import unittest
from unittest.mock import patch

from harness.matched_legacy import load


def records(method, split):
    for i in range(60, 24, -1):
        block = f"wmh_{i:03d}"
        for lang, condition, pred in (
            ("zh", "ba", "RIGHT"),
            ("en", "ab", "LEFT"),
            ("zh", "ab", "LEFT"),
            ("en", "ba", "RIGHT" if i == 25 else "LEFT"),
        ):
            if i == 27 and lang == "en":
                pred = "UNKNOWN"
            if method == "safe2":
                pred = "UNKNOWN"
            yield {
                "id": f"{block}_{condition}_{lang}",
                "model": "reader",
                "method": method,
                "split": split,
                "block": block,
                "condition": condition,
                "lang": lang,
                "pred": pred,
                "gold": "RIGHT" if condition == "ab" else "LEFT",
            }


class MatchedLegacyTest(unittest.TestCase):
    @patch("harness.revise.observed", side_effect=records)
    def test_alignment_and_decision_preservation(self, source):
        data = load("reader")
        self.assertEqual(source.call_count, 4)
        self.assertEqual(
            set(data),
            {"old_baseline", "old_cue", "old_direct2", "old_safe2", "old_swap", "old_votes"},
        )
        for key, rows in data.items():
            self.assertEqual(len(rows), 72)
            self.assertTrue(all(row["lang"] == "en" for row in rows))
            if key not in ("old_swap", "old_votes"):
                self.assertTrue(all(row["score"] == 0 for row in rows))
            else:
                self.assertEqual([{**r, "score": 0} for r in rows], data["old_baseline"])
        self.assertTrue(all(r["pred"] == "UNKNOWN" for r in data["old_safe2"]))
        self.assertEqual([r["score"] for r in data["old_swap"][:6]], [1, 1, 0, 0, 0, 0])
        self.assertEqual([r["score"] for r in data["old_votes"][:6]], [4, 4, 3, 1, 0, 0])

    def test_flipping_gold_cannot_change_decisions_or_scores(self):
        def flipped(method, split):
            for row in records(method, split):
                yield {**row, "gold": "LEFT" if row["gold"] == "RIGHT" else "RIGHT"}

        with patch("harness.revise.observed", side_effect=records):
            original = load("reader")
        with patch("harness.revise.observed", side_effect=flipped):
            changed = load("reader")
        for method, rows in original.items():
            for before, after in zip(rows, changed[method], strict=True):
                self.assertNotEqual(before["gold"], after["gold"])
                self.assertEqual({**before, "gold": after["gold"]}, after)

    def test_missing_view_rejected(self):
        def missing(method, split):
            yield from list(records(method, split))[1:]

        with patch("harness.revise.observed", side_effect=missing), self.assertRaises(ValueError):
            load("reader")
