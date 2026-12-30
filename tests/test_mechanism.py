import unittest

from harness.analyze import stability, transitions


class Disagreement(unittest.TestCase):
    def test_swaps_and_translations_count_each_error_once(self):
        rows = [
            {"id": str(i), "block": "b", "lang": l, "condition": o, "gold": g, "pred": p}
            for i, (l, o, g, p) in enumerate(
                [
                    ("en", "ab", "LEFT", "RIGHT"),
                    ("en", "ba", "RIGHT", "LEFT"),
                    ("zh", "ab", "LEFT", "LEFT"),
                    ("zh", "ba", "RIGHT", "UNKNOWN"),
                ]
            )
        ]
        result = stability(rows)
        self.assertEqual(sum(sum(d.values()) for d in result.values()), 2)
        self.assertEqual(result["wrong"]["correct"], 1)
        self.assertEqual(result["wrong"]["unknown"], 1)
        revised = [dict(r, pred="UNKNOWN") for r in reversed(rows)]
        table = transitions(rows, revised)["transition_table"]
        self.assertEqual(table["correct"]["unknown"], 1)
        self.assertEqual(table["wrong"]["unknown"], 2)
        self.assertEqual(table["unknown"]["unknown"], 1)
