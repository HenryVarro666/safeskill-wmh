"""Exploratory vote thresholds learned only from the validation cohort."""

from collections import Counter, defaultdict

from .core import MODELS, WORK, check, save
from .gates import _orient, _validate
from .metrics import summarize
from .revise import observed

POLICIES = ("baseline", "direct2", "safe2")
OPTIONS = {"triage3": (2, 3), "pool12": tuple(range(7, 13))}


def vote(arms, method, k):
    check(k in OPTIONS[method], "bad support threshold")
    indices = {m: _validate(arms[m])[0] for m in POLICIES}
    base = indices["baseline"]
    check(all(v.keys() == base.keys() for v in indices.values()), "policy mismatch")
    tally = defaultdict(Counter)
    pooled = method == "pool12"
    for i, r in base.items():
        for p, z in indices.items():
            row = z[i]
            check(
                row["method"] == p
                and all(row[f] == r[f] for f in ["block", "condition", "lang", "model", "split"]),
                "mismatched trial",
            )
            side = row["pred"]
            if side in ("LEFT", "RIGHT"):
                if pooled:
                    tally[r["block"]][_orient(side, r["condition"])] += 1
                else:
                    tally[i][side] += 1
    out = []
    for i, r in base.items():
        support = tally[r["block"] if pooled else i]
        side = next((s for s in ("LEFT", "RIGHT") if support[s] >= k), "UNKNOWN")
        out.append(
            {
                **r,
                "method": method,
                "kind": "derived",
                "pred": _orient(side, r["condition"]) if pooled else side,
            }
        )
    return out


def calibrate(arms):
    check(all(x["split"] == "validation" for m in POLICIES for x in arms[m]), "validation only")
    table = {}
    for method, options in OPTIONS.items():
        sweep = []
        for k in options:
            stats = summarize(vote(arms, method, k))
            sweep.append(
                {
                    "minimum": k,
                    **{
                        name: stats[name]
                        for name in (
                            "n",
                            "correct",
                            "wrong",
                            "unknown",
                            "coverage",
                            "risk",
                            "utility",
                        )
                    },
                }
            )
        allowed = [r for r in sweep if r["coverage"] >= 0.5]
        choice = (
            max(allowed, key=lambda r: (r["utility"], r["coverage"], -r["minimum"]))
            if allowed
            else sweep[0]
        )
        table[method] = {
            "minimum": choice["minimum"],
            "eligible": bool(allowed),
            "validation": sweep,
        }
    return table


def thresholds(val):
    return {
        m: calibrate({p: [r for r in val[p] if r["model"] == m] for p in POLICIES}) for m in MODELS
    }


if __name__ == "__main__":
    table = thresholds({p: list(observed(p, "validation")) for p in POLICIES})
    save(WORK / "plans" / "vote_thresholds.json", table)
    for m, d in table.items():
        print(m, {k: (v["minimum"], v["eligible"]) for k, v in d.items()})
