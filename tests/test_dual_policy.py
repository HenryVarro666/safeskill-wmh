"""Synthetic two-view fixtures only. No archives, reader calls or editor calls."""

import json
import unittest

from harness.dual_io import SEED, STAGES
from harness.dual_policy import (
    combine,
    decode,
    editor_text,
    feedback,
    guard,
    profile,
    select,
)

FLIP = {"LEFT": "RIGHT", "RIGHT": "LEFT"}
INITIAL = {(s, 0): SEED[s] for s in STAGES}


def inputs(wrong=()):
    template, vision, gate = [], {}, {}
    for i in range(24):
        block = f"secret_subject_{i // 2}"
        key = f"private_view_{i}"
        gold = ("LEFT", "RIGHT")[i % 2]
        template.append(
            {
                "id": key,
                "model": "secret_reader",
                "block": block,
                "gold": gold,
                "condition": ("ab", "ba")[i % 2],
                "source": "secret_site",
            }
        )
        side = FLIP[gold] if i in wrong else gold
        vision[key] = (side, i)
        gate[f"private_view_{i ^ 1}"] = (FLIP[side], 100 - i)
    return template, vision, gate


def rows(wrong=()):
    return combine(*inputs(wrong))


def edit():
    return {
        "vision": {
            "prompt": "Compare total white matter lesion extent across both panels using matching regions.",
            "skill": "Inspect the entire white matter on each panel. If one region dominates, compare the combined smaller foci elsewhere before deciding which total area is larger.",
        },
        "check": {
            "prompt": "Determine which total footprint remains larger when uncertain margins are included.",
            "skill": "Check bright cores first and then inspect faint boundaries. If adding a plausible margin changes the preferred panel, rate support for the chosen direction as weak.",
        },
    }


class DualPolicyTests(unittest.TestCase):
    def test_reverse_gate_never_overrides_vision_or_uses_gold(self):
        data, v, g = inputs()
        g[data[1]["id"]] = ("RIGHT", 0)
        g[data[0]["id"]] = ("RIGHT", 0)
        g[data[3]["id"]] = ("LEFT", 100)
        g[data[2]["id"]] = ("INVALID", 0)
        result = combine(data, v, g)
        self.assertEqual([r["score"] for r in result[:4]], [1, -1, -101, -102])
        self.assertEqual([r["agrees"] for r in result[:4]], [1, 0, 0, 0])
        self.assertEqual([r["pred"] for r in result], [v[r["id"]][0] for r in data])
        self.assertEqual([r["strength"] for r in result], list(range(24)))
        flipped = [dict(r, gold=FLIP[r["gold"]]) for r in reversed(data)]
        self.assertEqual(
            combine(flipped, v, g), [dict(r, gold=FLIP[r["gold"]]) for r in reversed(result)]
        )

    def test_unaligned_inputs_rejected(self):
        data, v, g = inputs()
        del g[data[-1]["id"]]
        with self.assertRaises(ValueError):
            combine(data, v, g)

    def test_profile_distinguishes_consistent_errors_and_screen_bias(self):
        records = rows({0, 1, 2, 19})
        for r in records:
            r["score"] = 1
        p = profile(records)
        self.assertEqual((p["both_wrong"], p["same_screen_side"]), (1, 2))
        self.assertEqual((p["agree_on_wrong"], p["agree_on_correct"]), (4, 20))
        self.assertEqual((p["cutoff_tied"], p["cutoff_accepted"]), (24, 18))
        self.assertEqual((p["expected_errors"], p["expected_correct_deferred"]), (3, 5))
        with self.assertRaises(ValueError):
            profile(records[:-1])
        with self.assertRaises(ValueError):
            profile([dict(records[0], model="other"), *records[1:]])

    def test_select_separates_best_direction_and_best_gate(self):
        def get(i, j):
            data, v, g = inputs(({0, 1, 2}, {0, 1}, {0, 2}, {0, 4})[i])
            if j == 3:
                for n in (0, 2):
                    g[data[n ^ 1]["id"]] = (v[data[n]["id"]][0], 100)
            return combine(data, v, g)

        choice = select(get)
        # V1 loses on both-wrong, V3 on regressions relative to the seed.
        self.assertEqual((choice["vision"], choice["check"]), (2, 3))
        self.assertEqual(choice["candidate"]["expected_errors"], 0)
        self.assertEqual(choice["trajectory"][2]["vs_previous"]["corrected"], 1)
        self.assertEqual(choice["trajectory"][2]["vs_previous"]["regressed"], 1)
        self.assertEqual(choice["trajectory"][2]["vs_seed"]["regressed"], 0)
        tied = select(lambda i, j: rows())
        self.assertEqual((tied["vision"], tied["check"]), (1, 1))

    def test_guard_accepts_exact_boundaries_and_counts_repairs(self):
        decision = guard(rows({0, 1}), rows({1, 18, 19})[::-1])
        self.assertTrue(decision["promoted"])
        self.assertEqual(
            decision["changes"],
            {
                "corrected": 1,
                "regressed": 2,
                "more_wrong_retained": 0,
                "correct_mass_lost": 0,
            },
        )

    def test_guard_vetoes_each_failure_independently(self):
        seed = rows({0, 1})
        invalid = rows({1})
        invalid[-1].update(other="INVALID", score=-102, agrees=0)
        fractional = rows({1, 18})
        fractional[18]["score"] = fractional[17]["score"]
        for reason, candidate in (
            ("direction_floor", rows({18, 19, 20, 21})),
            ("error_reduction", fractional),
            ("well_formed", invalid),
        ):
            with self.subTest(reason=reason):
                decision = guard(seed, candidate)
                self.assertFalse(decision["promoted"])
                self.assertEqual([k for k, ok in decision["checks"].items() if not ok], [reason])
        self.assertEqual(profile(fractional)["expected_errors"], 1.5)
        self.assertFalse(guard(seed, seed)["promoted"])

    def test_editor_only_receives_current_roles_and_aggregates(self):
        history = feedback(lambda i, j: rows({i}), 1)
        current = edit()
        policies = {**INITIAL, **{(s, 1): current[s] for s in STAGES}}
        text = editor_text(history, policies)
        self.assertEqual(json.loads(text.split("Development aggregates: ")[1]), history)
        for role in STAGES:
            self.assertIn(current[role]["skill"], text)
            self.assertNotIn(SEED[role]["skill"], text)
        for token in ("private_view_", "secret_", '"gold"', '"pred"', '"condition"', '"weights"'):
            self.assertNotIn(token, text)
        with self.assertRaises(ValueError):
            editor_text(feedback(lambda i, j: rows({i}), 3), policies)

    def test_decode_requires_distinct_revised_roles_and_blocks_leaks(self):
        good = edit()
        self.assertEqual(decode(json.dumps(good), INITIAL), good)
        for token in ("UNKNOWN", "wmh_007", "Amsterdam", "gpt-example", "validation scores"):
            bad = edit()
            bad["check"]["skill"] += " " + token
            with self.subTest(token=token), self.assertRaises(ValueError):
                decode(json.dumps(bad), INITIAL)
        for bad in (
            {"vision": good["vision"]},
            dict(good, check=good["vision"]),
            dict(good, vision=dict(good["vision"], prompt=SEED["vision"]["prompt"])),
            dict(good, check=dict(good["check"], gold="LEFT")),
            dict(good, check=SEED["vision"]),
            dict(good, check=dict(good["check"], skill=123)),
        ):
            with self.assertRaises(ValueError):
                decode(json.dumps(bad), INITIAL)
