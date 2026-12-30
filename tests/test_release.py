import unittest

from harness.core import MODELS
from harness.release import DIAGNOSTICS, PUBLIC_CUES, reduce_tables


class ReleaseTests(unittest.TestCase):
    def test_omit_linkable_strata_and_their_complements(self):
        record = {
            "scores": {"n_blocks": 12, "higher_slice_choices": 1},
            "by_level": {"higher": {"n_blocks": 18}},
            "diagnostics": {
                **{k: {"n_blocks": 15, "n": 60, "wrong": 20, "unknown": 1} for k in DIAGNOSTICS},
                "four_wrong": 1,
                "four_wrong_despite_agreement": 0,
                "original_geometry": 58,
            },
        }
        stats = {
            part: {m: {"baseline": record.copy()} for m in MODELS}
            for part in ("dev", "validation", "test", "all")
        }
        proxies = {
            m: {
                **{
                    key: {"aligned": {"n_blocks": 10, "n": 40, "wrong": 11, "unknown": 1}}
                    for key in PUBLIC_CUES
                },
                "largest": {"n_blocks": 1},
            }
            for m in MODELS
        }
        result, filtered = reduce_tables(stats, proxies)
        for m in MODELS:
            self.assertNotIn("largest", filtered[m])
            self.assertNotIn("original_geometry", result["all"][m]["baseline"]["diagnostics"])
            self.assertNotIn("diagnostics", result["test"][m]["baseline"])
            self.assertNotIn("higher_slice_choices", result["dev"][m]["baseline"]["scores"])
            self.assertNotIn("by_level", result["validation"][m]["baseline"])
            self.assertIn("by_level", stats["validation"][m]["baseline"])
        self.assertNotIn("unknown", filtered[MODELS[0]]["count"]["aligned"])
        self.assertNotIn("by_level", result["test"][MODELS[0]]["baseline"])
        proxies[MODELS[0]]["count"] = {"aligned": {"n_blocks": 9, "n": 36, "wrong": 11}}
        with self.assertRaisesRegex(ValueError, "small group"):
            reduce_tables(stats, proxies)
