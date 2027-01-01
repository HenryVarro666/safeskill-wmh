"""Generate the private Study 07 review page alongside the udes directory."""

import json
import math
import re
from pathlib import Path

from .core import MODELS, check


def _reading(row):
    """Classify expected retention changes without turning fractional ties into draws."""
    v, base, edit = (row[k] for k in ("v", "base", "edit"))
    valid = ("LEFT", "RIGHT")
    check(all(side in (*valid, "INVALID") for side in (v, base, edit)), "bad direction")
    scores = ("v_score", "base_score", "edit_score", "stability")
    check(all(type(row[k]) is int and 0 <= row[k] <= 100 for k in scores), "bad score")
    old, new = row["keep_base"], row["keep_edit"]
    check(all(0 <= w <= 1 for w in (old, new)), "bad retention weight")
    correct = v == row["gold"]
    wrong = not correct
    old_double = wrong and v in valid and base == v and old > 0
    new_double = wrong and v in valid and edit == v and new > 0
    change = new - old
    flags = {
        "old": old_double,
        "new": new_double,
        "both": old_double and new_double,
        "avoid": wrong and change < 0,
        "reject": wrong and old > 0 and new == 0,
        "rescue": correct and change > 0,
        "regress": (wrong and change > 0) or (correct and change < 0),
        "added": wrong and change > 0,
        "lost": correct and change < 0,
        "tie": any(0 < w < 1 for w in (old, new)),
        "invalid": "INVALID" in (v, base, edit),
    }
    return {
        **{k: row[k] for k in ("v", "base", "edit", *scores)},
        "keep_base": float(old),
        "keep_edit": float(new),
        "events": [k for k, value in flags.items() if value],
    }


def build(rows) -> str:
    """Join models on the same displayed image. Directions already use V coordinates."""
    subjects = {}
    for row in rows:
        model, gap, order = (row[k] for k in ("model", "gap", "order"))
        check(
            model in MODELS and gap in ("near", "far") and order in ("ab", "ba"),
            "bad cell",
        )
        check(re.fullmatch(r"udes/images/[a-fA-F0-9]+\.png", row["image"]), "bad image")
        left, right = row["left_mm2"], row["right_mm2"]
        check(all(math.isfinite(x) and x > 0 for x in (left, right)), "bad area")
        check(
            left != right and row["gold"] == ("LEFT" if left > right else "RIGHT"),
            "bad gold",
        )
        person = subjects.setdefault(
            row["subject"], {"scanner": row["scanner"], "pairs": {}}
        )
        check(person["scanner"] == row["scanner"], "scanner mismatch")
        pairs = person["pairs"].setdefault(gap, {})
        fields = {k: row[k] for k in ("image", "gold", "left_mm2", "right_mm2")}
        view = pairs.setdefault(order, {**fields, "readings": {}})
        check(
            all(view[k] == v for k, v in fields.items()),
            "inconsistent pair across models",
        )
        check(model not in view["readings"], "duplicate reading")
        view["readings"][model] = _reading(row)

    check(subjects, "empty review")
    for person in subjects.values():
        check("near" in person["pairs"], "missing near pair")
        for pairs in person["pairs"].values():
            for view in pairs.values():
                check(set(view["readings"]) == set(MODELS), "missing model")
            if len(pairs) == 2:
                a, b = pairs["ab"], pairs["ba"]
                check(
                    (a["left_mm2"], a["right_mm2"]) == (b["right_mm2"], b["left_mm2"]),
                    "mismatched order reversal",
                )
    payload = json.dumps(
        [MODELS, [subjects[s] for s in sorted(subjects)]],
        sort_keys=True,
        ensure_ascii=True,
        allow_nan=False,
        separators=(",", ":"),
    )
    template = Path(__file__).with_name("rsi.html.in").read_text(encoding="utf-8")
    return template.replace("__RSI_DATA__", payload.replace("<", "\\u003c"))
