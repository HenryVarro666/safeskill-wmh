"""Sensitivity of the same assessors to seeing the original image in a grouped packet."""

import argparse
import re
from pathlib import Path

from . import care_pixels, care_stats
from .care_run import ARMS, HOME, REPORTS
from .core import MODELS, check, digest, dumps, lines, read, save

OUT = REPORTS / "care_pixel_results.json"
METRICS = care_stats.ITEM_METRICS


def success(mark):
    return mark == "111000"


def transitions(before, after):
    check(len(before) == len(after) and len(before) > 0, "unpaired")
    return {
        "gain": sum(not b and a for b, a in zip(before, after, strict=True)),
        "loss": sum(b and not a for b, a in zip(before, after, strict=True)),
    }


def profile(ordered, judge):
    old, new = ([row[name][judge] for row in ordered] for name in ["ratings", "pixels"])

    def counts(grades):
        return {
            "joint": sum(map(success, grades)),
            **{k: sum(m[i] == "1" for m in grades) for i, k in enumerate("GLCHRX")},
        }

    return {
        "card": counts(old),
        "with_pixels": counts(new),
        "G_changes": transitions(
            [m[0] == "1" for m in old], [m[0] == "1" for m in new]
        ),
        "pass_changes": transitions(list(map(success, old)), list(map(success, new))),
    }


def join(rows, rejudged):
    care_stats._index(rows)
    merged = []
    for r, p in zip(rows, rejudged, strict=True):
        check(
            set(p) == {"id", "model", "arm", "ratings", "reused"},
            "unexpected rating fields",
        )
        check(all(p[k] == r[k] for k in ("id", "model", "arm")), "record mismatch")
        check(p["reused"] is (not r["image"]), "reuse mismatch")
        v = p["ratings"]
        check(
            isinstance(v, list)
            and len(v) == 2
            and all(isinstance(x, str) and re.fullmatch("[01]{6}", x) for x in v),
            "bad rating",
        )
        check(not p["reused"] or v == r["ratings"], "missing-image regrade")
        merged.append({**r, "pixels": v})
    check(sum(bool(r["image"]) for r in merged) == 208, "image count")
    return merged


def summarize(rows, rejudged):
    merged = join(rows, rejudged)
    data = {}
    samples = care_stats._samples()
    for model in MODELS:
        data[model] = {}
        all_rows = [r for r in merged if r["model"] == model]
        for j, judge in enumerate(MODELS):
            by_judge = {}
            for subset, n in (("attached", 52), ("all", 72)):
                pairs = [
                    [
                        r
                        for r in all_rows
                        if r["arm"] == a and (subset == "all" or r["image"])
                    ]
                    for a in ARMS
                ]
                for side in pairs:
                    side.sort(key=lambda r: r["id"])
                check(
                    len(pairs[0]) == n
                    and [r["id"] for r in pairs[0]] == [r["id"] for r in pairs[1]],
                    "unmatched",
                )
                profile_by_arm = {
                    a: profile(v, j) for a, v in zip(ARMS, pairs, strict=True)
                }
                diffs = {}
                for key, kind in [("ratings", "card"), ("pixels", "with_pixels")]:
                    passes = [[success(r[key][j]) for r in arr] for arr in pairs]
                    diffs[kind] = transitions(*passes)
                    if subset == "all":
                        # Sorted by identifier, so each adjacent block contains A, B and its control.
                        triplets = [
                            [
                                [(int(b),) for b in side[i : i + 3]]
                                for i in range(0, n, 3)
                            ]
                            for side in passes
                        ]
                        diffs[kind] = care_stats._compare(
                            *triplets, ("joint",), samples
                        )["joint"]
                by_judge[subset] = {"arms": profile_by_arm, "paired": diffs}
            data[model][judge] = by_judge
    attached = [r for r in merged if r["image"]]
    return {
        "models": data,
        "n_attached": 208,
        "reused": 80,
        "initial_disagreements_attached": sum(
            r["ratings"][0] != r["ratings"][1] for r in attached
        ),
        "new_disagreements_attached": sum(
            r["pixels"][0] != r["pixels"][1] for r in attached
        ),
        "ratings_sha256": digest(dumps(rejudged)),
    }


def verify(report, primary):
    check(
        report.keys()
        == {
            "models",
            "reused",
            "n_attached",
            "initial_disagreements_attached",
            "new_disagreements_attached",
            "ratings_sha256",
        },
        "public fields",
    )
    check(re.fullmatch("[0-9a-f]{64}", report["ratings_sha256"]), "digest")
    lock = read(care_pixels.LOCK)
    check(
        lock["runner_sha256"] == digest(Path(care_pixels.__file__).read_bytes()),
        "runner changed",
    )
    check(
        report["models"].keys() == set(MODELS)
        and report["n_attached"] == 208
        and report["reused"] == 80,
        "scope",
    )
    for name in ["initial_disagreements_attached", "new_disagreements_attached"]:
        check(type(report[name]) is int and 0 <= report[name] <= 208, "disagreements")

    def check_pair(p, start, end, n):
        check(type(p["gain"]) is int and type(p["loss"]) is int, "pair types")
        check(
            0 <= p["gain"] <= min(n - start, end)
            and 0 <= p["loss"] <= min(start, n - end)
            and p["gain"] - p["loss"] == end - start,
            "pair margins",
        )

    for m, readers in report["models"].items():
        check(readers.keys() == set(MODELS), "judges")
        old = primary["models"][m]
        for j, judge in enumerate(MODELS):
            ref = f"reviewer_{j + 1}"
            part = readers[judge]
            check(part.keys() == {"attached", "all"}, "unexpected subset")
            check(
                part["all"]["paired"]["card"] == old["paired"][ref]["item"]["joint"],
                "primary comparison mismatch",
            )
            for a in ARMS:
                check(
                    part["all"]["arms"][a]["card"]
                    == old["arms"][a]["reviewers"][ref]["overall"]["counts"],
                    "primary counts",
                )
                for k in METRICS:
                    diffs = [
                        part["all"]["arms"][a][f][k] - part["attached"]["arms"][a][f][k]
                        for f in ("card", "with_pixels")
                    ]
                    check(diffs[0] == diffs[1] and 0 <= diffs[0] <= 20, "reused scores")
            for subset, n in (("attached", 52), ("all", 72)):
                d = part[subset]
                check(
                    d.keys() == {"arms", "paired"}
                    and d["arms"].keys() == set(ARMS)
                    and d["paired"].keys() == {"card", "with_pixels"},
                    "comparison fields",
                )
                for kind in ("card", "with_pixels"):
                    p = d["paired"][kind]
                    fields = (
                        {"gain", "loss"}
                        if n == 52
                        else {"gain", "loss", "delta", "n", "ci95_low", "ci95_high"}
                    )
                    check(p.keys() == fields, "pair fields")
                    check_pair(p, *[d["arms"][a][kind]["joint"] for a in ARMS], n)
                    if subset == "all":
                        check(
                            p["n"] == 72
                            and p["delta"] == (p["gain"] - p["loss"]) / 72
                            and -1 <= p["ci95_low"] <= p["ci95_high"] <= 1,
                            "paired interval",
                        )
                    for a in ARMS:
                        counts = {"n": n, "counts": d["arms"][a][kind]}
                        care_stats._checks_profile(counts, METRICS, n)
                        care_stats._checks_success(counts)
                for a in ARMS:
                    arm = d["arms"][a]
                    check(
                        arm.keys()
                        == {"card", "with_pixels", "G_changes", "pass_changes"},
                        "arm fields",
                    )
                    for field, metric in [
                        ("G_changes", "G"),
                        ("pass_changes", "joint"),
                    ]:
                        check(
                            arm[field].keys() == {"gain", "loss"}, "transition fields"
                        )
                        check_pair(
                            arm[field],
                            arm["card"][metric],
                            arm["with_pixels"][metric],
                            n,
                        )
                        check(
                            arm[field] == part["attached"]["arms"][a][field],
                            "changed controls",
                        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--write", action="store_true")
    group.add_argument("--verify", action="store_true")
    args = p.parse_args()
    primary = read(REPORTS / "care_results.json")
    if args.write or args.verify:
        rows = lines(HOME / "scored.jsonl")
        check(
            digest(dumps(rows)) == read(care_pixels.LOCK)["primary_sha256"],
            "primary changes",
        )
        data = summarize(rows, lines(HOME / "pixel_ratings.jsonl"))
        verify(data, primary)
        if args.write:
            save(OUT, data)
        check(read(OUT) == data, "sensitivity replay")
    verify(read(OUT), primary)
    print(
        "Verified image-review sensitivity, matched results by judge and unchanged text controls."
    )


if __name__ == "__main__":
    main()
