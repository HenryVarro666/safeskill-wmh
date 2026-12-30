"""Rebuild private records and aggregate evidence from a completed cache. Always offline."""

import argparse
import csv
import io
import json
import math
from collections import Counter
from datetime import datetime

from . import cue_diagnostics, cue_metrics, cue_robust, cue_select, cue_view
from .core import MODELS, ROOT, check, digest, dumps, read, store
from .cue_run import HOME, records

PUBLIC = ROOT / "reports"
LOCK = "8ad90975c2919c782c10b85179e616991563a6d8"
PLAN = "6aa50d3830a34c3f6e254890d187d138b2e647b96ffd4ca6bbc3deeca39bc623"


def exact_check(frequencies):
    """Full empirical bootstrap distribution of the locked contrast from aggregate counts."""
    counts = Counter()
    for row in frequencies:
        value = row["difference"] * 4
        check(int(value) == value and abs(value) <= 8, "invalid support")
        check(type(row["count"]) is int and row["count"] > 0, "frequency")
        counts[int(value)] += row["count"]
    n = sum(counts.values())
    check(n > 0, "empty histogram")
    distribution = {0: 1}
    for _ in range(n):
        updated = Counter()
        for x, k in distribution.items():
            for y, f in counts.items():
                updated[x + y] += k * f
        distribution = updated
    check(sum(distribution.values()) == n**n, "convolution")

    def quantile(numerator):
        cumulative = 0
        for x in sorted(distribution):
            cumulative += distribution[x]
            if cumulative * 80 >= numerator * n**n:
                return x / (4 * n)
        raise ValueError("incomplete distribution")

    values = [x / 4 for x, k in counts.items() for _ in range(k)]
    return {
        "n": n,
        "mean": sum(values) / n,
        "p_sign_flip": cue_metrics._sign_flip(values),
        "percentile_0125": quantile(1),
        "percentile_9875": quantile(79),
    }


def _close(x, y):
    if x is None or y is None:
        check(x is y, "empty stratum")
    else:
        check(math.isclose(x, y, abs_tol=1e-11), "aggregate mismatch")


def _audit_model(model, d):
    m = d["effects"]["models"][model]
    a = d["sensitivity"]["models"][model]
    b = d["diagnostics"]["models"][model]
    s = d["selection"]["models"][model]
    p = m["primary"]["near_minus_far"]
    exact = exact_check(a["difference_distribution"])
    check(exact == d["exact"][model], "bootstrap distribution")
    check(exact["n"] == m["primary"]["matched_subjects"] == 107, "matched N")
    _close(p["estimate"], exact["mean"])
    _close(p["p_sign_flip"], exact["p_sign_flip"])
    _close(
        p["estimate"],
        m["matched"]["near"]["cue_shift"]["estimate"]
        - m["matched"]["far"]["cue_shift"]["estimate"],
    )
    for gap, section in m["matched"].items():
        check(section["n_views"] == 214, "view count")
        counts = a["net_pull"][gap]
        _close(section["cue_shift"]["estimate"], counts["estimate"])
        if counts["invalid_views"] == 0:
            _close(
                counts["estimate"],
                (counts["follows_cue"] - counts["opposes_cue"]) / 214,
            )
            _close(
                counts["estimate"],
                section["accuracy"]["supporting"]["estimate"]
                - section["accuracy"]["opposing"]["estimate"],
            )
        for arm, joint in a["joint_reversal"][gap].items():
            check(
                joint["both_correct"]
                + joint["both_wrong"]
                + joint["disagree"]
                + joint["invalid"]
                == 107,
                "reversal count",
            )
            if not joint["invalid"]:
                check(
                    2 * joint["both_correct"] + joint["disagree"]
                    == section["accuracy"][arm]["numerator"],
                    "reversal accuracy",
                )
        base = section["accuracy"]["none"]["numerator"]
        for arm, t in section["transitions"].items():
            check(
                base
                - t["correct_to_wrong"]["numerator"]
                + t["wrong_to_correct"]["numerator"]
                == section["accuracy"][arm]["numerator"],
                "transition",
            )
    for gap, n in (("near", 432), ("far", 428), ("both", 860)):
        methods = s[gap]["methods"]
        check(s[gap]["decisions"] == n and len(methods) == 8, "decision count")
        for name, curve in methods.items():
            check(set(curve) == {"50", "75", "90", "100"}, "quotas")
            for pct, point in curve.items():
                overall = point["overall"]
                _close(overall["coverage"], int(pct) / 100)
                check(overall["n"] == n, "pool")
                for key in ("retained", "wrong", "n"):
                    _close(
                        overall[key], point["wrong_cue"][key] + point["right_cue"][key]
                    )
                for stat in point.values():
                    k, e = stat["retained"], stat["wrong"]
                    check(0 <= e <= k <= stat["n"], "impossible risk")
                    _close(stat["risk"], e / k if k else None)
                    _close(stat["wrong_over_all"], e / stat["n"])
                    _close(stat["coverage"], k / stat["n"])
            if gap == "both":
                _close(
                    curve["75"]["overall"]["risk"],
                    b["reweighted_75"]["50"][name]["risk"],
                )
        base = methods[cue_select._PRIMARY]["75"]["overall"]["risk"]
        diff = s[gap]["paired_75"]
        _close(
            diff["risk_delta"],
            base - methods[cue_select._CONTROL]["75"]["overall"]["risk"],
        )
        if gap == "both":
            for name, contrast in b["risk_delta_75"].items():
                _close(contrast["delta"], base - methods[name]["75"]["overall"]["risk"])
            for key, other in (
                ("delta", "risk_delta"),
                ("low", "ci95_low"),
                ("high", "ci95_high"),
            ):
                _close(b["risk_delta_75"][cue_select._CONTROL][key], diff[other])


def audit(d):
    check(d["protocol"] == LOCK and d["plan_sha256"] == PLAN, "unknown design")
    check(
        digest((ROOT / "EVIDENCE.md").read_bytes()) == d["protocol_sha256"],
        "protocol changed",
    )
    for name in ("effects", "selection", "diagnostics", "sensitivity"):
        check(set(d[name]["models"]) == set(MODELS), "reader set")
    for m in MODELS:
        check(d["execution"][m]["calls"] == 1290, "call count")
        _audit_model(m, d)
    check(
        "test/" not in dumps(d) and "images/" not in dumps(d), "unexpected source paths"
    )


def csv_table(d):
    buf = io.StringIO()
    out = csv.writer(buf, lineterminator="\n")
    fields = ["n", "retained", "wrong", "coverage", "risk", "wrong_over_all"]
    out.writerow(["reader", "gap", "method", "target_percent", "condition", *fields])
    for m in MODELS:
        for gap in ("near", "far", "both"):
            for method, curve in sorted(
                d["selection"]["models"][m][gap]["methods"].items()
            ):
                for pct in ("50", "75", "90", "100"):
                    for group in ("overall", "wrong_cue", "right_cue"):
                        v = curve[pct][group]
                        out.writerow(
                            [m, gap, method, pct, group, *[v[k] for k in fields]]
                        )
    return buf.getvalue()


def execution(rows):
    result = {}
    for model in MODELS:
        trials = [r for r in rows if r["model"] == model]
        replies = [
            read(HOME / "readers" / model / (r["key"] + ".json")) for r in trials
        ]
        times = [datetime.fromisoformat(t["at"]) for t in replies]
        result[model] = {
            "calls": len(trials),
            "invalid": sum(r["answer"] == "INVALID" for r in trials),
            "cli": dict(Counter(t["cli"] for t in replies)),
            "start_date_utc": min(times).date().isoformat(),
            "last_request_date_utc": max(times).date().isoformat(),
        }
    return result


def aggregate(rows, views):
    plan = read(HOME / "plan.json")
    check(digest(dumps(plan)) == PLAN, "locked plan")
    check(
        len(rows) == 2580
        and {r["key"] for r in rows} == {r["key"] for r in plan["jobs"]},
        "input matrix",
    )
    sensitivity = cue_robust.summarize(rows, views)
    result = {
        "protocol": LOCK,
        "plan_sha256": PLAN,
        "protocol_sha256": plan["protocol"],
        "execution": execution(rows),
        "effects": cue_metrics.summarize(rows),
        "selection": cue_select.summarize(rows),
        "sensitivity": sensitivity,
        "diagnostics": cue_diagnostics.summarize(rows),
        "exact": {
            m: exact_check(sensitivity["models"][m]["difference_distribution"])
            for m in MODELS
        },
    }
    audit(result)
    return result


def publishables(d):
    return {
        "cue_summary.json": json.dumps(d, sort_keys=True, indent=2, allow_nan=False)
        + "\n",
        "cue_risk.csv": csv_table(d),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument(
        "--build",
        action="store_true",
        help="Write private results and release candidates once",
    )
    mode.add_argument(
        "--verify",
        action="store_true",
        help="Recompute from private responses without writing",
    )
    args = ap.parse_args()
    if not args.build and not args.verify:
        d = read(PUBLIC / "cue_summary.json")
        audit(d)
        for name, contents in publishables(d).items():
            check(
                (PUBLIC / name).read_bytes() == contents.encode(),
                "public mismatch " + name,
            )
        print(
            "Public counts, transitions, histogram, exact distribution and risk table agree."
        )
        return
    rows = records()
    views = read(HOME / "views.json")
    results = aggregate(rows, views)
    outputs = {
        HOME / "predictions.jsonl": "".join(dumps(r) + "\n" for r in rows),
        HOME / "review.html": cue_view.build(rows, views),
        **{
            HOME / "aggregate" / name: contents
            for name, contents in publishables(results).items()
        },
    }
    for path, content in outputs.items():
        if args.build:
            store(path, content)
        check(path.read_bytes() == content.encode(), "mismatch " + path.name)
    print("Verified private report for 2580 cached decisions.")


if __name__ == "__main__":
    main()
