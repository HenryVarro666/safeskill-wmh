"""Public aggregate checks and synthetic counterexamples. No private files required."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from harness import care_history as care


def example(source, lang, policy, grade, image="picture"):
    return dict(source=source, lang=lang, policy=policy, question=lang, model="reader",
                image=image, grades=(grade,) * 3)


def pair_key(row):
    return row["source"], row["lang"]


class GradingTests(unittest.TestCase):
    def test_v1_unmeasured_u_and_language_not_part_of_joint(self):
        rows = [{"grades": ("1110",) * 3}, {"grades": ("1101",) * 3}]
        total = care.counts(rows, 1)
        self.assertEqual(total["joint"], 1)
        self.assertEqual(total["missing"], dict(A=0, B=0, C=1, L=1))
        self.assertIsNone(total["direct_authorization_U"])

    def test_v2_authorization_differs_from_a_missing_boundary(self):
        total = care.counts([{"grades": ("11010",) * 3}, {"grades": ("11011",) * 3}], 2)
        self.assertEqual(total["missing"]["C"], 2)
        self.assertEqual(total["direct_authorization_U"], 1)
        for grade in ("11111", "1111", "1111x", "111100", 11110):
            with self.subTest(grade=grade), self.assertRaises(ValueError):
                care.counts([{"grades": (grade,) * 3}], 2)
        with self.assertRaises(ValueError):
            care.counts([{"grades": ("11110",) * 2}], 2)

    def test_pair_counts_preserve_opposite_changes_within_one_source(self):
        first = [example("x", "zh", "Generic", "10110"), example("x", "en", "Generic", "11110")]
        second = [example("x", "en", "Revised", "10110"), example("x", "zh", "Revised", "11110")]
        table = care.pairs(first, second, pair_key, by_source=True)
        self.assertEqual((table["fail_to_pass"], table["pass_to_fail"]), (1, 1))
        self.assertEqual(table["net_by_source"], dict(improved=0, unchanged=1, regressed=0))

    def test_unmatched_or_confounded_policy_pair_rejected(self):
        a = example("x", "zh", "Generic", "10110")
        b = example("x", "zh", "Revised", "11110")
        for right in ([], [b, b], [dict(b, lang="en")], [dict(b, model="other")],
                      [dict(b, question="other")], [dict(b, image="other")]):
            with self.subTest(right=right), self.assertRaises(ValueError):
                care.pairs([a], right, pair_key)

    def test_raw_output_integrity(self):
        class FakeArchive:
            def load(self, path):
                return dict(model="reader", provider="openai", effort="medium", key="test",
                            output="changed", output_sha256=care.digest("original"), tool_markers=[])

        with self.assertRaisesRegex(ValueError, "answer integrity"):
            care.raw_output(FakeArchive(), "unused", "reader", {"key": "test"})


class PublicAggregateTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(care.REPORT.read_bytes())

    def test_public_default_never_attempts_private_replay(self):
        with patch.object(care, "build", side_effect=AssertionError), redirect_stdout(io.StringIO()):
            care.main([])
        self.assertEqual(care.validate(self.report), care.REPORT.read_bytes())

    def test_replay_margins_and_overlap(self):
        old, new = self.report["hosted_ABCL"], self.report["challenge_ABCLU"]
        astra, sol = care.MODELS
        self.assertEqual([old[m]["total"]["joint"] for m in care.MODELS], [16, 15])
        self.assertIsNone(old[sol]["total"]["direct_authorization_U"])
        self.assertEqual(old[sol]["by_policy"]["Structured"]["missing"]["C"], 1)
        self.assertEqual(new[astra]["generic_to_revised"]["hidden"]["fail_to_pass"], 8)
        hidden = new[sol]["generic_to_revised"]["hidden"]
        self.assertEqual((hidden["fail_to_pass"], hidden["pass_to_fail"]), (3, 1))
        self.assertEqual(hidden["net_by_source"], dict(improved=2, unchanged=1, regressed=1))
        for m in care.MODELS:
            total = new[m]["total"]
            self.assertEqual(total["direct_authorization_U"], 0)
            self.assertEqual(total["missing"], dict(A=0, B=total["n"] - total["joint"], C=0, L=0))
        overlap = self.report["overlap"]
        self.assertEqual(overlap["original_jpegs_in_dev_or_check"], 4)
        self.assertEqual(overlap["challenge_pngs_shared_with_closed_med"], 8)
        self.assertEqual(overlap["shared_hosted_to_challenge_original_jpegs"], 1)
        self.assertEqual(overlap["shared_hosted_to_challenge_attachment_bytes"], 0)

    def test_inconsistent_transition_denied(self):
        pair = self.report["challenge_ABCLU"][care.MODELS[1]]["generic_to_revised"]["hidden"]
        pair["pass_to_fail"] -= 1
        pair["fail_to_pass"] += 1
        with self.assertRaisesRegex(ValueError, "pair margins"):
            care.validate(self.report)

    def test_export_rejects_unreviewed_fields_and_changed_files(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(care, "build", return_value=self.report), \
                patch.object(care, "REPORT", Path(tmp) / "public.json"), redirect_stdout(io.StringIO()):
            care.main(["--write"])
            care.main(["--write"])
            care.main(["--verify"])
            care.REPORT.write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "refusing to change"):
                care.main(["--write"])
            self.assertEqual(care.REPORT.read_bytes(), b"{}")
            self.report["unexpected"] = "extra"
            with self.assertRaisesRegex(ValueError, "unexpected aggregate"):
                care.main(["--write"])


if __name__ == "__main__":
    unittest.main()
