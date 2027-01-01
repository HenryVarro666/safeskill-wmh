"""Study 08. A fixed first direction, no privileged agreement tier in any new rule."""

from .core import check, dumps
from .rsi_rules import decode, weights

RULES = ("signed", "boundary", "strength")
SEED = {
    "prompt": "Compare total WMH extent on the two target slices and test whether uncertain borders can alter the ranking.",
    "skill": "Sum lesion footprints across both hemispheres. If neighboring slices are available, use them to check continuity and partial volume. Exclude the area on neighboring slices from the estimate. Report uncertainty if reasonable boundary changes could reverse the comparison.",
}
HEAD = (
    "Non-clinical visual research. Use only this image. No tools, files, delegation, lookup or explanation. "
    "These axial brain MRI FLAIR images are from one person at the same scale. "
    "Which TOP panel has the larger total area of white matter hyperintensities (WMH)? "
    "The two targets occupy the top row. If additional rows are present, each column shows "
    "the corresponding target's immediately inferior and superior slices, in that order. "
    "Those rows are context only. Some planes can repeat. Count WMH area on each target alone.\n"
)
TAIL = (
    "\nReturn exactly LEFT or RIGHT followed by two integers from 0 to 100, separated by spaces. "
    "The first integer rates visual support for your direction (0 indistinguishable, 100 unmistakable). "
    "The second rates boundary uncertainty (0 negligible, 100 plausible changes can easily reverse the rank). "
    "Choose a side even if uncertain. No other text."
)


def prompt(p):
    return HEAD + p["prompt"] + "\n" + p["skill"] + TAIL


def editor(history, policies):
    check(1 <= len(history) <= 3 and len(history) == len(policies), "editor ancestry")
    return (
        "Improve your own blinded MRI verification instructions for a research benchmark. "
        "No tools, files, code, external lookup or delegation. Edit both prompt and skill. "
        "The fixed opening and closing are: "
        + HEAD
        + TAIL
        + "\nThe selector answers or withholds a separate, fixed first reading. "
        "A double miss means both old reads preferred the same wrong slice. Repeated errors can look confident. "
        "Give a concrete new visual check to reduce those errors, using only target anatomy and optional adjacent "
        "slices. Make the skill usable when the two targets are shown alone. Distinguish uncertainty in the "
        "boundaries from confidence in a visible hotspot. Use uncertainty to flag fragile judgments. "
        "Do not prescribe scores, sides, IDs, reference answers, benchmarks or statistics. "
        "At 75 percent coverage prioritize fewer retained errors and fewer original double misses retained. "
        "Then consider mean risk at 50, 75 and 90 percent. Only your development aggregates follow. "
        "Baseline repeats the same instructions and favors agreement. New rankings use first strength s, "
        "new strength t and new uncertainty u. Signed uses s plus t if agreeing or minus t if disagreeing, "
        "then subtracts u. Boundary uses s minus twice u. Strength uses s plus t minus twice u. "
        "Higher rank is kept. Baseline uncertainty is a proxy, 100 minus check strength. The seed is a starting brief. The initial baseline uses no extra planes. "
        "Return only a JSON object with exactly two English strings. No digits, fixed side names, line breaks, "
        "model names, output instructions or abstention words in either field. "
        '{"prompt":"an objective of 12 to 38 words","skill":"a specific procedure of 35 to 90 words"}. '
        f"Round {len(history)} of three. Prior instructions: "
        + dumps(policies)
        + "\nFeedback: "
        + dumps(history)
    )


def validate(text, prior):
    return decode(text, prior)


def score(v, s, g, t, u, rule):
    check(rule in RULES, "unknown rule")
    if "INVALID" in (v, g):
        return -1000
    check(all(type(x) is int and 0 <= x <= 100 for x in (s, t, u)), "score bounds")
    if rule == "signed":
        return s + (t if v == g else -t) - u
    if rule == "boundary":
        return s - 2 * u
    return s + t - 2 * u


def profile(rows):
    bad = [r["v"] != r["gold"] for r in rows]
    old = [w and r["base"] == r["v"] != "INVALID" for w, r in zip(bad, rows)]
    shared = [w and r["g"] == r["v"] != "INVALID" for w, r in zip(bad, rows)]
    errors = {}
    for pct in (50, 75, 90):
        ww = weights([r["score"] for r in rows], pct)
        errors[pct] = sum(w for w, miss in zip(ww, bad) if miss)
        if pct == 75:
            keep = ww

    def mass(mask):
        return float(sum(w for w, yes in zip(keep, mask) if yes))

    def mean(flag):
        u = [r["u"] for r, w in zip(rows, bad) if w == flag and r["g"] != "INVALID"]
        return round(sum(u) / len(u), 3) if u else None

    return {
        "n": len(rows),
        "first_errors": sum(bad),
        "invalid": sum("INVALID" in (r["v"], r["g"]) for r in rows),
        "errors": float(errors[75]),
        "old_double": sum(old),
        "old_kept": mass(old),
        "double": sum(shared),
        "double_kept": mass(shared),
        "mean_risk": float(
            sum(e * 100 / (len(rows) * p) for p, e in errors.items()) / 3
        ),
        "uncertainty_on_first_errors": mean(True),
        "uncertainty_on_first_correct": mean(False),
    }


def select(history):
    check(len(history) == 4, "need three revisions")
    options = []
    for i in (1, 2, 3):
        for j, rule in enumerate(RULES):
            p = history[i][rule]
            options.append(
                (p["invalid"], p["errors"], p["old_kept"], p["mean_risk"], j, i)
            )
    *_, j, i = min(options)
    return {"round": i, "rule": RULES[j]}


def guard(base, chosen):
    flags = {
        "valid": chosen["invalid"] == 0,
        "gain": chosen["errors"] <= base["errors"] - 1 + 1e-10,
        "original_misses": chosen["old_kept"] <= base["old_kept"] + 1e-10,
        "mean_risk": chosen["mean_risk"] <= base["mean_risk"] + 1e-10,
    }
    return {"passed": all(flags.values()), "checks": flags}
