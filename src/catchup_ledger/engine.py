"""Business rules for adding, triaging, and closing ledger items."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
import re
from statistics import median
from .models import HistoryEvent, ItemKind, ItemStatus, LedgerItem, utc_now

class EngineError(Exception): pass
class NotFound(EngineError): pass
class DuplicateItem(EngineError): pass
UTC = timezone.utc

def parse_when(value, now=None):
    if value is None or str(value).strip() == "": return None
    text = str(value).strip(); now = now or datetime.now(UTC)
    match = re.fullmatch(r"(\d+)\s*([hdw])", text.lower())
    if match:
        return (now + timedelta(seconds=int(match.group(1)) * {"h": 3600, "d": 86400, "w": 604800}[match.group(2)])).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    named = {"today": (0, 23, 59), "tomorrow": (1, 23, 59), "明天": (1, 23, 59)}
    if text.lower() in named:
        days, hour, minute = named[text.lower()]; target = now + timedelta(days=days)
        return target.replace(hour=hour, minute=minute, second=0, microsecond=0).isoformat().replace("+00:00", "Z")
    normalized = text.replace("/", "-").replace("T", " ")
    if normalized.endswith("Z"): normalized = normalized[:-1] + "+00:00"
    try: parsed = datetime.fromisoformat(normalized)
    except ValueError as exc: raise EngineError("invalid date or duration: %s" % value) from exc
    if parsed.tzinfo is None: parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")

def dt_value(value):
    if not value: return None
    try: return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
    except (ValueError, TypeError): return None

def _event(item, event, detail="", actor="user"): item.history.append(HistoryEvent(utc_now(), event, detail, actor))

def _find(ledger, item_id):
    exact = [x for x in ledger.items if x.id.lower() == str(item_id).lower()]
    if not exact and len(str(item_id)) >= 2: exact = [x for x in ledger.items if x.id.lower().startswith(str(item_id).lower())]
    if len(exact) != 1: raise NotFound("item not found or identifier is ambiguous: %s" % item_id)
    return exact[0]

class LedgerEngine:
    def __init__(self, store): self.store = store
    def add(self, title, kind=ItemKind.ACTION_NEEDED, **kwargs):
        title = " ".join(str(title).split())
        if not title: raise EngineError("title cannot be empty")
        force = kwargs.pop("force", False); tags = kwargs.pop("tags", None)
        due_at, chase_at = parse_when(kwargs.pop("due", None)), parse_when(kwargs.pop("chase", None))
        with self.store.locked() as ledger:
            duplicate = next((x for x in ledger.items if x.status in (ItemStatus.OPEN, ItemStatus.SNOOZED) and x.title.casefold() == title.casefold()), None)
            if duplicate and not force: raise DuplicateItem("possible duplicate of %s" % duplicate.id)
            item = LedgerItem("K%d" % ledger.next_id, title, ItemKind(kind), ItemStatus.OPEN,
                              kwargs.pop("description", ""), kwargs.pop("assignee", ""), kwargs.pop("waiting_for", ""), due_at, chase_at,
                              tags=[str(x) for x in (tags or []) if str(x).strip()])
            ledger.next_id += 1; _event(item, "created", "item added"); ledger.items.append(item)
            ledger.history.append(HistoryEvent(utc_now(), "created", item.id + " " + title)); return item
    def get(self, item_id): return _find(self.store.load(), item_id)
    def update(self, item_id, **changes):
        with self.store.locked() as ledger:
            item = _find(ledger, item_id)
            for key, value in changes.items():
                if key not in {"title", "description", "assignee", "waiting_for", "kind", "due_at", "chase_at", "tags"}: continue
                if key in {"due_at", "chase_at"}: value = parse_when(value)
                if key == "kind" and not isinstance(value, ItemKind): value = ItemKind(value)
                setattr(item, key, value)
            item.updated_at = utc_now(); _event(item, "updated", ", ".join(changes)); return item
    def note(self, item_id, text, actor="user"):
        if not str(text).strip(): raise EngineError("note cannot be empty")
        with self.store.locked() as ledger:
            item = _find(ledger, item_id); item.notes.append(str(text).strip()); item.updated_at = utc_now(); _event(item, "note", str(text).strip(), actor); return item
    def snooze(self, item_id, until):
        wake = parse_when(until)
        with self.store.locked() as ledger:
            item = _find(ledger, item_id)
            if item.status in (ItemStatus.DONE, ItemStatus.CANCELLED): raise EngineError("closed items cannot be snoozed")
            item.status, item.snooze_until, item.updated_at = ItemStatus.SNOOZED, wake, utc_now(); _event(item, "snoozed", wake); return item
    def wait(self, item_id, waiting_for, chase=None):
        with self.store.locked() as ledger:
            item = _find(ledger, item_id); item.kind = ItemKind.WAITING_ON; item.waiting_for = str(waiting_for).strip(); item.chase_at = parse_when(chase); item.updated_at = utc_now(); _event(item, "waiting", item.waiting_for); return item
    def _close(self, item_id, status, actor):
        with self.store.locked() as ledger:
            item = _find(ledger, item_id); item.status, item.completed_at, item.snooze_until, item.updated_at = status, utc_now(), None, utc_now(); _event(item, status.value, "closed", actor); return item
    def done(self, item_id, actor="user"): return self._close(item_id, ItemStatus.DONE, actor)
    def cancel(self, item_id, actor="user"): return self._close(item_id, ItemStatus.CANCELLED, actor)
    def reopen(self, item_id):
        with self.store.locked() as ledger:
            item = _find(ledger, item_id); item.status, item.completed_at, item.snooze_until, item.updated_at = ItemStatus.OPEN, None, None, utc_now(); _event(item, "reopened"); return item
    def search(self, text="", status=None, kind=None, tag=None):
        needle = str(text).casefold(); return [x for x in self.store.load().items if (not needle or needle in (x.title + " " + x.description + " " + x.waiting_for).casefold()) and (status is None or x.status == status) and (kind is None or x.kind == kind) and (tag is None or tag in x.tags)]
    def triage(self, now=None):
        now = now or datetime.now(UTC)
        with self.store.locked() as ledger:
            for item in ledger.items:
                if item.status == ItemStatus.SNOOZED and (dt_value(item.snooze_until) or now) <= now:
                    item.status = ItemStatus.OPEN; item.snooze_until = None; item.updated_at = utc_now(); _event(item, "woke", "snooze elapsed")
            items = ledger.items
            open_items = [x for x in items if x.status in (ItemStatus.OPEN, ItemStatus.SNOOZED)]
            overdue = [x for x in open_items if dt_value(x.due_at) and dt_value(x.due_at) < now and x.status == ItemStatus.OPEN]
            due_soon = [x for x in open_items if dt_value(x.due_at) and now <= dt_value(x.due_at) <= now + timedelta(days=3) and x.status == ItemStatus.OPEN]
            chase = [x for x in open_items if dt_value(x.chase_at) and dt_value(x.chase_at) <= now and x.status == ItemStatus.OPEN]
            waiting = [x for x in open_items if x.kind == ItemKind.WAITING_ON and x.status == ItemStatus.OPEN]
            return {"now": now.isoformat().replace("+00:00", "Z"), "all": open_items, "overdue": overdue, "due_soon": due_soon, "chase": chase, "waiting": waiting}
    def stats(self, days=7, now=None):
        """Read-only flow and age numbers. Never wakes snoozed items or writes the ledger."""
        if days < 1: raise EngineError("days must be at least 1")
        now = now or datetime.now(UTC)
        try: cut = now - timedelta(days=days)
        except OverflowError as exc: raise EngineError("days is too large") from exc
        items = self.store.load().items
        active = [x for x in items if x.status in (ItemStatus.OPEN, ItemStatus.SNOOZED)]
        created = [x for x in items if dt_value(x.created_at) and dt_value(x.created_at) >= cut]
        closed = [x for x in items if x.status in (ItemStatus.DONE, ItemStatus.CANCELLED) and dt_value(x.completed_at) and dt_value(x.completed_at) >= cut]
        ages = [(now - dt_value(x.created_at)).total_seconds() / 86400 for x in active if dt_value(x.created_at)]
        overdue = [x for x in active if x.status == ItemStatus.OPEN and dt_value(x.due_at) and dt_value(x.due_at) < now]
        untouched = [x for x in active if dt_value(x.updated_at) and dt_value(x.updated_at) < cut]
        return {"now": now.isoformat().replace("+00:00", "Z"), "days": days, "total": len(items), "open": len(active),
                "open_by_kind": {k.value: sum(1 for x in active if x.kind == k) for k in ItemKind},
                "created": len(created), "closed": len(closed), "closed_per_created": round(len(closed) / len(created), 2) if created else None,
                "overdue": len(overdue), "untouched": len(untouched), "median_open_age_days": round(median(ages), 1) if ages else None}
    def duplicates(self):
        rows = self.search(status=ItemStatus.OPEN); return [(left, right) for i, left in enumerate(rows) for right in rows[i + 1:] if left.title.casefold() == right.title.casefold()]
