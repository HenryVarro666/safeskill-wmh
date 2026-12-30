"""Re-score cached replies. No calls to a model, even with incomplete records."""

import argparse
import csv
import io
import math

from . import matched_legacy, matched_plot, paired_view
from .core import MODELS, ROOT, WORK, check, digest, dumps, read, store
from .dual_io import HOME, cohort
from .dual_policy import before_after, profile, reads
from .dual_run import run
from .matched import compare, summarize

PRIMARY = 54
POINTS = (36, 48, 54, 60, 72)
SIDES = ("LEFT", "RIGHT")


def controls(rows):
    return {
        name: [{**r, "score": r[field] if field else 0} for r in rows]
        for name, field in (
            ("self", "strength"),
            ("agreement", "agrees"),
            ("swap", "swap"),
            ("random", None),
        )
    }


def transfer(old, current):
    # The G reply lives in original reversed display coordinates.
    reviewers = {r["id"]: r for r in current}
    check(
        len(reviewers) == len(current) == len(old) and set(reviewers) == {r["id"] for r in old},
        "transfer ids",
    )
    out = []
    for r in old:
        g = reviewers[r["id"]]
        check(all(g[t] == r[t] for t in ("condition", "model", "block")), "reviewer alignment")
        valid = g["other"] in SIDES and r["pred"] in SIDES
        agrees = g["other"] != r["pred"]
        score = ((1 if agrees else -1) * (1 + g["support"])) if valid else -102
        out.append({**r, "score": score})
    return out


def variants(get, v, g, promoted, old):
    base = get(0, 0)
    candidate = get(v, g)
    primary = candidate if promoted else base
    arms = {
        "guarded": primary,
        "seed": base,
        "challenger": candidate,
        "vision_only_edit": get(v, 0),
        "check_only_edit": get(0, g),
        **controls(primary),
        **{"challenger_" + k: rs for k, rs in controls(candidate).items()},
        **old,
    }
    for name in ("old_baseline", "old_direct2", "old_safe2"):
        arms[name + "_checked"] = transfer(arms[name], primary)
    return arms


def threshold(validation, rows):
    """Apply a fixed score cutoff and uniform tie fraction, without a test quota."""
    levels = sorted((r["score"] for r in validation if r["pred"] in SIDES), reverse=True)
    if len(levels) < 18:
        return None
    cut = levels[17]
    frac = (18 - sum(x > cut for x in levels)) / levels.count(cut)

    def weight(r):
        if r["pred"] not in SIDES or r["score"] < cut:
            return 0
        return frac if r["score"] == cut else 1

    answered = math.fsum(weight(r) for r in rows)
    wrong = math.fsum(weight(r) for r in rows if r["pred"] != r["gold"])
    return {
        "threshold": cut,
        "accept_tied": frac,
        "expected_answers": answered,
        "expected_wrong": wrong,
        "coverage": answered / len(rows),
        "risk": wrong / answered if answered else None,
    }


def csv_text(rows):
    f = io.StringIO(newline="")
    writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return f.getvalue()


def paired(arms, m):
    # Primary across the entire curve. Other comparisons at the prespecified k.
    pairs = [("seed", "guarded", k) for k in POINTS]
    for new in ("guarded", "challenger"):
        prefix = "" if new == "guarded" else "challenger_"
        pairs.extend(
            (prefix + method, new, PRIMARY) for method in ("self", "swap", "random", "agreement")
        )
    pairs.extend(
        (old, "guarded", PRIMARY)
        for old in ("old_baseline", "old_cue", "old_direct2", "old_safe2", "old_swap", "old_votes")
    )
    pairs.extend(
        (old, old + "_checked", PRIMARY) for old in ("old_baseline", "old_direct2", "old_safe2")
    )
    pairs.extend(
        (old, new, PRIMARY)
        for old, new in (
            ("seed", "challenger"),
            ("seed", "vision_only_edit"),
            ("seed", "check_only_edit"),
            ("vision_only_edit", "challenger"),
            ("check_only_edit", "challenger"),
            ("old_safe2", "challenger"),
            ("old_direct2", "challenger"),
        )
    )
    result = []
    for ref, name, k in pairs:
        stats = compare(arms[ref], arms[name], k)
        result.append({"model": m, "reference": ref, "method": name, "k": k, **stats})
    return result


def evaluate(m, arms):
    risk_rows = []
    private = []
    review = {}
    for r in cohort("test"):
        review[r["id"]] = {
            **{k: r[k] for k in ("id", "block", "image", "condition", "gold")},
            "model": m,
            "left_mm2": r["meta"]["left_mm2"],
            "right_mm2": r["meta"]["right_mm2"],
            "arms": {},
        }
    for name, rows in arms.items():
        check(len(rows) == len(review) == 72, "evaluation size")
        for k in POINTS:
            s = summarize(rows, k)
            weights = s.pop("weights")
            hard = set(s.pop("hard_ids"))
            risk_rows.append({"model": m, "method": name, **s})
            if k != PRIMARY:
                continue
            for r in rows:
                key = r["id"]
                q = review[key]
                check(
                    all(q[k] == r[k] for k in ("model", "block", "condition", "gold")),
                    "review alignment",
                )
                keep = key in hard if s["risk"] is not None else None
                info = {
                    "pred": r["pred"],
                    "score": r["score"],
                    "keep": keep,
                    "weight": weights.get(key),
                }
                q["arms"][name] = info
                private.append(
                    {
                        "model": m,
                        "method": name,
                        "id": key,
                        "block": r["block"],
                        "condition": r["condition"],
                        "gold": r["gold"],
                        **info,
                        "example_answer": (r["pred"] if keep else "UNKNOWN")
                        if keep is not None
                        else None,
                        "vision_strength": r.get("strength"),
                        "opposite_check_raw": r.get("other"),
                        "opposite_check_strength": r.get("support"),
                    }
                )
    return risk_rows, private, list(review.values())


def build():
    winners, decisions, limited = run()
    scores, deltas, private, review = [], [], [], []
    trace = {
        "development": winners,
        "validation": decisions,
        "policies": read(HOME / "policies.json"),
        "evaluation": {},
        "version": 1,
    }
    for m in MODELS:
        v, g = (winners[m][s] for s in ("vision", "check"))
        ok = decisions[m]["promoted"]
        get = reads("test", m, limited[m])
        val = reads("validation", m, limited[m])
        arms = variants(get, v, g, ok, matched_legacy.load(m))
        risk, trial, view = evaluate(m, arms)
        scores.extend(risk)
        deltas.extend(paired(arms, m))
        private.extend(trial)
        review.extend(view)
        policies = {"seed": (0, 0), "challenger": (v, g), "guarded": (v, g) if ok else (0, 0)}
        trace["evaluation"][m] = {
            name: {
                "rounds": list(indices),
                "summary": profile(arms[name], PRIMARY),
                "vs_seed": before_after(arms["seed"], arms[name], PRIMARY),
                "validation_transfer": threshold(val(*indices), arms[name]),
            }
            for name, indices in policies.items()
        }
    public = {
        "paired_risk.csv": csv_text(scores),
        "paired_deltas.csv": csv_text(deltas),
        "paired_trajectory.json": dumps(trace) + "\n",
        "paired_risk.svg": matched_plot.render(scores),
    }
    local = {
        "predictions.csv": "\ufeff" + csv_text(private),
        "predictions.jsonl": "".join(dumps(r) + "\n" for r in private),
        "离线复查.html": paired_view.render(review, WORK),
    }
    return public, local


def deliver(verify=False, release=False):
    public, local = build()
    output = {
        **{HOME / "aggregate" / k: v for k, v in public.items()},
        **{HOME / k: v for k, v in local.items()},
    }
    completed = {
        "new_readers": 1152,
        "editors": 6,
        "subjects": 60,
        "evaluation_subjects": 36,
        "sha256": {str(k.relative_to(HOME)): digest(v) for k, v in output.items()},
    }
    output[HOME / "complete.json"] = dumps(completed) + "\n"
    for p, data in output.items():
        if verify or release:
            check(p.read_bytes() == data.encode(), "rebuild differs for " + str(p))
        else:
            store(p, data)
    if release:
        for name, data in public.items():
            check(
                (ROOT / "reports" / name).read_bytes() == data.encode(), "public mismatch " + name
            )
    print("Matched outputs checked. 1,152 hosted reads, six edits, 36 evaluation blocks.")
    return completed


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--check-public", action="store_true")
    args = ap.parse_args()
    deliver(args.verify, args.check_public)
