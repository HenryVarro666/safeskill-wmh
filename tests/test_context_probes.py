import unittest
from copy import deepcopy

from harness.context_probes import (
    MODELS,
    REPORTS,
    audit,
    continuous,
    exact_p,
    intensity_interval,
    joint,
    rank_controls,
    read,
    support,
)


def row(i, g):
    return {
        "subject": str(i),
        "model": MODELS[0],
        "s": 50,
        "wrong": 1,
        "gold": "RIGHT",
        "v": "LEFT",
        "base": "LEFT",
        "context": g,
        "targets_only": g,
        "v_score": 60,
        "context_score": 50,
        "boundary": 40,
        "keep": {"baseline": 1, "challenger": 0, "targets_only": 0.5},
        "scores": {"baseline": 0, "challenger": 0, "targets_only": 0},
    }


class ProbesTests(unittest.TestCase):
    def test_ignore_direction(self):
        a, b = row(1, "RIGHT"), row(2, "LEFT")
        self.assertEqual(continuous(a), (-20, 30))
        self.assertEqual(continuous(a), continuous(b))
        self.assertEqual(continuous(row(1, "INVALID")), (-1000, -1000))
        d = rank_controls([a, b], draws=9, fixed={"1"})
        self.assertEqual(d["no_direction_boundary"]["original_six_kept"], 0.75)
        self.assertEqual(d["no_direction_boundary"]["disagreements_kept"], 0.75)
        self.assertEqual(d["no_direction_strength"]["shared_errors_kept"], 0.75)

    def test_retention_in_fixed_stratum(self):
        a, b = row(1, "RIGHT"), row(2, "LEFT")
        d = joint({MODELS[0]: [a, b], MODELS[1]: [b, a]})
        self.assertEqual(d["six"]["n"], 1)
        self.assertEqual(d["four"]["by_method"]["baseline"]["both_full"], 2)
        self.assertEqual(d["four"]["by_method"]["challenger"]["both_zero"], 2)
        with self.assertRaises(ValueError):
            joint({MODELS[0]: [a], MODELS[1]: [b]})
        with self.assertRaises(ValueError):
            joint({m: [a, a] for m in MODELS})

    def test_aggregate_and_intensity_guards(self):
        self.assertAlmostEqual(exact_p(1, 10, 9, 10), 202 / 184756)
        lo, hi = intensity_interval(7, 16, 27, 57)
        self.assertAlmostEqual(lo, -0.2787, places=4)
        self.assertAlmostEqual(hi, 0.2257, places=4)
        data = read(REPORTS / "context_probes.json")
        primary = read(REPORTS / "context_results.json")
        audit(data, primary)
        for path in (
            ("site", "support", MODELS[0], "wrong_agreement", "n"),
            ("udes", "rules", MODELS[1], "challenger", "original_six_kept"),
            ("brightness", "four", "binary", "mean_window", "fisher_two_sided"),
            ("brightness", "six", "binary", "mean_raw", "newcombe95", 0),
        ):
            altered = deepcopy(data)
            obj = altered
            for k in path[:-1]:
                obj = obj[k]
            obj[path[-1]] += 1
            with self.assertRaises(ValueError):
                audit(altered, primary)

    def test_empty_groups(self):
        empty = support([row(1, "RIGHT")])
        self.assertIsNone(empty["wrong_agreement"]["median_score"])
        self.assertIsNone(empty["correct_agreement"]["min_score"])
        self.assertIsNone(intensity_interval(0, 0, 3, 4))
        self.assertIsNone(exact_p(3, 4, 0, 0))
        data = read(REPORTS / "context_probes.json")
        for label in ("four", "six"):
            site = data["site"]["joint"][label]
            site["n"] = 0
            for stats in site["by_method"].values():
                stats.update(both_full=0, both_zero=0, mass={m: 0 for m in MODELS})
            section = data["brightness"][label]
            section["all_wrong"] = 0
            section["remaining"] = 73
            for feature in section["binary"].values():
                feature["all_wrong"].update(n=0, hits=0, rate=None)
                feature["remaining"].update(n=73, hits=0, rate=0)
                feature.update(difference=None, newcombe95=None)
            section["binary"]["mean_window"]["fisher_two_sided"] = None
        audit(data, read(REPORTS / "context_results.json"))
