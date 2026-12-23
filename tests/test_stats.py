import json, os, subprocess, sys, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "src"))
from catchup_ledger import LedgerEngine, LedgerStore
from catchup_ledger.engine import EngineError

NOW = datetime(2026, 1, 31, 12, tzinfo=timezone.utc)
def ago(days): return (NOW - timedelta(days=days)).isoformat().replace("+00:00", "Z")

class StatsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.path = Path(self.tmp.name) / "ledger.json"
        self.store = LedgerStore(self.path); self.store.initialize(); self.engine = LedgerEngine(self.store)
    def tearDown(self): self.tmp.cleanup()
    def fill(self):
        for title in ("old overdue", "fresh", "closed lately", "closed long ago", "asleep"): self.engine.add(title)
        with self.store.locked() as ledger:
            old, fresh, lately, long_ago, asleep = ledger.items
            old.created_at = old.updated_at = ago(20); old.due_at = ago(1)
            fresh.created_at = fresh.updated_at = ago(2)
            lately.created_at, lately.completed_at, lately.status = ago(10), ago(1), type(lately.status).DONE
            long_ago.created_at, long_ago.completed_at, long_ago.status = ago(30), ago(15), type(lately.status).CANCELLED
            asleep.created_at, asleep.updated_at, asleep.status, asleep.snooze_until, asleep.due_at = ago(4), ago(4), type(lately.status).SNOOZED, ago(1), ago(1)
    def test_counts(self):
        self.fill(); data = self.engine.stats(7, NOW)
        self.assertEqual((data["total"], data["open"], data["created"], data["closed"]), (5, 3, 2, 1))
        self.assertEqual((data["overdue"], data["untouched"], data["median_open_age_days"], data["closed_per_created"]), (1, 1, 4.0, 0.5))
        self.assertEqual(sum(data["open_by_kind"].values()), 3)
    def test_reading_stats_does_not_change_the_file(self):
        self.fill(); before = self.path.read_bytes(); self.engine.stats(7, NOW); self.assertEqual(self.path.read_bytes(), before)
    def test_empty_ledger_and_bad_window(self):
        data = self.engine.stats(); self.assertIsNone(data["median_open_age_days"]); self.assertIsNone(data["closed_per_created"])
        for days in (0, 10**6, 10**12):
            with self.assertRaises(EngineError): self.engine.stats(days)
    def test_cli(self):
        self.engine.add("One"); env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
        def run(*args): return subprocess.run([sys.executable, "-m", "catchup_ledger.cli", "--file", str(self.path), "stats", *args], env=env, text=True, capture_output=True)
        self.assertIn("created 1, closed 0", run().stdout); self.assertEqual(json.loads(run("--json").stdout)["open"], 1); self.assertEqual(run("--days", "0").returncode, 2)

if __name__ == "__main__": unittest.main()
