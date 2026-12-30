"""Audit the public tables without case data or any remote calls."""

import csv
from math import isclose

from .core import MODELS, ROOT, check, read
from .plot import render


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
    check(len(rows) == len(targets) == 32, "missing aggregate row")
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
        for ref, d in record.items():
            if not ref.startswith("vs_"):
                continue
            prior = stats[part][m][ref[3:]]["scores"]
            for field in ("accuracy", "utility", "wrong_rate", "coverage"):
                check(isclose(d["delta_" + field], s[field] - prior[field], abs_tol=1e-12), "delta")
            check(prior["wrong"] - d["wrong_removed"] + d["wrong_added"] == w, "wrong transition")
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
    print("Consistent public rows:", audit(ROOT / "reports"))
