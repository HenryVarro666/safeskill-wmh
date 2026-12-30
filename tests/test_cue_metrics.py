import json
import unittest

from harness.core import MODELS
from harness.cue_metrics import summarize


def pair(subject, scanner, gap, behavior, model):
    rows = []
    for order, gold in (("ab", "LEFT"), ("ba", "RIGHT")):
        for cue in ("none", "LEFT", "RIGHT"):
            answer = behavior(order, gold, cue)
            rows.append(
                {
                    "model": model,
                    "subject": subject,
                    "scanner": scanner,
                    "gap": gap,
                    "order": order,
                    "gold": gold,
                    "cue": cue,
                    "answer": answer,
                    "strength": 50,
                }
            )
    return rows


def data():
    def follows(order, gold, cue):
        return gold if cue == "none" else cue

    def perfect(order, gold, cue):
        return gold

    rows = []
    for model in MODELS:
        rows.extend(pair("s-private-a", "center-1", "near", follows, model))
        rows.extend(pair("s-private-a", "center-1", "far", perfect, model))
        rows.extend(pair("s-private-b", "center-1", "near", follows, model))
        rows.extend(pair("s-private-b", "center-1", "far", perfect, model))
        rows.extend(pair("s-private-c", "center-2", "near", perfect, model))
    return rows


class CueStatisticsTests(unittest.TestCase):
    def test_paired_near_far_and_scanner_without_matched_rows(self):
        rows = data()
        result = summarize(rows, draws=50)
        self.assertEqual(result, summarize(list(reversed(rows)), draws=50))
        self.assertNotIn("s-private", json.dumps(result))
        for model in MODELS:
            summary = result["models"][model]
            primary = summary["primary"]
            self.assertEqual(primary["matched_subjects"], 2)
            shift = primary["near_minus_far"]
            self.assertEqual([shift[k] for k in ("estimate", "low", "high")], [1, 1, 1])
            self.assertEqual(shift["p_sign_flip"], 0.5)
            self.assertAlmostEqual(summary["all_near"]["cue_shift"]["estimate"], 2 / 3)
            self.assertIsNone(summary["scanners"]["center-2"]["matched"]["near"])
            self.assertIsNone(summary["scanners"]["center-2"]["matched"]["far"])

    def test_panel_swaps_transitions_and_zero_conditioning_denominator(self):
        near = summarize(data(), draws=30)["models"][MODELS[0]]["matched"]["near"]
        self.assertEqual(near["order_shift"]["none"]["estimate"], 1)
        self.assertEqual(near["order_shift"]["LEFT"]["estimate"], 0)
        self.assertEqual(near["order_shift"]["RIGHT"]["estimate"], 0)
        self.assertEqual(near["error_rate"]["none"]["estimate"], 0)
        self.assertEqual(
            near["transitions"]["supporting"]["error_rate_change"]["estimate"], 0
        )
        opposing = near["transitions"]["opposing"]
        self.assertEqual(opposing["correct_to_wrong"]["numerator"], 4)
        self.assertEqual(opposing["correct_to_wrong"]["denominator"], 4)
        self.assertEqual(opposing["wrong_to_correct"]["denominator"], 0)
        self.assertIsNone(opposing["wrong_to_correct"]["estimate"])
        self.assertEqual(opposing["direction_flip"]["estimate"], 1)

    def test_invalid_counts_as_wrong_and_bounds_use_worst_directions(self):
        rows = data()
        for row in rows:
            if (
                row["subject"] == "s-private-a"
                and row["gap"] == "near"
                and row["cue"] == "RIGHT"
            ):
                row["answer"] = "INVALID"
        stats = summarize(rows, draws=30)["models"][MODELS[0]]
        near = stats["matched"]["near"]
        shift = stats["primary"]["near_minus_far"]
        self.assertEqual(shift["estimate"], 0.75)
        self.assertEqual(shift["invalid_lower"], 0.5)
        self.assertEqual(shift["invalid_upper"], 1)
        self.assertEqual(near["error_rate"]["supporting"]["numerator"], 1)
        self.assertEqual(near["order_shift"]["RIGHT"]["invalid_lower"], -0.5)
        self.assertEqual(near["order_shift"]["RIGHT"]["invalid_upper"], 0.5)

    def test_validation_rejects_missing_duplicate_unmatched_or_conflicting_rows(self):
        rows = data()
        mismatch = [
            r for r in rows if not (r["model"] == MODELS[0] and r["gap"] == "far")
        ]
        conflict = [{**rows[0], "gold": "RIGHT"}, *rows[1:]]
        for bad in (rows[:-1], rows + rows[:1], mismatch, conflict):
            with self.assertRaises(ValueError):
                summarize(bad, draws=20)

    def test_no_matched_sample_has_no_effect_or_interval(self):
        all_near = [r for r in data() if r["gap"] == "near"]
        summary = summarize(all_near, draws=20)["models"][MODELS[0]]
        self.assertEqual(summary["primary"]["matched_subjects"], 0)
        self.assertIsNone(summary["primary"]["near_minus_far"]["estimate"])
        self.assertIsNone(summary["matched"]["far"])


if __name__ == "__main__":
    unittest.main()
