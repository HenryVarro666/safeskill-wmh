"""Offline Study 08 public aggregate checks. No scan or individual reply access."""

import argparse
import csv
import io
import json

from . import context_rules as rules
from .context_lock import MANIFEST, PLAN, implementation
from .context_run import BASE, PIN
from .core import MODELS, ROOT, check, digest, dumps
from .rsi_audit import (
    _baseline_identity,
    _comparison,
    _count,
    _keys,
    _load,
    _range,
    _same,
)

REPORTS = ROOT / "reports"
SIZES = {"site": 73, "udes": 112}
METHODS = {
    "baseline",
    "challenger",
    "guarded",
    "targets_only",
    "score_only",
    "first_support",
    "no_uncertainty",
}
POINTS = ("50", "75", "90", "100")
FIELDS = ("coverage", "retained", "errors", "risk")


def _profile(p, n, baseline):
    check(p["n"] == n, "development or validation sample")
    for key in ("first_errors", "invalid", "old_double", "double"):
        _count(p[key], n, key)
    w, e, k = p["first_errors"], p["errors"], n * 0.75
    for key in ("first_errors", "old_double"):
        check(p[key] == baseline[key], "changed fixed initial decisions")
    _range(e, max(0, w - n + k), min(k, w), "profile errors")
    for field, kept in (("old_double", "old_kept"), ("double", "double_kept")):
        count = p[field]
        _count(count, w, field)
        _range(p[kept], max(0, count - w + e), min(count, e), kept)
    check(p["double"] + p["invalid"] <= n, "invalid included in double errors")
    if p is baseline:
        check(p["old_double"] == p["double"], "baseline double errors")
        _same(p["old_kept"], p["double_kept"], "baseline double retention")
    # Nested quotas imply bounds on the unreported 50% and 90% error counts.
    lo = (
        max(0, e - 0.25 * n) / (0.5 * n) + e / k + max(e, w - 0.1 * n) / (0.9 * n)
    ) / 3
    hi = (min(0.5 * n, e) / (0.5 * n) + e / k + min(w, e + 0.15 * n) / (0.9 * n)) / 3
    _range(p["mean_risk"], lo, hi, "mean risk")
    for name, count in (
        ("uncertainty_on_first_errors", w),
        ("uncertainty_on_first_correct", n - w),
    ):
        value = p[name]
        if value is None:
            check(count <= p["invalid"], "missing uncertainty")
        else:
            check(count > 0, "empty uncertainty group")
            _range(value, 0, 100, name)


def audit_lock(lock):
    check(lock["plan_commit"] == PLAN, "plan commit")
    check(lock["baseline_prompt"] == BASE, "baseline instructions")
    check(
        lock["protocol_sha256"] == digest((ROOT / "RSI08.md").read_bytes()),
        "protocol drift",
    )
    check(lock["implementation_sha256"] == implementation(), "implementation drift")
    check(lock["n_site"] == SIZES["site"], "external count")
    dev = lock["development"]
    _keys(dev, ("policies", "history", "selected"))
    for mapping in (*dev.values(), lock["validation"], lock["prompts"]):
        _keys(mapping, MODELS)
    for model in MODELS:
        history, policies = dev["history"][model], dev["policies"][model]
        check(
            len(history) == len(policies) == 4 and policies[0] == rules.SEED,
            "policy ancestry",
        )
        for i, entry in enumerate(history):
            _keys(entry, rules.RULES if i else ("baseline",))
            if i:
                rules.validate(json.dumps(policies[i]), policies[:i])
            for p in entry.values():
                _profile(p, 60, history[0]["baseline"])
                if i:
                    for key in (
                        "invalid",
                        "double",
                        "uncertainty_on_first_errors",
                        "uncertainty_on_first_correct",
                    ):
                        check(
                            p[key] == entry["signed"][key],
                            "ranking changed raw observations",
                        )
        selected = rules.select(history)
        check(dev["selected"][model] == selected, "development selection")
        choice = lock["validation"][model]
        check(all(choice[k] == v for k, v in selected.items()), "validation selection")
        policy = policies[selected["round"]]
        check(
            choice["policy"] == policy
            and lock["prompts"][model] == rules.prompt(policy),
            "locked verifier",
        )
        a, b = choice["baseline"], choice["challenger"]
        _profile(a, 48, a)
        _profile(b, 48, a)
        check(choice["guard"] == rules.guard(a, b), "promotion gate")

    # Reconstruct the committed descriptor from public metadata and pinned digests.
    committed = {k: v for k, v in lock.items() if k != "external_sha256"}
    committed.update(site_manifest=MANIFEST, historical_manifest=PIN)
    check(lock["external_sha256"] == digest(dumps(committed)), "external digest")


def _performance(p, n, wrong):
    k, e = p["retained"], p["errors"]
    _range(k, 0, n, "retained")
    _range(e, max(0, k - n + wrong), min(k, wrong), "errors")
    _same(p["coverage"], k / n, "coverage")
    if k:
        _same(p["risk"], e / k, "risk")
    else:
        check(p["risk"] is None, "risk at zero coverage")


def _turnover(t, d, base, chosen, n, wrong):
    _same(t["error_removed"], d["paired_wins"], "removed errors")
    _same(t["error_added"], d["paired_losses"], "added errors")
    lost, recovered = t["correct_lost"], t["correct_recovered"]
    k = base["retained"]
    _range(
        lost,
        0,
        min(k - base["errors"], n - wrong - k + chosen["errors"]),
        "correct lost",
    )
    _range(
        recovered,
        0,
        min(k - chosen["errors"], n - wrong - k + base["errors"]),
        "correct recovered",
    )
    _range(t["error_removed"], 0, wrong - chosen["errors"], "removed errors")
    _range(t["error_added"], 0, wrong - base["errors"], "added errors")
    _same(
        lost + t["error_removed"], recovered + t["error_added"], "turnover conservation"
    )
    _range(lost + t["error_removed"], 0, n - k, "total turnover")
    check(
        d["degeneracy"]["identical_weights"] is (lost + t["error_removed"] == 0),
        "turnover identity",
    )


def _stats(stats, n, choice):
    check(stats["subjects"] == stats["n"] == n, "sample count")
    _same(stats["retained"], n * 0.75, "quota")
    methods = {"baseline", *stats["methods"]}
    check(METHODS <= methods and "baseline" not in stats["methods"], "method list")
    curve = stats["curve"]
    _keys(curve, POINTS)
    wrong = curve["100"]["baseline"]["errors"]
    _range(wrong, 0, n, "first errors")
    check(wrong == int(wrong), "nonintegral full error count")
    target = "challenger" if choice["guard"]["passed"] else "baseline"
    previous = None
    for pct in POINTS:
        cells = curve[pct]
        _keys(cells, methods)
        for name, p in cells.items():
            _performance(p, n, wrong)
            _same(p["coverage"], int(pct) / 100, "quota coverage")
            if previous:
                _range(
                    p["errors"] - previous[name]["errors"],
                    0,
                    p["retained"] - previous[name]["retained"],
                    "nested quotas",
                )
        check(cells["guarded"] == cells[target], "guarded curve")
        previous = cells
    main = curve["75"]
    _same(stats["baseline_risk"], main["baseline"]["risk"], "baseline risk")
    for name, diff in stats["methods"].items():
        _comparison(diff, main["baseline"], main[name])
    _comparison(stats["vs_targets_only"], main["targets_only"], main["challenger"])
    _diagnostics(stats, n, wrong, main)
    guarded = stats["methods"]["guarded"]
    if target == "baseline":
        _baseline_identity(guarded, "rollback")
    else:
        check(guarded == stats["methods"]["challenger"], "promotion")
    _turnover(
        stats["turnover"],
        stats["methods"]["challenger"],
        main["baseline"],
        main["challenger"],
        n,
        wrong,
    )
    for method in ("baseline", "challenger"):
        transferred = stats["transfer"][method]
        _performance(transferred, n, wrong)
        _range(transferred["tie"], 0, 1, "transfer tie")
        point = transferred["point"]
        check(
            transferred["tie"] > 0
            and type(point) is int
            and (point == -1000 or -200 <= point <= 300),
            "transfer threshold",
        )


def _diagnostics(stats, n, wrong, main):
    a = stats["audit"]
    _same(a["first_wrong"], wrong, "audit first errors")
    invalid = a["invalid"]
    for key in ("v", "base", "context", "targets_only"):
        _count(invalid[key], n, key)
    for key in ("context_check_wrong", "target_check_wrong"):
        _count(a[key], n, key)
    for key in ("baseline_double", "context_double", "persistent", "new_double"):
        _count(a[key], wrong - invalid["v"], key)
    check(
        a["persistent"] <= a["baseline_double"]
        and a["context_double"] == a["persistent"] + a["new_double"],
        "double errors",
    )
    for key, count, method in (
        ("baseline_double_kept", "baseline_double", "baseline"),
        ("old_kept_by_context", "baseline_double", "challenger"),
        ("context_double_kept", "context_double", "challenger"),
        ("new_double_kept", "new_double", "challenger"),
    ):
        e = main[method]["errors"]
        _range(a[key], max(0, e - wrong + a[count]), min(e, a[count]), key)
    kept = a["context_double_kept"] - a["new_double_kept"]
    _range(kept, 0, a["persistent"], "persistent double kept")
    _range(
        a["old_kept_by_context"] - kept,
        0,
        a["baseline_double"] - a["persistent"],
        "broken double kept",
    )
    _range(a["agreements_deferred"], 0, n * 0.25, "deferred agreements")
    _range(a["disagreements_kept"], 0, n * 0.75, "retained disagreements")
    planes = stats["unique_planes"]
    _keys(planes, ("2", "3", "4"))
    for group in planes.values():
        _count(group["n"], n, "plane count")
    _same(sum(p["n"] for p in planes.values()), n, "plane totals")
    for method in ("baseline", "challenger", "targets_only"):
        for group in planes.values():
            p = group[method]
            _range(p["kept"], 0, group["n"], "plane retained")
            _range(p["errors"], 0, p["kept"], "plane errors")
            if p["kept"]:
                _same(p["risk"], p["errors"] / p["kept"], "plane risk")
            else:
                check(p["risk"] is None, "empty plane risk")
        for key, field in (("kept", "retained"), ("errors", "errors")):
            _same(
                sum(p[method][key] for p in planes.values()),
                main[method][field],
                "plane mass",
            )


def _hard(group, udes):
    check(group["n"] == 16, "diagnostic subset size")
    for role in ("context", "targets_only"):
        counts, mass = 0, 0
        for label in ("wrong", "correct", "invalid"):
            key = role + "_" + label
            _count(group[key], 16, key)
            _range(group[key + "_kept"], 0, group[key], key)
            counts += group[key]
            mass += group[key + "_kept"]
        check(counts == 16, "diagnostic partition")
        _same(group[role + "_kept"], mass, "diagnostic retained mass")
    _count(group["full_weight"], 16, "full weight")
    _count(group["zero_weight"], 16 - group["full_weight"], "zero weight")
    _range(
        group["context_kept"],
        group["full_weight"],
        16 - group["zero_weight"],
        "fractional weight",
    )
    # Every initial choice in this subset was wrong. A correct check cannot repair it.
    wrong = udes["curve"]["100"]["baseline"]["errors"]
    for method, key in (
        ("baseline", "baseline_kept"),
        ("prior", "prior_kept"),
        ("challenger", "context_kept"),
        ("targets_only", "targets_only_kept"),
    ):
        errors = udes["curve"]["75"][method]["errors"]
        _range(
            group[key], max(0, 16 - wrong + errors), errors, "diagnostic subset errors"
        )


def audit_results(lock, report, csv_text):
    check(
        report["external_sha256"] == lock["external_sha256"], "external lock mismatch"
    )
    _keys(report["hard16"], MODELS)
    expected = {}
    for cohort, n in SIZES.items():
        _keys(report[cohort], MODELS)
        for model in MODELS:
            stats = report[cohort][model]
            _stats(stats, n, lock["validation"][model])
            for pct, row in stats["curve"].items():
                for method, p in row.items():
                    expected[cohort, model, method, int(pct) / 100] = p
    for model in MODELS:
        _hard(report["hard16"][model], report["udes"][model])
        for method in ("baseline", "challenger"):
            a, b = (report[s][model]["transfer"][method] for s in SIZES)
            check(
                a["point"] == b["point"] and a["tie"] == b["tie"],
                "changed validation cutoff",
            )
    _keys(report["sensitivity"], MODELS)
    for model in MODELS:
        sensitivity = report["sensitivity"][model]
        _keys(sensitivity, ("core", "alt"))
        for s in sensitivity.values():
            _count(s["n"], SIZES["site"], "sensitivity denominator")
            _count(s["flipped"], s["n"], "sensitivity flips")
            check(s["n"] + s["ties"] == SIZES["site"], "sensitivity ties")
            if s["n"]:

                def cell(risk, n=s["n"]):
                    _range(risk, 0, 1, "sensitivity risk")
                    return {
                        "risk": risk,
                        "retained": n * 0.75,
                        "errors": risk * n * 0.75,
                    }

                diff = s["challenger"]
                _comparison(diff, cell(s["baseline_risk"]), cell(diff["risk"]))
    for ref in ("core", "alt"):
        a, b = (report["sensitivity"][model][ref] for model in MODELS)
        check((a["n"], a["flipped"]) == (b["n"], b["flipped"]), "reference alignment")
    reader = csv.DictReader(io.StringIO(csv_text))
    check(reader.fieldnames == ["cohort", "model", "method", *FIELDS], "CSV header")
    for row in reader:
        check(None not in row and None not in row.values(), "CSV shape")
        key = row["cohort"], row["model"], row["method"], float(row["coverage"])
        check(key in expected, "unexpected or duplicate CSV cell")
        record = expected.pop(key)
        for field in FIELDS:
            _same(float(row[field]), record[field], "CSV " + field)
    check(not expected, "missing CSV cells")


def audit(directory=REPORTS, lock_only=False):
    lock = _load(directory / "context_lock.json")
    audit_lock(lock)
    if not lock_only:
        audit_results(
            lock,
            _load(directory / "context_results.json"),
            (directory / "context_risk.csv").read_text(encoding="utf8"),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--lock", action="store_true", help="Check the study 08 pre-test lock alone"
    )
    args = parser.parse_args()
    audit(lock_only=args.lock)
    print(
        "Study 08 public lock verified."
        if args.lock
        else "Study 08 aggregate checks passed. Private image hashes and bootstrap samples were not replayed."
    )
