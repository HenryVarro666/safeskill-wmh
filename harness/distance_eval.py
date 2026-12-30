"""Offline summary for the exploratory distance-matched comparison."""

import argparse
import json
from itertools import product
from statistics import median

from .core import MODELS, ROOT, check, digest, dumps, read, store
from .cue_metrics import _RIGHT, _draws, _percentiles
from .cue_report import exact_check
from .cue_run import records as original
from .distance_run import HOME, records
from .distance_view import build as viewer

PIN = "6f5e1cc48e80d061207009dc4ed30422e092d6c2e7557b766666aedec54a0d28"
LOCK = "c429f12"
GAPS = ("near", "far")
SIDES = ("LEFT", "RIGHT")


def _effect(values, draws=10000, seed=60179):
    from collections import Counter

    n = len(values)
    if not n:
        return None
    counts = [{"difference": x, "count": c} for x, c in sorted(Counter(values).items())]
    distribution = [
        sum(values[i] * k for i, k in sample) / n for sample in _draws(n, draws, seed)
    ]
    low, high = _percentiles(distribution, 0.025)
    return {
        "n": n,
        "estimate": sum(values) / n,
        "low": low,
        "high": high,
        "histogram": counts,
    }


def _summarize_pairs(rows, ids, draws, seed):
    trials = {(r["subject"], r["gap"], r["cue"]): r["answer"] for r in rows}
    check(
        len(trials) == len(rows) == 4 * len(ids)
        and set(trials) == set(product(ids, GAPS, SIDES)),
        "incomplete pairs",
    )
    out = {}
    for gap in GAPS:
        pairs = [tuple(trials[s, gap, c] for c in SIDES) for s in ids]
        shift = [_RIGHT[r] - _RIGHT[l] for l, r in pairs]
        out[gap] = {
            "n": len(ids),
            "estimate": sum(shift) / len(ids),
            "follows": pairs.count(SIDES),
            "opposes": pairs.count(SIDES[::-1]),
            "invalid": sum("INVALID" in t for t in pairs),
        }
    differences = [
        _RIGHT[trials[s, "near", "RIGHT"]]
        - _RIGHT[trials[s, "near", "LEFT"]]
        - _RIGHT[trials[s, "far", "RIGHT"]]
        + _RIGHT[trials[s, "far", "LEFT"]]
        for s in ids
    ]
    out["near_minus_far"] = _effect(differences, draws, seed)
    out["invalid_bound_half_width"] = (
        0.5 * sum(r["answer"] == "INVALID" for r in rows) / len(ids)
    )
    return out


def summarize(rows, old, draws=10000, seed=60179):
    ids = sorted({r["subject"] for r in rows})
    reuse = {r["subject"] for r in rows if r["reused"]}
    layout = {}
    distances = {}
    triplets = {}
    for r in rows:
        s = r["subject"]
        check(r["model"] in MODELS and r["gold"] in SIDES, "reader or target")
        check(layout.setdefault(s, r["gold"]) == r["gold"], "changed anchor side")
        check(
            distances.setdefault(s, r["distance"])
            == r["distance"]
            == abs(r["partner"] - r["anchor"])
            > 0,
            "distance mismatch",
        )
        pair = r["anchor"], r["partner"]
        check(triplets.setdefault((s, r["gap"]), pair) == pair, "changed pair")
    for s in ids:
        i, j = triplets[s, "near"]
        a, k = triplets[s, "far"]
        check(i == a and j + k == 2 * i, "asymmetric triplet")
    out = {}
    for m in MODELS:
        matched = [r for r in rows if r["model"] == m]
        prior = [
            r
            for r in old
            if r["model"] == m
            and r["cue"] in SIDES
            and r["gold"] == layout.get(r["subject"])
        ]
        fresh = [r for r in matched if r["subject"] not in reuse]
        out[m] = {
            "distance_matched": _summarize_pairs(matched, ids, draws, seed),
            "original_same_side": _summarize_pairs(prior, ids, draws, seed),
            "no_reused_pair": _summarize_pairs(
                fresh, [s for s in ids if s not in reuse], draws, seed
            )
            if fresh
            else None,
            "invalid": sum(r["answer"] == "INVALID" for r in matched),
        }
    return {
        "type": "Exploratory. One fixed anchor side per participant, two opposing claims per pair.",
        "models": out,
        "protocol": LOCK,
        "draws": draws,
        "seed": seed,
        "subjects": len(ids),
        "reused_subjects": len(reuse),
        "total": len(rows),
        "reused": sum(r["reused"] for r in rows),
        "left_anchors": sum(v == "LEFT" for v in layout.values()),
        "superior_near_anchors": sum(
            i > j for (s, g), (i, j) in triplets.items() if g == "near"
        ),
        "median_index_distance": median(distances.values()),
        "median_relative_gap": {
            g: median(r["area_gap"] for r in rows if r["gap"] == g) for g in GAPS
        },
    }


def audit(d):
    check(
        d["total"] == 688
        and d["reused"] == 68
        and d["subjects"] == 86
        and d["reused_subjects"] == 17,
        "06 sample",
    )
    check(d["left_anchors"] == d["superior_near_anchors"] == 43, "unbalanced")
    for m in MODELS:
        for arm in ("distance_matched", "original_same_side", "no_reused_pair"):
            e = d["models"][m][arm]
            diff = e["near_minus_far"]
            n = 69 if arm == "no_reused_pair" else 86
            check(diff["n"] == n, "06 contrast")
            check(
                exact_check(diff["histogram"])["mean"] == diff["estimate"],
                "06 histogram",
            )
            check(
                abs(e["near"]["estimate"] - e["far"]["estimate"] - diff["estimate"])
                < 1e-10,
                "06 estimates",
            )
            for g in GAPS:
                v = e[g]
                check(
                    v["n"] == n
                    and abs(v["estimate"] * n - v["follows"] + v["opposes"])
                    <= v["invalid"] * 0.5 + 1e-9,
                    "06 shifts",
                )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    if not (args.build or args.verify):
        audit(read(ROOT / "reports/distance_summary.json"))
        print("Verified public triplet and contrast counts.")
        return
    check(digest(dumps(read(HOME / "plan.json"))) == PIN, "06 plan")
    rr = records()
    d = summarize(rr, original())
    audit(d)
    for fn, value in (
        ("review.html", viewer(rr)),
        ("predictions.jsonl", "".join(dumps(r) + "\n" for r in rr)),
        (
            "distance_summary.json",
            json.dumps(d, indent=2, sort_keys=True, allow_nan=False) + "\n",
        ),
    ):
        if args.build and not args.verify:
            store(HOME / fn, value)
        check((HOME / fn).read_bytes() == value.encode(), fn)
    print("Verified all 688 decisions and aggregate distance controls.")


if __name__ == "__main__":
    main()
