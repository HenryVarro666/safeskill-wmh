"""Secondary analyses on stored responses. No selection or inference."""

import argparse
import csv
import json
from collections import Counter
from math import comb, hypot, isclose, sqrt
from statistics import NormalDist, median

from .context_run import HOME
from .context_stats import summarize
from .core import MODELS, check, digest, lines, read
from .rsi_eval import REPORTS, formatted, output
from .rsi_rules import weights


def continuous(r):
    """Two post hoc, direction-blind alternatives to the signed score."""
    s, t, u = r["v_score"], r["context_score"], r["boundary"]
    if "INVALID" in (r["v"], r["context"]):
        return -1000, -1000
    return s - 2 * u, s + t - 2 * u


def rank_controls(rows, draws=10000, fixed=None):
    rescored = []
    for r in rows:
        a, b = continuous(r)
        rescored.append(
            {
                "subject": r["subject"],
                "wrong": r["wrong"],
                "scores": {
                    "baseline": r["scores"]["baseline"],
                    "challenger": r["scores"]["challenger"],
                    "targets_only": r["scores"]["targets_only"],
                    "no_direction_boundary": a,
                    "no_direction_strength": b,
                },
            }
        )
    comp = summarize(rescored, draws=draws)
    out = {}
    for method in (
        "baseline",
        "challenger",
        "targets_only",
        "no_direction_boundary",
        "no_direction_strength",
    ):
        g = {"baseline": "base", "targets_only": "targets_only"}.get(method, "context")
        k = weights([r["scores"][method] for r in rescored], 75)

        def mass(f, k=k):
            return float(sum(p for p, r in zip(k, rows) if f(r)))

        same = [r["v"] == r[g] != "INVALID" for r in rows]
        out[method] = {
            "agreements": sum(same),
            "disagreements_kept": mass(
                lambda r, role=g: (
                    "INVALID" not in (r["v"], r[role]) and r["v"] != r[role]
                )
            ),
            "shared_errors_kept": mass(
                lambda r, role=g: r["wrong"] and r["v"] == r[role] != "INVALID"
            ),
            "summary": comp["curve"]["75"][method],
            "delta_vs_blind": comp["methods"].get(method),
        }
        if fixed is not None:
            out[method]["original_six_kept"] = mass(lambda r: r["subject"] in fixed)
    return out


def joint(rows):
    a, b = (sorted(rows[m], key=lambda r: r["subject"]) for m in MODELS)
    check(
        len(a) == len(b)
        and all(
            (x["subject"], x["gold"]) == (y["subject"], y["gold"]) for x, y in zip(a, b)
        ),
        "paired models",
    )
    check(len({r["subject"] for r in a}) == len(a), "duplicate subject")
    out = {}
    for tag, keys in (("four", ("v", "base")), ("six", ("v", "base", "context"))):
        bad = [
            p
            for p in zip(a, b)
            if all(r[k] != "INVALID" and r[k] != r["gold"] for k in keys for r in p)
        ]
        out[tag] = {"n": len(bad), "by_method": {}}
        for method in ("baseline", "challenger", "targets_only"):
            both_kept = sum(all(r["keep"][method] == 1 for r in p) for p in bad)
            none = sum(all(r["keep"][method] == 0 for r in p) for p in bad)
            out[tag]["by_method"][method] = {
                "both_full": both_kept,
                "both_zero": none,
                "mass": {
                    m: sum(p[i]["keep"][method] for p in bad)
                    for i, m in enumerate(MODELS)
                },
            }
    return out


def support(rows, fixed=None):
    """Compare scores across groups without changing the full-cohort cutoff."""

    def describe(group):
        scores = [r["scores"]["challenger"] for r in group]
        return {
            "n": len(group),
            "kept": sum(r["keep"]["challenger"] for r in group),
            "median_strength": median(r["context_score"] for r in group)
            if group
            else None,
            "median_uncertainty": median(r["boundary"] for r in group)
            if group
            else None,
            "median_score": median(scores) if scores else None,
            "min_score": min(scores, default=None),
        }

    agree = [r for r in rows if r["v"] == r["context"] != "INVALID"]
    groups = {
        "correct_agreement": describe([r for r in agree if not r["wrong"]]),
        "wrong_agreement": describe([r for r in agree if r["wrong"]]),
        "minimum_selected": min(
            (r["scores"]["challenger"] for r in rows if r["keep"]["challenger"]),
            default=None,
        ),
    }
    if fixed is not None:
        groups["original_six"] = describe([r for r in rows if r["subject"] in fixed])
    return groups


def compute(part):
    items = lines(HOME / (part + ".jsonl"))
    by = {m: [r for r in items if r["model"] == m] for m in MODELS}
    n = 73 if part == "site" else 112
    check(
        Counter(r["model"] for r in items) == {m: n for m in MODELS}, "respondent count"
    )
    fixed = None
    if part == "udes":
        # Select by historical calls only, keeping all 112 subjects in the ranking.
        misses = [
            {
                r["subject"]
                for r in rows
                if all(
                    r[k] not in ("INVALID", r["gold"]) for k in ("v", "base", "edit")
                )
            }
            for rows in by.values()
        ]
        fixed = set.intersection(*misses)
        check(len(fixed) == 16, "historical overlap")
    return {
        "rules": {m: rank_controls(by[m], fixed=fixed) for m in MODELS},
        "support": {m: support(by[m], fixed) for m in MODELS},
        "joint": joint(by),
    }


def check_features(evidence):
    """Rejoin the locked feature table with mapped predictions by subject and order."""
    plan = (REPORTS / "context_exploration.md").read_text()
    lock = json.loads(plan.split("```json")[1].split("```")[0])
    check(evidence["lock"] == lock, "intensity lock")
    notes = HOME / "notes"
    for suffix, key in (
        (".py", "script"),
        (".features.csv", "features"),
        (".md", "protocol"),
    ):
        path = notes / ("brightness" + suffix)
        check(digest(path.read_bytes()) == lock[key + "_sha256"], "intensity " + key)
    path = HOME / "site.jsonl"
    check(digest(path.read_bytes()) == evidence["site_sha256"], "site join")
    with (notes / "brightness.features.csv").open() as f:
        features = {r["subject"]: r for r in csv.DictReader(f)}
    check(len(features) == lock["cohort_size"], "missing features")
    site = lines(path)
    for r in site:
        feat = features[r["subject"]]
        check(all(feat[k] == r[k] for k in ("gold", "order")), "feature direction")
    for name, keys in (("four", ("v", "base")), ("six", ("v", "base", "context"))):
        errors = Counter(
            r["subject"]
            for r in site
            for key in keys
            if r[key] not in (r["gold"], "INVALID")
        )
        for label, bad in (("all_wrong", True), ("remaining", False)):
            cases = [
                r for k, r in features.items() if (errors[k] == len(keys) * 2) == bad
            ]
            for feature, result in evidence[name]["binary"].items():
                counts = Counter(int(r[feature]) for r in cases)
                group = result[label]
                check(
                    (counts[1], counts[0], len(cases))
                    == (group["hits"], group["tied"], group["n"]),
                    "feature hits",
                )


def intensity_interval(a, n, b, m):
    """Newcombe interval based on two uncorrected Wilson score intervals."""
    if not n or not m:
        return None
    z = NormalDist().inv_cdf(0.975)

    def widths(k, size):
        p = k / size
        d = 1 + z * z / size
        offset = (0.5 - p) * z * z / size / d
        half = z * sqrt(p * (1 - p) / size + (z / (2 * size)) ** 2) / d
        return half - offset, half + offset

    al, ah = widths(a, n)
    bl, bh = widths(b, m)
    return a / n - b / m - hypot(al, bh), a / n - b / m + hypot(ah, bl)


def exact_p(a, n, b, m):
    """Two-sided Fisher test, conditioning on total cases and total positives."""
    if not n or not m:
        return None
    total = a + b

    def mass(i):
        return comb(total, i) * comb(n + m - total, n - i)

    possible = range(max(0, total - m), min(n, total) + 1)
    return sum(mass(i) for i in possible if mass(i) <= mass(a)) / comb(n + m, n)


def audit(data, main_result):
    """Cross-check public secondary totals against the frozen comparison."""
    for part, n in (("site", 73), ("udes", 112)):
        probe = data[part]
        for m in MODELS:
            locked = main_result[part][m]
            rules = probe["rules"][m]
            for method, entry in rules.items():
                v = entry["summary"]
                check(v["retained"] == 0.75 * n, "quota")
                check(isclose(v["risk"] * v["retained"], v["errors"]), "risk")
                check(0 <= entry["shared_errors_kept"] <= v["errors"] + 1e-9, "errors")
                if method in ("baseline", "challenger", "targets_only"):
                    check(v == locked["curve"]["75"][method], "changed comparison")
            details = probe["support"][m]
            right, wrong = details["correct_agreement"], details["wrong_agreement"]
            signed = rules["challenger"]
            check(right["n"] + wrong["n"] == signed["agreements"], "agreements")
            check(wrong["n"] == locked["audit"]["context_double"], "misses")
            check(isclose(wrong["kept"], signed["shared_errors_kept"]), "kept misses")
            check(
                isclose(
                    right["kept"] + wrong["kept"] + signed["disagreements_kept"],
                    n * 0.75,
                ),
                "decision mass",
            )
            if part == "udes":
                old = main_result["hard16"][m]
                check(details["original_six"]["n"] == old["n"] == 16, "fixed set")
                check(
                    details["original_six"]["kept"] == old["context_kept"], "fixed mass"
                )
                for method, key in (
                    ("baseline", "baseline_kept"),
                    ("challenger", "context_kept"),
                    ("targets_only", "targets_only_kept"),
                ):
                    check(
                        isclose(rules[method]["original_six_kept"], old[key]), "subset"
                    )
        for tag in ("four", "six"):
            group = probe["joint"][tag]
            check(group["n"] <= probe["joint"]["four"]["n"] <= n, "nested groups")
            for stat in group["by_method"].values():
                for mass in stat["mass"].values():
                    check(
                        stat["both_full"] <= mass <= group["n"] - stat["both_zero"],
                        "joint retention",
                    )
    check(set(data["brightness"]) == {"four", "six"}, "missing brightness group")
    for tag, section in data["brightness"].items():
        count = data["site"]["joint"][tag]["n"]
        check(count == section["all_wrong"], "intensity stratum")
        for feature in section["binary"].values():
            for name, size in (("all_wrong", count), ("remaining", 73 - count)):
                group = feature[name]
                check(group["n"] == size and 0 <= group["hits"] <= size, "denominator")
                if size:
                    check(
                        isclose(group["rate"], group["hits"] / size), "intensity rate"
                    )
                else:
                    check(group["rate"] is None, "empty group")
            if count in (0, 73):
                check(
                    feature["difference"] is None and feature["newcombe95"] is None,
                    "undefined contrast",
                )
                continue
            a, b = feature["all_wrong"]["hits"], feature["remaining"]["hits"]
            expected = intensity_interval(a, count, b, 73 - count)
            check(
                len(feature["newcombe95"]) == 2
                and all(
                    isclose(x, y, abs_tol=1e-12)
                    for x, y in zip(expected, feature["newcombe95"])
                ),
                "intensity interval",
            )
            check(
                isclose(
                    feature["difference"],
                    feature["all_wrong"]["rate"] - feature["remaining"]["rate"],
                ),
                "intensity difference",
            )

    primary = data["brightness"]["four"]["binary"]["mean_window"]
    args = [
        primary[k][field] for k in ("all_wrong", "remaining") for field in ("hits", "n")
    ]
    p = exact_p(*args)
    value = primary["fisher_two_sided"]
    check(value is None if p is None else isclose(value, p), "Fisher test")


def main(verify):
    result = {p: compute(p) for p in ("site", "udes")}
    evidence = read(HOME / "notes/brightness.results.json")
    check_features(evidence)
    for group in ("four", "six"):
        check(
            result["site"]["joint"][group]["n"] == evidence[group]["all_wrong"],
            "brightness grouping",
        )
    result["brightness"] = {k: evidence[k] for k in ("four", "six")}
    result["note"] = (
        "The two direction-blind rules reuse nominated checks after seeing the site result. They are descriptive. The intensity probe was specified before site inference."
    )
    audit(result, read(REPORTS / "context_results.json"))
    output(REPORTS / "context_probes.json", formatted(result), verify)
    print("Verified secondary rankings, reader overlap and intensity counts")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--public", action="store_true")
    args = parser.parse_args()
    if args.public:
        audit(
            read(REPORTS / "context_probes.json"),
            read(REPORTS / "context_results.json"),
        )
        print("Checked public secondary totals")
    else:
        main(args.verify)
