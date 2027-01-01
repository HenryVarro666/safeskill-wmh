"""Build the private Study 08 review page beside its images directory."""

import json
import math
import re
from pathlib import Path

from .core import MODELS, check

_ROLES = ("v", "base", "edit", "context")
_SCORES = ("v_score", "base_score", "edit_score", "stability", "context_score", "boundary")
_WEIGHTS = ("keep_base", "keep_edit", "keep_context")
_SIDES = ("LEFT", "RIGHT")


def _reading(item, gold):
    check(all(item[k] in (*_SIDES, "INVALID") for k in _ROLES), "invalid direction")
    check(all(type(item[k]) is int and 0 <= item[k] <= 100 for k in _SCORES), "invalid score")
    check(all(0 <= item[k] <= 1 for k in _WEIGHTS), "invalid weight")
    old, new = item["keep_edit"], item["keep_context"]
    previous = all(item[k] in _SIDES and item[k] != gold for k in _ROLES[:3])
    answer = item["context"]
    flags = {
        "triple": previous,
        "still": previous and answer == item["v"],
        "corrected": previous and answer == gold,
        "right": answer == gold,
        "wrong": answer in _SIDES and answer != gold,
        "invalid": answer == "INVALID",
        "kept": new > 0,
        "full": new == 1,
        "partial": 0 < new < 1,
        "deferred": new == 0,
        "less": new < old,
        "more": new > old,
        "same": new == old,
        "removed": old > 0 and new == 0,
        "added": old == 0 and new > 0,
    }
    return {
        **{k: item[k] for k in (*_ROLES, *_SCORES)},
        **{k: float(item[k]) for k in _WEIGHTS},
        "flags": [name for name, value in flags.items() if value],
    }


def build(rows) -> str:
    """Keep directions in first-read coordinates. The page exchanges image columns."""
    check(len(rows) == 16, "expected 16 cases")
    items = {}
    for row in rows:
        n, image, gold = row["number"], row["image"], row["gold"]
        check(type(n) is int and n >= 0 and n not in items, "invalid or duplicate case number")
        check(re.fullmatch(r"images/[0-9a-fA-F]{20}\.png", image), "invalid context image path")
        left, right = row["left_mm2"], row["right_mm2"]
        check(all(math.isfinite(a) and a > 0 for a in (left, right)), "invalid area")
        check(left != right and gold == ("LEFT" if left > right else "RIGHT"), "incorrect gold")
        check(set(row["readings"]) == set(MODELS), "missing or unexpected model")
        items[n] = {
            "number": n,
            "image": image,
            "gold": gold,
            "left": left,
            "right": right,
            "readings": {m: _reading(row["readings"][m], gold) for m in MODELS},
        }
    payload = json.dumps(
        [MODELS, [items[n] for n in sorted(items)]],
        sort_keys=True,
        ensure_ascii=True,
        allow_nan=False,
        separators=(",", ":"),
    )
    template = Path(__file__).with_name("context.html.in").read_text(encoding="utf-8")
    return template.replace("__CONTEXT_DATA__", payload.replace("<", "\\u003c"))
