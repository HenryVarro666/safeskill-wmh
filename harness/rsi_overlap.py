"""Check the descriptive overlap of external errors and replay the validation flows."""

import argparse
from collections import Counter

from .core import MODELS, check, read
from .rsi_eval import HOME, REPORTS, audit, both, data, formatted, output, quota, subset


def overlap(groups):
    first, second = groups
    weights = [
        quota(rr, method) for rr in groups for method in ("baseline", "challenger")
    ]
    joint = full = 0
    for i, (a, b) in enumerate(zip(first, second, strict=True)):
        check(
            all(a[k] == b[k] for k in ("subject", "gap", "order", "gold")), "alignment"
        )
        if all(both(r, key) for r in (a, b) for key in ("base", "edit")):
            joint += 1
            full += int(all(w[i] == 1 for w in weights))
    return {"all_six_wrong": joint, "full_weight_for_both_arms_and_readers": full}


def replay():
    val = read(HOME / "validation.json")
    ext = [subset(data("external", m, val[m]), "near") for m in MODELS]
    result = overlap(ext)
    public = read(REPORTS / "rsi07_results.json")
    check(
        result["all_six_wrong"] == public["overlap"]["near"]["all_checks_wrong"],
        "common misses",
    )
    result["validation_near"] = {
        m: audit(subset(data("validation", m, val[m]), "near")) for m in MODELS
    }
    result["external_near_weights"] = {
        m: {
            method: dict(Counter(map(str, quota(rr, method))))
            for method in ("baseline", "challenger")
        }
        for m, rr in zip(MODELS, ext)
    }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    output(REPORTS / "rsi07_overlap.json", formatted(replay()), not args.write)
    print("Verified near-pair overlap and validation accounting")
