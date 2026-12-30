import json
import unittest

from harness.core import MODELS
from harness.cue_robust import summarize


def example():
    rows, views = [], []
    cases = (
        ("subject-a", "Utrecht", "near", (2, 5), (13, 14), "follow"),
        ("subject-a", "Utrecht", "far", (2, 6), (10, 14), "correct"),
        ("subject-b", "Amsterdam/GE1T5", "near", (1, 3), (19, 17), "oppose"),
        ("subject-b", "Amsterdam/GE1T5", "far", (1, 8), (19, 5), "correct"),
        ("subject-c", "Amsterdam/GE1T5", "near", (1, 3), (19, 16), "correct"),
    )
    for subject, scanner, gap, z, area, behavior in cases:
        for order in ("ab", "ba"):
            sl, sr = (0, 1) if order == "ab" else (1, 0)
            gold = "LEFT" if area[sl] > area[sr] else "RIGHT"
            identity = {
                "subject": subject,
                "scanner": scanner,
                "gap": gap,
                "order": order,
                "gold": gold,
            }
            views.append(
                {
                    **identity,
                    "meta": {
                        "left_z": z[sl],
                        "right_z": z[sr],
                        "left_mm2": area[sl],
                        "right_mm2": area[sr],
                    },
                }
            )
            for model in MODELS:
                for cue in ("none", "LEFT", "RIGHT"):
                    answer = gold
                    if cue != "none":
                        if behavior == "follow":
                            answer = cue
                        elif behavior == "oppose":
                            answer = "RIGHT" if cue == "LEFT" else "LEFT"
                    rows.append(
                        dict(
                            **identity, model=model, cue=cue, answer=answer, strength=50
                        )
                    )
    return rows, views


class RobustnessTests(unittest.TestCase):
    def test_joint_reversal_keeps_physical_cue_and_separates_disagreement(self):
        rows, views = example()
        for row in rows:
            if (
                row["subject"] == "subject-b"
                and row["gap"] == "near"
                and row["cue"] == "none"
            ):
                row["answer"] = "INVALID" if row["order"] == "ba" else row["gold"]
            if (
                row["subject"] == "subject-a"
                and row["gap"] == "near"
                and row["cue"] == "none"
            ):
                row["answer"] = "LEFT"
        result = summarize(rows, views)
        for model in MODELS:
            record = result["models"][model]["joint_reversal"]["near"]
            self.assertEqual(record["supporting"]["both_correct"], 1)
            self.assertEqual(record["supporting"]["both_wrong"], 1)
            self.assertEqual(record["opposing"]["both_correct"], 1)
            self.assertEqual(record["opposing"]["both_wrong"], 1)
            self.assertEqual(record["none"]["invalid"], 1)
            self.assertEqual(record["none"]["wrong_to_correct"], 1)
            self.assertEqual(record["none"]["directional_change_rate"], 1)

    def test_matched_sensitivity_distributions_and_net_pull(self):
        rows, views = example()
        result = summarize(rows, views)
        self.assertEqual(result, summarize(rows[::-1], views[::-1]))
        self.assertEqual(result["matched_subjects"], 2)
        self.assertNotIn("subject-a", json.dumps(result))
        model = result["models"][MODELS[0]]
        self.assertEqual(model["overall"], {"n_subjects": 2, "estimate": 0})
        self.assertEqual(
            model["difference_distribution"],
            [{"difference": -1, "count": 1}, {"difference": 1, "count": 1}],
        )
        self.assertEqual(model["leave_one_scanner_out"]["Utrecht"]["estimate"], -1)
        self.assertEqual(model["scanner_cohorts"]["original"]["estimate"], 1)
        self.assertEqual(model["distance_delta"]["le_2"]["estimate"], 1)
        self.assertEqual(model["distance_delta"]["gt_2"]["estimate"], -1)
        self.assertEqual(model["anchor_direction"]["both_larger_higher"]["estimate"], 1)
        self.assertEqual(model["anchor_direction"]["both_larger_lower"]["estimate"], -1)
        self.assertIsNone(model["anchor_direction"]["opposite_direction"]["estimate"])
        self.assertEqual(result["geometry"]["near"]["distance"]["median"], 2.5)
        self.assertEqual(result["geometry"]["far"]["larger_area_mm2"]["median"], 16.5)
        self.assertEqual(model["net_pull"]["near"]["follows_cue"], 2)
        self.assertEqual(model["net_pull"]["near"]["opposes_cue"], 2)

    def test_net_pull_separates_invalid_imputation_from_directional_switches(self):
        rows, views = example()
        for row in rows:
            if (
                row["subject"] == "subject-a"
                and row["gap"] == "near"
                and row["cue"] == "RIGHT"
            ):
                row["answer"] = "INVALID"
        net = summarize(rows, views)["models"][MODELS[0]]["net_pull"]["near"]
        self.assertEqual(net["invalid_views"], 2)
        self.assertEqual(net["n_valid_views"], 2)
        self.assertEqual(net["follows_cue"], 0)
        self.assertEqual(net["opposes_cue"], 2)
        self.assertEqual(net["net_directional_numerator"], -2)
        self.assertEqual(net["net_neutral_invalid_numerator"], -1)
        self.assertEqual(net["estimate"], -0.25)

    def test_rejects_inconsistent_or_missing_view_metadata(self):
        rows, views = example()
        right = views[1]
        mismatched = {**right, "meta": {**right["meta"], "right_z": 100}}
        with self.assertRaisesRegex(ValueError, "does not reverse"):
            summarize(rows, [views[0], mismatched, *views[2:]])
        with self.assertRaisesRegex(ValueError, "Missing view metadata"):
            summarize(rows, views[:-1])


if __name__ == "__main__":
    unittest.main()
