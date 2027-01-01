import unittest

from harness import context_eval as ev
from harness import context_rules as rules
from harness import context_run as run


def row(s=60, g="LEFT", t=60, u=55, key="b"):
    return {
        "v": "LEFT",
        "base": "LEFT",
        "gold": "RIGHT",
        "s": s,
        "g": g,
        "t": t,
        "u": u,
        "first_key": "v",
        "base_key": "b",
        "key": key,
        "subject": "one",
        "order": "ab",
    }


class RuleTests(unittest.TestCase):
    def test_no_rule_forces_agreement(self):
        for k in rules.RULES:
            self.assertLess(
                rules.score("LEFT", 15, "LEFT", 10, 80, k),
                rules.score("LEFT", 90, "RIGHT", 30, 10, k),
            )
            self.assertEqual(rules.score("LEFT", 100, "INVALID", 0, 0, k), -1000)
        self.assertEqual(rules.score("LEFT", 60, "RIGHT", 40, 50, "signed"), -30)
        for k in ("boundary", "strength"):
            self.assertEqual(
                rules.score("LEFT", 50, "LEFT", 50, 60, k),
                rules.score("LEFT", 50, "RIGHT", 50, 60, k),
            )

    def test_reject_missing_or_unpaired_controls(self):
        c = {"rule": "signed", "guard": {"passed": False}}
        a, b, d = row(u=40), row(g="RIGHT", key="context"), row(key="target")
        for mutation in (
            {"v": "RIGHT"},
            {"first_key": "other"},
            {"gold": "LEFT"},
            {"key": "context"},
        ):
            with self.assertRaises(ValueError):
                ev.pair(a, b, {**d, **mutation}, c)
        r = ev.pair(a, b, d, c)
        self.assertEqual(r["wrong"], 1)
        self.assertEqual(r["scores"]["guarded"], 260)
        self.assertEqual(r["scores"]["challenger"], -55)
        self.assertEqual(r["scores"]["targets_only"], 65)
        self.assertEqual(r["scores"]["score_only"], 80)
        self.assertEqual(r["scores"]["no_uncertainty"], 0)

    def test_original_misses_and_reversals(self):
        obs = [row(g="RIGHT") for _ in range(4)]
        p = rules.profile(run.scored(obs, "strength"))
        self.assertEqual(p["old_kept"], 3)
        self.assertEqual(p["double_kept"], 0)
        self.assertEqual(p["errors"], 3)
        self.assertEqual(p["mean_risk"], 1)
        self.assertFalse(rules.guard(p, p)["passed"])
        better = {**p, "errors": 2, "old_kept": 2}
        self.assertTrue(rules.guard(p, better)["passed"])
        for regression in (
            {"invalid": 1},
            {"errors": 2.1},
            {"mean_risk": 1.1},
            {"old_kept": 3.1},
        ):
            self.assertFalse(rules.guard(p, {**better, **regression})["passed"])

    def test_invalid_previous_and_signed_control(self):
        bad = {**row(), "v": "INVALID"}
        self.assertEqual(rules.profile(run.scored([bad], "signed"))["invalid"], 0)
        for rule, point in (("strength", 120), ("signed", 0), ("boundary", 60)):
            choice = {"rule": rule, "guard": {"passed": False}}
            sample = ev.pair(row(), row(g="RIGHT", key="c"), row(key="t"), choice)
            self.assertEqual(sample["scores"]["no_uncertainty"], point)

    def test_selection_and_tiebreak(self):
        p = rules.profile(run.scored([row()], "signed"))
        history = [{"baseline": p}] + [{k: p for k in rules.RULES} for _ in range(3)]
        self.assertEqual(rules.select(history), {"rule": "signed", "round": 1})
        history[2]["boundary"] = {**p, "old_kept": 0}
        history[3]["strength"] = {**p, "errors": 0, "invalid": 1}
        self.assertEqual(rules.select(history), {"rule": "boundary", "round": 2})
        with self.assertRaises(ValueError):
            rules.select(history[1:])

    def test_sensitivity_no_ties_and_tie_exclusion(self):
        r = {
            "subject": "one",
            "v": "LEFT",
            "gold": "LEFT",
            "scores": {"baseline": 4, "challenger": 5},
        }
        ref = {
            "subject": "one",
            "left_core_pixels": 1,
            "right_core_pixels": 2,
            "left_alt_pixels": 1,
            "right_alt_pixels": 1,
        }
        p = ev.reference([r], [ref])
        self.assertEqual(p["alt"]["n"], 0)
        self.assertEqual(p["core"]["flipped"], 1)
        self.assertEqual(p["core"]["baseline_risk"], 1)

    def test_control_does_not_carry_different_instructions(self):
        ops = run.inputs("site", rules.SEED, True)
        self.assertEqual(ops[0][1], ops[1][1])
        self.assertEqual([a[0] for a in ops], ["context", "back"])
        self.assertNotEqual(ops[0][1], run.BASE)
