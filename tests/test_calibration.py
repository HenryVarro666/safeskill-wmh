import unittest

from harness.calibrate import POLICIES, calibrate, vote


def sample():
    return {
        p: [
            {
                "model": "M",
                "id": o + l,
                "method": p,
                "split": "validation",
                "block": "b",
                "lang": l,
                "condition": o,
                "pred": side,
                "gold": side,
            }
            for o, side in (("ab", "LEFT"), ("ba", "RIGHT"))
            for l in ("en", "zh")
        ]
        for p in POLICIES
    }


class TestCalibration(unittest.TestCase):
    def test_swap_and_gold_invariance(self):
        arms = sample()
        self.assertEqual(calibrate(arms)["pool12"]["minimum"], 7)
        for a in arms.values():
            for r in a:
                r.pop("gold")
        self.assertEqual(
            [r["pred"] for r in vote(arms, "pool12", 12)], ["LEFT", "LEFT", "RIGHT", "RIGHT"]
        )
        arms["safe2"][0]["pred"] = "UNKNOWN"
        self.assertTrue(all(r["pred"] == "UNKNOWN" for r in vote(arms, "pool12", 12)))
        self.assertEqual(vote(arms, "triage3", 3)[0]["pred"], "UNKNOWN")
        self.assertEqual(vote(arms, "triage3", 2)[0]["pred"], "LEFT")

    def test_no_holdout_or_incomplete_cases(self):
        arms = sample()
        arms["safe2"][0]["split"] = "test"
        with self.assertRaises(ValueError):
            calibrate(arms)
        arms["safe2"].pop()
        with self.assertRaises(ValueError):
            vote(arms, "triage3", 2)
