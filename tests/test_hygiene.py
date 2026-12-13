import json, re, unittest
from pathlib import Path
ROOT = Path(__file__).parents[1]
class HygieneTests(unittest.TestCase):
    def test_no_machine_paths_or_private_markers(self):
        for path in ROOT.rglob("*"):
            if path.is_file() and ".git" not in path.parts and path.suffix not in (".pyc",):
                data = path.read_text(encoding="utf-8", errors="ignore")
                self.assertNotIn(chr(47) + "Users/", data, str(path)); self.assertNotIn("SECRET_TOKEN_" + "123", data, str(path)); self.assertNotIn("private." + "example", data, str(path))
    def test_sample_is_synthetic_and_valid(self):
        data = json.loads((ROOT / "examples/sample_ledger.json").read_text()); self.assertEqual(data["schema_version"], 1); self.assertEqual(len(data["items"]), 3); self.assertTrue(all(x["id"].startswith("K") for x in data["items"]))
    def test_citation_has_required_fields(self):
        text = (ROOT / "CITATION.cff").read_text(); self.assertIn("cff-version: 1.2.0", text); self.assertIn("title:", text); self.assertIn("authors:", text)

if __name__ == "__main__": unittest.main()
