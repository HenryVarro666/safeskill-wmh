import unittest

from harness.core import MODELS
from harness.cue_mix import summarize


class MixTest(unittest.TestCase):
    def test_case_mix_alone(self):
        rows = []
        for model in MODELS:
            for gap, score in (("near", 10), ("far", 90)):
                for order, gold, wrong in (
                    ("ab", "LEFT", "RIGHT"),
                    ("ba", "RIGHT", "LEFT"),
                ):
                    for cue in ("none", "LEFT", "RIGHT"):
                        rows.append(
                            {
                                "model": model,
                                "subject": "synthetic",
                                "scanner": "A",
                                "gap": gap,
                                "order": order,
                                "gold": gold,
                                "cue": cue,
                                "answer": wrong if gap == "near" else gold,
                                "strength": score,
                            }
                        )
        d = summarize(rows, draws=10)
        self.assertEqual(d["interaction"]["estimate"], 0)
        for m in MODELS:
            score = d["models"][m]["informed_strength"]
            self.assertAlmostEqual(score["case_mix_change"], -1 / 6)
            self.assertEqual(score["within_change"], 0)
            self.assertEqual(score["equal_coverage_in_each_gap_risk"], 0.5)
            self.assertAlmostEqual(score["quota_risk"], 1 / 3)
