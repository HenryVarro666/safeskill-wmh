import unittest

from harness.gates import derive


def rows(predictions, method="baseline"):
    cells = (("en", "ab"), ("en", "ba"), ("zh", "ab"), ("zh", "ba"))
    return [
        {
            "id": f"{lang}-{condition}",
            "block": "example",
            "split": "val",
            "model": "reader",
            "lang": lang,
            "condition": condition,
            "pred": pred,
            "method": method,
            "kind": "direct",
        }
        for (lang, condition), pred in zip(cells, predictions)
    ]


def decisions(result):
    return {method: [row["pred"] for row in group] for method, group in result.items()}


class GateTests(unittest.TestCase):
    def test_swap_and_three_of_four_consensus(self):
        baseline = rows(["LEFT", "RIGHT", "LEFT", "INVALID"])
        safe = rows(["RIGHT", "LEFT", "RIGHT", "LEFT"], "safe")
        self.assertEqual(
            decisions(derive(baseline, safe[::-1])),
            {
                "swap": ["LEFT", "RIGHT", "UNKNOWN", "UNKNOWN"],
                "majority": ["LEFT", "RIGHT", "LEFT", "RIGHT"],
                "unanimity": ["UNKNOWN"] * 4,
                "fallback": ["LEFT", "RIGHT", "LEFT", "RIGHT"],
                "defer": ["UNKNOWN"] * 4,
            },
        )

    def test_unanimity_and_fallback_priority(self):
        predictions = ["RIGHT", "LEFT", "RIGHT", "LEFT"]
        base = rows(predictions)
        self.assertEqual(decisions(derive(base, base))["unanimity"], predictions)

        base = rows(["RIGHT", "LEFT", "RIGHT", "RIGHT"])
        safe = rows(["UNKNOWN", "UNKNOWN", "UNKNOWN", "RIGHT"], "safe")
        result = decisions(derive(base, safe))
        self.assertEqual(result["majority"], predictions)
        self.assertEqual(result["fallback"], ["RIGHT", "LEFT", "RIGHT", "RIGHT"])

    def test_fixed_side_and_nonanswers_are_not_agreement(self):
        baseline = rows(["LEFT", "LEFT", "INVALID", "UNKNOWN"])
        result = decisions(derive(baseline, baseline))
        for method in ("swap", "majority", "unanimity", "defer"):
            self.assertEqual(result[method], ["UNKNOWN"] * 4)
        self.assertEqual(result["fallback"], ["LEFT", "LEFT", "UNKNOWN", "UNKNOWN"])

    def test_label_optional_and_never_used_for_decisions(self):
        baseline = rows(["LEFT", "RIGHT", "LEFT", "RIGHT"])
        safe = rows(["UNKNOWN"] * 4)
        unlabeled = decisions(derive(baseline, safe))
        for label in ("LEFT", "RIGHT"):
            labeled = [{**row, "gold": label} for row in baseline]
            result = derive(labeled, safe)
            self.assertEqual(decisions(result), unlabeled)
            for method, group in result.items():
                for source, derived in zip(labeled, group):
                    self.assertEqual(
                        derived,
                        {**source, "kind": "derived", "method": method, "pred": derived["pred"]},
                    )
        self.assertNotIn("gold", baseline[0])
        self.assertEqual(baseline[0]["kind"], "direct")

    def test_rejects_incomplete_or_misaligned_inputs(self):
        base = rows(["LEFT"] * 4)
        changed_ids = [{**row, "id": "other-" + row["id"]} for row in base]
        changed_split = [{**row, "split": "test"} for row in base]
        changed_model = [{**row, "model": "other"} for row in base]
        duplicated = base[:3] + [base[0]]
        for invalid in (base[:3], changed_ids, changed_split, changed_model, duplicated):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                derive(base, invalid)


if __name__ == "__main__":
    unittest.main()
