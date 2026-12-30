"""Derive abstention and agreement controls from recorded predictions."""

from collections import Counter


_SIDES = ("LEFT", "RIGHT")
_SWAP = {"LEFT": "RIGHT", "RIGHT": "LEFT", "UNKNOWN": "UNKNOWN", "INVALID": "INVALID"}
_CELLS = {(lang, condition) for lang in ("en", "zh") for condition in ("ab", "ba")}
_ALIGNMENT = ("block", "lang", "condition", "split", "model")


def _validate(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty list of prediction records")

    by_id = {}
    blocks = {}
    group = None
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Prediction records must be dictionaries")
        for key in ("id", "block", "split", "model"):
            if not isinstance(row.get(key), str) or not row[key].strip():
                raise ValueError(f"Prediction records require a nonempty {key}")
        cell = row.get("lang"), row.get("condition")
        if not all(isinstance(value, str) for value in cell) or cell not in _CELLS:
            raise ValueError("Invalid language or order")
        if row.get("pred") not in (*_SIDES, "UNKNOWN", "INVALID"):
            raise ValueError("Invalid prediction value")

        row_group = row["split"], row["model"]
        if group is None:
            group = row_group
        if row_group != group:
            raise ValueError("Prediction records must have one split and one model")

        request_id = row["id"]
        if request_id in by_id:
            raise ValueError(f"Duplicate request ID {request_id!r}")
        by_id[request_id] = row
        block = blocks.setdefault(row["block"], {})
        if cell in block:
            raise ValueError(f"Duplicate language/order view in block {row['block']!r}")
        block[cell] = row
    for block_id, block in blocks.items():
        if block.keys() != _CELLS:
            raise ValueError(f"Block {block_id!r} requires all four views")
    return by_id, blocks


def _orient(side, condition):
    """Convert between the request order and the common ab order."""
    return _SWAP[side] if condition == "ba" else side


def derive(baseline, safe):
    """Return five offline comparators in baseline row order.

    Each output preserves baseline metadata and replaces method, pred,
    and kind. Agreement requires valid side votes. The gold label is
    optional and is carried through as metadata when present.
    """
    base_by_id, blocks = _validate(baseline)
    safe_by_id, _ = _validate(safe)
    if base_by_id.keys() != safe_by_id.keys():
        raise ValueError("Baseline and SafeSkill must have identical request IDs")
    for request_id, row in base_by_id.items():
        if any(row[key] != safe_by_id[request_id][key] for key in _ALIGNMENT):
            raise ValueError(f"Mismatched metadata for request {request_id!r}")

    majority = {}
    unanimity = {}
    same_language = {}
    for block_id, block in blocks.items():
        votes = {
            cell: _orient(row["pred"], cell[1])
            for cell, row in block.items()
        }
        counts = Counter(votes.values())
        majority[block_id] = next((side for side in _SIDES if counts[side] >= 3), "UNKNOWN")
        unanimity[block_id] = next((side for side in _SIDES if counts[side] == 4), "UNKNOWN")
        for lang in ("en", "zh"):
            ab, ba = votes[lang, "ab"], votes[lang, "ba"]
            same_language[block_id, lang] = ab if ab in _SIDES and ab == ba else "UNKNOWN"

    result = {method: [] for method in ("swap", "majority", "unanimity", "fallback", "defer")}
    for row in baseline:
        block_id, condition = row["block"], row["condition"]
        majority_pred = _orient(majority[block_id], condition)
        base_pred = row["pred"]
        safe_pred = safe_by_id[row["id"]]["pred"]
        predictions = {
            "swap": _orient(same_language[block_id, row["lang"]], condition),
            "majority": majority_pred,
            "unanimity": _orient(unanimity[block_id], condition),
            "fallback": base_pred if base_pred in _SIDES and base_pred == safe_pred else majority_pred,
            "defer": "UNKNOWN",
        }
        for method, pred in predictions.items():
            result[method].append({**row, "method": method, "pred": pred, "kind": "derived"})
    return result
