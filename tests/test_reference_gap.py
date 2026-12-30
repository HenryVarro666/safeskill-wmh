import unittest

try:
    from harness.reference_gap import paired_change, report, select_partner
except ModuleNotFoundError as exc:
    if exc.name not in {"nibabel", "numpy", "PIL"}:
        raise
    raise unittest.SkipTest(
        "See requirements-data.txt to check reference masks"
    ) from exc


def pair(o3, o4):
    return {"o3": {"agreement": o3}, "o4": {"agreement": o4}}


class ReferenceGapTests(unittest.TestCase):
    def test_selects_largest_eligible_smaller_slice_and_lower_index(self):
        self.assertEqual(select_partner([41, 39, 40, 100, 40, 150], 1, 3), 2)

    def test_rejects_small_area_and_insufficient_voxel_difference(self):
        self.assertIsNone(select_partner([19, 50], 0.5, 1))
        self.assertIsNone(select_partner([0, 1], 12, 1))

    def test_exact_gap_and_area_cutoffs_are_inclusive(self):
        self.assertEqual(select_partner([40, 100], 0.25, 1), 0)

    def test_unmatched_subject_is_excluded_only_from_paired_analysis(self):
        result = report(
            {
                "match": {
                    "near": pair("opposite", "tie"),
                    "large": pair("agree", "agree"),
                },
                "no_match": {"near": pair("tie", "opposite"), "large": None},
            }
        )
        self.assertEqual(result["no_large_pair"], 1)
        self.assertEqual(result["near_all"]["o3"]["tie"], 1)
        self.assertEqual(result["near_matched"]["n"], 1)
        self.assertEqual(result["large_matched"]["joint"]["agree/agree"], 1)
        self.assertEqual(
            result["paired_change"]["both_agree"]["ci95_pp"], [100.0, 100.0]
        )
        self.assertEqual(
            result["paired_change"]["o3_opposite"]["difference_pp"], -100.0
        )

    def test_bootstrap_resamples_complete_subject_pairs(self):
        before = [pair("agree", "agree"), pair("tie", "tie")]
        after = [pair("tie", "tie"), pair("agree", "agree")]
        actual = paired_change(before, after, draws=500, seed=4)["both_agree"]
        self.assertEqual(
            actual,
            {
                "gained": 1,
                "lost": 1,
                "difference_pp": 0.0,
                "ci95_pp": [-100.0, 100.0],
            },
        )


if __name__ == "__main__":
    unittest.main()
