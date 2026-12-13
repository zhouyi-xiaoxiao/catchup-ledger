"""Typed, serializable models for a small personal follow-up ledger."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

SCHEMA_VERSION = 1

def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

class ItemKind(str, Enum):
    ACTION_NEEDED = "action_needed"
    WAITING_ON = "waiting_on"
    DEADLINE = "deadline"
    FOLLOWUP = "followup"

class ItemStatus(str, Enum):
    OPEN = "open"
    SNOOZED = "snoozed"
    DONE = "done"
    CANCELLED = "cancelled"

@dataclass
class HistoryEvent:
    timestamp: str
    event: str
    detail: str = ""
    actor: str = "user"

    def to_dict(self) -> Dict[str, Any]:
        return {"timestamp": self.timestamp, "event": self.event, "detail": self.detail, "actor": self.actor}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "HistoryEvent":
        return cls(str(data.get("timestamp", "")), str(data.get("event", "")), str(data.get("detail", "")), str(data.get("actor", "user")))

@dataclass
class LedgerItem:
    id: str
    title: str
    kind: ItemKind = ItemKind.ACTION_NEEDED
    status: ItemStatus = ItemStatus.OPEN
    description: str = ""
    assignee: str = ""
    waiting_for: str = ""
    due_at: Optional[str] = None
    chase_at: Optional[str] = None
    snooze_until: Optional[str] = None
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)
    completed_at: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    history: List[HistoryEvent] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "title": self.title, "kind": self.kind.value, "status": self.status.value,
                "description": self.description, "assignee": self.assignee, "waiting_for": self.waiting_for,
                "due_at": self.due_at, "chase_at": self.chase_at, "snooze_until": self.snooze_until,
                "created_at": self.created_at, "updated_at": self.updated_at, "completed_at": self.completed_at,
                "tags": list(self.tags), "notes": list(self.notes), "history": [x.to_dict() for x in self.history]}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LedgerItem":
        try: kind = ItemKind(data.get("kind", ItemKind.ACTION_NEEDED.value))
        except ValueError: kind = ItemKind.ACTION_NEEDED
        try: status = ItemStatus(data.get("status", ItemStatus.OPEN.value))
        except ValueError: status = ItemStatus.OPEN
        return cls(id=str(data.get("id", "")), title=str(data.get("title", "")), kind=kind, status=status,
                   description=str(data.get("description", "")), assignee=str(data.get("assignee", "")),
                   waiting_for=str(data.get("waiting_for", "")), due_at=data.get("due_at"), chase_at=data.get("chase_at"),
                   snooze_until=data.get("snooze_until"), created_at=str(data.get("created_at", utc_now())),
                   updated_at=str(data.get("updated_at", data.get("created_at", utc_now()))), completed_at=data.get("completed_at"),
                   tags=[str(x) for x in data.get("tags", [])], notes=[str(x) for x in data.get("notes", [])],
                   history=[HistoryEvent.from_dict(x) for x in data.get("history", []) if isinstance(x, dict)])

@dataclass
class Ledger:
    schema_version: int = SCHEMA_VERSION
    next_id: int = 1
    items: List[LedgerItem] = field(default_factory=list)
    history: List[HistoryEvent] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {"schema_version": self.schema_version, "next_id": self.next_id,
                "items": [x.to_dict() for x in self.items], "history": [x.to_dict() for x in self.history]}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Ledger":
        items = [LedgerItem.from_dict(x) for x in data.get("items", []) if isinstance(x, dict)]
        maximum = max([int(x.id[1:]) for x in items if x.id.startswith("K") and x.id[1:].isdigit()] or [0])
        return cls(int(data.get("schema_version", SCHEMA_VERSION)), max(int(data.get("next_id", 1)), maximum + 1), items,
                   [HistoryEvent.from_dict(x) for x in data.get("history", []) if isinstance(x, dict)])
