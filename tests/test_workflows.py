"""Run the workflow scripts under Node with a scripted agent, without calling a model."""
import json, shutil, subprocess, unittest
from pathlib import Path
ROOT = Path(__file__).parents[1]
HARNESS = r"""
const fs = require('fs')
const [file, input] = [process.argv[1], JSON.parse(process.argv[2])]
const source = fs.readFileSync(file, 'utf8').replace(/^export const meta/, 'const meta')
const calls = []
const agent = async (prompt, o) => { calls.push({ label: o.label, prompt }); const r = input.replies[o.label]; return r === undefined ? null : r }
const parallel = (thunks) => Promise.all(thunks.map(t => t()))
const AsyncFunction = (async () => {}).constructor
new AsyncFunction('agent', 'parallel', 'phase', 'log', 'args', source)(agent, parallel, () => {}, () => {}, input.args)
  .then(result => console.log(JSON.stringify({ result, calls })), e => { console.error(e.message); process.exit(3) })
"""
ARGS = {"ledger": "/tmp/ledger.json", "today": "2026-01-31", "readers": 2, "ids": ["K1", "K2", "K3", "K4"]}
LANE_ARGS = dict(ARGS, ids=["K1", "K2", "K3", "K4", "K5", "K6"])

def triage_row(item, cls, sensitive=False):
    return {"id": item, "cls": cls, "hard_date": "", "sensitive": sensitive, "question": "", "default_action": "", "why": "", "batch_key": ""}
def lane_row(item, kind, risk="none", ready=True, flight=False):
    return {"id": item, "kind": kind, "risk": risk, "in_flight": flight, "ready_now": ready, "hard_date": "", "cwd": "", "next": "", "evidence": ""}

@unittest.skipUnless(shutil.which("node"), "node is not installed")
class WorkflowTests(unittest.TestCase):
    def run_script(self, name, replies, args=ARGS, code=0):
        out = subprocess.run(["node", "-e", HARNESS, str(ROOT / "workflows" / name), json.dumps({"replies": replies, "args": args})], text=True, capture_output=True)
        self.assertEqual(out.returncode, code, out.stderr); return json.loads(out.stdout) if code == 0 else out.stderr

    def triage_replies(self):
        return {"classify:1/2": {"rows": [triage_row("K1", "stale"), triage_row("K3", "stale", True)]},
                "classify:2/2": {"rows": [triage_row("K2", "stale"), triage_row("K4", "batch")]},
                "synthesize": {"questions": [], "stale_ids": ["K1", "K2", "K3"], "batches": [{"name": "b", "ids": ["K4"], "status": ""}]},
                "verify": {"stale_remove": [{"id": "K2", "why": "refund open"}], "batch_remove": [], "question_fixes": [], "missed_urgent": []}}
    def test_triage_closes_only_checked_known_nonsensitive_items(self):
        result = self.run_script("needs-you-triage.js", self.triage_replies())["result"]
        self.assertEqual(result["close_candidates"], ["K1"]); self.assertTrue(result["complete"]); self.assertEqual(result["batches"][0]["ids"], ["K4"])
    def test_triage_without_verifier_closes_nothing(self):
        replies = self.triage_replies(); del replies["verify"]; result = self.run_script("needs-you-triage.js", replies)["result"]
        self.assertFalse(result["verified"]); self.assertEqual(result["close_candidates"], [])
    def test_triage_reports_a_failed_reader(self):
        replies = self.triage_replies(); del replies["classify:2/2"]; result = self.run_script("needs-you-triage.js", replies)["result"]
        self.assertFalse(result["complete"]); self.assertEqual(result["failed_readers"], [2]); self.assertEqual(result["expected"], 4)
        self.assertEqual((result["close_candidates"], result["batches"]), ([], []))
    def test_triage_does_not_close_an_item_it_also_asks_about(self):
        for place in ("questions", "missed_urgent"):
            replies = self.triage_replies()
            if place == "questions": replies["synthesize"]["questions"] = [{"n": 1, "question": "q", "default_action": "", "ids": ["K1"], "why_now": ""}]
            else: replies["verify"]["missed_urgent"] = [{"id": "K1", "question": "q", "why": ""}]
            self.assertEqual(self.run_script("needs-you-triage.js", replies)["result"]["close_candidates"], [], place)
    def test_triage_with_a_missing_item_closes_nothing(self):
        replies = self.triage_replies(); replies["classify:2/2"]["rows"].pop(); result = self.run_script("needs-you-triage.js", replies)["result"]
        self.assertEqual((result["complete"], result["close_candidates"], result["batches"]), (False, [], []))

    def test_triage_lists_items_the_synthesis_left_out(self):
        replies = self.triage_replies(); replies["synthesize"]["stale_ids"] = []; replies["synthesize"]["batches"] = []
        result = self.run_script("needs-you-triage.js", replies)["result"]
        self.assertEqual((result["close_candidates"], result["not_selected"]), ([], ["K1", "K2", "K3", "K4"]))
    def test_triage_with_a_repeated_or_invented_item_proposes_nothing(self):
        question = lambda *ids: {"n": 1, "question": "q", "default_action": "", "ids": list(ids), "why_now": ""}
        def stale(s): s["stale_ids"].append("K99")
        def batch(s): s["batches"][0]["ids"].append("K99")
        def asked(s): s["questions"].append(question("K99"))
        def stale_twice(s): s["stale_ids"].append("K1")
        def stale_and_batch(s): s["batches"][0]["ids"].append("K1")
        def stale_and_asked(s): s["questions"].append(question("K1"))
        def two_batches(s): s["batches"].append({"name": "c", "ids": ["K4"], "status": ""})
        for change, repeated, unknown in ((stale, [], ["K99"]), (batch, [], ["K99"]), (asked, [], ["K99"]), (stale_twice, ["K1"], []), (stale_and_batch, ["K1"], []), (stale_and_asked, ["K1"], []), (two_batches, ["K4"], [])):
            replies = self.triage_replies(); change(replies["synthesize"]); result = self.run_script("needs-you-triage.js", replies)["result"]
            self.assertEqual((result["complete"], result["close_candidates"], result["batches"]), (False, [], []), change.__name__)
            self.assertEqual(result["proposal_problems"], {"repeated": repeated, "unknown": unknown}, change.__name__)
    def test_triage_closes_and_batches_only_what_readers_classed_that_way(self):
        replies = self.triage_replies(); replies["synthesize"]["stale_ids"] = ["K1", "K4"]; replies["synthesize"]["batches"] = [{"name": "b", "ids": ["K3"], "status": ""}]
        result = self.run_script("needs-you-triage.js", replies)["result"]
        self.assertEqual((result["complete"], result["close_candidates"], result["batches"], result["not_selected"]), (True, ["K1"], [], ["K2", "K3", "K4"]))
    def test_an_objection_to_an_unknown_item_voids_the_check(self):
        triage = self.triage_replies(); triage["verify"]["stale_remove"] = [{"id": "k1", "why": "open"}]
        result = self.run_script("needs-you-triage.js", triage)["result"]; self.assertEqual((result["verified"], result["close_candidates"], result["batches"]), (False, [], []))
        for key, value in (("remove_from_groups", {"id": "k1", "reason": "r"}), ("not_closable", {"id": "k5", "reason": "r"}), ("brief_fixes", {"group": "other", "fix": "f"})):
            lanes = self.lane_replies(); lanes["verify"][key] = [value]; result = self.route(lanes)
            self.assertEqual((result["verified"], result["groups"], result["close_candidates"]), (False, [], []), key)

    def lane_replies(self):
        rows = [lane_row("K1", "check"), lane_row("K2", "build"), lane_row("K3", "release", "production"), lane_row("K4", "draft", flight=True), lane_row("K5", "done_or_moot"), lane_row("K6", "wait")]
        return {"classify:1/2": {"rows": rows[0::2]}, "classify:2/2": {"rows": rows[1::2]},
                "plan": {"groups": [{"group": "a", "cwd": "/tmp", "ids": ["K1"], "brief": "b"}, {"group": "b", "cwd": "/tmp", "ids": ["K2"], "brief": "b"}], "close_candidates": [{"id": "K5", "evidence": "merged"}],
                         "owner_back": [], "waiting": [{"id": "K6", "who": "Alex", "chase": ""}], "hold": [{"ids": ["K3", "K4"], "reason": "r"}]},
                "verify": {"remove_from_groups": [], "brief_fixes": [], "not_closable": []}}
    def route(self, replies): return self.run_script("agent-lane-routing.js", replies, LANE_ARGS)["result"]
    def held(self, result): return sorted(i for h in result["hold"] for i in h["ids"])
    def test_routing_accepts_a_plan_that_places_every_item_once(self):
        replies = self.lane_replies(); replies["verify"]["brief_fixes"] = [{"group": "b", "fix": "add a check"}]; result = self.route(replies)
        self.assertEqual((result["complete"], result["verified"], result["unplaced"]), (True, True, []))
        self.assertEqual([(g["ids"], g["brief_fixes"]) for g in result["groups"]], [(["K1"], []), (["K2"], ["add a check"])]); self.assertEqual([x["id"] for x in result["close_candidates"]], ["K5"])
    def test_routing_with_an_item_left_out_of_the_plan_proposes_nothing(self):
        def no_group(p): p["groups"].pop()
        def no_close(p): p["close_candidates"].clear()
        def no_wait(p): p["waiting"].clear()
        def no_hold(p): p["hold"][0]["ids"].remove("K3")
        for change, item in ((no_group, "K2"), (no_close, "K5"), (no_wait, "K6"), (no_hold, "K3")):
            replies = self.lane_replies(); change(replies["plan"]); result = self.route(replies)
            self.assertEqual((result["complete"], result["verified"], result["groups"], result["close_candidates"]), (False, False, [], []), item)
            self.assertEqual(result["plan_problems"], {"left_out": [item], "repeated": [], "unknown": []}); self.assertIn(item, result["unplaced"])
    def test_routing_with_a_repeated_or_invented_item_proposes_nothing(self):
        for ids, repeated, unknown in ((["K1"], ["K1"], []), (["K5"], ["K5"], []), (["K3"], ["K3"], []), (["K99"], [], ["K99"])):
            replies = self.lane_replies(); replies["plan"]["hold"].append({"ids": ids, "reason": "r"}); result = self.route(replies)
            self.assertEqual((result["complete"], result["groups"], result["close_candidates"]), (False, [], []), ids)
            self.assertEqual(result["plan_problems"], {"left_out": [], "repeated": repeated, "unknown": unknown}); self.assertNotIn("K99", self.held(result))
        replies = self.lane_replies(); replies["plan"]["groups"][0]["ids"] = ["K1", "K1"]; self.assertEqual(self.route(replies)["plan_problems"]["repeated"], ["K1"])
    def test_routing_enforces_the_safety_filter_in_code(self):
        for unsafe in ("K3", "K4"):
            replies = self.lane_replies(); replies["plan"]["hold"][0]["ids"].remove(unsafe); replies["plan"]["groups"][0]["ids"].append(unsafe); result = self.route(replies)
            self.assertEqual(([g["ids"] for g in result["groups"]], self.held(result), result["unplaced"]), ([["K2"]], ["K1", "K3", "K4"], []))
        replies = self.lane_replies(); replies["plan"]["waiting"] = []; replies["plan"]["close_candidates"].append({"id": "K6", "evidence": "e"}); result = self.route(replies)
        self.assertEqual(([x["id"] for x in result["close_candidates"]], self.held(result)), (["K5"], ["K3", "K4", "K6"]))
    def test_routing_holds_what_the_verifier_rejects(self):
        replies = self.lane_replies(); replies["verify"].update(remove_from_groups=[{"id": "K2", "reason": "collides"}], not_closable=[{"id": "K5", "reason": "not merged"}]); result = self.route(replies)
        self.assertEqual(([g["ids"] for g in result["groups"]], result["close_candidates"], self.held(result), result["unplaced"]), ([["K1"]], [], ["K2", "K3", "K4", "K5"], []))
    def test_routing_without_plan_or_verifier_proposes_nothing(self):
        for label in ("plan", "verify"):
            replies = self.lane_replies(); del replies[label]; result = self.route(replies)
            self.assertEqual((result["complete"], result["verified"], result["groups"], result["close_candidates"]), (label == "verify", False, [], []))
    def test_routing_with_a_failed_reader_or_missing_item_hands_out_nothing(self):
        failed = self.lane_replies(); del failed["classify:2/2"]; short = self.lane_replies(); short["classify:2/2"]["rows"].pop()
        for replies in (failed, short):
            result = self.route(replies); self.assertEqual((result["complete"], result["groups"], result["close_candidates"]), (False, [], []))
    def test_readers_cannot_hide_or_invent_items(self):
        triage = self.triage_replies(); triage["classify:1/2"]["rows"].pop(0); result = self.run_script("needs-you-triage.js", triage)["result"]
        self.assertEqual((result["complete"], result["missing"], result["close_candidates"]), (False, ["K1"], []))
        triage = self.triage_replies(); triage["synthesize"]["questions"] = [{"n": 1, "question": "q", "default_action": "", "ids": ["K99"], "why_now": ""}]
        self.assertEqual(self.run_script("needs-you-triage.js", triage)["result"]["questions"], [])
        lanes = self.lane_replies(); lanes["classify:1/2"]["rows"].append(lane_row("K99", "build")); result = self.route(lanes)
        self.assertEqual((result["complete"], len(result["groups"]), len(result["rows"])), (True, 2, 6))
    def test_an_item_with_two_rows_counts_as_not_read(self):
        triage = self.triage_replies(); triage["classify:1/2"]["rows"].append(triage_row("K1", "decide", True)); result = self.run_script("needs-you-triage.js", triage)["result"]
        self.assertEqual((result["complete"], result["missing"], result["close_candidates"]), (False, ["K1"], []))
        lanes = self.lane_replies(); lanes["classify:1/2"]["rows"].append(lane_row("K1", "release", "production")); result = self.route(lanes)
        self.assertEqual((result["complete"], result["missing"], result["groups"]), (False, ["K1"], []))
    def test_missing_args_are_rejected(self):
        for name in ("needs-you-triage.js", "agent-lane-routing.js"): self.assertIn("args.ledger", self.run_script(name, {}, {}, 3)); self.assertIn("args.ids", self.run_script(name, {}, {"ledger": "/tmp/l.json", "today": "2026-01-31"}, 3))

if __name__ == "__main__": unittest.main()
