"""The correction flow: what the server saves, what the page tells the person, and the landing page sample.
Run from the project folder:  python -m unittest discover -s tests -t . -v

The server tests run the app in a separate process with a temporary review file and no AI key, so they never touch
saved decisions or call Gemini. The page tests run the real functions from static/index.html in Node, and are
skipped when Node is not installed.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
SAMPLE = "email_416"      # the landing page example: one digit apart in the gross weight
BLANK = "email_516"       # a review case with a blank value
WEIGHT = "gross_weight_kg"

SCRIPT = r'''
import json, sys
from pathlib import Path
import app, store

app.STORE = store.FileStore(Path(sys.argv[1]) / "reviews.json")
c = app.app.test_client()
SAMPLE, BLANK, WEIGHT = sys.argv[2:5]
get = lambda eid: c.get(f"/api/emails/{eid}").get_json()
listed = lambda eid: next(e for e in c.get("/api/emails").get_json()["emails"] if e["id"] == eid)
sides = lambda d: tuple({r["field"]: r[s] for r in d["table"]} for s in ("si", "bl"))
out = {}

out["before"] = get(SAMPLE)
si, bl = sides(out["before"])

r = c.post(f"/api/emails/{SAMPLE}/recheck", json={"si": si, "bl": {**bl, WEIGHT: "999,999 KG"}})
out["still_wrong"] = r.get_json()

r = c.post(f"/api/emails/{SAMPLE}/recheck", json={"si": si, "bl": {**bl, WEIGHT: si[WEIGHT]}, "note": "fixed"})
out["accepted_code"], out["accepted"], out["accepted_listed"] = r.status_code, r.get_json(), listed(SAMPLE)
out["accepted_again"] = get(SAMPLE)

out["undone"] = c.delete(f"/api/emails/{SAMPLE}/review").get_json()
out["undone_listed"] = listed(SAMPLE)

r = c.post(f"/api/emails/{SAMPLE}/recheck", json={"si": si, "bl": {**bl, WEIGHT: ""}})
out["blank_code"], out["blank_error"], out["after_blank"] = r.status_code, r.get_json()["error"], get(SAMPLE)

review = get(BLANK)
out["review_before"] = review
filled = {s: {f: (review["form"][s].get(f) if isinstance(review.get("form"), dict) else None) for f in si}
          for s in ("si", "bl")}
for f in si:
    one = filled["si"][f] or filled["bl"][f]
    filled["si"][f] = filled["si"][f] or one
    filled["bl"][f] = filled["bl"][f] or one
r = c.post(f"/api/emails/{BLANK}/recheck", json=filled)
out["review_code"], out["review_after"] = r.status_code, r.get_json()
c.delete(f"/api/emails/{BLANK}/review")

out["resolved"] = c.post(f"/api/emails/{BLANK}/resolve", json={"note": "asked the sender"}).get_json()
out["reopened"] = c.delete(f"/api/emails/{BLANK}/review").get_json()
print("RESULT " + json.dumps(out))
'''


class ServerCorrectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = {**os.environ, "GEMINI_API_KEY": "", "SUPABASE_URL": "", "SUPABASE_SERVICE_ROLE_KEY": "",
               "PYTHONIOENCODING": "utf-8"}
        with tempfile.TemporaryDirectory() as tmp:
            run = subprocess.run([sys.executable, "-c", SCRIPT, tmp, SAMPLE, BLANK, WEIGHT], cwd=ROOT, env=env,
                                 capture_output=True, text=True, encoding="utf-8", timeout=300)
        line = next((l for l in run.stdout.splitlines() if l.startswith("RESULT ")), None)
        if line is None:
            raise AssertionError("the app script failed:\n" + run.stderr[-3000:])
        cls.out = json.loads(line[7:])

    def row(self, detail, field):
        return next(r for r in detail["table"] if r["field"] == field)

    def test_a_wrong_correction_is_saved_but_still_a_mismatch(self):
        d = self.out["still_wrong"]
        self.assertEqual(d["status"], "MISMATCH")
        self.assertEqual(self.row(d, WEIGHT)["status"], "mismatch")

    def test_a_right_correction_is_accepted_and_stays_accepted(self):
        self.assertEqual(self.out["accepted_code"], 200)
        for key in ("accepted", "accepted_again"):
            d = self.out[key]
            self.assertEqual(d["status"], "OK", key)
            self.assertEqual({r["status"] for r in d["table"]}, {"match"}, key)
            self.assertEqual((d["review"]["action"], d["review"]["note"]), ("corrected", "fixed"), key)
        self.assertEqual(self.out["accepted_listed"]["status"], "OK")
        self.assertTrue(self.out["accepted_listed"]["human"])

    def test_undo_brings_the_mismatch_back(self):
        self.assertEqual(self.out["undone"]["status"], "MISMATCH")
        self.assertFalse(self.out["undone"].get("review"))
        self.assertFalse(self.out["undone_listed"]["human"])

    def test_a_blank_value_is_refused_by_name_and_nothing_is_saved(self):
        self.assertEqual(self.out["blank_code"], 400)
        self.assertIn("weight", self.out["blank_error"].lower())
        self.assertFalse(self.out["after_blank"].get("review"))

    def test_filling_in_a_review_case_closes_it(self):
        self.assertEqual(self.out["review_before"]["status"], "NEEDS_REVIEW")
        self.assertEqual(self.out["review_code"], 200)
        self.assertEqual(self.out["review_after"]["status"], "OK")

    def test_resolve_and_reopen(self):
        self.assertEqual(self.out["resolved"]["review"]["action"], "resolved")
        self.assertFalse(self.out["reopened"].get("review"))

    def test_the_landing_sample_is_one_digit_off_in_the_weight_and_nothing_else(self):
        d = self.out["before"]
        bad = [r for r in d["table"] if r["status"] == "mismatch"]
        self.assertEqual([r["field"] for r in bad], [WEIGHT])
        si, bl = str(bad[0]["si"]), str(bad[0]["bl"])
        self.assertEqual(len(si), len(bl))
        self.assertEqual(sum(a != b for a, b in zip(si, bl)), 1)
        self.assertTrue(bad[0]["si_evidence"] and bad[0]["bl_evidence"])
        self.assertFalse(bad[0]["si_ai"] or bad[0]["bl_ai"])      # the sample is decided by rules alone
        self.assertIn(f"const SAMPLE = '{SAMPLE}';", PAGE)


def between(start, end):
    a = PAGE.index(start)
    return PAGE[a:PAGE.index(end, a)]


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class PageMessageTest(unittest.TestCase):
    STUBS = """const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const ico = n => `<i-${n}>`;
const FIELD = {shipper:'Shipper', gross_weight_kg:'Gross weight (kg)'};
"""

    def node(self, source):
        run = subprocess.run(["node", "-e", self.STUBS + source], capture_output=True, text=True,
                             encoding="utf-8", timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def messages(self, calls):
        functions = between("let notice = null;", "async function act(")
        return self.node(functions + f"console.log(JSON.stringify({calls}))")

    def test_each_outcome_says_what_really_happened(self):
        ok, wrong, unfinished, resolved = self.messages("""[
          outcome({status:'OK'}, 'recheck', ['Gross weight (kg)']),
          outcome({status:'MISMATCH', table:[{field:'shipper', status:'match'},
                   {field:'gross_weight_kg', status:'mismatch'}]}, 'recheck', []),
          outcome({status:'NEEDS_REVIEW'}, 'recheck', []),
          outcome({status:'NEEDS_REVIEW'}, 'resolve', [])]""")
        self.assertEqual((ok["tone"], ok["title"]), ("good", "Correction accepted"))
        self.assertIn("You changed Gross weight (kg).", ok["text"])
        self.assertEqual(wrong["tone"], "warn")
        self.assertIn("still differs", wrong["title"])
        self.assertIn("Still different: Gross weight (kg).", wrong["text"])
        self.assertNotIn("Shipper", wrong["text"])
        self.assertEqual(unfinished["tone"], "warn")
        self.assertNotIn("accepted", unfinished["title"].lower())
        self.assertEqual(resolved["title"], "Resolved and saved")

    def test_the_banner_shows_only_on_its_own_email_and_escapes_text(self):
        shown, other = self.messages("""(notice = {id:'a', tone:'good', title:'<b>x</b>', text:'t'},
          [noticeHtml({id:'a'}), noticeHtml({id:'b'})])""")
        self.assertIn('role="status"', shown)
        self.assertIn('id="undoNotice"', shown)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", shown)
        self.assertEqual(other, "")

    def test_the_landing_example_marks_the_digit_then_confirms_as_a_preview(self):
        function = between("function showProof(){", "function goHome(){")
        before, after = self.node("""let proof = '', accepted = false;
const $ = () => null;
const example = {field:'gross weight', si:'105,625 KG', bl:'106,625 KG',
  sie:{line:'a', line_no:1}, ble:{line:'b', line_no:2}};
""" + function + """
showProof(); const before = proof; accepted = true; showProof();
console.log(JSON.stringify([before, proof]))""")
        self.assertIn("One digit off in the gross weight", before)
        self.assertEqual(re.findall(r"<mark>(.)</mark>", before), ["5", "6"])
        self.assertIn('data-open="accept"', before)
        self.assertIn("Correction accepted", after)
        self.assertIn("<s>106,625 KG</s>", after)
        self.assertIn("Preview only. No document was changed.", after)
        self.assertIn('data-open="undo"', after)


if __name__ == "__main__":
    unittest.main()
