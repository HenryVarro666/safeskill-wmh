import unittest
from collections import defaultdict
from fractions import Fraction
from random import Random

from harness.rsi_stats import summarize


def row(subject, gap, wrong, baseline, challenger):
    return {
        "subject": subject,
        "gap": gap,
        "wrong": wrong,
        "scores": {"baseline": baseline, "challenger": challenger, "equal": baseline},
    }


class RiskStatsTests(unittest.TestCase):
    def test_fractional_quota_and_wrong_mass_changes(self):
        rows = [
            row("a", "near", 1, 3, 1),
            row("b", "near", 0, 3, 4),
            row("c", "near", 1, 1, 5),
        ]
        near = summarize(rows, draws=20)["near"]
        self.assertEqual(near["retained"], 2.25)
        self.assertAlmostEqual(near["baseline_risk"], 1.25 / 2.25)
        comparison = near["methods"]["challenger"]
        self.assertEqual(comparison["paired_wins"], 0.75)
        self.assertEqual(comparison["paired_losses"], 0.75)
        self.assertEqual(comparison["delta"], 0)
        self.assertFalse(comparison["degeneracy"]["no_wrong_weight_change"])
        same = near["methods"]["equal"]
        self.assertEqual(same["delta"], 0)
        self.assertEqual(same["ci97_5_low"], 0)
        self.assertTrue(all(same["degeneracy"].values()))

    def test_ties_split_errors_uniformly(self):
        rows = [
            row("a", "near", 1, 5, 2),
            row("b", "near", 0, 5, 3),
            row("c", "near", 0, 5, 1),
            row("d", "near", 1, 5, 0),
        ]
        near = summarize(rows, draws=20)["near"]
        self.assertAlmostEqual(near["baseline_risk"], 0.5)
        result = near["methods"]["challenger"]
        self.assertAlmostEqual(result["risk"], 1 / 3)
        self.assertAlmostEqual(result["delta"], -1 / 6)
        self.assertEqual(result["paired_wins"], 0.75)
        self.assertEqual(result["paired_losses"], 0.25)

    def test_pooled_bootstrap_matches_duplicated_subject_records(self):
        rows = [
            row("a", "near", 0, 1, 4),
            row("a", "far", 1, 3, 2),
            row("b", "near", 1, 2, 1),
            row("c", "near", 0, 2, 3),
            row("c", "far", 1, 1, 5),
        ]
        result = summarize(rows, draws=111, seed=21)
        self.assertEqual(result, summarize(rows[::-1], draws=111, seed=21))
        self.assertEqual((result["pooled"]["subjects"], result["pooled"]["n"]), (3, 5))
        self.assertEqual((result["far"]["subjects"], result["far"]["n"]), (2, 2))

        clusters = defaultdict(list)
        for observation in rows:
            clusters[observation["subject"]].append(observation)

        def risk(batch, method):
            quota = Fraction(3 * len(batch), 4)
            remaining = quota
            counts = defaultdict(list)
            for r in batch:
                counts[r["scores"][method]].append(r["wrong"])
            errors = Fraction(0)
            for score in sorted(counts, reverse=True):
                tier = counts[score]
                take = min(remaining, len(tier))
                errors += take * Fraction(sum(tier), len(tier))
                remaining -= take
            return errors / quota

        rng = Random(21)
        values = []
        for _ in range(111):
            chosen = rng.choices(sorted(clusters), k=len(clusters))
            draw = [r for s in chosen for r in clusters[s]]
            values.append(risk(draw, "challenger") - risk(draw, "baseline"))
        values.sort()
        for key, p in (
            ("ci97_5_low", 0.0125),
            ("ci97_5_high", 0.9875),
            ("ci95_low", 0.025),
            ("ci95_high", 0.975),
        ):
            x = p * (len(values) - 1)
            i = int(x)
            expected = values[i] + (values[i + 1] - values[i]) * (x - i)
            self.assertAlmostEqual(
                result["pooled"]["methods"]["challenger"][key], expected
            )

    def test_empty_far_and_single_subject(self):
        result = summarize([row("a", "near", 1, 7, 0)], draws=12)
        self.assertEqual(result["far"]["subjects"], 0)
        self.assertIsNone(result["far"]["baseline_risk"])
        self.assertIsNone(result["far"]["methods"]["challenger"]["delta"])
        self.assertEqual(result["near"]["baseline_risk"], 1)
        self.assertTrue(
            result["near"]["methods"]["challenger"]["degeneracy"]["constant_bootstrap"]
        )

    def test_rejects_duplicates_and_inconsistent_scores(self):
        a = row("a", "near", 1, 7, 0)
        b = row("b", "near", 0, 6, 2)
        for invalid in (
            [a, a],
            [{**a, "gap": "far"}],
            [a, {**b, "scores": {"baseline": 1, "challenger": 2}}],
            [{**a, "wrong": True}],
        ):
            with self.assertRaises(ValueError):
                summarize(invalid, draws=10)


if __name__ == "__main__":
    unittest.main()
