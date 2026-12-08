"""The gates must fail closed. Run: .venv/bin/python -m unittest discover -s tests"""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from studio import archive, hx, ledger

EP = Path(__file__).resolve().parent.parent / "episodes" / "follow-the-crowd"


class LedgerGate(unittest.TestCase):
    def test_invented_evidence_is_not_found(self):
        doc = json.loads((EP / "ledger.json").read_text())
        doc["claims"] = [dict(doc["claims"][0], id="X1", evidence=["Asch found that 90 per cent of people always conformed."])]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "ledger.json"
            p.write_text(json.dumps(doc))
            if not (ledger.CACHE / "asch1956.json").exists():
                self.skipTest("paper text not cached here")
            probs = ledger.check(p)
            self.assertTrue(any("X1" in x for x in probs))
            self.assertEqual(json.loads(p.read_text())["claims"][0]["checked"], "not_found")


class ScriptGate(unittest.TestCase):
    def _check(self, script, led=None, reg=None):
        led = led or json.loads((EP / "ledger.json").read_text())
        with mock.patch.object(hx, "load", return_value=(script, led)), \
             mock.patch.object(hx, "episode_dir", return_value=EP):
            if reg is not None:
                with mock.patch.object(archive, "registry", return_value=reg):
                    return hx.check("follow-the-crowd", "x.json")
            return hx.check("follow-the-crowd", "x.json")

    def base(self):
        return json.loads((EP / "short.json").read_text())

    def test_pilot_passes(self):
        self.assertEqual(self._check(self.base())[0], [])

    def test_number_without_claim_blocks(self):
        s = self.base()
        s["chapters"][0]["scenes"][0]["narration"] = "Exactly 91% of people always conform."
        self.assertTrue(any("91" in p for p in self._check(s)[0]))

    def test_unverified_claim_blocks(self):
        led = json.loads((EP / "ledger.json").read_text())
        led["claims"][1]["checked"] = "not_found"
        cid = led["claims"][1]["id"]
        s = self.base()
        s["chapters"][0]["scenes"][0]["claims"] = [cid]
        self.assertTrue(any(cid in p for p in self._check(s, led)[0]))

    def test_unlicensed_or_unchecked_stock_blocks(self):
        reg = copy.deepcopy(archive.registry())
        reg["assets"]["clip1"] = {"kind": "film", "license_code": "pexels", "license": "Pexels", "status": "ok",
                                  "source_page": "x", "generated": True}
        s = self.base()
        s["chapters"][0]["scenes"][0]["visual"]["asset"] = "clip1"
        probs = self._check(s, reg=reg)[0]
        self.assertTrue(any("human approval" in p for p in probs))
        self.assertTrue(any("Content ID" in p for p in probs))
        reg["assets"]["clip1"]["license_code"] = "cc-by-sa"
        self.assertTrue(any("not allowed" in p for p in self._check(s, reg=reg)[0]))

    def test_advice_blocks(self):
        s = self.base()
        s["chapters"][0]["scenes"][0]["narration"] = "You should always trust your eyes."
        self.assertTrue(any("advice" in p for p in self._check(s)[0]))


if __name__ == "__main__":
    unittest.main()


class StudioRules(unittest.TestCase):
    """The studio's anti-slop rules (Dec 2026) fail closed."""
    def _check(self, script):
        led = json.loads((EP / "ledger.json").read_text())
        with mock.patch.object(hx, "load", return_value=(script, led)), \
             mock.patch.object(hx, "episode_dir", return_value=EP):
            return hx.check("follow-the-crowd", "x.json")[0]

    def base(self):
        return json.loads((EP / "short.json").read_text())

    def test_template_line_blocks(self):
        s = self.base()
        s["chapters"][0]["scenes"][1]["narration"] = "This is the story of a line. " + s["chapters"][0]["scenes"][1]["narration"]
        self.assertTrue(any("rule 3" in p for p in self._check(s)))

    def test_second_person_lesson_card_blocks(self):
        s = self.base()
        s["chapters"][0]["scenes"][3]["shots"][0]["text"] = ["You can resist the crowd."]
        self.assertTrue(any("second-person" in p for p in self._check(s)))

    def test_short_ending_on_teaser_blocks(self):
        s = self.base()
        s["chapters"][0]["scenes"][-1]["narration"] = "Watch the full episode to find out."
        self.assertTrue(any("rule 6" in p for p in self._check(s)))

    def test_disclosure_never_claims_human_review_before_publishing(self):
        s = self.base()
        self.assertNotIn(hx.HUMAN_REVIEWED, hx.disclosure(s))
        self.assertNotRegex(hx.disclosure(s), r"(?i)claude|anthropic|kokoro|openai")
