import unittest
from unittest.mock import patch

from harness import dual_eval

MODEL = "synthetic-reader"


def records(n=72):
    return [
        {
            "id": f"example-{index}",
            "block": f"subject-{index // 2}",
            "condition": "ab" if index % 2 == 0 else "ba",
            "model": MODEL,
            "image": "unused.png",
            "gold": "LEFT" if index % 2 == 0 else "RIGHT",
            "pred": "LEFT" if index % 2 == 0 else "RIGHT",
            "meta": {"left_mm2": 20, "right_mm2": 18},
            "score": 4,
            "strength": 27,
            "other": "RIGHT" if index % 2 == 0 else "LEFT",
            "support": 30,
            "agrees": 1,
            "swap": 0,
        }
        for index in range(n)
    ]


class DualEvaluationTests(unittest.TestCase):
    def test_transfer_aligns_reversed_g_with_old_direction_and_preserves_old_v(self):
        old = records(6)
        current = [{**row, "pred": "UNKNOWN", "support": 10 + i} for i, row in enumerate(old)]
        current[2]["other"] = old[2]["pred"]  # Same raw side contradicts after reversal.
        current[3]["other"] = "INVALID"
        current[4]["other"] = "UNKNOWN"
        old[5]["pred"] = "UNKNOWN"
        transferred = dual_eval.transfer(old, current[::-1])
        self.assertEqual([r["score"] for r in transferred], [11, 12, -13, -102, -102, -102])
        self.assertEqual(
            transferred, [{**r, "score": t["score"]} for r, t in zip(old, transferred)]
        )
        self.assertEqual([r["score"] for r in old], [4] * len(old))

    def test_transfer_checks_view_identity(self):
        old = records(4)
        with self.assertRaisesRegex(ValueError, "transfer ids"):
            dual_eval.transfer(old, old[:-1])
        for field, value in (("condition", "ba"), ("model", "another"), ("block", "another")):
            mismatched = [{**old[0], field: value}, *old[1:]]
            with (
                self.subTest(field=field),
                self.assertRaisesRegex(ValueError, "reviewer alignment"),
            ):
                dual_eval.transfer(old, mismatched)

    def test_variants_fallback_and_component_controls_use_correct_versions(self):
        rows = records()
        v, g = 2, 1
        versions = {}
        for vi, gi in ((0, 0), (v, 0), (0, g), (v, g)):
            versions[vi, gi] = [
                {
                    **row,
                    "score": 10 * vi + gi,
                    "strength": 10 + vi,
                    "support": 20 + gi,
                    "other": row["other"] if gi == 0 else row["pred"],
                    "agrees": int(gi == 0),
                    "swap": int(vi == v),
                }
                for row in rows
            ]
        legacy = {
            f"old_{name}": rows for name in ("baseline", "cue", "direct2", "safe2", "swap", "votes")
        }

        def get(vi, gi):
            return versions[vi, gi]

        for promoted in (False, True):
            with self.subTest(promoted=promoted):
                arms = dual_eval.variants(get, v, g, promoted, legacy)
                primary = versions[v, g] if promoted else versions[0, 0]
                self.assertIs(arms["guarded"], primary)
                self.assertIs(arms["seed"], versions[0, 0])
                self.assertIs(arms["challenger"], versions[v, g])
                self.assertIs(arms["vision_only_edit"], versions[v, 0])
                self.assertIs(arms["check_only_edit"], versions[0, g])
                for control, field in (
                    ("self", "strength"),
                    ("agreement", "agrees"),
                    ("swap", "swap"),
                ):
                    self.assertEqual(arms[control], [{**r, "score": r[field]} for r in primary])
                    self.assertEqual(
                        arms["challenger_" + control],
                        [{**r, "score": r[field]} for r in versions[v, g]],
                    )
                self.assertEqual(arms["random"], [{**r, "score": 0} for r in primary])
                for method in ("baseline", "direct2", "safe2"):
                    self.assertEqual(
                        {r["score"] for r in arms[f"old_{method}_checked"]},
                        {-22 if promoted else 21},
                    )

    def test_threshold_transfers_cut_and_tie_probability_without_test_quota(self):
        validation = records(24)
        for i, row in enumerate(validation):
            row["score"] = 10 if i < 16 else 5
        validation[22].update(pred="UNKNOWN", score=70)
        validation[23].update(pred="INVALID", score=80)
        rows = records()
        for i, row in enumerate(rows):
            row["score"] = 11 if i < 20 else 5 if i < 50 else 0
        rows[0].update(pred="UNKNOWN")
        rows[1].update(pred="INVALID")
        rows[2]["pred"] = "RIGHT"
        rows[20]["pred"] = "RIGHT"
        result = dual_eval.threshold(validation, rows)
        self.assertEqual(result["threshold"], 5)
        self.assertAlmostEqual(result["accept_tied"], 1 / 3)
        self.assertAlmostEqual(result["expected_answers"], 28)
        self.assertAlmostEqual(result["expected_wrong"], 4 / 3)
        self.assertAlmostEqual(result["coverage"], 28 / 72)
        self.assertAlmostEqual(result["risk"], (4 / 3) / 28)

        for row in validation[17:]:
            row["pred"] = "UNKNOWN"
        self.assertIsNone(dual_eval.threshold(validation, rows))
        for row in validation:
            row["pred"] = row["gold"]
        none_retained = [{**row, "score": -1} for row in rows]
        result = dual_eval.threshold(validation, none_retained)
        self.assertEqual(result["coverage"], 0)
        self.assertIsNone(result["risk"])

    def test_evaluate_distinguishes_fractional_weights_and_hard_examples(self):
        cohort = records()
        tied = [{**r, "pred": "LEFT"} for r in cohort]
        insufficient = [{**r, "pred": "UNKNOWN"} if i >= 53 else r for i, r in enumerate(cohort)]
        with patch.object(dual_eval, "cohort", return_value=cohort) as source:
            scores, private, review = dual_eval.evaluate(
                MODEL, {"tied": tied, "limited": insufficient}
            )
        source.assert_called_once_with("test")
        self.assertEqual(len(scores), 2 * len(dual_eval.POINTS))
        self.assertEqual(len(private), 144)
        self.assertEqual(len(review), 72)
        k54 = {r["method"]: r for r in scores if r["k"] == 54}
        self.assertEqual(k54["tied"]["risk"], 0.5)
        self.assertEqual(k54["tied"]["tie_n"], 72)
        self.assertEqual(k54["tied"]["tie_take"], 54)
        self.assertEqual(k54["limited"]["eligible"], 53)
        self.assertIsNone(k54["limited"]["risk"])
        tied_rows = [r for r in private if r["method"] == "tied"]
        self.assertEqual(sum(r["keep"] for r in tied_rows), 54)
        self.assertEqual({r["weight"] for r in tied_rows}, {0.75})
        self.assertEqual(sum(r["example_answer"] == "UNKNOWN" for r in tied_rows), 18)
        limited_rows = [r for r in private if r["method"] == "limited"]
        self.assertTrue(
            all(r["keep"] is r["weight"] is r["example_answer"] is None for r in limited_rows)
        )
        self.assertEqual(review[0]["arms"]["tied"]["weight"], 0.75)
        self.assertEqual(review[0]["arms"]["limited"]["weight"], None)
        self.assertEqual(tied_rows[0]["opposite_check_raw"], "RIGHT")
        self.assertEqual(tied_rows[0]["vision_strength"], 27)

    def test_evaluate_checks_count_and_metadata(self):
        cohort = records()
        with patch.object(dual_eval, "cohort", return_value=cohort):
            with self.assertRaisesRegex(ValueError, "evaluation size"):
                dual_eval.evaluate(MODEL, {"bad": cohort[:-1]})
            reversed_label = [{**cohort[0], "gold": "RIGHT"}, *cohort[1:]]
            with self.assertRaisesRegex(ValueError, "review alignment"):
                dual_eval.evaluate(MODEL, {"bad": reversed_label})


if __name__ == "__main__":
    unittest.main()
