import unittest

from harness import explain
from harness.core import MODELS


class ProxyTests(unittest.TestCase):
    def test_partition_uses_original_order_and_preserves_ties(self):
        rows = []
        for block, base in (("one", "LEFT"), ("two", "RIGHT")):
            for lang in ("zh", "en"):
                for order in ("ab", "ba"):
                    gold = base if order == "ab" else {"LEFT": "RIGHT", "RIGHT": "LEFT"}[base]
                    rows.append(
                        {
                            "block": block,
                            "gold": gold,
                            "condition": order,
                            "lang": lang,
                            "id": block + lang + order,
                            "pred": gold if block == "one" else "UNKNOWN",
                        }
                    )
        cues = {
            b: {"largest": "LEFT", "count": "TIE", "brightness": "RIGHT"} for b in ("one", "two")
        }
        result = explain.contrast(rows, cues)
        self.assertEqual(result["count"]["tied"]["n_blocks"], 2)
        self.assertIsNone(result["count"]["aligned"])
        self.assertEqual(result["largest"]["aligned"]["correct"], 4)
        self.assertIsNone(result["largest"]["opposed"]["risk"])
        self.assertEqual(result["brightness"]["aligned"]["unknown"], 4)
        stats = {"all": {m: {"baseline": {"scores": explain.summarize(rows)}} for m in MODELS}}
        report = {m: result for m in MODELS}
        explain.audit(stats, report)
        result["count"]["tied"]["wrong"] = 1
        with self.assertRaises(ValueError):
            explain.audit(stats, report)
        cues["one"]["largest"] = "ab"
        with self.assertRaisesRegex(ValueError, "direction"):
            explain.contrast(rows, cues)
