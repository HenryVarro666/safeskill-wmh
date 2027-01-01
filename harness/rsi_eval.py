"""Offline replay and matched-call error accounting for experiment 07."""

import argparse
import csv
import io
import json

from . import rsi_rules as rules
from . import rsi_run as run
from . import rsi_stats, rsi_view
from .core import MODELS, ROOT, check, digest, dumps, read, store

HOME = run.HOME
REPORTS = ROOT / "reports"
GAPS = ("near", "far", "pooled")
ARMS = ("baseline", "challenger")
COVERAGE = (50, 75, 90, 100)


def formatted(data):
    return (
        json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)
        + "\n"
    )


def output(path, content, verify):
    if not verify:
        store(path, content)
    check(path.read_text(encoding="utf8") == content, "changed " + str(path))


def locked(verify):
    spec = read(HOME / "external.json")
    choices = read(HOME / "validation.json")
    check(spec["choices"] == digest(dumps(choices)), "changed validation")
    check(spec["views"] == digest(dumps(read(run.EXTERNAL / "views.json"))), "views")
    check(spec["protocol"] == digest((ROOT / "RSI07.md").read_bytes()), "protocol")
    check(spec["base"] == run.BASE, "changed baseline")
    check(
        spec["layout"]
        == [[r[k]["sha"] for k in ("view", "back")] for r in run.source("external")],
        "layout",
    )
    public = {
        "internal_plan_commit": (HOME / "plan.commit").read_text().strip(),
        "protocol_sha256": spec["protocol"],
        "implementation_sha256": spec["implementation"],
        "external_lock_sha256": digest(dumps(spec)),
        "planned_external_pairs": {"near": 112, "far": 103},
        "baseline_prompt": run.BASE,
        "development": read(HOME / "development.json"),
        "validation": choices,
        "external_verifiers": {
            m: rules.text_for(c["policy"]) for m, c in choices.items()
        },
    }
    output(REPORTS / "rsi07_lock.json", formatted(public), verify)
    return public["external_lock_sha256"]


def rank(r, rule):
    return rules.score(r["v"], r["sv"], r["g"], r["sg"], r["stability"], rule)


def join(a, b, choice):
    for k in ("model", "subject", "gap", "order", "gold", "v", "sv", "first_key"):
        check(a[k] == b[k], "unpaired " + k)
    check(len({a["first_key"], a["second_key"], b["second_key"]}) == 3, "call count")
    rule = choice["rule"]
    base, edit = rank(a, "joint"), rank(b, rule)
    scores = {
        "baseline": base,
        "challenger": edit,
        "guarded": edit if choice["guard"]["passed"] else base,
        "prompt_only": rank(b, "joint"),
        "score_only": rank(a, rule),
        "first_support": a["sv"] if a["v"] != "INVALID" else -1000,
    }
    return {
        **{
            k: a[k]
            for k in ("model", "subject", "gap", "order", "gold", "v", "first_key")
        },
        "base": a["g"],
        "edit": b["g"],
        "v_score": a["sv"],
        "base_score": a["sg"],
        "edit_score": b["sg"],
        "stability": b["stability"],
        "base_key": a["second_key"],
        "edit_key": b["second_key"],
        "wrong": int(a["v"] != a["gold"]),
        "scores": scores,
    }


def data(part, m, choice):
    a = run.observations(part, m)
    b = run.observations(part, m, choice["policy"])
    return [join(x, y, choice) for x, y in zip(a, b, strict=True)]


def subset(rows, gap):
    return [r for r in rows if gap in ("pooled", r["gap"])]


def quota(rows, method, pct=75):
    return rules.weights([r["scores"][method] for r in rows], pct)


def perf(rows, weights):
    n = sum(weights)
    check(len(rows) == len(weights), "missing weights")
    e = sum(w * r["wrong"] for w, r in zip(weights, rows))
    return {
        "retained": float(n),
        "errors": float(e),
        "coverage": float(n / len(rows)),
        "risk": float(e / n) if n else None,
        "near_retained": float(
            sum(w for r, w in zip(rows, weights) if r["gap"] == "near")
        ),
    }


def transfer(validation, rows, method):
    """Fix the last occupied validation tier and the tie probability at that tier."""
    by = {
        r["scores"][method]: w
        for r, w in zip(validation, quota(validation, method))
        if w
    }
    point = min(by)
    weights = [
        by[point] if r["scores"][method] == point else int(r["scores"][method] > point)
        for r in rows
    ]
    return {"point": point, "tie": float(by[point]), **perf(rows, weights)}


def agreement(r, role):
    return r[role] == r["v"] != "INVALID"


def both(r, role):
    return bool(r["wrong"]) and agreement(r, role)


def concordance(rows, field):
    """P(correct pair ranks above double miss), with half credit for ties."""
    good = [field(r) for r in rows if not r["wrong"]]
    bad = [field(r) for r in rows if r["wrong"]]
    if not good or not bad:
        return None
    return sum((g > b) + 0.5 * (g == b) for g in good for b in bad) / (
        len(good) * len(bad)
    )


def audit(rows):
    a, b = [quota(rows, k) for k in ARMS]
    minus = [max(x - y, 0) for x, y in zip(a, b)]
    plus = [max(y - x, 0) for x, y in zip(a, b)]

    def mass(w, condition):
        return float(sum(v for v, r in zip(w, rows) if condition(r)))

    def old(r):
        return both(r, "base")

    def new(r):
        return both(r, "edit")

    def still(r):
        return old(r) and new(r)

    def broken(r):
        return old(r) and r["edit"] == r["gold"]

    def fresh(r):
        return new(r) and not old(r)

    def err(r):
        return bool(r["wrong"])

    result = {
        "first_errors": sum(map(err, rows)),
        "invalid": {
            role: sum(r[role] == "INVALID" for r in rows)
            for role in ("v", "base", "edit")
        },
        "old_double": sum(map(old, rows)),
        "new_double": sum(map(new, rows)),
        "still_double": sum(map(still, rows)),
        "broken_double": sum(map(broken, rows)),
        "fresh_double": sum(map(fresh, rows)),
        "old_double_kept_base": mass(a, old),
        "old_double_kept_edit": mass(b, old),
        "new_double_kept_edit": mass(b, new),
        "fresh_double_kept_edit": mass(b, fresh),
        "error_removed": mass(minus, err),
        "error_added": mass(plus, err),
        "old_double_removed": mass(minus, old),
        "old_double_added": mass(plus, old),
        "removed_after_disagreement": mass(minus, broken),
        "removed_despite_agreement": mass(minus, still),
        "correct_lost": mass(minus, lambda r: not err(r)),
        "correct_recovered": mass(plus, lambda r: not err(r)),
        "old_double_high_support": sum(
            old(r) and min(r["v_score"], r["base_score"]) >= 75 for r in rows
        ),
        "old_double_high_kept": mass(
            a, lambda r: old(r) and min(r["v_score"], r["base_score"]) >= 75
        ),
    }
    for role, method in zip(("base", "edit"), ARMS):
        aligned = [r for r in rows if agreement(r, role)]
        correct = [r for r in aligned if not err(r)]
        wrong = [r for r in aligned if err(r)]

        def support(r, role=role):
            return min(r["v_score"], r[role + "_score"])

        def avg(rr, fn):
            return sum(map(fn, rr)) / len(rr) if rr else None

        result[method] = {
            "agreement_only": perf(rows, [int(agreement(r, role)) for r in rows]),
            "mean_min_correct": avg(correct, support),
            "mean_min_double": avg(wrong, support),
            "support_concordance": concordance(aligned, support),
            "score_concordance": concordance(
                aligned, lambda r, method=method: r["scores"][method]
            ),
        }
        if role == "edit":
            result[method].update(
                mean_stability_correct=avg(correct, lambda r: r["stability"]),
                mean_stability_double=avg(wrong, lambda r: r["stability"]),
                stability_concordance=concordance(aligned, lambda r: r["stability"]),
            )
    return result


def model_summary(rows, validation, draws=10_000):
    stats = rsi_stats.summarize(rows, draws=draws)
    for gap, group in stats.items():
        rr = subset(rows, gap)
        group["audit"] = audit(rr)
        group["transfer"] = {m: transfer(subset(validation, gap), rr, m) for m in ARMS}
        group["curve"] = {
            str(pct): {m: perf(rr, quota(rr, m, pct)) for m in rr[0]["scores"]}
            for pct in COVERAGE
        }
        for method, c in group["curve"]["75"].items():
            target = (
                group["baseline_risk"]
                if method == "baseline"
                else group["methods"][method]["risk"]
            )
            check(abs(c["risk"] - target) < 1e-12, "inconsistent risk")
        check(
            abs(
                group["audit"]["error_removed"]
                - group["methods"]["challenger"]["paired_wins"]
            )
            < 1e-12,
            "removed",
        )
    return stats


def paired_overlap(a, b):
    for x, y in zip(a, b, strict=True):
        check(
            all(x[k] == y[k] for k in ("subject", "gap", "gold", "order")),
            "model alignment",
        )
    result = {}
    for gap in GAPS:
        pairs = list(zip(subset(a, gap), subset(b, gap)))
        result[gap] = {
            "both_baseline_double": sum(
                both(x, "base") and both(y, "base") for x, y in pairs
            ),
            "both_challenger_double": sum(
                both(x, "edit") and both(y, "edit") for x, y in pairs
            ),
            "all_checks_wrong": sum(
                all(both(r, t) for r in pair for t in ("base", "edit"))
                for pair in pairs
            ),
        }
    return result


def review_rows(rows):
    images = {(s["subject"], s["gap"]): s["view"] for s in run.source("external")}
    for gap in GAPS[:2]:
        rr = subset(rows, gap)
        for r, a, b in zip(
            rr, quota(rr, "baseline"), quota(rr, "challenger"), strict=True
        ):
            v = images[r["subject"], gap]
            check(
                v["order"] == r["order"] and v["gold"] == r["gold"],
                "review orientation",
            )
            yield {
                **r,
                "keep_base": a,
                "keep_edit": b,
                "scanner": v["scanner"],
                "image": "udes/" + v["image"],
                **{k: v["meta"][k] for k in ("left_mm2", "right_mm2")},
            }


def curves(report):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    fields = ("coverage", "retained", "errors", "risk", "near_retained")
    writer.writerow(["model", "gap", "method", *fields])
    for m in MODELS:
        for gap in GAPS:
            for methods in report["models"][m][gap]["curve"].values():
                for method, c in sorted(methods.items()):
                    writer.writerow([m, gap, method, *(c[k] for k in fields)])
    return out.getvalue()


def evaluate(verify):
    choices = run.external()
    lock = locked(True)
    rows = {m: data("external", m, c) for m, c in choices.items()}
    book = {
        m: model_summary(rows[m], data("validation", m, c)) for m, c in choices.items()
    }
    report = {
        "external_lock_sha256": lock,
        "models": book,
        "overlap": paired_overlap(*(rows[m] for m in MODELS)),
    }
    output(REPORTS / "rsi07_results.json", formatted(report), verify)
    output(REPORTS / "rsi07_risk.csv", curves(report), verify)
    output(
        HOME / "decisions.jsonl",
        "".join(dumps(r) + "\n" for m in MODELS for r in rows[m]),
        verify,
    )
    output(
        HOME / "review.html",
        rsi_view.build([r for m in MODELS for r in review_rows(rows[m])]),
        verify,
    )
    for m in MODELS:
        near = book[m]["near"]
        print(m, near["baseline_risk"], near["methods"]["challenger"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--verify",
        action="store_true",
        help="compare with saved files without rewriting",
    )
    p.add_argument(
        "--lock",
        action="store_true",
        help="publish local aggregate lock before external readings",
    )
    args = p.parse_args()
    if args.lock:
        run.external(freeze=True)
        print(locked(args.verify))
    else:
        evaluate(args.verify)
