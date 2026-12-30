"""Immutable prompts, two separate readings, model-specific development and rollback."""

import json
import re
from collections import defaultdict

from .core import check, dumps
from .dual_io import HOME, STAGES, cohort, fetch, frozen, parse, prompt
from .matched import summarize

ROUNDS = (1, 2, 3)


def combine(template, v, g):
    """For each view use only the independent G reply to the opposite orientation."""
    cells = {(r["block"], r["condition"]): r["id"] for r in template}
    ids = {r["id"] for r in template}
    check(len(ids) == len(cells) == len(template) and ids == v.keys() == g.keys(), "unaligned")
    result = []
    for r in template:
        i = r["id"]
        j = cells[r["block"], {"ab": "ba", "ba": "ab"}[r["condition"]]]
        side, strength = v[i]
        other, support = g[j]
        agreement = side != other and "INVALID" not in (side, other)
        score = (1 + support) * (1 if agreement else -1)
        result.append(
            {
                **{k: r[k] for k in ("id", "block", "model", "condition", "gold")},
                "pred": side,
                "strength": strength,
                "other": other,
                "support": support,
                "score": score if other != "INVALID" else -102,
                "agrees": int(agreement),
                "swap": int(side != v[j][0] and "INVALID" not in (side, v[j][0])),
            }
        )
    return result


def reads(part, model, policies):
    data = [dict(r, model=model) for r in cohort(part)]
    tables = {}
    for (stage, i), policy in policies.items():
        text = prompt(stage, policy)
        tables[stage, i] = {
            r["id"]: parse(fetch(model, text, r["meta"]["sha256"])["output"]) for r in data
        }

    def get(vision, gate):
        return combine(data, tables["vision", vision], tables["check", gate])

    return get


def before_after(prior, rows, k=18):
    a = {r["id"]: r for r in prior}
    b = {r["id"]: r for r in rows}
    check(a.keys() == b.keys() and all(a[i]["gold"] == b[i]["gold"] for i in a), "alignment")
    wa, wb = (summarize(records, k)["weights"] for records in (prior, rows))
    correct_a = {i for i in a if a[i]["gold"] == a[i]["pred"]}
    correct_b = {i for i in b if b[i]["gold"] == b[i]["pred"]}
    change = {"corrected": len(correct_b - correct_a), "regressed": len(correct_a - correct_b)}
    if wa and wb:
        # Each is marginal change in expected retained mass for the same view.
        change.update(
            {
                "more_wrong_retained": round(
                    sum(
                        max(0, wb[i] - (wa[i] if i not in correct_a else 0))
                        for i in sorted(b)
                        if i not in correct_b
                    ),
                    6,
                ),
                "correct_mass_lost": round(
                    sum(
                        max(0, wa[i] - (wb[i] if i in correct_b else 0)) for i in sorted(correct_a)
                    ),
                    6,
                ),
            }
        )
    return change


def profile(rows, k=18):
    check(len({r["model"] for r in rows}) == 1, "mixed model")
    groups = defaultdict(list)
    for r in rows:
        groups[r["block"]].append(r)
    check(all(len(z) == 2 for z in groups.values()), "expected two views")
    s = summarize(rows, k)
    ok = [r["pred"] == r["gold"] for r in rows]
    wrong = len(rows) - sum(ok)
    return {
        "views": len(rows),
        "correct": sum(ok),
        "failures": wrong,
        "both_wrong": sum(all(r["pred"] != r["gold"] for r in z) for z in groups.values()),
        "same_screen_side": sum(z[0]["pred"] == z[1]["pred"] != "INVALID" for z in groups.values()),
        "invalid": sum(r[key] == "INVALID" for r in rows for key in ("pred", "other")),
        "agree_on_wrong": sum(r["agrees"] for r, c in zip(rows, ok) if not c),
        "agree_on_correct": sum(r["agrees"] for r, c in zip(rows, ok) if c),
        "retained": k,
        "expected_errors": s["errors"],
        "expected_correct_deferred": sum(ok) - (k - s["errors"])
        if s["errors"] is not None
        else None,
        "cutoff_tied": s["tie_n"],
        "cutoff_accepted": s["tie_take"],
    }


def feedback(get, upto):
    result = []
    for i in range(upto + 1):
        rows = get(i, i)
        record = {"round": i, **profile(rows)}
        if i:
            record["vs_seed"] = before_after(get(0, 0), rows)
            record["vs_previous"] = before_after(get(i - 1, i - 1), rows)
        result.append(record)
    return result


def editor_text(history, policies):
    i = len(history)
    check(i in ROUNDS, "round outside schedule")
    allowed = {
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
        "round",
    }
    for entry in history:
        for k, value in entry.items():
            if k in ("vs_seed", "vs_previous"):
                check(
                    set(value)
                    <= {"corrected", "regressed", "more_wrong_retained", "correct_mass_lost"}
                    and all(type(v) in (int, float) for v in value.values()),
                    "unexpected details",
                )
            else:
                check(
                    k in allowed and (type(value) in (int, float) or value is None),
                    "unexpected details",
                )
    prior = {stage: policies[stage, i - 1] for stage in STAGES}
    return (
        "Edit your own two independent roles for a non-clinical image comparison benchmark. "
        "No tools, lookup, delegation, code, reasoning trace, or patient information. "
        "Each role sees a pair of same-scale axial FLAIR slices. The goal is larger total area of "
        "white matter hyperintensities (WMH), not diagnosis. The output format is fixed externally: "
        "a forced side and integer evidence strength, 0 indistinguishable, 50 moderate, 100 unmistakable. "
        "Role vision proposes the direction. Improve its full-coverage accuracy while protecting "
        "correct answers from regressions. Role check independently reads the reverse display, blind "
        "to vision. It cannot change the proposed answer. Its evidence strength ranks accepted items: "
        "agreement ranks above disagreement, stronger agreement ranks higher and stronger disagreement "
        "lower. The selector keeps the top 18 of 24 views. A cutoff tie is averaged. "
        "Make strong agreement less likely on visually unreliable choices. Avoid blanket uncertainty. "
        "Each role must stand alone. The reader has no metadata, reference, prior response, or tools. "
        "The same image pair occurs twice in reversed order. Both wrong means consistently choosing "
        "the wrong slice. Same screen side reveals failure to follow an exchanged panel. "
        "The history is pooled over twelve development participants for your reader only. "
        "Treat any worsening as a regression signal. Do not infer specific causes from totals. "
        "Revise BOTH the prompt and the operational skill for each role with a concrete visual check. "
        "Use distinct role texts. Do not encode the data, numbers of cases, scores, order, side "
        "preferences, IDs, sites or model names. Do not change the response format, use UNKNOWN, "
        "force a constant strength, or ask for reasoning. "
        "Return only a JSON object with exactly these keys and English string values inside the roles: "
        '{"vision":{"prompt":"objective","skill":"trigger and action"},'
        '"check":{"prompt":"objective","skill":"trigger and action"}}. '
        "Each prompt should be 10 to 45 words. Each skill should be 25 to 105 words. "
        f"This is edit {i} of 3. Current policy: "
        + dumps(prior)
        + "\nDevelopment aggregates: "
        + dumps(history)
    )


def decode(text, policies):
    obj = json.loads(re.sub(r"^\x60\x60\x60(?:json)?\s*|\s*\x60\x60\x60$", "", text.strip()))
    check(set(obj) == set(STAGES), "stage keys")
    seen = {prompt(stage, policy) for (stage, _), policy in policies.items()}
    for stage in STAGES:
        policy = obj[stage]
        check(
            isinstance(policy, dict) and all(isinstance(v, str) for v in policy.values()),
            "bad role",
        )
        rendered = prompt(stage, policy)
        check(rendered not in seen, "repeated policy")
        seen.add(rendered)
        for name, value in policy.items():
            check(
                isinstance(value, str) and 4 <= len(value.split()) <= 165 and len(value) < 1600,
                "length",
            )
            check(
                value.strip() != policies[stage, len(policies) // 2 - 1][name].strip(),
                "unchanged field",
            )
            check(
                not re.search(
                    r"UNKNOWN|wmh_|[\x00-\x1f]|https?:|/Users/|Utrecht|Amsterdam|Singapore|gpt-|\b(?:astra|sol)\b|\b(?:development|training|validation) (?:set|scores?)\b",
                    value,
                    re.IGNORECASE,
                ),
                "forbidden policy text",
            )
    return obj


def revision(model, policies, index, live=False):
    check(len(policies) == 2 * index, "editor ancestry")
    get = reads("dev", model, policies)
    history = feedback(get, index - 1)
    text = editor_text(history, policies)
    reply = fetch(model, text, live=live)
    obj = decode(reply["output"], policies)
    entry = {
        "model": model,
        "round": index,
        "key": reply["key"],
        "output_sha256": reply["output_sha256"],
        "history": history,
        "roles": obj,
    }
    frozen(HOME / "edits" / model / f"round-{index}.json", entry, live)
    return obj


def select(get):
    vision = []
    for i in ROUNDS:
        rows = get(i, i)
        s = profile(rows)
        v = (s["failures"], s["both_wrong"], before_after(get(0, 0), rows)["regressed"], i)
        vision.append(v)
    v = min(vision)[-1]
    gates = []
    for j in ROUNDS:
        rows = get(v, j)
        errors = summarize(rows, 18)["errors"]
        other = [summarize(rows, k)["risk"] for k in (12, 16, 20)]
        gates.append(
            (errors if errors is not None else 25, sum(r if r is not None else 2 for r in other), j)
        )
    # Collapse machine differences between mathematically identical fractional ties.
    g = min(gates, key=lambda t: (round(t[0], 12), round(t[1], 12), t[2]))[-1]
    return {
        "vision": v,
        "check": g,
        "vision_order": [list(x) for x in vision],
        "check_order": [list(x) for x in gates],
        "trajectory": feedback(get, 3),
        "candidate": profile(get(v, g)),
    }


def guard(seed, candidate):
    a, b = profile(seed), profile(candidate)
    checks = {
        "well_formed": b["invalid"] == 0,
        "direction_floor": b["correct"] >= a["correct"] - 1,
        "error_reduction": b["expected_errors"] is not None
        and a["expected_errors"] is not None
        and a["expected_errors"] - b["expected_errors"] >= 1 - 1e-10,
    }
    return {
        "seed": a,
        "candidate": b,
        "changes": before_after(seed, candidate),
        "checks": checks,
        "promoted": all(checks.values()),
    }
