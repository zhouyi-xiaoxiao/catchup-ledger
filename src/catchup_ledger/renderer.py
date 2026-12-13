"""Human and machine-readable ledger views."""
from __future__ import annotations
import json
from .engine import LedgerEngine
from .models import ItemStatus

def _line(item):
    text = "- [%s] **%s** %s" % ("x" if item.status == ItemStatus.DONE else " ", item.id, item.title)
    extras = []
    if item.waiting_for: extras.append("waiting for " + item.waiting_for)
    if item.due_at: extras.append("due " + item.due_at)
    if item.chase_at: extras.append("chase " + item.chase_at)
    return text + (" (" + ", ".join(extras) + ")" if extras else "")

def markdown_dashboard(engine):
    triage = engine.triage(); lines = ["# Catch-up ledger", "", "Generated at " + triage["now"], ""]
    sections = [("Overdue", triage["overdue"]), ("Chase now", triage["chase"]), ("Due soon", triage["due_soon"]), ("Waiting on others", triage["waiting"])]
    shown = set()
    for title, rows in sections:
        lines += ["## " + title, ""]
        unique = [x for x in rows if x.id not in shown]; shown.update(x.id for x in unique)
        lines += [_line(x) for x in unique] or ["_None._"]; lines.append("")
    lines += ["## Other open items", ""]
    lines += [_line(x) for x in triage["all"] if x.id not in shown] or ["_None._"]
    return "\n".join(lines).rstrip() + "\n"

def json_export(engine): return json.dumps(engine.store.load().to_dict(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
def terminal_digest(engine):
    triage = engine.triage(); return "open=%d overdue=%d due_soon=%d chase=%d waiting=%d" % (len(triage["all"]), len(triage["overdue"]), len(triage["due_soon"]), len(triage["chase"]), len(triage["waiting"]))
