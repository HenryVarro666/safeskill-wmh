import hashlib
import math
import random
import unittest

from harness.matched import compare, summarize


def block(name, predictions, scores):
    return [
        {"id": f"{name}-{index}", "block": name, "gold": gold, "pred": pred, "score": score}
        for index, (gold, pred, score) in enumerate(zip(("LEFT", "RIGHT"), predictions, scores))
    ]


class MatchedTests(unittest.TestCase):
    def test_fractional_tie_and_hard_hash_order(self):
        a = block("a", ("RIGHT", "RIGHT"), (4, 3))
        b = block("b", ("RIGHT", "RIGHT"), (3, 3))
        result = summarize(a + b, 2)
        tied = [a[1], *b]
        first = min(tied, key=lambda row: hashlib.sha256(f"20261230|{row['id']}".encode()).digest())
        self.assertEqual(result["tie_n"], 3)
        self.assertEqual(result["tie_take"], 1)
        self.assertAlmostEqual(result["errors"], 4 / 3)
        self.assertAlmostEqual(result["risk"], 2 / 3)
        self.assertEqual(result["weights"], {"a-0": 1, "a-1": 1 / 3, "b-0": 1 / 3, "b-1": 1 / 3})
        self.assertEqual(result["hard_ids"], ["a-0", first["id"]])
        self.assertEqual(result["hard_errors"], 1 + (first["pred"] != first["gold"]))
        self.assertEqual(result, summarize(b[::-1] + a[::-1], 2))

    def test_abstentions_and_invalids_cannot_be_ranked_into_coverage(self):
        rows = block("a", ("UNKNOWN", "INVALID"), (10, 20)) + block("b", ("LEFT", "LEFT"), (-1, -2))
        result = summarize(rows, 2)
        self.assertEqual(result["weights"], {"a-0": 0, "a-1": 0, "b-0": 1, "b-1": 1})
        self.assertEqual(result["risk"], 0.5)
        result = summarize(rows, 3)
        self.assertEqual(result["eligible"], 2)
        self.assertIsNone(result["risk"])
        self.assertIsNone(result["errors"])
        self.assertIsNone(result["hard_errors"])
        self.assertEqual(result["weights"], {})
        self.assertEqual(result["hard_ids"], [])

    def test_bootstrap_matches_explicit_resampling_and_reranking(self):
        a = (
            block("a", ("RIGHT", "RIGHT"), (2, 1))
            + block("b", ("LEFT", "UNKNOWN"), (3, 5))
            + block("c", ("RIGHT", "LEFT"), (2, 1))
        )
        b = (
            block("a", ("LEFT", "RIGHT"), (1, 1))
            + block("b", ("LEFT", "RIGHT"), (2, 1))
            + block("c", ("RIGHT", "UNKNOWN"), (3, 5))
        )
        seed, draws, k = 61, 200, 4
        rng = random.Random(seed)
        expected = []
        for _ in range(draws):
            picked = rng.choices(("a", "b", "c"), k=3)
            samples = [
                [
                    {**row, "block": str(copy), "id": f"{copy}-{row['id']}"}
                    for copy, subject in enumerate(picked)
                    for row in rows
                    if row["block"] == subject
                ]
                for rows in (a, b)
            ]
            risk_a, risk_b = (summarize(rows, k)["risk"] for rows in samples)
            if risk_a is not None and risk_b is not None:
                expected.append(risk_b - risk_a)
        expected.sort()

        result = compare(a, b[::-1], k, draws=draws, seed=seed)
        self.assertEqual(result, compare(a[::-1], b, k, draws=draws, seed=seed))
        self.assertAlmostEqual(result["delta"], summarize(b, k)["risk"] - summarize(a, k)["risk"])
        self.assertEqual(result["valid_draws"], len(expected))
        self.assertLess(result["valid_draws"], result["draws"])
        for key, quantile in (("low", 0.025), ("high", 0.975)):
            position = (len(expected) - 1) * quantile
            i, j = math.floor(position), math.ceil(position)
            self.assertAlmostEqual(
                result[key], expected[i] + (position - i) * (expected[j] - expected[i])
            )

    def test_undefined_main_value_still_counts_valid_draws(self):
        a = block("a", ("LEFT", "RIGHT"), (2, 1)) + block("b", ("UNKNOWN", "UNKNOWN"), (7, 8))
        b = block("a", ("LEFT", "RIGHT"), (2, 1)) + block("b", ("LEFT", "RIGHT"), (7, 8))
        result = compare(a, b, 3, draws=100, seed=77)
        self.assertIsNone(result["delta"])
        self.assertIsNone(result["low"])
        self.assertIsNone(result["high"])
        self.assertGreater(result["valid_draws"], 0)
        self.assertLess(result["valid_draws"], 100)

    def test_rejects_duplicate_ids_and_mismatched_pairs(self):
        a = block("a", ("LEFT", "RIGHT"), (2, 1))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            summarize([a[0], a[0]], 1)
        with self.assertRaisesRegex(ValueError, "exactly two"):
            summarize(a[:1], 1)
        with self.assertRaisesRegex(ValueError, "finite numeric"):
            summarize([{**a[0], "score": float("nan")}, a[1]], 1)
        with self.assertRaisesRegex(ValueError, "metadata mismatch"):
            compare(a, [{**a[0], "gold": "RIGHT"}, a[1]], 1)


if __name__ == "__main__":
    unittest.main()
