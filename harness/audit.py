"""Audit the public tables without case data or any remote calls."""

import csv
from math import isclose

from .core import MODELS, ROOT, check, read
from .explain import audit as audit_proxies
from .plot import render
from .release import PUBLIC_CUES


def audit(directory):
    stats = read(directory / "results.json")
    with (directory / "counts.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    targets = {
        (part, m, arm)
        for part in ("dev", "validation", "test", "all")
        for m in MODELS
        for arm in stats[part][m]
    }
    check(len(rows) == len(targets) == 36, "missing aggregate row")
    for r in rows:
        key = r["split"], r["model"], r["method"]
        targets.remove(key)
        part, m, arm = key
        record = stats[part][m][arm]
        s = record["scores"]
        n, c, w, u, i = (int(r[k]) for k in ("n", "correct", "wrong", "unknown", "invalid"))
        check(
            n == c + w + u + i == {"dev": 48, "validation": 48, "test": 144, "all": 240}[part],
            "outcome counts",
        )
        check(s["n_blocks"] * 4 == n, "incomplete block")
        for label, value in r.items():
            if label in ("model", "method", "split"):
                continue
            if value == "":
                check(s[label] is None, "undefined denominator")
            else:
                check(float(value) == s[label], "CSV / JSON difference")
        check(s["risk"] == (w / (c + w) if c + w else None), "selective risk")
        check(s["accuracy"] == c / n and s["coverage"] == (c + w) / n, "coverage")
        check(s["utility"] == (c - 2 * (w + i)) / n, "utility")
        cf = record["confusion"]
        check(sum(sum(x.values()) for x in cf.values()) == n, "confusion matrix")
        check(sum(x[k] for k, x in cf.items()) == c, "diagonal")
        if "by_level" in record:
            higher, lower = (record["by_level"][k] for k in ("higher", "lower"))
            if higher:
                check(higher["correct"] == higher["higher_slice_choices"], "higher reference")
            if lower:
                check(lower["wrong"] == lower["higher_slice_choices"], "lower reference")
            for key in (
                "n_blocks",
                "correct",
                "wrong",
                "unknown",
                "invalid",
                "higher_slice_choices",
            ):
                check(sum(d[key] for d in (higher, lower) if d) == s[key], "slice level counts")
        else:
            check(part in ("dev", "validation"), "missing slice level counts")
        for ref, d in record.items():
            if not ref.startswith("vs_"):
                continue
            prior = stats[part][m][ref[3:]]["scores"]
            for field in ("accuracy", "utility", "wrong_rate", "coverage"):
                check(
                    isclose(d["delta_" + field], s[field] - prior[field], abs_tol=1e-12),
                    "delta",
                )
            check(
                prior["wrong"] - d["wrong_removed"] + d["wrong_added"] == w,
                "wrong transition",
            )
            check(
                prior["correct"] - d["correct_lost"] + d["correct_gained"] == c,
                "correct transition",
            )
    check(not targets and sum(stats["direct_records"].values()) == 1728, "study total")
    check((directory / "outcomes.svg").read_text() == render(stats), "figure is stale")
    policies = read(directory / "policies.json")
    for change in read(directory / "trajectory.json")["changes"]:
        check(
            policies[change["method"]] == policies["baseline"] + "\n\n" + change["edit"]["policy"],
            "trace",
        )
    return len(rows)


if __name__ == "__main__":
    directory = ROOT / "reports"
    print("Consistent public rows:", audit(directory))
    audit_proxies(read(directory / "results.json"), read(directory / "proxies.json"), PUBLIC_CUES)
    changes = read(directory / "trajectory.json")["changes"]
    check(
        {c["method"] for c in changes} == {"safe1", "safe2", "direct1", "direct2"},
        "edits",
    )
    check(
        len(changes) == len({c["edit"]["policy"] for c in changes}) == 4,
        "duplicate revision",
    )
    for change in changes:
        edit = change["edit"]
        check(50 <= len(edit["policy"].split()) <= 160, "word limit")
        for field in ("trigger", "priority", "regression"):
            check(
                bool(edit[field].strip()) == change["method"].startswith("safe"),
                "audit field",
            )
    print("Checked proxy strata and four distinct policy edits.")
