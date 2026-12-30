import unittest
from unittest.mock import patch

from harness.cue_report import exact_check
from harness.cue_run import CUES, plan, prompt


class CueReportTest(unittest.TestCase):
    def test_convolution_and_sign_flip(self):
        f = exact_check([{"difference": -1, "count": 1}, {"difference": 1, "count": 1}])
        self.assertEqual(
            f,
            {
                "mean": 0,
                "n": 2,
                "percentile_0125": -1,
                "percentile_9875": 1,
                "p_sign_flip": 1,
            },
        )
        self.assertEqual(
            exact_check([{"difference": 0.5, "count": 3}])["p_sign_flip"], 0.25
        )
        for rows in (
            [],
            [{"difference": 0.1, "count": 1}],
            [{"difference": 1, "count": -1}],
        ):
            with self.assertRaises(ValueError):
                exact_check(rows)

    def test_minimal_intervention(self):
        self.assertEqual(
            prompt("LEFT").replace("The LEFT panel", "The RIGHT panel"), prompt("RIGHT")
        )
        self.assertEqual(len({prompt(c) for c in CUES}), 3)
        self.assertIn("Preliminary reading: Unavailable.", prompt("none"))
        with self.assertRaises(ValueError):
            prompt("gold")

    def test_reject_altered_manifest_before_fetch(self):
        with (
            patch("harness.cue_run.read", return_value=[]),
            patch("harness.cue_run.fetch") as live,
        ):
            with self.assertRaises(ValueError):
                plan()
            live.assert_not_called()
