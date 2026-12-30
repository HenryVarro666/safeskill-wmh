"""Read frozen test replies for matched coverage comparisons. No new inference."""

from . import revise
from .core import check
from .gates import _orient, _validate

_METHODS = ("baseline", "cue", "direct2", "safe2")
_FIELDS = ("id", "block", "model", "condition", "lang", "gold", "pred")


def _support(block, condition):
    """Count support for this English prediction in common AB coordinates."""
    votes = {cell: _orient(row["pred"], cell[1]) for cell, row in block.items()}
    side = votes["en", condition]
    if side not in ("LEFT", "RIGHT"):
        return 0, 0
    other = "ba" if condition == "ab" else "ab"
    return int(votes["en", other] == side), sum(v == side for v in votes.values())


def load(model):
    """Return 72 English items per method. Tied scores are left for random thinning.

    The two agreement rankings preserve each baseline decision, including
    abstentions. Four-view support includes the target prediction itself.
    Gold is copied solely for downstream evaluation.
    """
    result = {}
    for method in _METHODS:
        rows = [r for r in revise.observed(method, "test") if r["model"] == model]
        _, blocks = _validate(rows)
        check(len(blocks) == 36, "Expected 36 test subjects")
        for r in rows:
            check(r["split"] == "test" and r["method"] == method, "Wrong split or method")
            check(r["id"] == f"{r['block']}_{r['condition']}_{r['lang']}", "Mismatched view")
        english = [
            {**{key: row[key] for key in _FIELDS}, "score": 0}
            for row in sorted(rows, key=lambda r: r["id"])
            if row["lang"] == "en"
        ]
        result["old_" + method] = english
        if method == "baseline":
            baseline = blocks
        else:
            check(blocks.keys() == baseline.keys(), "Mismatched test subjects")

    result["old_swap"] = []
    result["old_votes"] = []
    for row in result["old_baseline"]:
        swap, votes = _support(baseline[row["block"]], row["condition"])
        result["old_swap"].append({**row, "score": swap})
        result["old_votes"].append({**row, "score": votes})
    return result
