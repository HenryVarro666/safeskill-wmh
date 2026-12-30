import unittest
from itertools import product

from harness.core import MODELS
from harness.distance_eval import summarize


def fixture():
    return [
        {
            "subject": s,
            "gap": g,
            "model": m,
            "cue": c,
            "gold": s,
            "reused": s == "LEFT" and g == "far",
            "distance": 2,
            "anchor": 5,
            "partner": 7 if g == "near" else 3,
            "area_gap": 0.1 if g == "near" else 0.6,
            "answer": c if g == "near" else s,
        }
        for s, g, m, c in product(
            ("LEFT", "RIGHT"), ("near", "far"), MODELS, ("LEFT", "RIGHT")
        )
    ]


class TestDistance(unittest.TestCase):
    def test_orientation_and_reuse(self):
        rows = fixture()
        x = summarize(rows, rows, draws=10)
        self.assertEqual(x["left_anchors"], 1)
        self.assertEqual(x["reused"], 4)
        for d in x["models"].values():
            self.assertEqual(d["distance_matched"]["near_minus_far"]["estimate"], 1)
            self.assertEqual(d["no_reused_pair"]["near_minus_far"]["n"], 1)

    def test_fail_closed(self):
        for field, value in (
            ("distance", 1),
            ("partner", 3),
            ("anchor", 6),
            ("gold", "RIGHT"),
        ):
            rows = fixture()
            rows[0][field] = value
            with self.assertRaises(ValueError):
                summarize(rows, rows, draws=10)
        rows = fixture()
        with self.assertRaises(ValueError):
            summarize(rows[:-1], rows, draws=10)

    def test_symmetric_partners_and_thresholds(self):
        try:
            from harness.distance_pairs import triplets
        except ModuleNotFoundError as exc:
            if exc.name not in {"numpy", "PIL", "nibabel"}:
                raise
            self.skipTest("Requires image libraries")
        self.assertEqual(list(triplets([85, 100, 40], 1)), [(1, 0, 2)])
        self.assertEqual(list(triplets([84, 100, 41], 1)), [])
        self.assertEqual(list(triplets([85, 100, 40], 0.2)), [])
