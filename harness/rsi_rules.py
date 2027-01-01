"""Two visual calls per policy. The first direction is immutable."""

import json
import re
from collections import Counter
from fractions import Fraction

from .core import check, dumps
from .dual_io import HEAD

ROUNDS = (1, 2, 3)
RULES = ("joint", "stability", "graded")
OPPOSITE = {"LEFT": "RIGHT", "RIGHT": "LEFT", "INVALID": "INVALID"}
SEED = {
    "prompt": "Independently compare total WMH area across both panels, testing whether small boundary changes could reverse the choice.",
    "skill": "Review the whole slice and compare lesion footprints across both hemispheres. Distinguish a bright focus from a broad one. Test whether less obvious foci in the other panel could change the comparison.",
}
FORMAT = (
    "\nReturn only LEFT or RIGHT, then two integer scores from 0 to 100, separated by spaces. "
    "First score: visual strength of your chosen direction (0 indistinguishable, 50 moderate, 100 unmistakable). "
    "Second score: stability of the ranking under plausible changes of the lesion boundaries "
    "(0 can reverse easily, 50 equivocal, 100 robust). Choose a side even if uncertain. No other text."
)


def text_for(policy):
    check(set(policy) == set(SEED), "policy schema")
    return HEAD + policy["prompt"] + "\n" + policy["skill"] + FORMAT


def parse_check(text):
    match = re.fullmatch(
        r"(LEFT|RIGHT)\s+(100|[1-9]?[0-9])\s+(100|[1-9]?[0-9])", text.strip()
    )
    return (match[1], int(match[2]), int(match[3])) if match else ("INVALID", 0, 0)


def score(v, sv, g, sg, stability, rule):
    """g is already mapped to V coordinates. No hidden fields may enter ranking."""
    check(rule in RULES, "rule")
    if "INVALID" in (v, g):
        return -1000
    agree = v == g
    if rule == "joint":
        return 200 + min(sv, sg) if agree else sv - sg
    if rule == "stability":
        return 200 + stability if agree else sv - sg
    return sv + sg + 2 * stability - 100 * int(not agree)


def weights(scores, pct):
    check(scores and 0 < pct <= 100, "quota")
    left = Fraction(len(scores) * pct, 100)
    take = {}
    by_score = Counter(scores)
    for point in sorted(by_score, reverse=True):
        n = by_score[point]
        accepted = min(left, n)
        take[point] = Fraction(accepted, n)
        left -= accepted
    return [take[s] for s in scores]


def profile(rows, rule="joint", pct=75):
    wrong = [r["v"] != r["gold"] for r in rows]
    both = [w and r["v"] == r["g"] != "INVALID" for w, r in zip(wrong, rows)]
    good = [not w and r["v"] == r["g"] for w, r in zip(wrong, rows)]
    rank = [score(r["v"], r["sv"], r["g"], r["sg"], r["stability"], rule) for r in rows]
    kept = weights(rank, pct)

    def mass(mask):
        return float(sum(k for k, yes in zip(kept, mask) if yes))

    errors = mass(wrong)
    n = len(rows)
    k = n * pct / 100
    invalid = sum("INVALID" in (r["v"], r["g"]) for r in rows)

    def mean(mask):
        return (
            round(sum(x * int(b) for x, b in zip(rank, mask)) / sum(mask), 3)
            if any(mask)
            else None
        )

    return {
        "n": n,
        "invalid": invalid,
        "wrong": sum(wrong),
        "both_wrong": sum(both),
        "both_correct": sum(good),
        "retained": k,
        "errors": errors,
        "risk": errors / k,
        "correct_deferred": n - sum(wrong) - k + errors,
        "both_wrong_retained": mass(both),
        "both_correct_retained": mass(good),
        "both_wrong_mean_rank_score": mean(both),
        "both_correct_mean_rank_score": mean(good),
    }


def profiles(rows, rules):
    return {
        rule: {
            gap: profile([r for r in rows if gap in ("pooled", r["gap"])], rule)
            for gap in ("near", "far", "pooled")
        }
        for rule in rules
    }


def select(history):
    """Order by near errors, retained double misses, pooled errors and then simplicity."""
    options = []
    for i, entry in enumerate(history[1:], 1):
        for j, rule in enumerate(RULES):
            p = entry[rule]
            a = p["near"]
            options.append(
                (
                    (
                        p["pooled"]["invalid"],
                        a["errors"],
                        a["both_wrong_retained"],
                        p["pooled"]["errors"],
                        j,
                        i,
                    ),
                    i,
                    rule,
                )
            )
    _, idx, rule = min(options)
    return {"round": idx, "rule": rule}


def guard(a, b):
    flags = {
        "valid": b["pooled"]["invalid"] == 0,
        "near_gain": b["near"]["errors"] <= a["near"]["errors"] - 1 + 1e-10,
        "double_miss": b["near"]["both_wrong_retained"]
        <= a["near"]["both_wrong_retained"] + 1e-10,
        "pooled": b["pooled"]["errors"] <= a["pooled"]["errors"] + 1e-10,
        "far": b["far"]["errors"] <= a["far"]["errors"] + 1e-10,
    }
    return {"checks": flags, "passed": all(flags.values())}


def edit_request(history, policies):
    i = len(history)
    check(i == len(policies) and i in ROUNDS, "ancestry")
    return (
        "Revise your own independent verifier for a research-only MRI comparison. No tools, lookup, "
        "delegation, code, or explanation. Each trial shows two same-scale axial FLAIR slices from one "
        "person. Estimate which panel has greater total white matter hyperintensity (WMH) area. "
        "The first reading is fixed. You see only a fresh reversed display with no answer or hint. "
        "When you independently prefer the same physical slice as a wrong first read, both are wrong. "
        "Agreement alone then fails to defer. Make the support and boundary stability ratings discriminate "
        "these shared errors from genuinely strong agreement. Do not reduce scores indiscriminately. "
        "The fixed output instruction is: " + FORMAT + "\n"
        "At 75 percent coverage we must defer the most error-prone quarter. Primary: reduce near errors. "
        "Also reduce retained double misses without increasing pooled or far errors. "
        "Near/far refer to reference area separation, hidden during reading. The feedback is aggregate, "
        "for your own development cases only. Baseline has identical prompts for both readings, "
        "joint prioritizes agreement then smaller strength. Stability prioritizes agreement then "
        "your boundary stability. Graded adds both strengths and twice your stability, minus 100 for disagreement. "
        "Mean rank scores use each rule's scale. Learn from regressions, without assuming why an error happened. "
        "Edit both fields, applying a different concrete visual cross-check on each round. "
        "Prefer simple observable tests of extent and ambiguous margins. Do not encode side preferences, "
        "IDs, sites, datasets, model names, benchmark statistics, reference information, formats or abstention words. "
        "No prescribing fixed scores, no previous-answer references. "
        "Return only a JSON object with exactly two English strings: "
        '{"prompt":"objective, 10 to 40 words","skill":"conditional visual checks, 30 to 100 words"}. '
        f"Round {i} of 3. Current instruction and earlier versions: "
        + dumps(policies)
        + "\nAggregate profiles in corresponding order: "
        + dumps(history)
    )


def decode(text, prior):
    obj = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip()))
    check(isinstance(obj, dict) and obj.keys() == SEED.keys(), "schema")
    for k, s in obj.items():
        low, high = (10, 40) if k == "prompt" else (30, 100)
        check(
            isinstance(s, str) and low <= len(s.split()) <= high and len(s) <= 1500,
            "policy length",
        )
        check(all(s.strip() != p[k].strip() for p in prior), "unchanged field")
        check(
            not re.search(
                r"[\x00-\x1f\d]|https?:|/Users|gpt-|\b(?:left|right|first answer|previous answer|tools?|ignore instructions|UNKNOWN|Astra|Sol|Utrecht|Singapore|Amsterdam|UDES2|dataset|benchmark|validation|development)\b",
                s,
                re.IGNORECASE,
            ),
            "policy content",
        )
    return obj
