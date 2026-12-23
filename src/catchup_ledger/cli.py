"""Command line interface for catchup-ledger."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from .engine import DuplicateItem, EngineError, LedgerEngine
from .models import ItemKind, ItemStatus
from .renderer import json_export, markdown_dashboard, terminal_digest
from .store import LedgerStore

def parser():
    ap = argparse.ArgumentParser(prog="catchup-ledger", description="Track follow-ups, waiting items, deadlines, and next actions.")
    ap.add_argument("--file", default="ledger.json", help="ledger JSON path")
    sub = ap.add_subparsers(dest="command")
    sub.add_parser("init", help="create a ledger")
    add = sub.add_parser("add", help="add an item"); add.add_argument("title"); add.add_argument("--kind", choices=[x.value for x in ItemKind], default="action_needed"); add.add_argument("--description", default=""); add.add_argument("--assignee", default=""); add.add_argument("--wait", default="", dest="waiting_for"); add.add_argument("--due", default=""); add.add_argument("--chase", default=""); add.add_argument("--tag", action="append", default=[]); add.add_argument("--force", action="store_true")
    listing = sub.add_parser("list", help="list items"); listing.add_argument("--status", choices=[x.value for x in ItemStatus]); listing.add_argument("--kind", choices=[x.value for x in ItemKind]); listing.add_argument("--search", default="")
    show = sub.add_parser("show", help="show an item"); show.add_argument("id")
    tri = sub.add_parser("triage", help="show a Markdown triage dashboard"); tri.add_argument("--digest", action="store_true")
    note = sub.add_parser("note", help="add a note"); note.add_argument("id"); note.add_argument("text")
    wait = sub.add_parser("wait", help="mark an item as waiting"); wait.add_argument("id"); wait.add_argument("waiting_for"); wait.add_argument("--chase", default="")
    snooze = sub.add_parser("snooze", help="snooze an item"); snooze.add_argument("id"); snooze.add_argument("until")
    for name in ("done", "reopen", "cancel"):
        cmd = sub.add_parser(name); cmd.add_argument("id")
    export = sub.add_parser("export", help="export JSON or Markdown"); export.add_argument("--format", choices=("json", "markdown"), default="json")
    stats = sub.add_parser("stats", help="show whether the ledger is being worked down"); stats.add_argument("--days", type=int, default=7); stats.add_argument("--json", action="store_true")
    demo = sub.add_parser("demo", help="create a synthetic demo ledger"); demo.add_argument("--fresh", action="store_true")
    return ap

def main(argv=None):
    args = parser().parse_args(argv); store = LedgerStore(args.file); engine = LedgerEngine(store)
    try:
        if args.command in (None, "init"):
            store.initialize(); print("initialized %s" % Path(args.file)); return 0
        if args.command == "add":
            item = engine.add(args.title, ItemKind(args.kind), description=args.description, assignee=args.assignee, waiting_for=args.waiting_for, due=args.due, chase=args.chase, tags=args.tag, force=args.force); print("added %s: %s" % (item.id, item.title)); return 0
        if args.command == "list":
            rows = engine.search(args.search, status=ItemStatus(args.status) if args.status else None, kind=ItemKind(args.kind) if args.kind else None); print(json.dumps([x.to_dict() for x in rows], ensure_ascii=False, indent=2)); return 0
        if args.command == "show": print(json.dumps(engine.get(args.id).to_dict(), ensure_ascii=False, indent=2)); return 0
        if args.command == "triage": print(terminal_digest(engine) if args.digest else markdown_dashboard(engine), end=""); return 0
        if args.command == "note": engine.note(args.id, args.text); print("noted %s" % args.id); return 0
        if args.command == "wait": engine.wait(args.id, args.waiting_for, args.chase); print("waiting %s" % args.id); return 0
        if args.command == "snooze": engine.snooze(args.id, args.until); print("snoozed %s" % args.id); return 0
        if args.command == "done": engine.done(args.id); print("done %s" % args.id); return 0
        if args.command == "reopen": engine.reopen(args.id); print("reopened %s" % args.id); return 0
        if args.command == "cancel": engine.cancel(args.id); print("cancelled %s" % args.id); return 0
        if args.command == "export": print(json_export(engine) if args.format == "json" else markdown_dashboard(engine), end=""); return 0
        if args.command == "stats":
            data = engine.stats(args.days)
            if args.json: print(json.dumps(data, ensure_ascii=False, indent=2)); return 0
            print("open %d (%s)" % (data["open"], ", ".join("%s %d" % kv for kv in data["open_by_kind"].items())))
            print("last %d days: created %d, closed %d" % (data["days"], data["created"], data["closed"]))
            print("overdue %d, untouched for %d+ days %d, median open age %s days" % (data["overdue"], data["days"], data["untouched"], "n/a" if data["median_open_age_days"] is None else data["median_open_age_days"])); return 0
        if args.command == "demo":
            if args.fresh and store.exists(): store.path.unlink()
            if not store.exists(): store.initialize()
            for title, kind, waiting in (("Review demo outline", ItemKind.ACTION_NEEDED, ""), ("Confirm demo meeting", ItemKind.WAITING_ON, "Alice"), ("Send weekly follow-up", ItemKind.FOLLOWUP, "")):
                try: engine.add(title, kind, waiting_for=waiting)
                except DuplicateItem: pass
            print(markdown_dashboard(engine), end=""); return 0
        parser().print_help(); return 0
    except (EngineError, DuplicateItem) as exc:
        print("error: %s" % exc, file=sys.stderr); return 2

if __name__ == "__main__": raise SystemExit(main())
