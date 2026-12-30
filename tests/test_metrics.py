import unittest

from harness.metrics import compare, summarize


def block(block_id, predictions=("RIGHT", "LEFT", "RIGHT", "LEFT")):
    cells = (("en", "ab"), ("en", "ba"), ("zh", "ab"), ("zh", "ba"))
    gold = ("RIGHT", "LEFT", "RIGHT", "LEFT")
    return [
        {
            "id": f"{block_id}-{lang}-{condition}",
            "block": block_id,
            "lang": lang,
            "condition": condition,
            "gold": answer,
            "pred": prediction,
        }
        for (lang, condition), answer, prediction in zip(cells, gold, predictions)
    ]


class MetricsTests(unittest.TestCase):
    def test_summary_penalties_pairs_and_higher_slice_choice(self):
        rows = block("all") + block("mixed", ("LEFT", "RIGHT", "UNKNOWN", "INVALID"))
        result = summarize(rows)
        self.assertEqual(
            {key: result[key] for key in ("n", "correct", "wrong", "unknown", "invalid")},
            {"n": 8, "correct": 4, "wrong": 2, "unknown": 1, "invalid": 1},
        )
        self.assertEqual(result["coverage"], 0.75)
        self.assertEqual(result["accuracy"], 0.5)
        self.assertEqual(result["risk"], 2 / 6)
        self.assertEqual(result["wrong_rate"], 0.25)
        self.assertEqual(result["utility"], -0.25)
        self.assertEqual(result["all_correct_blocks_rate"], 0.5)
        self.assertEqual(result["both_correct_order_pairs_rate"], 0.5)
        self.assertEqual(result["both_wrong_order_pairs_rate"], 0.25)
        self.assertEqual(result["fixed_side_order_pairs_rate"], 0)
        self.assertEqual(result["agree_language_pairs_rate"], 0.5)
        self.assertEqual(result["agree_answered_language_pairs_rate"], 1)
        self.assertEqual(result["higher_slice_choices_rate"], 4 / 6)
        self.assertEqual(result["always_higher_slice_blocks_rate"], 0.5)

    def test_fixed_side_and_all_abstentions(self):
        fixed = summarize(block("fixed", ("LEFT",) * 4))
        self.assertEqual(fixed["fixed_side_order_pairs_rate"], 1)
        result = summarize(block("abstain", ("UNKNOWN",) * 4))
        self.assertEqual(result["coverage"], 0)
        self.assertEqual(result["utility"], 0)
        self.assertIsNone(result["risk"])
        self.assertIsNone(result["agree_answered_language_pairs_rate"])
        self.assertIsNone(result["higher_slice_choices_rate"])

    def test_comparison_reorders_rows_and_bootstraps_subjects(self):
        a = block("a", ("LEFT", "RIGHT", "RIGHT", "LEFT")) + block("b")
        b = block("a") + block("b", ("UNKNOWN",) * 4)
        result = compare(a, b[::-1])
        self.assertEqual(result, compare(a[::-1], b))
        self.assertEqual(result["wrong_to_correct_ids"], ["a-en-ab", "a-en-ba"])
        self.assertEqual(result["wrong_removed"], 2)
        self.assertEqual(result["correct_lost"], 4)
        self.assertEqual(result["delta_accuracy"], -0.25)
        self.assertEqual(result["delta_accuracy_ci95_low"], -1)
        self.assertEqual(result["delta_accuracy_ci95_high"], 0.5)
        self.assertEqual(result["delta_wrong_rate"], -0.25)
        self.assertEqual(result["delta_utility"], 0.25)
        self.assertEqual(result["delta_coverage"], -0.5)

    def test_wrong_to_invalid_keeps_utility_penalty(self):
        a = block("one", ("LEFT", "RIGHT", "RIGHT", "LEFT"))
        b = block("one", ("UNKNOWN", "INVALID", "RIGHT", "LEFT"))
        result = compare(a, b)
        self.assertEqual(result["wrong_to_unknown_ids"], ["one-en-ab"])
        self.assertEqual(result["wrong_to_invalid_ids"], ["one-en-ba"])
        self.assertEqual(result["delta_utility"], 0.5)

    def test_validates_ids_cells_and_paired_gold(self):
        valid = block("a")
        swapped_gold = [
            {**row, "gold": "LEFT" if row["gold"] == "RIGHT" else "RIGHT"}
            for row in valid
        ]
        with self.assertRaisesRegex(ValueError, "identical request IDs"):
            compare(valid, block("b"))
        with self.assertRaisesRegex(ValueError, "Mismatched task metadata"):
            compare(valid, swapped_gold)
        for invalid in (
            valid[:3],
            valid + [valid[0]],
            [{**valid[0], "pred": "maybe"}, *valid[1:]],
            [{**valid[0], "gold": "LEFT"}, *valid[1:]],
        ):
            with self.assertRaises(ValueError):
                summarize(invalid)


if __name__ == "__main__":
    unittest.main()
