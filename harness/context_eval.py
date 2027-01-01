"""Offline comparison. No new inference, training, reranking on case IDs or use of masks in scores."""

import argparse
import csv
import io

from . import context_run as run
from . import context_stats, context_view, rsi_eval, rsi_run
from .core import MODELS, check, dumps, read
from .rsi_eval import REPORTS, formatted, output
from .rsi_rules import weights

HOME = run.HOME
ARMS = ("baseline", "challenger")


def pair(a, b, c, choice):
    for k in ("subject", "order", "gold", "v", "s", "base", "first_key", "base_key"):
        check(a[k] == b[k] == c[k], "unpaired " + k)
    check(
        len({a["first_key"], a["base_key"], b["key"], c["key"]}) == 4,
        "expected four unique reads",
    )
    rule = choice["rule"]

    def grade(row):
        return run.scored([row], rule)[0]["score"]

    reference = run.scored([a], "baseline")[0]["score"]
    candidate = grade(b)
    no_penalty = run.rules.score(b["v"], b["s"], b["g"], b["t"], 0, rule)
    return {
        **{
            k: a[k]
            for k in ("subject", "order", "gold", "v", "base", "first_key", "base_key")
        },
        "v_score": a["s"],
        "base_score": a["t"],
        "context": b["g"],
        "context_score": b["t"],
        "boundary": b["u"],
        "context_key": b["key"],
        "targets_key": c["key"],
        "targets_only": c["g"],
        "targets_score": c["t"],
        "targets_uncertainty": c["u"],
        "wrong": int(a["v"] != a["gold"]),
        "scores": {
            "baseline": reference,
            "challenger": candidate,
            "guarded": candidate if choice["guard"]["passed"] else reference,
            "first_support": a["s"] if a["v"] != "INVALID" else -1000,
            "targets_only": grade(c),
            "score_only": grade(a),
            "no_uncertainty": no_penalty,
        },
    }


def dataset(part, m, choice):
    policy = choice["policy"]
    a = run.observations(part, m)
    b = run.observations(part, m, policy)
    c = run.observations(part, m, policy, True)
    rows = []
    for x, y, z, rec in zip(a, b, c, run.records(part), strict=True):
        row = pair(x, y, z, choice)
        check(row["subject"] == rec["subject"], "image order mismatch")
        row.update(model=m, unique_extra=rec["unique_extra"])
        rows.append(row)
    if part == "udes":
        prev = read(rsi_run.HOME / "validation.json")[m]
        old = rsi_eval.data("external", m, prev)
        prior = {r["subject"]: r for r in old if r["gap"] == "near"}
        for r in rows:
            old = prior[r["subject"]]
            for k in ("order", "gold", "first_key", "base_key", "base", "v"):
                check(old[k] == r[k], "07 alignment")
            r.update(
                {k: old[k] for k in ("edit", "edit_score", "stability", "edit_key")}
            )
            r["scores"]["prior"] = old["scores"]["challenger"]
    for name in rows[0]["scores"]:
        for row, w in zip(rows, quota(rows, name), strict=True):
            row.setdefault("keep", {})[name] = float(w)
    return rows


def quota(rows, name):
    return weights([r["scores"][name] for r in rows], 75)


def transfer(m, choice, rows):
    result = {}
    for method, policy, rule in (
        ("baseline", None, "baseline"),
        ("challenger", choice["policy"], choice["rule"]),
    ):
        old = run.scored(run.observations("validation", m, policy), rule)
        scores = [r["score"] for r in old]
        boundary = {s: w for s, w in zip(scores, weights(scores, 75)) if w}
        point = min(boundary)
        tie = boundary[point]
        keep = [
            tie if s == point else int(s > point)
            for s in [r["scores"][method] for r in rows]
        ]
        k = sum(keep)
        e = sum(w * r["wrong"] for w, r in zip(keep, rows))
        result[method] = {
            "point": point,
            "tie": float(tie),
            "coverage": float(k / len(rows)),
            "retained": float(k),
            "errors": float(e),
            "risk": float(e / k) if k else None,
        }
    return result


def shared(row, role):
    return bool(row["wrong"]) and row[role] == row["v"] != "INVALID"


def accounting(rows):
    a, b = ([r["keep"][k] for r in rows] for k in ARMS)

    def mass(w, flag):
        return sum(x for x, r in zip(w, rows) if flag(r))

    def base(r):
        return shared(r, "base")

    def ctx(r):
        return shared(r, "context")

    return {
        "first_wrong": sum(r["wrong"] for r in rows),
        "invalid": {
            role: sum(r[role] == "INVALID" for r in rows)
            for role in ("v", "base", "context", "targets_only")
        },
        "baseline_double": sum(map(base, rows)),
        "context_double": sum(map(ctx, rows)),
        "persistent": sum(base(r) and ctx(r) for r in rows),
        "new_double": sum(ctx(r) and not base(r) for r in rows),
        "baseline_double_kept": mass(a, base),
        "old_kept_by_context": mass(b, base),
        "context_double_kept": mass(b, ctx),
        "new_double_kept": mass(b, lambda r: ctx(r) and not base(r)),
        "agreements_deferred": mass(
            [1 - w for w in b], lambda r: r["context"] == r["v"] != "INVALID"
        ),
        "disagreements_kept": mass(
            b,
            lambda r: (
                "INVALID" not in (r["context"], r["v"]) and r["context"] != r["v"]
            ),
        ),
        "context_check_wrong": sum(r["context"] != r["gold"] for r in rows),
        "target_check_wrong": sum(r["targets_only"] != r["gold"] for r in rows),
    }


def summarize(rows, choice):
    main = context_stats.summarize(rows)
    main["audit"] = accounting(rows)
    main["transfer"] = transfer(rows[0]["model"], choice, rows)
    # Same estimand and draws as primary, now relative to the target-only ablation.
    compact = [
        {
            **r,
            "scores": {
                "baseline": r["scores"]["targets_only"],
                "challenger": r["scores"]["challenger"],
            },
        }
        for r in rows
    ]
    main["vs_targets_only"] = context_stats.summarize(compact)["methods"]["challenger"]
    main["unique_planes"] = {}
    for k in (2, 3, 4):
        group = [r for r in rows if r["unique_extra"] == k]
        sub = {"n": len(group)}
        for method in (*ARMS, "targets_only"):
            kept = sum(r["keep"][method] for r in group)
            errors = sum(r["keep"][method] * r["wrong"] for r in group)
            sub[method] = {
                "kept": kept,
                "errors": errors,
                "risk": errors / kept if kept else None,
            }
        main["unique_planes"][str(k)] = sub
    return main


def diagnose(rows):
    by_model = {m: {r["subject"]: r for r in group} for m, group in rows.items()}
    subjects = sorted(by_model[MODELS[0]])
    check(
        len(subjects) == 112 and set(subjects) == set(by_model[MODELS[1]]),
        "incomplete UDES2",
    )
    refs = {r["subject"]: r for r in run.records("udes")}
    records = []
    for number, s in enumerate(subjects, 1):
        rr = {m: by_model[m][s] for m in MODELS}
        if not all(shared(r, "base") and shared(r, "edit") for r in rr.values()):
            continue
        ref = refs[s]
        readings = {
            m: {
                **r,
                "keep_base": r["keep"]["baseline"],
                "keep_edit": r["keep"]["prior"],
                "keep_context": r["keep"]["challenger"],
            }
            for m, r in rr.items()
        }
        records.append(
            {
                "number": number,
                "image": ref["context"]["image"],
                "gold": ref["gold"],
                "left_mm2": ref["left_mm2"],
                "right_mm2": ref["right_mm2"],
                "readings": readings,
            }
        )
    check(len(records) == 16, "changed shared subset")
    result = {}
    for m in MODELS:
        hard = [p["readings"][m] for p in records]
        stats = {"n": len(hard)}
        for method, name in (
            ("baseline", "baseline"),
            ("prior", "prior"),
            ("challenger", "context"),
            ("targets_only", "targets_only"),
        ):
            stats[name + "_kept"] = sum(r["keep"][method] for r in hard)
        for key in ("context", "targets_only"):
            for label, flag in (
                ("correct", lambda r, k=key: r[k] == r["gold"]),
                ("wrong", lambda r, k=key: r[k] == r["v"]),
                ("invalid", lambda r, k=key: r[k] == "INVALID"),
            ):
                group = [r for r in hard if flag(r)]
                stats[key + "_" + label] = len(group)
                stats[key + "_" + label + "_kept"] = sum(
                    r["keep"]["challenger" if key == "context" else key] for r in group
                )
        stats["zero_weight"] = sum(r["keep_context"] == 0 for r in hard)
        stats["full_weight"] = sum(r["keep_context"] == 1 for r in hard)
        result[m] = stats
    return result, records


def reference(rows, meta):
    out = {}
    for key in ("core", "alt"):
        subset = []
        for row, ref in zip(rows, meta, strict=True):
            check(row["subject"] == ref["subject"], "sensitivity alignment")
            x, y = (ref[side + "_" + key + "_pixels"] for side in ("left", "right"))
            if x != y:
                g = "LEFT" if x > y else "RIGHT"
                subset.append(
                    {**row, "wrong": int(row["v"] != g), "flip": int(row["gold"] != g)}
                )
        n = len(subset)
        result = {
            "ties": len(rows) - n,
            "n": n,
            "flipped": sum(r["flip"] for r in subset),
        }
        if n:
            summary = context_stats.summarize(
                [{**r, "scores": {k: r["scores"][k] for k in ARMS}} for r in subset]
            )
            result.update(
                {
                    "baseline_risk": summary["baseline_risk"],
                    "challenger": summary["methods"]["challenger"],
                }
            )
        out[key] = result
    return out


def curves(report):
    o = io.StringIO()
    w = csv.writer(o, lineterminator="\n")
    w.writerow(("cohort", "model", "method", "coverage", "retained", "errors", "risk"))
    for group in ("site", "udes"):
        for m in MODELS:
            for methods in report[group][m]["curve"].values():
                for name, p in sorted(methods.items()):
                    w.writerow(
                        (
                            group,
                            m,
                            name,
                            *(p[k] for k in ("coverage", "retained", "errors", "risk")),
                        )
                    )
    return o.getvalue()


def evaluate(verify):
    report = {"external_sha256": read(REPORTS / "context_lock.json")["external_sha256"]}
    for part in ("site", "udes"):
        choices = run.trial(part)
        cases = {m: dataset(part, m, choices[m]) for m in MODELS}
        output(
            HOME / (part + ".jsonl"),
            "".join(dumps(r) + "\n" for m in MODELS for r in cases[m]),
            verify,
        )
        report[part] = {m: summarize(cases[m], choices[m]) for m in MODELS}
        if part == "udes":
            report["hard16"], review = diagnose(cases)
            output(HOME / "review.html", context_view.build(review), verify)
            output(HOME / "hard16.json", formatted(review), verify)
        else:
            report["sensitivity"] = {
                m: reference(cases[m], run.records(part)) for m in MODELS
            }
    output(REPORTS / "context_results.json", formatted(report), verify)
    output(REPORTS / "context_risk.csv", curves(report), verify)
    for m, r in report["site"].items():
        print(m, r["baseline_risk"], r["methods"]["challenger"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    evaluate(parser.parse_args().verify)
