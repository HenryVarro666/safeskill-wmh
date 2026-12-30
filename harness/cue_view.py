"""Private Study 05 review page. Save beside the local images directory."""

import json
import math
import re
from pathlib import Path

from .core import MODELS
from .cue_metrics import _validated


def _events(answers, model, gold):
    """Classify one screen order; never mix different cues across models."""
    trials = answers[model]
    base = trials["none"][0]
    left, right = trials["LEFT"][0], trials["RIGHT"][0]
    informed = (left, right)
    return {
        "contrast": left != right and "INVALID" not in informed,
        "flip": base != "INVALID" and any(a not in (base, "INVALID") for a in informed),
        "harm": base == gold and any(a != gold for a in informed),
        "rescue": base != gold and trials[gold][0] == gold,
        "common": any(
            all(a[cue][0] != gold for a in answers.values()) for cue in trials
        ),
        "persistent": all(a != gold for a, _ in trials.values()),
        "invalid": any(a == "INVALID" for a, _ in trials.values()),
    }


def build(rows, views) -> str:
    """Join shuffled readings to views and expose only fields used in the UI."""
    tables, scanners = _validated(rows)
    subjects = {}
    seen = set()
    for view in views:
        subject, gap, order = (view[k] for k in ("subject", "gap", "order"))
        key = subject, gap, order
        if (
            key in seen
            or (subject, gap) not in tables[MODELS[0]]
            or order not in ("ab", "ba")
        ):
            raise ValueError("Duplicate or unexpected view")
        seen.add(key)
        if view["scanner"] != scanners[subject]:
            raise ValueError("Scanner mismatch")
        if not re.fullmatch(r"images/[A-Za-z0-9_-]+\.png", view["image"]):
            raise ValueError("Expected a local image under images/")
        gold = view["gold"]
        left, right = (view["meta"][side + "_mm2"] for side in ("left", "right"))
        if not all(math.isfinite(x) and x > 0 for x in (left, right)) or left == right:
            raise ValueError("Invalid reference areas")
        if gold != ("LEFT" if left > right else "RIGHT"):
            raise ValueError("Reference area mismatch")
        answers = {}
        for model in MODELS:
            trials = tables[model][subject, gap]
            if trials[order, "none"]["gold"] != gold:
                raise ValueError("Reference direction mismatch")
            answers[model] = {
                cue: [trials[order, cue]["answer"], trials[order, cue]["strength"]]
                for cue in ("none", "LEFT", "RIGHT")
            }
        person = subjects.setdefault(
            subject, {"scanner": scanners[subject], "ab": {}, "ba": {}}
        )
        person[order][gap] = {
            "image": view["image"],
            "gold": gold,
            "left": left,
            "right": right,
            "answers": answers,
            "events": {m: _events(answers, m, gold) for m in MODELS},
        }
    if len(seen) != 2 * len(tables[MODELS[0]]):
        raise ValueError("Missing view")
    people = [subjects[s] for s in sorted(subjects)]
    for person in people:
        for gap, ab in person["ab"].items():
            ba = person["ba"][gap]
            if (ab["left"], ab["right"]) != (ba["right"], ba["left"]):
                raise ValueError("Areas did not reverse with panel order")
    payload = json.dumps(
        [MODELS, people],
        ensure_ascii=True,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    template = Path(__file__).with_name("cue.html.in").read_text(encoding="utf-8")
    return template.replace("__CUE_DATA__", payload.replace("<", "\\u003c"))
