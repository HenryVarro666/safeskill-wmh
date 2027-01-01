"""Replay only Study 05 neutral reads, using Python's standard library."""

import json
import re
from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from math import isclose
from pathlib import Path
from statistics import mean, median, quantiles

ROOT = Path(__file__).resolve().parents[1] / "evidence05"
MODELS = ("gpt-6.3-astra", "gpt-6.2-sol")
ORDERS = ("ab", "ba")
GAPS = ("near", "far")
POOLS = ("both", *GAPS)
QUOTAS = (50, 75, 90, 100)
STATUS = ("both_correct", "split", "both_wrong")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def load_neutral():
    manifest = (ROOT / "views.json").read_bytes()
    plan = json.loads((ROOT / "plan.json").read_bytes())
    check(sha256(manifest.strip()).hexdigest() == plan["manifest"], "views hash")
    views = {v["image"]: v for v in json.loads(manifest)}
    check(len(views) == 430, "unexpected view count")
    tables = {m: defaultdict(dict) for m in MODELS}
    files = []
    expected = {(m, image) for m in MODELS for image in views}
    for job in plan["jobs"]:
        if job["cue"] != "none":
            continue
        model, image, key = (job[k] for k in ("model", "image", "key"))
        expected.remove((model, image))
        v = views[image]
        s, g, o = v["subject"], v["gap"], v["order"]
        table = tables[model][s, g]
        check(g in GAPS and o in ORDERS and o not in table, "matrix key")
        record = (ROOT / "readers" / model / (key + ".json")).read_bytes()
        files.append(sha256(record).digest())
        r = json.loads(record)
        check(key == r["key"] and model == r["model"], "identity")
        check(r["image_sha256"] == job["sha"] == v["sha"], "image integrity")
        check(r["prompt"] == plan["prompts"]["none"], "non-neutral reading")
        check(
            sha256(r["output"].encode()).hexdigest() == r["output_sha256"],
            "answer hash",
        )
        answer = re.fullmatch(r"(LEFT|RIGHT) (100|[0-9]{1,2})", r["output"].strip())
        check(answer is not None, "malformed neutral response")
        meta = v["meta"]
        panels = [(meta[d + "_z"], meta[d + "_pixels"]) for d in ("left", "right")]
        gold = "LEFT" if panels[0][1] > panels[1][1] else "RIGHT"
        check(gold == v["gold"] and panels[0][1] != panels[1][1], "reference")
        table[o] = (answer[1], int(answer[2]), answer[1] != gold, panels)
    check(not expected and len(files) == 860, "incomplete neutral views")
    for table in tables.values():
        check(Counter(g for _, g in table) == {"near": 108, "far": 107}, "coverage")
        for (s, g), pair in table.items():
            check(
                (s, "near") in table and pair["ab"][3] == pair["ba"][3][::-1],
                "paired order",
            )
    return tables, {
        "plan_sha256_trimmed": sha256(
            (ROOT / "plan.json").read_bytes().strip()
        ).hexdigest(),
        "views_sha256_trimmed": plan["manifest"],
        "neutral_returns": len(files),
        "sha256_concatenated_binary_return_digests_in_plan_order": sha256(
            b"".join(files)
        ).hexdigest(),
    }


def score(pairs):
    # A physical agreement has opposite screen answers. Gold is only used for evaluation.
    ranks, errors, status, support = {}, {}, {}, {}
    for key, pair in pairs.items():
        a, b = pair["ab"], pair["ba"]
        status[key] = STATUS[int(a[2]) + int(b[2])]
        support[key] = (a[1], b[1])
        agree = a[0] != b[0]
        check(agree == (status[key] != "split"), "physical agreement")
        for order, first, other in (("ab", a, b), ("ba", b, a)):
            ranks[key, order] = (
                (1, min(first[1], other[1])) if agree else (0, first[1] - other[1])
            )
            errors[key, order] = int(first[2])
    return ranks, errors, status, support


def subset(keys, pool):
    return [key for key in keys if pool == "both" or key[1] == pool]


def weights(keys, ranks, percent):
    tiers = Counter(ranks[k, o] for k in keys for o in ORDERS)
    budget = Fraction(len(keys) * 2 * percent, 100)
    left = budget
    allocation = {}
    for tier, size in sorted(tiers.items(), reverse=True):
        allocation[tier] = min(left / size, Fraction(1))
        if left > 0:
            boundary = {
                "type": "agreement" if tier[0] else "disagreement",
                "value": tier[1],
                "tied_views": size,
                "weight": float(allocation[tier]),
            }
        left -= allocation[tier] * size
    check(left == 0, "unfilled quota")
    return {(k, o): allocation[ranks[k, o]] for k in keys for o in ORDERS}, boundary


def fraction(num, den):
    return float(num / den) if den else None


def retention(keys, errors, status, w):
    cells = [(k, o) for k in keys for o in ORDERS]
    total = len(cells)
    wrong = sum(errors[i] for i in cells)
    kept = sum(w[i] for i in cells)
    kept_wrong = sum(w[i] * errors[i] for i in cells)
    lost_correct = total - wrong - (kept - kept_wrong)
    double = [k for k in keys if status[k] == "both_wrong"]
    # For double errors, both views have exactly the same score and marginal weight.
    dw = [w[k, "ab"] for k in double]
    kept_double = 2 * sum(dw)
    check(all(w[k, "ab"] == w[k, "ba"] for k in double), "double error tie")
    return {
        "views": total,
        "wrong": wrong,
        "correct": total - wrong,
        "kept": float(kept),
        "kept_wrong": float(kept_wrong),
        "kept_correct": float(kept - kept_wrong),
        "rejected_wrong": float(wrong - kept_wrong),
        "rejected_correct": float(lost_correct),
        "coverage": fraction(kept, total),
        "retained_risk": fraction(kept_wrong, kept),
        "rejected_correct_fraction_of_all_correct": fraction(
            lost_correct, total - wrong
        ),
        "double_wrong_pairs": len(double),
        "double_wrong_views": 2 * len(double),
        "kept_double_wrong_views": float(kept_double),
        "kept_split_wrong_views": float(kept_wrong - kept_double),
        "double_wrong_share_of_kept_errors": fraction(kept_double, kept_wrong),
        "double_wrong_pairs_full_weight": sum(p == 1 for p in dw),
        "double_wrong_pairs_partial_weight": sum(0 < p < 1 for p in dw),
        "double_wrong_pairs_zero_weight": sum(p == 0 for p in dw),
        "kept_double_wrong_pair_equivalents": float(sum(dw)),
    }


def describe(values):
    if not values:
        return {"n": 0}
    q = quantiles(values, n=4, method="inclusive") if len(values) > 1 else values * 3
    return {
        "n": len(values),
        "mean": mean(values),
        "median": median(values),
        "q1": q[0],
        "q3": q[2],
        "min": min(values),
        "max": max(values),
        "at_least": {
            str(th): sum(x >= th for x in values) for th in (50, 60, 70, 75, 80, 90)
        },
    }


def support_stats(keys, state, support):
    result = {}
    for status in STATUS:
        scores = [support[k] for k in keys if state[k] == status]
        low = list(map(min, scores))
        result[status] = {
            "pairs": len(scores),
            "each_view": describe([v for pair in scores for v in pair]),
            "lower_of_two": describe(low),
            "higher_of_two": describe(list(map(max, scores))),
            "lower_histogram": dict(Counter(low)),
        }
    return result


def matrix(ab):
    counts = Counter(ab)
    return {i: {j: counts[i, j] for j in STATUS} for i in STATUS}


def overlap(a, b):
    return {
        "first": len(a),
        "second": len(b),
        "intersection": len(a & b),
        "union": len(a | b),
        "first_only": len(a - b),
        "second_only": len(b - a),
    }


def per_model(scored):
    ranks, errors, state, supports = scored
    by_gap = [
        {s for (s, g), x in state.items() if g == gap and x == "both_wrong"}
        for gap in GAPS
    ]
    matched = [s for s, g in state if g == "far"]
    report = {
        "near_far_double_wrong_people": overlap(*by_gap),
        "near_far_matched_people": len(matched),
        "near_rows_far_columns_matched": matrix(
            (state[s, "near"], state[s, "far"]) for s in matched
        ),
        "pools": {},
    }
    for pool in POOLS:
        keys = subset(state, pool)
        result = {"support": support_stats(keys, state, supports), "selection": {}}
        for pct in QUOTAS:
            w, boundary = weights(keys, ranks, pct)
            row = {"boundary": boundary, "overall": retention(keys, errors, state, w)}
            if pool == "both":
                row["under_pooled_cutoff"] = {
                    gap: retention(subset(keys, gap), errors, state, w) for gap in GAPS
                }
            result["selection"][str(pct)] = row
        report["pools"][pool] = result
    return report


def model_intersection(first, second):
    a, b = first[2], second[2]
    check(a.keys() == b.keys(), "different model cohorts")
    result = {}
    for pool in POOLS:
        keys = subset(a, pool)
        dw1, dw2 = [{k for k in keys if state[k] == "both_wrong"} for state in (a, b)]
        shared = dw1 & dw2
        result[pool] = {
            "astra_rows_sol_columns": matrix((a[k], b[k]) for k in keys),
            "double_wrong_pairs": overlap(dw1, dw2),
            "people_with_any_double_error": overlap(
                {s for s, _ in dw1}, {s for s, _ in dw2}
            ),
            "people_with_same_double_error_pair": len({s for s, _ in shared}),
            "shared_pairs_lower_support": {
                model: describe([min(scored[3][k]) for k in shared])
                for model, scored in zip(MODELS, (first, second))
            },
            "wrong_views": overlap(
                *[
                    {(k, o) for k in keys for o in ORDERS if scored[1][k, o]}
                    for scored in (first, second)
                ]
            ),
        }
    return result


def crosscheck(result):
    raw = (ROOT / "aggregate" / "cue_summary.json").read_bytes()
    cache = json.loads(raw)
    check(
        cache["plan_sha256"] == result["sources"]["plan_sha256_trimmed"],
        "study version",
    )
    source = cache["selection"]["models"]
    count = 0
    for model in MODELS:
        for pool in POOLS:
            curve = source[model][pool]["methods"]["blind_swap"]
            for pct, ours in result["models"][model]["pools"][pool][
                "selection"
            ].items():
                x = ours["overall"]
                for group, copies in (
                    ("overall", 2),
                    ("right_cue", 1),
                    ("wrong_cue", 1),
                ):
                    expected = {
                        "n": copies * x["views"],
                        "wrong": copies * x["kept_wrong"],
                        "retained": copies * x["kept"],
                        "risk": x["retained_risk"],
                        "coverage": x["coverage"],
                        "wrong_over_all": x["kept_wrong"] / x["views"],
                    }
                    for key, value in expected.items():
                        check(
                            isclose(
                                curve[pct][group][key], value, rel_tol=0, abs_tol=1e-12
                            ),
                            (model, pool, pct, group, key),
                        )
                        count += 1
    return {
        "fields_matched": count,
        "tolerance": 1e-12,
        "summary_sha256": sha256(raw).hexdigest(),
    }


def history():
    tables, provenance = load_neutral()
    scored = {model: score(table) for model, table in tables.items()}
    result = {
        "sources": provenance,
        "notes": [
            "Only original neutral returns. Each subject-gap pair has two panel orders. Both wrong means the same smaller slice was selected twice.",
            "Agreement outranks disagreement. Use the lower support for agreement and first minus reverse support for disagreement.",
            "Study 05 duplicated blind responses across cue labels. This replay counts each ordered image once.",
            "All quotas use uniform fractional weights at ties. 75 percent of 430 is 322.5 expected views.",
            "Pair equivalents sum the common marginal weights, with no assumption about joint selection of tied views.",
            "Separate gap pools rerank within gap. Under_pooled_cutoff applies the original pooled ranking separately to each gap.",
            "Overlap first/second means near/far within a model and Astra/Sol across models. Support is self-reported and uncalibrated.",
        ],
        "models": {model: per_model(table) for model, table in scored.items()},
        "intersection": model_intersection(*(scored[m] for m in MODELS)),
    }
    result["crosscheck"] = crosscheck(result)
    return result


if __name__ == "__main__":
    import argparse

    from .core import store

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    result = history()
    dest = ROOT.parent / "reports" / "rsi07_history.json"
    text = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.write:
        store(dest, text)
    check(dest.read_text() == text, "historical summary mismatch")
    print(result["crosscheck"])
