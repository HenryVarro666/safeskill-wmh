import json
import unittest

from harness import rsi_stats
from harness.context_stats import summarize


def record(subject, wrong, baseline, challenger):
    return {
        "subject": subject,
        "wrong": wrong,
        "scores": {"baseline": baseline, "challenger": challenger, "constant": 0},
    }


class ContextStatsTests(unittest.TestCase):
    def test_main_statistics_reuse_subject_bootstrap(self):
        rows = [
            record("private-a", 0, 40, 70),
            record("private-b", 1, 40, 90),
            record("private-c", 1, 20, 30),
            record("private-d", 0, 10, 30),
            record("private-e", 1, 5, 30),
        ]
        got = summarize(rows, draws=111, seed=81071)
        expected = rsi_stats.summarize(
            [{**r, "gap": "near"} for r in rows], draws=111, seed=81071
        )["near"]
        self.assertEqual({k: got[k] for k in expected}, expected)
        self.assertEqual(got, summarize(rows[::-1], draws=111))
        self.assertNotIn("private-", json.dumps(got))
        self.assertEqual(got["retained"], 3.75)

    def test_curves_and_ties_at_fractional_coverage(self):
        rows = [
            record("a", 1, 5, 1),
            record("b", 0, 5, 3),
            record("c", 1, 5, 2),
        ]
        stats = summarize(rows, draws=25)
        self.assertEqual(set(stats["curve"]), {"50", "75", "90", "100"})
        self.assertEqual(
            stats["curve"]["50"]["baseline"],
            {"coverage": 0.5, "retained": 1.5, "errors": 1, "risk": 2 / 3},
        )
        self.assertEqual(
            stats["curve"]["75"]["challenger"],
            {"coverage": 0.75, "retained": 2.25, "errors": 1.25, "risk": 1.25 / 2.25},
        )
        self.assertEqual(stats["curve"]["90"]["constant"]["retained"], 2.7)
        self.assertEqual(stats["curve"]["100"]["challenger"]["risk"], 2 / 3)

    def test_turnover_keeps_error_and_correct_mass_accounting(self):
        rows = [
            record("a", 1, 5, 1), record("b", 0, 2, 4),
            record("c", 1, 1, 5), record("d", 0, 1, 2),
        ]
        stats = summarize(rows, draws=20)
        self.assertEqual(
            stats["turnover"],
            {"error_removed": 1, "error_added": 0.5, "correct_lost": 0, "correct_recovered": 0.5},
        )
        self.assertEqual(stats["methods"]["challenger"]["paired_wins"], stats["turnover"]["error_removed"])
        self.assertEqual(stats["methods"]["challenger"]["paired_losses"], stats["turnover"]["error_added"])

    def test_rejects_duplicate_subjects_and_bad_scores(self):
        sample = record("a", 1, 0, 1)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            summarize([sample, sample], draws=10)
        with self.assertRaisesRegex(ValueError, "integer"):
            summarize([{**sample, "scores": {"baseline": 0.1, "challenger": 1}}], draws=10)


if __name__ == "__main__":
    unittest.main()
