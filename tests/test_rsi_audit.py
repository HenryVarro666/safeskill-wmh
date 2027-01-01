"""Study 07 aggregate validation using synthetic readings only."""

import json
import unittest
from copy import deepcopy
from unittest.mock import patch

from harness import rsi_audit as audit
from harness import rsi_eval as evaluate
from harness import rsi_rules as rules
from harness.core import MODELS, ROOT, digest
from harness.cue_run import prompt
from harness.rsi_run import implementation


def readings(model, counts, edited):
    for gap, n in zip(("near", "far"), counts):
        for i in range(n):
            wrong = i % 4 == 0
            yield {
                "model": model,
                "subject": str(i),
                "order": "ab",
                "gap": gap,
                "gold": "RIGHT" if wrong else "LEFT",
                "v": "LEFT",
                "sv": 50,
                "g": "LEFT",
                "sg": 10 if edited and wrong else 80,
                "stability": 80,
                "first_key": "v",
                "second_key": "e" if edited else "b",
            }


def synthetic_lock():
    dev = {"history": {}, "policies": {}, "selected": {}}
    choices = {}
    for model in MODELS:
        base = rules.profiles(list(readings(model, (60, 59), False)), ("joint",))
        changed = rules.profiles(list(readings(model, (60, 59), True)), rules.RULES)
        history = [base] + [deepcopy(changed) for _ in range(3)]
        policies = [rules.SEED] + [
            {
                "prompt": f"Compare total visible lesion area across both panels with particular attention to the {region}.",
                "skill": (
                    f"Inspect the {region} before adding the remaining visible foci. "
                    "If a prominent cluster appears to dominate, compare its footprint against "
                    "the combined scattered changes elsewhere and discount any isolated difference in brightness."
                ),
            }
            for region in ("margins", "cores", "periphery")
        ]
        best = rules.select(history)
        dev["history"][model] = history
        dev["policies"][model] = policies
        dev["selected"][model] = best
        a = rules.profiles(list(readings(model, (48, 48), False)), ("joint",))["joint"]
        b = rules.profiles(
            list(readings(model, (48, 48), model == MODELS[0])), ("joint",)
        )["joint"]
        choices[model] = {
            **best,
            "baseline": a,
            "challenger": b,
            "guard": rules.guard(a, b),
            "policy": policies[best["round"]],
        }
    return {
        "internal_plan_commit": "11f117e4b457a45e36ab155403a46e3263a332bb",
        "implementation_sha256": implementation(),
        "protocol_sha256": digest((ROOT / "RSI07.md").read_bytes()),
        "external_lock_sha256": "b" * 64,
        "planned_external_pairs": {"near": 112, "far": 103},
        "baseline_prompt": prompt("none"),
        "development": dev,
        "validation": choices,
        "external_verifiers": {
            m: rules.text_for(c["policy"]) for m, c in choices.items()
        },
    }


def synthetic_report(lock):
    groups, external = {}, {}
    for model in MODELS:
        choice = lock["validation"][model]

        def joined(counts, edited, model=model, choice=choice):
            a = readings(model, counts, False)
            b = readings(model, counts, edited)
            result = []
            for i, (first, second) in enumerate(zip(a, b)):
                second["second_key"] = "e"
                if counts[0] == 112 and i == 0:
                    second["g"] = "INVALID"
                result.append(evaluate.join(first, second, choice))
            return result

        external[model] = joined((112, 103), True)
        validation = joined((48, 48), model == MODELS[0])
        groups[model] = evaluate.model_summary(external[model], validation, draws=8)
        # The audit verifies the published draw count, not the private bootstrap itself.
        for group in groups[model].values():
            for diff in group["methods"].values():
                diff["draws"] = 10000
    result = {
        "external_lock_sha256": lock["external_lock_sha256"],
        "models": groups,
        "overlap": evaluate.paired_overlap(*external.values()),
    }
    return json.loads(evaluate.formatted(result)), evaluate.curves(result)


class PublicAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lock = json.loads(evaluate.formatted(synthetic_lock()))
        cls.report, cls.csv = synthetic_report(cls.lock)

    def test_lock_only_needs_no_result(self):
        with patch.object(audit, "_load", return_value=self.lock) as load:
            audit.audit(lock_only=True)
            load.assert_called_once_with(audit.REPORTS / "rsi07_lock.json")

    def test_lock_rejects_changed_choice_and_gate(self):
        model = MODELS[0]
        for path, value in (
            (("baseline_prompt",), "changed"),
            (("protocol_sha256",), "a" * 64),
            (("implementation_sha256", "core"), "a" * 64),
            (("planned_external_pairs", "far"), 102),
            (("external_verifiers", model), "changed"),
            (("development", "selected", model, "round"), 2),
            (("development", "history", model, 0, "joint", "near", "n"), 61),
            (("validation", model, "rule"), "graded"),
            (("validation", model, "guard", "passed"), False),
            (("validation", model, "guard", "checks", "near_gain"), False),
            (("validation", model, "challenger", "near", "retained"), 35),
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                lock = deepcopy(self.lock)
                change(lock, path, value)
                audit.audit_lock(lock)

    def test_sorted_json_and_csv_with_promotion_and_rollback(self):
        self.assertEqual(
            [self.lock["validation"][m]["guard"]["passed"] for m in MODELS],
            [True, False],
        )
        self.assertEqual(len(self.csv.splitlines()), 145)
        audit.audit_results(self.lock, self.report, self.csv)

    def test_fixed_answer_interval_bounds(self):
        # Use a control other than the joint identities. Preserve nesting and
        # make the bootstrap nonconstant so only the matched bound can fail.
        report = deepcopy(self.report)
        method = report["models"][MODELS[1]]["near"]["methods"]["first_support"]
        method["degeneracy"]["constant_bootstrap"] = False
        method.update(
            ci97_5_low=-1 / 3, ci95_low=-1 / 3, ci95_high=1 / 3, ci97_5_high=1 / 3
        )
        audit.audit_results(self.lock, report, self.csv)
        for field, value in (("ci97_5_low", -0.334), ("ci97_5_high", 0.334)):
            with (
                self.subTest(field=field),
                self.assertRaisesRegex(ValueError, "matched risk"),
            ):
                method[field] = value
                audit.audit_results(self.lock, report, self.csv)
            method[field] = -1 / 3 if field.endswith("low") else 1 / 3

    def test_joint_controls_require_full_comparison_identity(self):
        self.assertEqual(self.lock["validation"][MODELS[1]]["rule"], "joint")
        for method, field, value in (
            ("score_only", ("degeneracy", "identical_weights"), False),
            ("score_only", ("degeneracy", "constant_bootstrap"), False),
            ("score_only", ("ci97_5_low",), -1e-11),
            ("prompt_only", ("ci97_5_low",), -1 / 3),
        ):
            with (
                self.subTest(method=method, field=field),
                self.assertRaisesRegex(ValueError, "joint"),
            ):
                report = deepcopy(self.report)
                change(
                    report["models"][MODELS[1]]["near"]["methods"][method], field, value
                )
                audit.audit_results(self.lock, report, self.csv)

    def test_consistency_checks_independent_of_csv(self):
        for path, value in (
            (("subjects",), 111),
            (("methods", "challenger", "delta"), 0.1),
            (("methods", "challenger", "paired_losses"), 1.5),
            (("methods", "challenger", "ci95_low"), 2),
            (("methods", "guarded", "ci97_5_high"), 0.01),
            (("audit", "old_double_removed"), 10),
            (("audit", "correct_recovered"), 0),
            (("audit", "still_double"), 22),
            (("audit", "removed_despite_agreement"), 10),
            (("audit", "error_removed"), 0),
            (("transfer", "challenger", "tie"), 1.1),
            (("curve", "90", "baseline", "retained"), 99),
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                report = deepcopy(self.report)
                change(report["models"][MODELS[1]]["near"], path, value)
                audit.audit_results(self.lock, report, self.csv)

    def test_reject_corrupt_overlap_lock_id_and_csv(self):
        for path, value in (
            (("overlap", "near", "all_checks_wrong"), 113),
            (("external_lock_sha256",), "e" * 64),
        ):
            with self.assertRaises(ValueError):
                report = deepcopy(self.report)
                change(report, path, value)
                audit.audit_results(self.lock, report, self.csv)
        for text in (self.csv.replace("0.75,", "0.76,", 1), self.csv + self.csv):
            with self.assertRaises(ValueError):
                audit.audit_results(self.lock, self.report, text)


def change(obj, path, value):
    for field in path[:-1]:
        obj = obj[field]
    obj[path[-1]] = value
