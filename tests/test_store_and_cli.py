import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from catchup_ledger import Ledger, LedgerStore, LedgerEngine
from catchup_ledger.renderer import json_export, markdown_dashboard, terminal_digest

ROOT = Path(__file__).parents[1]
class StoreAndCliTests(unittest.TestCase):
    def setUp(self): self.tmp = tempfile.TemporaryDirectory(); self.path = Path(self.tmp.name) / "ledger.json"; self.store = LedgerStore(self.path); self.engine = LedgerEngine(self.store); self.store.initialize()
    def tearDown(self): self.tmp.cleanup()
    def test_atomic_save_backup(self):
        item = self.engine.add("First"); self.engine.note(item.id, "second"); self.assertTrue(self.path.exists()); self.assertTrue(self.store.backup_path.exists()); self.assertEqual(json.loads(self.path.read_text())["schema_version"], 1); self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
    def test_markdown_json_digest(self):
        self.engine.add("Dashboard item", due="1d"); self.assertIn("# Catch-up ledger", markdown_dashboard(self.engine)); self.assertIn("Dashboard item", json_export(self.engine)); self.assertIn("open=1", terminal_digest(self.engine))
    def test_cli_all_subcommands(self):
        env = dict(os.environ); env["PYTHONPATH"] = str(ROOT / "src")
        def run(*args): return subprocess.run([sys.executable, "-m", "catchup_ledger.cli", "--file", str(self.path), *args], cwd=ROOT, env=env, text=True, capture_output=True)
        for args in (("init",), ("add", "CLI item"), ("list",), ("show", "K1"), ("note", "K1", "memo"), ("wait", "K1", "Alex", "--chase", "1d"), ("snooze", "K1", "1h"), ("reopen", "K1"), ("done", "K1"), ("reopen", "K1"), ("cancel", "K1"), ("triage",), ("triage", "--digest"), ("export",), ("export", "--format", "markdown")):
            result = run(*args); self.assertEqual(result.returncode, 0, (args, result.stderr))
    def test_lock_file_is_created(self): self.engine.add("Lock"); self.assertTrue(self.store.lock_path.exists())

if __name__ == "__main__": unittest.main()
