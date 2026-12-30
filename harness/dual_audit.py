"""Audit the public dual-stage reports using only their aggregate data."""

import csv
import itertools
import json
import math
import re
from pathlib import Path
from xml.etree import ElementTree

from .matched_plot import render

MODELS = ("gpt-6.3-astra", "gpt-6.2-sol")
COVERAGES = (36, 48, 54, 60, 72)
PRIMARY = 54
ROUNDS = (1, 2, 3)
CONTROLS = ("self", "swap", "random", "agreement")
LEGACY = ("old_baseline", "old_cue", "old_direct2", "old_safe2", "old_swap", "old_votes")
CHECKED = ("old_baseline", "old_direct2", "old_safe2")
METHODS = {
    "seed",
    "challenger",
    "guarded",
    "vision_only_edit",
    "check_only_edit",
    *CONTROLS,
    *("challenger_" + name for name in CONTROLS),
    *LEGACY,
    *(name + "_checked" for name in CHECKED),
}
RISK_FIELDS = (
    "model",
    "method",
    "n",
    "k",
    "eligible",
    "risk",
    "errors",
    "tie_n",
    "tie_take",
    "hard_errors",
)
DELTA_FIELDS = ("model", "reference", "method", "k", "delta", "low", "high", "valid_draws", "draws")
PRIVATE = re.compile(
    r"""\bwmh[_-]\d+\b|\b(?:sub(?:ject)?|case)[_-]\d+\b|\b[a-z]+_\d+_(?:ab|ba)_(?:en|zh)\b"""
    r"""|(?<!\w)(?:~?/|[a-z]:\\)(?:Users|home|tmp|private|Volumes|mnt|var)[/\\]"""
    r"""|\b(?:rsi04|wmh60|images|raw|overlays)/|file://|data:image/|\.(?:nii(?:\.gz)?|png)\b"""
    r"""|\b(?:sk-proj-|github_pat_|gh[pousr]_)|[\w.+-]+@[\w.-]+\.[a-z]{2,}""",
    re.IGNORECASE,
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def same(a, b):
    if a is None or b is None:
        return a is b
    return math.isclose(a, b, abs_tol=1e-10, rel_tol=1e-10)


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def fields(record, expected):
    require(isinstance(record, dict) and record.keys() == set(expected), "Unexpected report fields")


def text(directory, name):
    data = (directory / name).read_text(encoding="utf-8")
    require(not PRIVATE.search(data), f"Potential private value in {name}")
    return data


def json_fields(pairs):
    record = dict(pairs)
    require(len(record) == len(pairs), "Duplicate JSON field")
    for key, value in pairs:
        require(not PRIVATE.search(key), "Potential private JSON key")
        if isinstance(value, str):
            require(not PRIVATE.search(value), "Potential private JSON value")
    return record


def invalid_constant(value):
    raise ValueError(f"Nonfinite JSON number: {value}")


def read_csv(data, columns, numbers, counts):
    reader = csv.DictReader(data.splitlines())
    require(tuple(reader.fieldnames or ()) == columns, "Unexpected CSV header")
    result = []
    for row in reader:
        require(None not in row and None not in row.values(), "Malformed CSV row")
        for key in counts:
            row[key] = int(row[key]) if row[key] else None
        for key in numbers:
            row[key] = float(row[key]) if row[key] else None
            require(row[key] is None or math.isfinite(row[key]), f"Nonfinite {key}")
        result.append(row)
    return result


def risk_rows(data):
    rows = read_csv(
        data,
        RISK_FIELDS,
        ("risk", "errors"),
        ("n", "k", "eligible", "tie_n", "tie_take", "hard_errors"),
    )
    scores = {}
    for row in rows:
        model, method, k = key = (row["model"], row["method"], row["k"])
        require(
            model in MODELS and method in METHODS and k in COVERAGES and key not in scores,
            "Unexpected or repeated risk row",
        )
        eligible, risk, errors = (row[name] for name in ("eligible", "risk", "errors"))
        tie, take, hard = (row[name] for name in ("tie_n", "tie_take", "hard_errors"))
        require(row["n"] == 72 and integer(eligible, 0, 72), "Invalid risk denominator")
        if eligible < k:
            require(
                risk is errors is hard is None and tie == take == 0,
                "Unavailable risk must be blank",
            )
        else:
            require(
                integer(tie, 1, eligible) and integer(take, 1, min(k, tie)), "Invalid cutoff tie"
            )
            require(
                k - take + tie <= eligible and integer(hard, 0, k), "Inconsistent retained counts"
            )
            require(
                errors is not None and 0 <= errors <= k and same(risk, errors / k),
                "Risk does not equal errors / k",
            )
            require(
                any(
                    0 <= round(errors - wrong * take / tie) <= k - take
                    and same(errors - wrong * take / tie, round(errors - wrong * take / tie))
                    and max(0, take - (tie - wrong))
                    <= hard - round(errors - wrong * take / tie)
                    <= min(take, wrong)
                    for wrong in range(tie + 1)
                ),
                "Tie expectation and hard errors cannot coexist",
            )
        scores[key] = row
    require(
        scores.keys() == {(m, a, k) for m in MODELS for a in METHODS for k in COVERAGES},
        "Missing risk rows",
    )
    for model in MODELS:
        for method in METHODS:
            sequence = [scores[model, method, k] for k in COVERAGES]
            require(
                len({r["eligible"] for r in sequence}) == 1, "Eligibility changes across coverage"
            )
            available = [r for r in sequence if r["risk"] is not None]
            for a, b in itertools.pairwise(available):
                require(
                    -1e-10 <= b["errors"] - a["errors"] <= b["k"] - a["k"] + 1e-10,
                    "Expected errors inconsistent across coverage",
                )
                require(
                    0 <= b["hard_errors"] - a["hard_errors"] <= b["k"] - a["k"],
                    "Hard errors inconsistent across coverage",
                )
    return rows, scores


def delta_rows(data, scores):
    pairs = {
        (ref, arm, PRIMARY)
        for ref, arm in (
            *(("seed", arm) for arm in ("challenger", "vision_only_edit", "check_only_edit")),
            *(
                (arm, "challenger")
                for arm in ("vision_only_edit", "check_only_edit", "old_safe2", "old_direct2")
            ),
            *((arm, "guarded") for arm in (*CONTROLS, *LEGACY)),
            *(("challenger_" + arm, "challenger") for arm in CONTROLS),
            *((arm, arm + "_checked") for arm in CHECKED),
        )
    }
    pairs.update(("seed", "guarded", k) for k in COVERAGES)
    rows = read_csv(data, DELTA_FIELDS, ("delta", "low", "high"), ("k", "valid_draws", "draws"))
    seen = set()
    for row in rows:
        model, ref, arm, k = key = (row["model"], row["reference"], row["method"], row["k"])
        require(
            model in MODELS and (ref, arm, k) in pairs and key not in seen,
            "Unexpected or repeated delta",
        )
        seen.add(key)
        a, b = (scores[model, method, k]["risk"] for method in (ref, arm))
        delta = b - a if a is not None and b is not None else None
        require(same(row["delta"], delta), "Delta is not method minus reference")
        require(
            row["draws"] == 10_000 and integer(row["valid_draws"], 0, 10_000),
            "Invalid bootstrap counts",
        )
        low, high = row["low"], row["high"]
        if delta is None or not row["valid_draws"]:
            require(low is high is None, "Unavailable interval must be blank")
        else:
            require(
                low is not None and high is not None and -1 <= low <= high <= 1, "Invalid interval"
            )
        if min(scores[model, method, k]["eligible"] for method in (ref, arm)) == 72:
            require(row["valid_draws"] == 10_000, "Complete directional data require valid draws")
    require(seen == {(m, *pair) for m in MODELS for pair in pairs}, "Missing deltas")
    return len(rows)


PROFILE = (
    "views",
    "correct",
    "failures",
    "both_wrong",
    "same_screen_side",
    "invalid",
    "agree_on_wrong",
    "agree_on_correct",
    "retained",
    "expected_errors",
    "expected_correct_deferred",
    "cutoff_tied",
    "cutoff_accepted",
)


def profile(data, n, k):
    fields(data, PROFILE)
    require(data["views"] == n and data["retained"] == k, "Invalid profile denominator")
    c, w = data["correct"], data["failures"]
    require(integer(c, 0, n) and w == n - c, "Invalid profile counts")
    require(integer(data["both_wrong"], max(0, w - n // 2), w // 2), "Invalid pair failures")
    for name, upper in (
        ("same_screen_side", n // 2),
        ("invalid", 2 * n),
        ("agree_on_wrong", w),
        ("agree_on_correct", c),
    ):
        require(integer(data[name], 0, upper), f"Invalid {name}")
    errors, deferred = data["expected_errors"], data["expected_correct_deferred"]
    tie, take = data["cutoff_tied"], data["cutoff_accepted"]
    if errors is None:
        require(deferred is None and tie == take == 0, "Unavailable profile risk")
    else:
        require(max(0, k - c) - 1e-10 <= errors <= min(k, w) + 1e-10, "Invalid profile errors")
        require(same(deferred, c - k + errors), "Invalid expected correct deferred")
        require(
            integer(tie, 1, n) and integer(take, 1, min(k, tie)) and k - take + tie <= n,
            "Invalid profile tie",
        )
    return data


def change(data, a, b, k):
    optional = (
        ("more_wrong_retained", "correct_mass_lost")
        if None not in (a["expected_errors"], b["expected_errors"])
        else ()
    )
    fields(data, ("corrected", "regressed", *optional))
    corrected, regressed = data["corrected"], data["regressed"]
    require(integer(corrected, 0, min(a["failures"], b["correct"])), "Invalid corrected count")
    require(integer(regressed, 0, min(a["correct"], b["failures"])), "Invalid regressed count")
    require(
        a["correct"] + corrected - regressed == b["correct"], "Incorrect change in correct counts"
    )
    for name in optional:
        require(0 <= data[name] <= k, f"Invalid {name}")


def development(data):
    fields(data, ("vision", "check", "vision_order", "check_order", "trajectory", "candidate"))
    history = data["trajectory"]
    require(len(history) == 4, "Incomplete development history")
    prior = []
    order = []
    for i, entry in enumerate(history):
        extra = ("vs_seed", "vs_previous") if i else ()
        fields(entry, (*PROFILE, "round", *extra))
        require(entry["round"] == i, "Wrong development round")
        current = profile({k: entry[k] for k in PROFILE}, 24, 18)
        if i:
            change(entry["vs_seed"], prior[0], current, 18)
            change(entry["vs_previous"], prior[-1], current, 18)
            order.append(
                [current["failures"], current["both_wrong"], entry["vs_seed"]["regressed"], i]
            )
        prior.append(current)
    require(
        data["vision_order"] == order and data["vision"] == min(order)[-1],
        "Incorrect vision selection",
    )
    check = data["check_order"]
    require(len(check) == 3 and [x[-1] for x in check] == list(ROUNDS), "Missing check search rows")
    for entry in check:
        require(
            len(entry) == 3 and (0 <= entry[0] <= 18 or entry[0] == 25) and 0 <= entry[1] <= 6,
            "Invalid check search scores",
        )
    best = min(check, key=lambda t: (round(t[0], 12), round(t[1], 12), t[2]))
    require(data["check"] == best[-1], "Incorrect check selection")
    selected = profile(data["candidate"], 24, 18)
    require(
        same(
            best[0], selected["expected_errors"] if selected["expected_errors"] is not None else 25
        ),
        "Check selection and profile disagree",
    )


def validation(data):
    fields(data, ("seed", "candidate", "changes", "checks", "promoted"))
    a, b = (profile(data[name], 24, 18) for name in ("seed", "candidate"))
    change(data["changes"], a, b, 18)
    conditions = {
        "well_formed": b["invalid"] == 0,
        "direction_floor": b["correct"] >= a["correct"] - 1,
        "error_reduction": None not in (a["expected_errors"], b["expected_errors"])
        and a["expected_errors"] - b["expected_errors"] >= 1 - 1e-10,
    }
    fields(data["checks"], conditions)
    require(
        all(data["checks"][k] is v for k, v in conditions.items()),
        "Incorrect validation guard checks",
    )
    require(data["promoted"] is all(conditions.values()), "Incorrect promotion")


def trajectory(data, scores):
    fields(data, ("development", "validation", "policies", "evaluation", "version"))
    require(data["version"] == 1, "Unknown report version")
    for section in ("development", "validation", "policies", "evaluation"):
        fields(data[section], MODELS)
    for model in MODELS:
        policies = data["policies"][model]
        fields(policies, (f"{stage}-{i}" for stage in ("vision", "check") for i in (0, *ROUNDS)))
        for policy in policies.values():
            fields(policy, ("prompt", "skill"))
            require(all(isinstance(v, str) and v.strip() for v in policy.values()), "Empty policy")
        dev, val, test = (data[k][model] for k in ("development", "validation", "evaluation"))
        development(dev)
        validation(val)
        fields(test, ("seed", "challenger", "guarded"))
        winner = "challenger" if val["promoted"] else "seed"
        require(test["guarded"] == test[winner], "Guarded trace does not reproduce chosen arm")
        comparators = {
            name: name.removesuffix("_checked") for name in METHODS if name.endswith("_checked")
        }
        comparators["guarded"] = winner
        for k in COVERAGES:
            for name, ref in comparators.items():
                a, b = scores[model, name, k], scores[model, ref, k]
                require(a["eligible"] == b["eligible"], "Re-scoring changed response eligibility")
                if name == "guarded":
                    require({**a, "method": ref} == b, "Guarded scores do not match selected arm")
        v, g = dev["vision"], dev["check"]
        rounds = {"seed": [0, 0], "challenger": [v, g]}
        rounds["guarded"] = rounds[winner]
        for method, entry in test.items():
            fields(entry, ("rounds", "summary", "vs_seed", "validation_transfer"))
            require(entry["rounds"] == rounds[method], "Incorrect evaluation rounds")
            s = profile(entry["summary"], 72, PRIMARY)
            change(entry["vs_seed"], test["seed"]["summary"], s, PRIMARY)
            row = scores[model, method, PRIMARY]
            require(
                same(s["expected_errors"], row["errors"])
                and s["cutoff_tied"] == row["tie_n"]
                and s["cutoff_accepted"] == row["tie_take"],
                "Trace disagrees with risk at k=54",
            )
            transfer = entry["validation_transfer"]
            validated = val["seed" if entry["rounds"] == [0, 0] else "candidate"]
            if validated["expected_errors"] is None:
                require(transfer is None, "Insufficient validation data for cutoff")
                continue
            fields(
                transfer,
                (
                    "threshold",
                    "accept_tied",
                    "expected_answers",
                    "expected_wrong",
                    "coverage",
                    "risk",
                ),
            )
            answers, wrong = transfer["expected_answers"], transfer["expected_wrong"]
            require(integer(transfer["threshold"], -102, 101), "Invalid transfer threshold")
            require(
                same(
                    transfer["accept_tied"], validated["cutoff_accepted"] / validated["cutoff_tied"]
                ),
                "Transfer tie fraction mismatch",
            )
            require(
                0 <= wrong <= answers <= row["eligible"]
                and same(transfer["coverage"], answers / 72),
                "Invalid transfer counts",
            )
            require(
                same(transfer["risk"], wrong / answers if answers else None),
                "Invalid transfer risk",
            )


def audit(directory):
    directory = Path(directory)
    rows, scores = risk_rows(text(directory, "paired_risk.csv"))
    deltas = delta_rows(text(directory, "paired_deltas.csv"), scores)
    trace = json.loads(
        text(directory, "paired_trajectory.json"),
        object_pairs_hook=json_fields,
        parse_constant=invalid_constant,
    )
    trajectory(trace, scores)
    svg = text(directory, "paired_risk.svg")
    require(not re.search(r"<!DOCTYPE|<!ENTITY", svg, re.IGNORECASE), "Unexpected SVG declaration")
    root = ElementTree.fromstring(svg)
    namespace = "{http://www.w3.org/2000/svg}"
    require(root.tag == namespace + "svg" and root.get("role") == "img", "Invalid SVG root")
    require(
        all(root.find(namespace + tag) is not None for tag in ("title", "desc")),
        "SVG missing accessible title or description",
    )
    require(svg == render(rows), "SVG does not reproduce from the risk table")
    return len(rows), deltas


if __name__ == "__main__":
    counts = audit(Path(__file__).resolve().parents[1] / "reports")
    print(f"Audited {counts[0]} risk rows, {counts[1]} paired deltas, policy selection and SVG.")
