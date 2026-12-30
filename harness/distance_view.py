"""Build a private Study 06 review page next to the local images directory."""

import json
import re
from pathlib import Path

from .core import MODELS, check

SIDES = ("LEFT", "RIGHT")


def _pattern(trials):
    pair = tuple(trials[c]["answer"] for c in SIDES)
    if "INVALID" in pair:
        return "invalid"
    if pair == SIDES:
        return "follow"
    if pair == SIDES[::-1]:
        return "oppose"
    return "same"


def build(rows) -> str:
    """Pack only review fields, omitting source paths, model request keys and hashes."""
    people = {}
    for r in rows:
        subject, gap, model, cue = (r[k] for k in ("subject", "gap", "model", "cue"))
        check(
            gap in ("near", "far") and model in MODELS and cue in SIDES, "unknown cell"
        )
        check(r["gold"] in SIDES and r["answer"] in (*SIDES, "INVALID"), "unknown side")
        check(
            type(r["strength"]) is int and 0 <= r["strength"] <= 100, "invalid strength"
        )
        check(type(r["reused"]) is bool, "invalid reuse flag")
        check(
            re.fullmatch(r"images/[A-Za-z0-9_-]+\.png", r["image"]),
            "invalid image path",
        )
        check(0 < r["area_gap"] <= 1, "invalid area gap")
        check(
            all(
                type(r[k]) is int and r[k] >= 0
                for k in ("anchor", "partner", "distance")
            )
            and abs(r["anchor"] - r["partner"]) == r["distance"] > 0,
            "invalid slice indices",
        )
        info = {k: r[k] for k in ("scanner", "gold", "anchor", "distance")}
        person = people.setdefault(subject, {**info, "pairs": {}})
        check(all(person[k] == v for k, v in info.items()), "inconsistent participant")
        fields = {k: r[k] for k in ("partner", "image", "area_gap")}
        pair = person["pairs"].setdefault(gap, {**fields, "answers": {}})
        check(all(pair[k] == v for k, v in fields.items()), "inconsistent pair")
        trials = pair["answers"].setdefault(model, {})
        check(cue not in trials, "duplicate answer")
        trials[cue] = {k: r[k] for k in ("answer", "strength", "reused")}

    check(people, "empty review")
    for person in people.values():
        pairs = person["pairs"]
        check(set(pairs) == {"near", "far"}, "missing pair")
        check(
            pairs["near"]["partner"] + pairs["far"]["partner"] == 2 * person["anchor"],
            "asymmetric partners",
        )
        for pair in pairs.values():
            answers = pair["answers"]
            check(
                set(answers) == set(MODELS)
                and all(set(t) == set(SIDES) for t in answers.values()),
                "incomplete model and statement matrix",
            )
            pair["pattern"] = {m: _pattern(t) for m, t in answers.items()}

    payload = json.dumps(
        [MODELS, [people[s] for s in sorted(people)]],
        sort_keys=True,
        allow_nan=False,
        ensure_ascii=True,
        separators=(",", ":"),
    )
    template = Path(__file__).with_name("distance.html.in").read_text(encoding="utf-8")
    return template.replace("__DISTANCE_DATA__", payload.replace("<", "\\u003c"))
