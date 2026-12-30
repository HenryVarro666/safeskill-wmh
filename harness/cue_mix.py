"""Exploratory accounting of case mix at one pooled quota. No model calls."""

import argparse
import json
from collections import Counter, defaultdict
from fractions import Fraction
from math import isclose

from .core import MODELS, ROOT, check, read, store
from .cue_metrics import _features, _validated
from .cue_run import HOME, records
from .cue_select import _index, _trials
from .distance_eval import _effect


def _cutoff(ts):
    tiers = Counter(score for score, *_ in ts)
    remaining = Fraction(3 * len(ts), 4)
    weights = {}
    for score in sorted(tiers, reverse=True):
        kept = min(remaining, tiers[score])
        weights[score] = Fraction(kept, tiers[score])
        remaining -= kept
    check(remaining == 0, "incomplete quota")
    return weights


def decomposition(cases, labels):
    results = defaultdict(dict)
    groups = {g: _trials(cases, labels, g) for g in ("near", "far", "both")}
    for name, pool in groups["both"].items():
        weights = _cutoff(pool)
        baseline = 0
        after_mix = 0
        actual = 0
        standardized = 0
        denominator = Fraction(len(pool) * 3, 4)
        for gap in ("near", "far"):
            trials = groups[gap][name]
            if not trials:
                continue
            within = _cutoff(trials)
            n = len(trials)
            e = sum(t[2] for t in trials)
            k = sum(weights[t[0]] for t in trials)
            wrong = sum(weights[t[0]] * t[2] for t in trials)
            baseline += e
            after_mix += k * Fraction(e, n)
            actual += wrong
            standardized += sum(within[t[0]] * t[2] for t in trials)
            results[name][gap] = {
                "n": n,
                "errors": e,
                "retained": float(k),
                "wrong": float(wrong),
                "coverage": float(k / n),
                "risk": float(wrong / k) if k else None,
            }
        before = Fraction(baseline, len(pool))
        results[name].update(
            {
                "full_risk": float(before),
                "quota_risk": float(actual / denominator),
                "case_mix_change": float(after_mix / denominator - before),
                "within_change": float((actual - after_mix) / denominator),
                "equal_coverage_in_each_gap_risk": float(standardized / denominator),
            }
        )
    return dict(results)


def summarize(rows, draws=10000):
    tables, scanners = _validated(rows)
    trials, labels = _index(rows)
    ids = sorted(s for s in scanners if (s, "far") in trials[MODELS[0]])
    differences = {}
    for m in MODELS:
        differences[m] = [
            [_features(tables[m][s, g])["cue_shift"] for g in ("near", "far")]
            for s in ids
        ]
    d = [
        (sol[0] - sol[1]) - (astra[0] - astra[1])
        for sol, astra in zip(differences[MODELS[1]], differences[MODELS[0]])
    ]
    return {
        "analysis": "Exploratory after reviewing the primary estimates. The between-reader contrast is Sol minus Astra "
        "in near-minus-far text shifts on the same participants. Nominal 95% percentile interval.",
        "draws": draws,
        "seed": 51497,
        "interaction": _effect(d, draws, 51497),
        "accounting": "At the pooled 75% cutoff use full-coverage stratum risks weighted by the retained mix. "
        "Subtract full risk for case_mix_change. Subtract the mixture from retained risk for within_change. "
        "Separately, recompute a 75% quota within each gap for equal_coverage_in_each_gap_risk. "
        "The gap requires reference masks and is used only for interpretation.",
        "models": {m: decomposition(trials[m], labels) for m in MODELS},
    }


def audit(d, summary):
    check(d["interaction"]["n"] == 107, "contrast")
    models = summary["effects"]["models"]
    e = [models[m]["primary"]["near_minus_far"]["estimate"] for m in MODELS]
    check(
        isclose(e[1] - e[0], d["interaction"]["estimate"], abs_tol=1e-12),
        "paired model comparison",
    )
    for m in MODELS:
        for name, p in d["models"][m].items():
            base = summary["selection"]["models"][m]
            risk = base["both"]["methods"][name]
            check(isclose(risk["100"]["overall"]["risk"], p["full_risk"]), "full risk")
            check(
                isclose(risk["75"]["overall"]["risk"], p["quota_risk"]), "pooled risk"
            )
            check(
                isclose(
                    p["full_risk"] + p["case_mix_change"] + p["within_change"],
                    p["quota_risk"],
                ),
                "sum",
            )
            check(
                isclose(p["near"]["retained"] + p["far"]["retained"], 645),
                "mixed budget",
            )
            total = sum(
                base[g]["methods"][name]["75"]["overall"]["wrong"]
                for g in ("near", "far")
            )
            check(
                isclose(total / 645, p["equal_coverage_in_each_gap_risk"]),
                "within-gap risk",
            )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    modes = ap.add_mutually_exclusive_group()
    modes.add_argument("--build", action="store_true")
    modes.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    local = args.build or args.verify
    path = HOME / "aggregate" if local else ROOT / "reports"
    target = path / "cue_mix.json"
    d = summarize(records()) if local else read(target)
    audit(d, read(path / "cue_summary.json"))
    output = json.dumps(d, sort_keys=True, indent=2, allow_nan=False) + "\n"
    if args.build:
        store(target, output)
    check(output.encode() == target.read_bytes(), "mixed report mismatch")
    print("Verified case mix decomposition.")
