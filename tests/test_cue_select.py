"""Synthetic study 05 trials. No access to private images or model responses."""

import json
import unittest
from random import Random

from harness.core import MODELS
from harness.cue_select import _joint, _rank, summarize


def case(subject, gap="near", blind_correct=True, model=MODELS[0]):
    # The informed reader always copies the displayed cue.
    rows = []
    for order, gold, opposite in (("ab", "LEFT", "RIGHT"), ("ba", "RIGHT", "LEFT")):
        for cue in ("none", "LEFT", "RIGHT"):
            rows.append(
                {
                    "model": model,
                    "scanner": "scanner A",
                    "subject": subject,
                    "order": order,
                    "gap": gap,
                    "cue": cue,
                    "gold": gold,
                    "answer": (gold if blind_correct else opposite)
                    if cue == "none"
                    else cue,
                    "strength": 50,
                    "unused": "unused metadata",
                }
            )
    return rows


def summary(rows):
    return summarize(rows, draws=5)["models"][MODELS[0]]


class CueSelectTests(unittest.TestCase):
    def test_reversed_check_uses_mapped_side_and_flipped_cue(self):
        table = {
            ("ab", "none"): ("RIGHT", 99),
            ("ab", "LEFT"): ("LEFT", 40),
            ("ab", "RIGHT"): ("LEFT", 70),
            ("ba", "none"): ("RIGHT", 30),
            ("ba", "LEFT"): ("RIGHT", 10),
            ("ba", "RIGHT"): ("LEFT", 35),
        }
        scores = _rank(table, "ab", "LEFT")
        self.assertEqual(scores["safeskill_reverse_blind"], ("LEFT", (2, 30)))
        self.assertEqual(scores["same_order_blind"], ("LEFT", (1, -59)))
        self.assertEqual(scores["reverse_informed"], ("LEFT", (1, 5)))
        self.assertEqual(scores["blind_swap"], ("RIGHT", (1, 69)))
        self.assertEqual(scores["blind_strength"], ("RIGHT", (1, 99)))

    def test_agreement_at_zero_beats_disagreement_at_maximum(self):
        self.assertGreater(
            _joint(("LEFT", 0), ("LEFT", 0)), _joint(("LEFT", 100), ("RIGHT", 0))
        )
        self.assertGreater(
            _joint(("LEFT", 0), ("RIGHT", 100)), _joint(("LEFT", 0), ("INVALID", 0))
        )

    def test_global_ranking_strata_and_fractional_cutoff(self):
        pool = summary(case("a"))["both"]
        methods = pool["methods"]
        safe = methods["safeskill_reverse_blind"]
        self.assertEqual(safe["50"]["wrong_cue"]["coverage"], 0)
        self.assertIsNone(safe["50"]["wrong_cue"]["risk"])
        self.assertEqual(safe["75"]["right_cue"]["coverage"], 1)
        self.assertEqual(safe["75"]["wrong_cue"]["coverage"], 0.5)
        self.assertEqual(safe["75"]["wrong_cue"]["risk"], 1)
        self.assertEqual(safe["75"]["wrong_cue"]["wrong_over_all"], 0.5)
        self.assertEqual(safe["75"]["overall"]["risk"], 1 / 3)
        self.assertEqual(safe["90"]["overall"]["retained"], 3.6)
        self.assertEqual(safe["90"]["overall"]["wrong"], 1.6)
        self.assertEqual(methods["reverse_informed"]["75"]["overall"]["risk"], 0.5)
        self.assertAlmostEqual(pool["paired_75"]["risk_delta"], -1 / 6)
        for name, curve in methods.items():
            expected = 0 if name in ("blind_swap", "blind_strength") else 0.5
            self.assertEqual(curve["100"]["overall"]["risk"], expected, name)

    def test_changing_references_does_not_change_retention(self):
        rows = case("a") + case("b", blind_correct=False)
        flipped = [
            dict(r, gold="LEFT" if r["gold"] == "RIGHT" else "RIGHT") for r in rows
        ]
        original = summary(rows)["both"]["methods"]
        other = summary(flipped)["both"]["methods"]
        for name, curve in original.items():
            for pct, p in curve.items():
                q = other[name][pct]
                self.assertEqual(p["wrong_cue"]["retained"], q["right_cue"]["retained"])
                self.assertAlmostEqual(p["overall"]["risk"] + q["overall"]["risk"], 1)

    def test_invalid_is_lowest_and_counts_as_error_when_retained(self):
        rows = case("a")
        rows[1].update(answer="INVALID", strength=0)
        methods = summary(rows)["near"]["methods"]
        for name in ("informed_random", "informed_strength", "informed_cue_agreement"):
            self.assertEqual(methods[name]["75"]["overall"]["wrong"], 2)
            self.assertEqual(methods[name]["100"]["overall"]["wrong"], 3)
        rows = case("b")
        rows[0].update(answer="INVALID", strength=0)
        self.assertEqual(
            summary(rows)["near"]["methods"]["safeskill_reverse_blind"]["100"][
                "overall"
            ]["wrong"],
            2,
        )

    def test_paired_bootstrap_recomputes_quota_for_unequal_clusters(self):
        # Subject a contributes two pairs with perfect blind reads, b contributes
        # one with reversed blind reads. All informed control scores tie.
        rows = case("a") + case("a", "far") + case("b", blind_correct=False)
        result = summarize(rows, draws=71, seed=123)["models"][MODELS[0]]
        self.assertEqual(
            (result["far"]["subjects"], result["both"]["decisions"]), (1, 12)
        )
        paired = result["both"]["paired_75"]
        self.assertAlmostEqual(paired["risk_delta"], -1 / 18)
        # For a,a retain 12 with 4 errors. For b,b retain 6 with 4 errors.
        rng = Random(123)
        deltas = sorted(
            (-1 / 6, -1 / 18, 1 / 6)[rng.choices("ab", k=2).count("b")]
            for _ in range(71)
        )
        self.assertAlmostEqual(paired["ci95_low"], 0.25 * deltas[1] + 0.75 * deltas[2])
        self.assertAlmostEqual(
            paired["ci95_high"], 0.25 * deltas[-2] + 0.75 * deltas[-3]
        )
        self.assertEqual(
            result, summarize(rows[::-1], draws=71, seed=123)["models"][MODELS[0]]
        )

    def test_model_separation_empty_far_and_aggregate_only(self):
        rows = case("private_subject") + case(
            "private_subject", model=MODELS[1], blind_correct=False
        )
        report = summarize(rows, draws=3)
        self.assertNotIn("private_subject", json.dumps(report, allow_nan=False))
        models = report["models"]
        self.assertIsNone(models[MODELS[0]]["far"]["paired_75"])
        self.assertLess(models[MODELS[0]]["both"]["paired_75"]["risk_delta"], 0)
        self.assertGreater(models[MODELS[1]]["both"]["paired_75"]["risk_delta"], 0)

    def test_reject_malformed_or_incomplete_inputs(self):
        rows = case("a")
        bad = [
            [],
            rows[:-1],
            rows + rows,
            case("a", "far"),
            rows + case("b", model=MODELS[1]),
        ]
        for changes in (
            {"strength": True},
            {"strength": 101},
            {"gold": "RIGHT"},
            {"answer": "INVALID"},
            {"scanner": "other"},
        ):
            bad.append([dict(rows[0], **changes), *rows[1:]])
        for i, sample in enumerate(bad):
            with self.subTest(i=i), self.assertRaises(ValueError):
                summary(sample)
