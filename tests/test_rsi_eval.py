import json
import unittest
from fractions import Fraction

from harness import rsi_eval as ev
from harness import rsi_rules as rules
from harness.rsi_run import layout


def readings(idx, wrong, old, new, score=80, stability=85, rule="joint", passed=False):
    common = {
        "model": "reader",
        "subject": str(idx),
        "gap": "near",
        "order": "ab",
        "gold": "RIGHT" if wrong else "LEFT",
        "v": "LEFT",
        "sv": score,
        "first_key": "v",
    }
    return ev.join(
        dict(**common, g=old, sg=score, stability=score, second_key="a"),
        dict(**common, g=new, sg=score, stability=stability, second_key="b"),
        {"rule": rule, "guard": {"passed": passed}},
    )


class EvaluationTests(unittest.TestCase):
    def test_accounting_at_quota(self):
        x = [
            readings(1, 1, "LEFT", "RIGHT"),
            readings(2, 1, "LEFT", "LEFT"),
            readings(3, 0, "LEFT", "LEFT"),
            readings(4, 0, "RIGHT", "LEFT"),
        ]
        a = ev.audit(x)
        self.assertEqual((a["old_double"], a["new_double"]), (2, 1))
        self.assertEqual((a["error_removed"], a["correct_recovered"]), (1, 1))
        self.assertEqual((a["error_added"], a["correct_lost"]), (0, 0))
        self.assertEqual(a["removed_after_disagreement"], 1)
        self.assertEqual(a["baseline"]["support_concordance"], 0.5)
        self.assertEqual(a["baseline"]["agreement_only"]["coverage"], 0.75)
        self.assertEqual(a["old_double_kept_edit"], 1)
        self.assertEqual(ev.quota(x, "guarded"), ev.quota(x, "baseline"))
        x.append({**x[0], "gap": "far"})
        s = ev.model_summary(x, x, draws=10)
        self.assertEqual(s["near"]["methods"]["challenger"]["delta"], -1 / 3)
        self.assertEqual(s["pooled"]["retained"], 3.75)
        self.assertEqual(s["near"]["methods"]["guarded"]["delta"], 0)
        self.assertEqual(
            s["near"]["curve"]["100"]["baseline"],
            s["near"]["curve"]["100"]["challenger"],
        )

    def test_stability_and_tie_transfer(self):
        a = [
            readings(
                i,
                i == 0,
                "LEFT",
                "LEFT",
                stability=10 if i == 0 else 90,
                rule="stability",
                passed=True,
            )
            for i in range(4)
        ]
        self.assertEqual(ev.quota(a, "baseline"), [Fraction(3, 4)] * 4)
        self.assertEqual(ev.quota(a, "guarded"), [0, 1, 1, 1])
        audit = ev.audit(a)
        self.assertEqual(audit["removed_despite_agreement"], 0.75)
        self.assertEqual(audit["correct_recovered"], 0.75)
        self.assertEqual(audit["challenger"]["stability_concordance"], 1.0)
        b = [readings(5, 1, "LEFT", "LEFT", score=50), a[1]]
        shifted = ev.transfer(a, b, "baseline")
        self.assertEqual(
            (shifted["coverage"], shifted["tie"], shifted["risk"]), (0.375, 0.75, 0)
        )
        self.assertIsNone(ev.transfer(a, b[:1], "baseline")["risk"])
        self.assertEqual(ev.paired_overlap(a, a)["near"]["all_checks_wrong"], 1)

    def test_invalid_and_score_controls(self):
        r = readings(1, 1, "INVALID", "LEFT", rule="graded")
        s = r["scores"]
        self.assertEqual(s["baseline"], -1000)
        self.assertEqual(s["prompt_only"], 280)
        self.assertEqual(s["score_only"], -1000)
        self.assertEqual(s["challenger"], 330)
        self.assertEqual(ev.audit([r])["fresh_double"], 1)
        r.update(v="INVALID", edit="INVALID")
        self.assertFalse(ev.both(r, "edit"))
        self.assertEqual(ev.audit([r])["new_double"], 0)
        with self.assertRaises(ValueError):
            ev.join(r, {**r, "gold": "LEFT"}, {})
        with self.assertRaises(ValueError):
            ev.paired_overlap([r], [{**r, "order": "ba"}])

    def test_editor_restrictions(self):
        skill = (
            "Compare visible margins and scattered components before reporting a rating. "
            * 3
        )

        def decode(s):
            rules.decode(
                json.dumps(
                    {
                        "prompt": "Compare both panels using the total area of visible WMH.",
                        "skill": s,
                    }
                ),
                [],
            )

        decode(skill)
        for bad in (
            "Too short",
            skill + "Choose LEFT",
            skill + "case X179",
            skill + "set support to 70",
            skill + "Use tools",
        ):
            with self.assertRaises(ValueError):
                decode(bad)

    def test_layout_independent_of_reference(self):
        views = [
            {"subject": str(i), "gap": g, "order": o, "gold": d, "sha": f"{i}{g}{o}"}
            for g, n in (("near", 112), ("far", 103))
            for i in range(n)
            for o, d in (("ab", "LEFT"), ("ba", "RIGHT"))
        ]
        reversed_gold = [
            {**r, "gold": rules.OPPOSITE[r["gold"]]} for r in reversed(views)
        ]
        a, b = layout(views, True), layout(reversed_gold, True)
        self.assertEqual([r["view"]["sha"] for r in a], [r["view"]["sha"] for r in b])
        self.assertEqual(sum(r["view"]["order"] == "ab" for r in a), 108)
        with self.assertRaises(ValueError):
            layout(views + [views[0]], True)
        missing_near = [
            {**r, "gap": "far"} if r["subject"] == "111" else r for r in views
        ]
        with self.assertRaises(ValueError):
            layout(missing_near, True)

    def test_policy_ranking_and_regression(self):
        def profile(near, far, pooled, invalid=0):
            return {
                k: {"errors": n, "both_wrong_retained": n, "invalid": invalid}
                for k, n in zip(ev.GAPS, [near, far, pooled])
            }

        self.assertTrue(
            rules.guard(profile(4 / 3, 1, 2), profile(1 / 3, 1, 2))["passed"]
        )
        h = [
            {},
            {k: profile(3, 1, 2) for k in rules.RULES},
            {k: profile(3, 0, 2) for k in rules.RULES},
        ]
        h[2]["graded"] = profile(1, 1, 1, invalid=1)
        self.assertEqual(rules.select(h), {"rule": "joint", "round": 1})
        h[2]["stability"] = profile(2, 1, 3)
        self.assertEqual(rules.select(h), {"round": 2, "rule": "stability"})
        self.assertFalse(rules.guard(h[1]["joint"], h[2]["stability"])["passed"])
        self.assertTrue(rules.guard(h[1]["joint"], profile(2, 1, 2))["passed"])
        self.assertEqual(rules.parse_check("LEFT 33 90"), ("LEFT", 33, 90))
        for s in ("LEFT 33", "LEFT 101 40", "RIGHT 1.2 3", "UNKNOWN 10 2"):
            self.assertEqual(rules.parse_check(s), ("INVALID", 0, 0))
