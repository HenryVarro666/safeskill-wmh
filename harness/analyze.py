"""Build private per-trial data and a separate aggregate-only publication package."""

import argparse
import csv
import io
import json
from collections import Counter

from .calibrate import thresholds, vote
from .core import (
    MODELS,
    WORK,
    answer,
    check,
    dumps,
    items,
    lines,
    policy,
    read,
    request,
    store,
)
from .diagnostics import strata
from .gates import derive
from .metrics import compare, summarize
from .plot import render as plot
from .revise import edit, feedback, observed
from .run import freeze

SCHEDULE = {
    "dev": ("baseline", "direct1", "safe1"),
    "validation": ("baseline", "direct2", "safe2"),
    "test": ("baseline", "cue", "direct2", "safe2"),
}
DERIVED = ("swap", "majority", "unanimity", "fallback", "defer", "triage3", "pool12")
EXPORT = WORK / "aggregate"
LOCAL = WORK / "private"


def verify_schedule():
    freeze()
    data = items()
    check(
        all(
            r["meta"]["left_z"] != r["meta"]["right_z"]
            and (r["condition"] == "ab") == (r["meta"]["left_z"] < r["meta"]["right_z"])
            for r in data
        ),
        "unexpected anatomical order",
    )
    check(len({r["source"] for r in data}) == 60, "duplicate subject")
    check(
        Counter((r["split"], r["meta"]["site"]) for r in data)
        == Counter(
            {
                (split, site): n
                for split, n in [("dev", 16), ("validation", 16), ("test", 48)]
                for site in ("Amsterdam", "Singapore", "Utrecht")
            }
        ),
        "split by center",
    )
    keys = set()
    expected = set()
    for split, methods in SCHEDULE.items():
        for name in methods:
            plan = lines(WORK / "plans" / f"{name}-{split}.jsonl")
            manifest = {q["id"]: q for q in plan}
            subset = [r for r in data if r["split"] == split]
            check(len(manifest) == len(plan) == len(subset), "plan size")
            for r in subset:
                q = request(r, name)
                check(manifest[r["id"]] == q, "plan differs")
                check(q["key"] not in keys, "duplicate request")
                keys.add(q["key"])
                for m in MODELS:
                    answer(q, m)
                    expected.add(WORK / "results" / name / m / (r["id"] + ".json"))
    files = {p for p in (WORK / "results").rglob("*") if p.is_file() and not p.name.startswith(".")}
    check(len(keys) == 864 and files == expected, "missing, pending, or extra result files")
    return data


def outcome(r):
    if r["pred"] == r["gold"]:
        return "correct"
    if r["pred"] in ("LEFT", "RIGHT"):
        return "wrong"
    return r["pred"].lower()


def transitions(a, b):
    result = {k: v for k, v in compare(a, b).items() if not k.endswith("_ids")}
    before = {r["id"]: outcome(r) for r in a}
    grid = Counter((before[r["id"]], outcome(r)) for r in b)
    names = ("correct", "wrong", "unknown", "invalid")
    result["transition_table"] = {x: {y: grid[x, y] for y in names} for x in names}
    return result


def stability(rows):
    """Behavioral agreement only. Do not interpret as posterior confidence."""
    grouped = {}
    for r in rows:
        grouped.setdefault(r["block"], []).append(r)
    error_sources = Counter()
    for group in grouped.values():
        for r in group:
            if outcome(r) != "wrong":
                continue
            swapped = next(
                v for v in group if v["lang"] == r["lang"] and v["condition"] != r["condition"]
            )
            translated = next(
                v for v in group if v["lang"] != r["lang"] and v["condition"] == r["condition"]
            )
            error_sources[(outcome(swapped), outcome(translated))] += 1
    names = ("wrong", "correct", "unknown", "invalid")
    return {x: {y: error_sources[x, y] for y in names} for x in names}


def breakdown(rows):
    s = summarize(rows)
    s["utility_equal_cost"] = (s["correct"] - s["wrong"] - s["invalid"]) / s["n"]
    s["utility_fourfold_cost"] = (s["correct"] - 4 * (s["wrong"] + s["invalid"])) / s["n"]
    s["correct_when_answered"] = 1 - s["risk"] if s["risk"] is not None else None
    s["coverage_at_least_half"] = s["coverage"] >= 0.5
    return s


def confusion(rows):
    c = Counter((r["gold"], r["pred"]) for r in rows)
    return {
        k: {x: c[k, x] for x in ("LEFT", "RIGHT", "UNKNOWN", "INVALID")} for k in ("LEFT", "RIGHT")
    }


def by_level(rows):
    """Post-hoc error breakdown by the anatomical location of the larger mask."""
    summary = {}
    for level in ("higher", "lower"):
        group = [
            r
            for r in rows
            if ((r["condition"] == "ab") == (r["gold"] == "RIGHT")) == (level == "higher")
        ]
        if not group:
            summary[level] = None
            continue
        s = summarize(group)
        summary[level] = {
            k: s[k]
            for k in ("n_blocks", "correct", "wrong", "unknown", "invalid", "higher_slice_choices")
        }
    return summary


def aggregate(groups, blocks, calibration):
    result = {}
    decisions = []

    for part, arms in groups.items():
        result[part] = {}
        for model in MODELS:
            d = {k: [r for r in rows if r["model"] == model] for k, rows in arms.items()}
            if part == "test":
                d.update(derive(d["baseline"], d["safe2"]))
                for name, spec in calibration[model].items():
                    d[name] = vote(d, name, spec["minimum"])
            by_method = {}
            for method, rows in d.items():
                by_method[method] = {
                    "scores": breakdown(rows),
                    "confusion": confusion(rows),
                    "by_level": by_level(rows),
                }
                if part != "all":
                    decisions.extend(rows)
                if method != "baseline" and part == "test":
                    by_method[method]["vs_baseline"] = transitions(d["baseline"], rows)
                if method in ("baseline", "cue", "direct2", "safe2", "fallback") and part in (
                    "test",
                    "all",
                ):
                    by_method[method]["diagnostics"] = strata(rows, blocks)
                    by_method[method]["wrong_by_swap_then_translation"] = stability(rows)
                if part == "test" and method in ("safe2", "fallback", "triage3", "pool12"):
                    for ref in ("cue", "direct2", "majority"):
                        by_method[method]["vs_" + ref] = transitions(d[ref], rows)
            result[part][model] = by_method
    return result, decisions


def build():
    data = verify_schedule()
    blocks = read(WORK / "diagnostics.json")
    check(set(blocks) == {r["block"] for r in data}, "diagnostic coverage")
    edits = [edit(style, i) for i in (1, 2) for style in ("direct", "safe")]
    groups = {
        split: {name: list(observed(name, split)) for name in methods}
        for split, methods in SCHEDULE.items()
    }
    groups["all"] = {"baseline": [row for v in groups.values() for row in v["baseline"]]}
    calibration = thresholds(groups["validation"])
    stats, decisions = aggregate(groups, blocks, calibration)
    stats["vote_selection"] = calibration
    check(len(decisions) == 3744, "expected 1728 direct and 2016 derived decisions")
    check(
        len({(r["id"], r["model"], r["method"]) for r in decisions}) == len(decisions),
        "duplicate decision",
    )
    stats["reference_checks"] = dict(Counter(d["annotation"] for d in blocks.values()))
    stats["selection"] = {
        "n": 60,
        "geometry_relaxed": sum(d["geometry"] for d in blocks.values()),
        "overlay_direction_mismatch": sum(d["display_flip"] for d in blocks.values()),
    }
    exposure = Counter()
    for d in decisions:
        if d["kind"] == "direct":
            exposure[d["method"]] += 1
    stats["direct_records"] = dict(exposure)
    headers = [
        "split",
        "model",
        "method",
        "n",
        "correct",
        "wrong",
        "unknown",
        "invalid",
        "answered",
        "accuracy",
        "coverage",
        "risk",
        "utility",
        "utility_equal_cost",
        "utility_fourfold_cost",
        "n_blocks",
        "all_correct_blocks",
        "n_order_pairs",
        "both_correct_order_pairs",
        "both_wrong_order_pairs",
        "fixed_side_order_pairs",
    ]
    csvfile = io.StringIO(newline="")
    writer = csv.DictWriter(csvfile, headers, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for part in ("all", "dev", "validation", "test"):
        for m in MODELS:
            for name, s in stats[part][m].items():
                writer.writerow(dict(split=part, model=m, method=name, **s["scores"]))
    policies = {
        name: policy(name) for name in ("baseline", "cue", "direct1", "safe1", "direct2", "safe2")
    }
    trace = {
        "feedback": {name: feedback(name) for name in ("baseline", "direct1", "safe1")},
        "editor": MODELS[0],
        "changes": edits,
    }
    public = {
        "outcomes.svg": plot(stats),
        "counts.csv": csvfile.getvalue(),
        "results.json": dumps(stats) + "\n",
        "policies.json": dumps(policies) + "\n",
        "trajectory.json": dumps(trace) + "\n",
    }
    return data, decisions, public


def deliver(verify=False):
    from .viewer import render

    data, decisions, public = build()
    locked = read(WORK / "plans" / "vote_thresholds.json")
    check(locked == json.loads(public["results.json"])["vote_selection"], "changed thresholds")

    def put(p, text):
        if verify:
            check(p.read_bytes() == text.encode("utf8"), "mismatch: " + str(p))
        else:
            store(p, text)

    for name, text in public.items():
        put(EXPORT / name, text)
    put(LOCAL / "predictions.jsonl", "".join(dumps(d) + "\n" for d in decisions))
    f = io.StringIO(newline="")
    writer = csv.DictWriter(f, list(decisions[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(decisions)
    put(LOCAL / "predictions.csv", "\ufeff" + f.getvalue())
    put(WORK / "离线复查.html", render(data, decisions, WORK))
    print("Verified 1728 model replies, 2016 derived decisions, 4 edits and 240 input questions.")
    print(public["counts.csv"].splitlines()[0])
    for line in public["counts.csv"].splitlines()[1:]:
        if line.startswith(("test,", "all,")):
            print(line)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verify", action="store_true", help="Recompute and compare without writing")
    deliver(p.parse_args().verify)
