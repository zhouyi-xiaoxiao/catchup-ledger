import sys, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from catchup_ledger import DuplicateItem, EngineError, ItemKind, ItemStatus, LedgerEngine, LedgerStore, NotFound, parse_when

class EngineTests(unittest.TestCase):
    def setUp(self): self.tmp = tempfile.TemporaryDirectory(); self.engine = LedgerEngine(LedgerStore(Path(self.tmp.name) / "ledger.json"))
    def tearDown(self): self.tmp.cleanup()
    def test_add_assigns_stable_id_and_history(self):
        item = self.engine.add("Draft proposal", tags=["work"]); self.assertEqual(item.id, "K1"); self.assertEqual(item.history[0].event, "created")
    def test_duplicate_is_rejected_and_force_allows(self):
        self.engine.add("Same title")
        with self.assertRaises(DuplicateItem): self.engine.add(" same   title ")
        self.assertEqual(self.engine.add("Same title", force=True).id, "K2")
    def test_full_lifecycle_and_audit(self):
        item = self.engine.add("Lifecycle"); self.engine.note(item.id, "progress"); self.engine.snooze(item.id, "1h"); self.assertEqual(self.engine.get(item.id).status, ItemStatus.SNOOZED); self.engine.reopen(item.id); self.engine.done(item.id, actor="tester"); self.assertEqual(self.engine.get(item.id).status, ItemStatus.DONE); self.assertEqual(self.engine.get(item.id).history[-1].actor, "tester"); self.engine.reopen(item.id); self.assertEqual(self.engine.get(item.id).status, ItemStatus.OPEN)
    def test_wait_and_chase_triage(self):
        item = self.engine.add("Reply", kind=ItemKind.ACTION_NEEDED); self.engine.wait(item.id, "Alex", "1h"); now = datetime.now(timezone.utc) + timedelta(hours=2); triage = self.engine.triage(now); self.assertIn(item.id, [x.id for x in triage["chase"]]); self.assertIn(item.id, [x.id for x in triage["waiting"]])
    def test_due_overdue(self):
        item = self.engine.add("Deadline", due="1h"); now = datetime.now(timezone.utc) + timedelta(hours=2); self.assertIn(item.id, [x.id for x in self.engine.triage(now)["overdue"]])
    def test_snooze_wakes_in_triage(self):
        item = self.engine.add("Later"); self.engine.snooze(item.id, "1h"); now = datetime.now(timezone.utc) + timedelta(hours=2); self.engine.triage(now); self.assertEqual(self.engine.get(item.id).status, ItemStatus.OPEN)
    def test_search_and_filters(self):
        self.engine.add("Alpha", tags=["red"]); self.engine.add("Beta", kind=ItemKind.WAITING_ON, waiting_for="Alex"); self.assertEqual(len(self.engine.search("alp")), 1); self.assertEqual(len(self.engine.search(kind=ItemKind.WAITING_ON)), 1); self.assertEqual(len(self.engine.search(tag="red")), 1)
    def test_prefix_and_missing_id(self):
        item = self.engine.add("Find me"); self.assertEqual(self.engine.get(item.id[:2]).id, item.id)
        with self.assertRaises(NotFound): self.engine.get("K999")
    def test_invalid_date(self):
        with self.assertRaises(EngineError): parse_when("never")
    def test_cancel_and_snooze_closed_rejected(self):
        item = self.engine.add("Cancel"); self.engine.cancel(item.id)
        with self.assertRaises(EngineError): self.engine.snooze(item.id, "1d")
    def test_duplicate_detection(self):
        self.engine.add("One"); self.engine.add("One", force=True); self.assertEqual(len(self.engine.duplicates()), 1)
    def test_relative_date_units(self):
        now = datetime(2026, 1, 1, tzinfo=timezone.utc); self.assertTrue(parse_when("2h", now).startswith("2026-01-01T02")); self.assertTrue(parse_when("1d", now).startswith("2026-01-02")); self.assertTrue(parse_when("1w", now).startswith("2026-01-08"))
    def test_iso_date_normalization(self): self.assertEqual(parse_when("2026-02-03T10:20Z"), "2026-02-03T10:20:00Z")
    def test_date_without_timezone_is_utc(self): self.assertEqual(parse_when("2026-02-03 10:20"), "2026-02-03T10:20:00Z")
    def test_today_and_tomorrow(self):
        now = datetime(2026, 1, 1, 12, tzinfo=timezone.utc); self.assertIn("23:59:00Z", parse_when("today", now)); self.assertIn("2026-01-02", parse_when("tomorrow", now))
    def test_update_fields(self):
        item = self.engine.add("Update"); changed = self.engine.update(item.id, title="Updated", description="Details", assignee="Alex", tags=["x"], kind=ItemKind.FOLLOWUP); self.assertEqual(changed.title, "Updated"); self.assertEqual(changed.kind, ItemKind.FOLLOWUP); self.assertEqual(changed.tags, ["x"])
    def test_update_dates(self):
        item = self.engine.add("Dates"); self.assertEqual(self.engine.update(item.id, due_at="2d").due_at is not None, True); self.assertEqual(self.engine.update(item.id, chase_at=None).chase_at, None)
    def test_note_requires_text(self):
        item = self.engine.add("Note")
        with self.assertRaises(EngineError): self.engine.note(item.id, " ")
    def test_wait_replaces_kind_and_person(self):
        item = self.engine.add("Wait"); changed = self.engine.wait(item.id, "Jordan"); self.assertEqual(changed.kind, ItemKind.WAITING_ON); self.assertEqual(changed.waiting_for, "Jordan")
    def test_done_actor_is_recorded(self):
        item = self.engine.add("Actor"); self.engine.done(item.id, "reviewer"); self.assertEqual(self.engine.get(item.id).history[-1].actor, "reviewer")
    def test_cancel_reopen_clears_completion(self):
        item = self.engine.add("Cancel reopen"); self.engine.cancel(item.id); self.engine.reopen(item.id); self.assertIsNone(self.engine.get(item.id).completed_at)
    def test_search_is_case_insensitive(self): self.engine.add("Case Sensitive"); self.assertEqual(len(self.engine.search("CASE")), 1)
    def test_search_description_and_waiting_for(self):
        self.engine.add("One", description="unique phrase"); self.engine.add("Two", waiting_for="Taylor"); self.assertEqual(len(self.engine.search("unique")), 1); self.assertEqual(len(self.engine.search("taylor")), 1)
    def test_search_status(self):
        item = self.engine.add("Status"); self.engine.done(item.id); self.assertEqual(len(self.engine.search(status=ItemStatus.DONE)), 1); self.assertEqual(len(self.engine.search(status=ItemStatus.OPEN)), 0)
    def test_triage_does_not_show_snoozed_as_due(self):
        item = self.engine.add("Snoozed due", due="1h"); self.engine.snooze(item.id, "1d"); now = datetime.now(timezone.utc) + timedelta(hours=2); self.assertNotIn(item.id, [x.id for x in self.engine.triage(now)["overdue"]])
    def test_triage_due_soon(self):
        item = self.engine.add("Soon", due="2d"); now = datetime.now(timezone.utc); self.assertIn(item.id, [x.id for x in self.engine.triage(now)["due_soon"]])
    def test_history_has_note_detail(self):
        item = self.engine.add("History"); self.engine.note(item.id, "checkpoint"); self.assertEqual(self.engine.get(item.id).history[-1].detail, "checkpoint")
    def test_ids_continue_after_reload(self):
        self.engine.add("A"); self.engine.add("B"); other = LedgerEngine(self.engine.store); self.assertEqual(other.add("C").id, "K3")
    def test_cancel_status_filter(self):
        item = self.engine.add("Cancelled"); self.engine.cancel(item.id); self.assertEqual(self.engine.search(status=ItemStatus.CANCELLED)[0].id, item.id)
    def test_deadline_kind(self): self.assertEqual(self.engine.add("Deadline", kind=ItemKind.DEADLINE).kind, ItemKind.DEADLINE)
    def test_followup_kind(self): self.assertEqual(self.engine.add("Follow", kind=ItemKind.FOLLOWUP).kind, ItemKind.FOLLOWUP)

if __name__ == "__main__": unittest.main()
