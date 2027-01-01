"""Check public study 07 aggregate arithmetic offline, without reading any case files."""

import argparse
import csv
import io
import json
import math
import re

from . import rsi_rules as rules
from .core import MODELS, ROOT, check, digest
from .cue_run import prompt
from .rsi_run import implementation

REPORTS = ROOT / "reports"
PAIRS = {"near": 112, "far": 103}
GAPS = ("near", "far", "pooled")
METHODS = (
    "baseline",
    "challenger",
    "guarded",
    "prompt_only",
    "score_only",
    "first_support",
)
POINTS = ("50", "75", "90", "100")
FIELDS = ("coverage", "retained", "errors", "risk", "near_retained")
EPS = 1e-9


def _pairs(items):
    result = dict(items)
    check(len(items) == len(result), "duplicate JSON key")
    return result


def _load(path):
    return json.loads(path.read_text(encoding="utf8"), object_pairs_hook=_pairs)


def _keys(obj, keys):
    check(isinstance(obj, dict) and obj.keys() == set(keys), f"expected fields {keys}")


def _range(x, low, high, name):
    check(
        type(x) in (int, float) and math.isfinite(x) and low - EPS <= x <= high + EPS,
        f"out of range: {name}",
    )


def _same(x, y, name):
    _range(x, y, y, name)


def _count(x, n, name):
    check(type(x) is int and 0 <= x <= n, f"invalid count: {name}")


def _profile(p, sizes):
    _keys(p, GAPS)
    for gap, a in p.items():
        n = sum(sizes.values()) if gap == "pooled" else sizes[gap]
        check(a["n"] == n, "internal sample size")
        k = n * 0.75
        _same(a["retained"], k, "internal quota")
        for field in ("wrong", "invalid", "both_wrong", "both_correct"):
            _count(a[field], n, field)
        e, w = a["errors"], a["wrong"]
        _range(e, max(0, w - (n - k)), min(k, w), "internal errors")
        _same(a["risk"], e / k, "internal risk")
        _same(a["correct_deferred"], n - w - k + e, "deferred correct")
        for field, full, kept in (("both_wrong", w, e), ("both_correct", n - w, k - e)):
            count = a[field]
            _count(count, full, field)
            _range(
                a[field + "_retained"],
                max(0, count - full + kept),
                min(count, kept),
                field,
            )
            mean = a[field + "_mean_rank_score"]
            if count:
                _range(mean, 0, 400, field)
            else:
                check(mean is None, "mean for empty group")
        check(
            a["invalid"] + a["both_wrong"] + a["both_correct"] <= n, "internal overlap"
        )
    for field in ("wrong", "invalid", "both_wrong", "both_correct"):
        _same(p["pooled"][field], p["near"][field] + p["far"][field], field)


def audit_lock(lock):
    """Replay nomination and promotion. The private layout digest is a cross-file identifier."""
    check(
        lock["internal_plan_commit"] == "11f117e4b457a45e36ab155403a46e3263a332bb",
        "plan commit",
    )
    check(
        re.fullmatch(r"[0-9a-f]{64}", lock["external_lock_sha256"]), "external digest"
    )
    check(
        lock["protocol_sha256"] == digest((ROOT / "RSI07.md").read_bytes()),
        "protocol drift",
    )
    check(lock.get("implementation_sha256") == implementation(), "implementation drift")
    check(lock["planned_external_pairs"] == PAIRS, "external sample")
    check(lock["baseline_prompt"] == prompt("none"), "baseline prompt")
    dev = lock["development"]
    _keys(dev, ("policies", "history", "selected"))
    for obj in (*dev.values(), lock["validation"], lock["external_verifiers"]):
        _keys(obj, MODELS)
    for model in MODELS:
        policies, history = dev["policies"][model], dev["history"][model]
        check(
            len(policies) == len(history) == 4 and policies[0] == rules.SEED,
            "revision count",
        )
        for i, entry in enumerate(history):
            _keys(entry, rules.RULES if i else ("joint",))
            if i:
                rules.decode(json.dumps(policies[i]), policies[:i])
            for record in entry.values():
                _profile(record, {"near": 60, "far": 59})
                for gap in GAPS:
                    check(
                        record[gap]["wrong"] == history[0]["joint"][gap]["wrong"],
                        "changed V",
                    )
                    for field in ("invalid", "both_wrong", "both_correct"):
                        check(
                            record[gap][field] == entry["joint"][gap][field],
                            "rule changed answers",
                        )
        winner = rules.select(history)
        check(dev["selected"][model] == winner, "development nomination")
        v = lock["validation"][model]
        check(
            all(v[key] == value for key, value in winner.items()),
            "validation nomination",
        )
        policy = policies[winner["round"]]
        check(
            v["policy"] == policy
            and lock["external_verifiers"][model] == rules.text_for(policy),
            "changed external verifier",
        )
        a, b = v["baseline"], v["challenger"]
        for p in (a, b):
            _profile(p, {"near": 48, "far": 48})
        check(all(a[g]["wrong"] == b[g]["wrong"] for g in GAPS), "validation V")
        check(v["guard"] == rules.guard(a, b), "validation gate")


def _performance(p, n, near, wrong):
    k, e = p["retained"], p["errors"]
    _range(k, 0, n, "retained")
    _range(e, max(0, k - n + wrong), min(k, wrong), "errors")
    _range(p["near_retained"], max(0, k - n + near), min(k, near), "retained near")
    _same(p["coverage"], k / n, "coverage")
    if k:
        _same(p["risk"], e / k, "risk")
    else:
        check(p["risk"] is None, "undefined risk")


def _comparison(d, base, current):
    k = current["retained"]
    check(d["draws"] == 10000, "bootstrap draws")
    _same(d["risk"], current["risk"], "curve risk")
    _same(d["delta"], current["risk"] - base["risk"], "delta")
    wins, losses = d["paired_wins"], d["paired_losses"]
    _range(wins, 0, min(base["errors"], k - current["errors"]), "wins")
    _range(losses, 0, min(current["errors"], k - base["errors"]), "losses")
    _same(losses - wins, d["delta"] * k, "change in expected errors")
    intervals = [d[f] for f in ("ci97_5_low", "ci95_low", "ci95_high", "ci97_5_high")]
    # The two selectors keep 3/4 of the same fixed answers in every resample.
    # At most 1/4 can change membership, giving an absolute risk bound of 1/3.
    for x in [d["delta"], *intervals]:
        _range(x, -1 / 3, 1 / 3, "matched risk difference")
    check(intervals == sorted(intervals), "interval nesting")
    flags = d["degeneracy"]
    _keys(flags, ("identical_weights", "no_wrong_weight_change", "constant_bootstrap"))
    check(all(type(flag) is bool for flag in flags.values()), "degeneracy flags")
    check(flags["no_wrong_weight_change"] is (wins == losses == 0), "weight change")
    check(
        not flags["identical_weights"] or flags["no_wrong_weight_change"],
        "identical weights",
    )
    if flags["constant_bootstrap"]:
        _same(intervals[0], intervals[-1], "constant bootstrap")


def _baseline_identity(d, name):
    check(all(d["degeneracy"].values()), name + " degeneracy")
    for field in (
        "delta",
        "paired_wins",
        "paired_losses",
        "ci95_low",
        "ci95_high",
        "ci97_5_low",
        "ci97_5_high",
    ):
        check(d[field] == 0, name + " must be exactly zero")


def _account(a, curve, d, n, near):
    wrong = a["first_errors"]
    _count(wrong, n, "first errors")
    _keys(a["invalid"], ("v", "base", "edit"))
    for count in a["invalid"].values():
        _count(count, n, "invalid")
    for field in (
        "old_double",
        "new_double",
        "still_double",
        "broken_double",
        "fresh_double",
    ):
        _count(a[field], wrong - a["invalid"]["v"], field)
    old, new, same = a["old_double"], a["new_double"], a["still_double"]
    _same(same + a["fresh_double"], new, "new double errors")
    unresolved = old - same - a["broken_double"]
    _count(unresolved, a["invalid"]["edit"], "unresolved double errors")
    for method, count in (("baseline", old), ("challenger", new)):
        info = a[method]
        agree = info["agreement_only"]
        _performance(agree, n, near, wrong)
        _same(agree["errors"], count, "agreement-only errors")
        correct = agree["retained"] - count
        check(correct == int(correct), "agreement-only count")
        for name, value in info.items():
            if name.startswith("mean_"):
                if count if name.endswith("_double") else correct:
                    _range(value, 0, 100, name)
                else:
                    check(value is None, "empty mean")
            if name.endswith("_concordance"):
                if count and correct:
                    _range(value, 0, 1, name)
                else:
                    check(value is None, "empty concordance")
    base, edit = curve["baseline"], curve["challenger"]
    for field, limit, quota in (
        ("old_double_kept_base", old, base),
        ("old_double_kept_edit", old, edit),
        ("new_double_kept_edit", new, edit),
        ("fresh_double_kept_edit", a["fresh_double"], edit),
    ):
        _range(
            a[field],
            max(0, limit - wrong + quota["errors"]),
            min(limit, quota["errors"]),
            field,
        )
    _count(a["old_double_high_support"], old, "high support")
    _range(
        a["old_double_high_kept"],
        0,
        min(a["old_double_high_support"], a["old_double_kept_base"]),
        "high support kept",
    )
    retained_still = a["new_double_kept_edit"] - a["fresh_double_kept_edit"]
    _range(retained_still, 0, same, "still retained")
    _range(
        a["old_double_kept_edit"] - retained_still,
        0,
        old - same,
        "previous double retained",
    )
    for name, bound in (("removed", "paired_wins"), ("added", "paired_losses")):
        _same(a["error_" + name], d[bound], name)
        _range(a["old_double_" + name], 0, d[bound], "double " + name)
    _same(
        a["old_double_kept_base"] - a["old_double_removed"] + a["old_double_added"],
        a["old_double_kept_edit"],
        "old double balance",
    )
    _range(
        a["removed_after_disagreement"],
        0,
        a["broken_double"],
        "removed after disagreement",
    )
    _range(a["removed_despite_agreement"], 0, same, "removed despite agreement")
    _range(
        a["old_double_removed"]
        - a["removed_after_disagreement"]
        - a["removed_despite_agreement"],
        0,
        unresolved,
        "double removal decomposition",
    )
    _range(a["correct_lost"], 0, base["retained"] - base["errors"], "correct lost")
    _range(
        a["correct_recovered"],
        0,
        edit["retained"] - edit["errors"],
        "correct recovered",
    )
    _same(
        a["correct_lost"] + a["error_removed"],
        a["correct_recovered"] + a["error_added"],
        "retention mass",
    )


def _group(g, gap, choice):
    n = PAIRS.get(gap, sum(PAIRS.values()))
    near = 0 if gap == "far" else PAIRS["near"]
    check(
        g["n"] == n and g["subjects"] == (103 if gap == "far" else 112),
        "external denominator",
    )
    _same(g["retained"], n * 0.75, "external quota")
    _keys(g["curve"], POINTS)
    _keys(g["methods"], METHODS[1:])
    target = "challenger" if choice["guard"]["passed"] else "baseline"
    wrong = g["audit"]["first_errors"]
    previous = None
    for pct in POINTS:
        row = g["curve"][pct]
        _keys(row, METHODS)
        for name, p in row.items():
            _performance(p, n, near, wrong)
            _same(p["retained"], n * int(pct) / 100, "quota")
            if previous:
                prior = previous[name]
                added = p["retained"] - prior["retained"]
                for field in ("errors", "near_retained"):
                    _range(p[field] - prior[field], 0, added, "non-nested " + field)
            if pct == "100":
                _same(p["errors"], wrong, "full coverage")
        previous = row
        check(row["guarded"] == row[target], "guarded curve")
        if choice["rule"] == "joint":
            check(
                row["score_only"] == row["baseline"]
                and row["prompt_only"] == row["challenger"],
                "joint-rule controls",
            )
    curve = g["curve"]["75"]
    _same(g["baseline_risk"], curve["baseline"]["risk"], "baseline risk")
    for name, d in g["methods"].items():
        _comparison(d, curve["baseline"], curve[name])
    guarded = g["methods"]["guarded"]
    if choice["rule"] == "joint":
        _baseline_identity(g["methods"]["score_only"], "joint score-only")
        check(
            g["methods"]["prompt_only"] == g["methods"]["challenger"],
            "joint prompt-only comparison",
        )
    if target == "baseline":
        _baseline_identity(guarded, "rollback")
    else:
        check(guarded == g["methods"]["challenger"], "promoted comparison")
    _account(g["audit"], curve, g["methods"]["challenger"], n, near)
    _keys(g["transfer"], METHODS[:2])
    for p in g["transfer"].values():
        _performance(p, n, near, wrong)
        _range(p["tie"], 0, 1, "transfer tie")
        check(
            p["tie"] > 0 and type(p["point"]) is int and -1000 <= p["point"] <= 400,
            "transfer cutoff",
        )


def audit_results(lock, report, csv_text):
    check(
        report["external_lock_sha256"] == lock["external_lock_sha256"], "lock mismatch"
    )
    _keys(report["models"], MODELS)
    _keys(report["overlap"], GAPS)
    expected = [["model", "gap", "method", *FIELDS]]
    for model in MODELS:
        groups = report["models"][model]
        _keys(groups, GAPS)
        for gap in GAPS:
            group = groups[gap]
            _group(group, gap, lock["validation"][model])
            for pct in POINTS:
                for method, cells in sorted(group["curve"][pct].items()):
                    expected.append(
                        [model, gap, method, *(str(cells[k]) for k in FIELDS)]
                    )
        for key in (
            "first_errors",
            "old_double",
            "new_double",
            "still_double",
            "broken_double",
            "fresh_double",
            "old_double_high_support",
        ):
            _same(
                groups["pooled"]["audit"][key],
                sum(groups[g]["audit"][key] for g in PAIRS),
                "pooled " + key,
            )
        for role in ("v", "base", "edit"):
            _same(
                groups["pooled"]["audit"]["invalid"][role],
                sum(groups[g]["audit"]["invalid"][role] for g in PAIRS),
                "pooled invalid",
            )
        for arm in METHODS[:2]:
            agreement = {g: groups[g]["audit"][arm]["agreement_only"] for g in GAPS}
            _same(
                agreement["pooled"]["retained"],
                sum(agreement[g]["retained"] for g in PAIRS),
                "pooled agreement",
            )
            _same(
                agreement["pooled"]["near_retained"],
                agreement["near"]["retained"],
                "pooled agreement composition",
            )
    for gap, overlap in report["overlap"].items():
        a, b = (report["models"][m][gap]["audit"] for m in MODELS)
        n = PAIRS.get(gap, sum(PAIRS.values()))
        for key, field in (
            ("both_baseline_double", "old_double"),
            ("both_challenger_double", "new_double"),
            ("all_checks_wrong", "still_double"),
        ):
            value = overlap[key]
            _count(value, min(a[field], b[field]), "cross-reader overlap")
            check(value >= a[field] + b[field] - n, "overlap lower bound")
            if gap == "pooled":
                _same(
                    value,
                    sum(report["overlap"][g][key] for g in PAIRS),
                    "pooled overlap",
                )
        check(
            overlap["all_checks_wrong"]
            <= min(overlap["both_baseline_double"], overlap["both_challenger_double"]),
            "double overlap",
        )
    check(
        list(csv.reader(io.StringIO(csv_text))) == expected,
        "risk CSV disagrees with JSON",
    )


def audit(directory=REPORTS, lock_only=False):
    lock = _load(directory / "rsi07_lock.json")
    audit_lock(lock)
    if not lock_only:
        audit_results(
            lock,
            _load(directory / "rsi07_results.json"),
            (directory / "rsi07_risk.csv").read_text(encoding="utf8"),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--lock", action="store_true", help="Check only the pre-evaluation lock"
    )
    args = parser.parse_args()
    audit(lock_only=args.lock)
    print(
        "Study 07 public lock verified."
        if args.lock
        else "Study 07 aggregate checks passed. Bootstrap draws and private image hashes are not replayed."
    )
