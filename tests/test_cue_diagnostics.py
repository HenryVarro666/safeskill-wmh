import unittest

from harness.core import MODELS
from harness.cue_diagnostics import _discrimination, _mixture, summarize
from harness.cue_select import _CONTROL, _PRIMARY
from harness.cue_select import summarize as locked


def fixture():
    return [
        {
            "subject": str(i),
            "scanner": "A",
            "model": model,
            "gap": gap,
            "order": order,
            "cue": cue,
            "gold": gold,
            "answer": gold if cue == "none" or i == 0 else cue,
            "strength": 50,
        }
        for model in MODELS
        for i, gap in [(0, "near"), (1, "near"), (1, "far")]
        for order, gold in (("ab", "LEFT"), ("ba", "RIGHT"))
        for cue in ("none", "LEFT", "RIGHT")
    ]


class DiagnosticsTest(unittest.TestCase):
    def test_unweighted_matches_locked_estimator_and_bootstrap(self):
        rows = fixture()
        a, b = summarize(rows, draws=100), locked(rows, draws=100)
        for m in MODELS:
            x, y = a["models"][m], b["models"][m]["both"]
            for method, stats in x["reweighted_75"]["50"].items():
                self.assertAlmostEqual(
                    stats["risk"], y["methods"][method]["75"]["overall"]["risk"]
                )
            for key, base in (
                ("delta", "risk_delta"),
                ("low", "ci95_low"),
                ("high", "ci95_high"),
            ):
                self.assertAlmostEqual(
                    x["risk_delta_75"][_CONTROL][key], y["paired_75"][base]
                )
            gate = x["groups"]["both"]["agreements"][_PRIMARY]["overall"]
            self.assertEqual(
                (gate["answered"], gate["wrong"], gate["correct_lost"]), (8, 0, 0)
            )

    def test_mixture_when_cue_is_unreliable(self):
        trials = [((1, 0), "s", 1, False), ((1, 0), "s", 0, True)]
        self.assertAlmostEqual(_mixture(trials, 10)["risk"], 0.9)
        self.assertIsNone(_mixture(trials, 100)["opposing_coverage"])
        self.assertIsNone(_mixture(trials, 0)["aligned_risk"])
        self.assertEqual(
            _mixture([((0, 0), "s", 1, False), ((2, 0), "s", 0, True)], 50)[
                "opposing_risk"
            ],
            1,
        )

    def test_support_ties_and_degenerate(self):
        rows = fixture()
        self.assertEqual(_discrimination(rows)["auc_correct"], 0.5)
        self.assertIsNone(_discrimination([])["auc_correct"])
        for r in rows:
            if r["answer"] != r["gold"]:
                r["strength"] = 1
        self.assertEqual(_discrimination(rows)["auc_correct"], 1)
