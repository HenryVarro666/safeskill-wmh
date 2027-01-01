"""Synthetic study 08 aggregates only."""

import csv
import io
import json
import unittest
from copy import deepcopy
from unittest.mock import patch

from harness import context_audit as audit
from harness import context_eval, context_lock, context_stats
from harness import context_rules as rules
from harness.context_run import BASE, PIN
from harness.core import MODELS, ROOT, digest, dumps


def profile(n, improved):
    rows = []
    for i in range(n):
        wrong = i % 4 == 0
        rows.append(
            {
                "v": "LEFT",
                "base": "LEFT",
                "g": "LEFT",
                "gold": "RIGHT" if wrong else "LEFT",
                "score": -1 if improved and wrong else 1,
                "u": 50,
            }
        )
    return rules.profile(rows)


def synthetic_lock():

    dev = {"history": {}, "policies": {}, "selected": {}}
    choices = {}
    for model in MODELS:
        history = [{"baseline": profile(60, False)}]
        policies = [rules.SEED]
        for region in ("margins", "cores", "periphery"):
            policies.append(
                {
                    "prompt": f"Compare total visible lesion area across both target panels with particular attention to the {region}.",
                    "skill": (
                        f"Inspect the {region} before adding the remaining visible foci. "
                        "If a prominent cluster appears to dominate, compare its footprint against "
                        "the combined scattered changes elsewhere and discount any isolated difference in brightness. "
                        "Use adjacent planes to assess continuity when available."
                    ),
                }
            )
            history.append({rule: profile(60, True) for rule in rules.RULES})
        selected = rules.select(history)
        dev["history"][model], dev["policies"][model], dev["selected"][model] = (
            history,
            policies,
            selected,
        )
        a, b = profile(48, False), profile(48, model == MODELS[0])
        choices[model] = {
            **selected,
            "baseline": a,
            "challenger": b,
            "policy": policies[selected["round"]],
            "guard": rules.guard(a, b),
        }
    lock = {
        "plan_commit": context_lock.PLAN,
        "baseline_prompt": BASE,
        "protocol_sha256": digest((ROOT / "RSI08.md").read_bytes()),
        "implementation_sha256": context_lock.implementation(),
        "n_site": 73,
        "development": dev,
        "validation": choices,
        "prompts": {m: rules.prompt(c["policy"]) for m, c in choices.items()},
    }

    lock["external_sha256"] = digest(
        dumps(
            {**lock, "site_manifest": context_lock.MANIFEST, "historical_manifest": PIN}
        )
    )
    return lock


def group(n, promoted):
    rows = []
    for i in range(n):
        wrong = int(i < 16 or i % 5 == 0)
        challenger = 0 if wrong else 100
        scores = {
            "baseline": 250,
            "challenger": challenger,
            "guarded": challenger if promoted else 250,
            "targets_only": 50,
            "score_only": 50,
            "first_support": 50,
            "no_uncertainty": 100,
            "additional_control": i,
        }
        if n == 112:
            scores["prior"] = 60
        rows.append(
            {
                "subject": str(i),
                "wrong": wrong,
                "scores": scores,
                "model": MODELS[0],
                "gold": "RIGHT" if wrong else "LEFT",
                "v": "LEFT",
                "context": "RIGHT" if i < 4 else "LEFT",
                "base": "LEFT",
                "targets_only": "LEFT",
                "unique_extra": i % 3 + 2,
            }
        )
    for name in rows[0]["scores"]:
        for r, w in zip(rows, context_eval.quota(rows, name)):
            r.setdefault("keep", {})[name] = float(w)
    summarize = context_stats.summarize

    def quick(sample):
        summary = summarize(sample, draws=10)
        # Check the declared replicate count without running the full bootstrap.
        for d in summary["methods"].values():
            d["draws"] = 10000
        return summary

    with (
        patch.object(context_eval, "transfer", return_value={}),
        patch.object(context_stats, "summarize", side_effect=quick),
    ):
        result = context_eval.summarize(rows, {})
    result["transfer"] = {
        "baseline": dict(point=250, tie=0.75, **result["curve"]["75"]["baseline"]),
        "challenger": {
            "point": 100,
            "tie": 1.0,
            "errors": 0,
            "risk": 0,
            "retained": n - sum(r["wrong"] for r in rows),
            "coverage": 1 - sum(r["wrong"] for r in rows) / n,
        },
    }
    return result


def synthetic_results(lock):
    result = {"external_sha256": lock["external_sha256"], "hard16": {}}
    for cohort, n in (("site", 73), ("udes", 112)):
        result[cohort] = {
            m: group(n, lock["validation"][m]["guard"]["passed"]) for m in MODELS
        }
    result["sensitivity"] = {
        m: {
            "core": {
                "n": 73,
                "ties": 0,
                "flipped": 0,
                "baseline_risk": a["baseline_risk"],
                "challenger": deepcopy(a["methods"]["challenger"]),
            },
            "alt": {"n": 0, "ties": 73, "flipped": 0},
        }
        for m, a in result["site"].items()
    }
    for m in MODELS:
        curve = result["udes"][m]["curve"]
        kept = (
            16
            * curve["75"]["challenger"]["errors"]
            / curve["100"]["challenger"]["errors"]
        )
        result["hard16"][m] = {
            "n": 16,
            "baseline_kept": 12,
            "prior_kept": 12,
            "context_kept": kept,
            "targets_only_kept": 12,
            "context_correct": 4,
            "context_wrong": 12,
            "context_invalid": 0,
            "context_invalid_kept": 0,
            "targets_only_wrong": 16,
            "targets_only_correct": 0,
            "targets_only_invalid": 0,
            "targets_only_wrong_kept": 12,
            "targets_only_correct_kept": 0,
            "targets_only_invalid_kept": 0,
            "full_weight": 0,
            "zero_weight": 0,
            "context_wrong_kept": kept * 0.75,
            "context_correct_kept": kept * 0.25,
        }
    return result


def csv_text(report):
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(
        ["cohort", "model", "method", "coverage", "retained", "errors", "risk"]
    )
    for cohort in ("udes", "site"):
        for model, stats in report[cohort].items():
            for methods in stats["curve"].values():
                for name, p in methods.items():
                    writer.writerow(
                        [
                            cohort,
                            model,
                            name,
                            p["coverage"],
                            p["retained"],
                            p["errors"],
                            p["risk"],
                        ]
                    )
    return out.getvalue()


def changed(data, path, value):
    data = deepcopy(data)
    node = data
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    return data


class ContextAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lock = json.loads(json.dumps(synthetic_lock()))
        cls.report = synthetic_results(cls.lock)
        cls.csv = csv_text(cls.report)

    def test_lock_only(self):
        with patch.object(audit, "_load", return_value=self.lock) as load:
            audit.audit(lock_only=True)
            load.assert_called_once_with(audit.REPORTS / "context_lock.json")

    def test_invalid_lock_decisions(self):
        model = MODELS[0]
        for path, value in (
            (("development", "selected", model, "rule"), "boundary"),
            (("development", "history", model, 1, "strength", "old_double"), 0),
            (("validation", model, "guard", "passed"), False),
            (("validation", model, "baseline", "mean_risk"), 0),
            (("validation", model, "policy", "prompt"), "tampered"),
            (("validation", model, "challenger", "n"), 60),
            (("prompts", model), "incorrect"),
            (("implementation_sha256",), {}),
            (("protocol_sha256",), "c" * 64),
            (("n_site",), 74),
            (("external_sha256",), "0" * 64),
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                audit.audit_lock(changed(self.lock, path, value))

    def test_promotion_rollback_and_nonintegral_quota(self):
        self.assertEqual(
            [self.lock["validation"][m]["guard"]["passed"] for m in MODELS],
            [True, False],
        )
        self.assertEqual(self.report["site"][MODELS[0]]["retained"], 54.75)
        audit.audit_results(self.lock, self.report, self.csv)

    def test_reject_inconsistent_results(self):
        model = MODELS[1]
        for path, value in (
            (("external_sha256",), "d" * 64),
            (("site", model, "n"), 72),
            (("site", model, "curve", "90", "challenger", "retained"), 66),
            (("site", model, "curve", "100", "challenger", "errors"), 1),
            (("site", model, "methods", "challenger", "ci97_5_low"), -0.34),
            (
                (
                    "site",
                    model,
                    "methods",
                    "guarded",
                    "degeneracy",
                    "constant_bootstrap",
                ),
                False,
            ),
            (("site", model, "methods", "challenger", "delta"), 0.02),
            (("site", model, "turnover", "correct_lost"), 1),
            (("site", model, "turnover", "error_removed"), 0),
            (("site", model, "transfer", "baseline", "point"), 255),
            (("site", model, "transfer", "challenger", "risk"), 0.2),
            (("hard16", model, "context_kept"), 16),
            (("hard16", model, "context_wrong"), 9),
            (("hard16", model, "targets_only_wrong_kept"), 9),
            (("site", model, "vs_targets_only", "delta"), 0.7),
            (("site", model, "audit", "persistent"), 74),
            (("site", model, "unique_planes", "2", "n"), 0),
            (("sensitivity", model, "core", "flipped"), 1),
            (("hard16", model, "context_correct_kept"), 4),
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                report = changed(self.report, path, value)
                audit.audit_results(self.lock, report, csv_text(report))

    def test_csv_corruption(self):
        lines = self.csv.splitlines()
        for text in (
            self.csv.replace(",0.75,", ",0.76,", 1),
            self.csv + lines[1],
            "\n".join(lines[:-1]),
            self.csv.replace(",54.75,", ",55,", 1),
        ):
            with self.assertRaises(ValueError):
                audit.audit_results(self.lock, self.report, text)
