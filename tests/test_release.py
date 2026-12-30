import unittest

from harness.core import MODELS
from harness.release import DIAGNOSTICS, PUBLIC_CUES, reduce_tables


class ReleaseTests(unittest.TestCase):
    def test_omit_linkable_strata_and_their_complements(self):
        record = {
            "scores": {"n_blocks": 12, "higher_slice_choices": 1},
            "by_level": {"higher": {"n_blocks": 18}},
            "diagnostics": {**dict.fromkeys(DIAGNOSTICS, 1), "original_geometry": 58},
        }
        stats = {
            part: {m: {"baseline": record.copy()} for m in MODELS}
            for part in ("dev", "validation", "test", "all")
        }
        proxies = {
            m: {**{key: {"n_blocks": 10} for key in PUBLIC_CUES}, "largest": {"n_blocks": 1}}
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
        proxies[MODELS[0]]["count"] = {"n_blocks": 9}
        with self.assertRaisesRegex(ValueError, "small group"):
            reduce_tables(stats, proxies)
