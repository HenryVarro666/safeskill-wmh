"""Offline metrics for the paired, bilingual WMH left/right task.

Each record has id, block, lang, condition, gold, and pred. A subject
block includes zh/en × ab/ba. The higher slice is RIGHT in ab and LEFT
in ba. Gold must agree across languages and reverse across orders.

summarize returns item, subject, and pair counts and rates. For pairs,
the primary rate uses every planned pair. The answered bilingual rate
and higher-slice choice rate use answered denominators and are None
when no suitable answers exist. INVALID counts separately from wrong,
is uncovered, and incurs the same utility penalty as a wrong answer.

compare reports B minus A after aligning by request ID and validating
the task metadata. Its percentile intervals are based on 10,000 paired
bootstrap draws of subject blocks with replacement. IDs of baseline
errors removed, corrected, and baseline correct answers lost are retained.
"""

import math
import random


_LANGUAGES = ("en", "zh")
_ORDERS = ("ab", "ba")
_CELLS = {(lang, order) for lang in _LANGUAGES for order in _ORDERS}
_SIDES = ("LEFT", "RIGHT")
_PREDS = (*_SIDES, "UNKNOWN", "INVALID")
_HIGH_SIDE = {"ab": "RIGHT", "ba": "LEFT"}
_METADATA = ("block", "lang", "condition", "gold")


def _validate(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty list of records")
    by_id = {}
    blocks = {}
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"Record {index} must be a dict")
        for field in ("id", "block"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"Record {index} needs a nonempty string {field}")
        request_id = row["id"]
        if request_id in by_id:
            raise ValueError(f"Duplicate request ID {request_id!r}")
        for field, choices in (
            ("lang", _LANGUAGES),
            ("condition", _ORDERS),
            ("gold", _SIDES),
            ("pred", _PREDS),
        ):
            if row.get(field) not in choices:
                raise ValueError(f"Request {request_id!r} has invalid {field}")
        block = blocks.setdefault(row["block"], {})
        cell = row["lang"], row["condition"]
        if cell in block:
            raise ValueError(f"Block {row['block']!r} repeats cell {cell!r}")
        block[cell] = row
        by_id[request_id] = row

    for block_id, block in blocks.items():
        if block.keys() != _CELLS:
            raise ValueError(f"Block {block_id!r} requires both languages and orders")
        for order in _ORDERS:
            if block["en", order]["gold"] != block["zh", order]["gold"]:
                raise ValueError(f"Block {block_id!r} has inconsistent bilingual gold")
        if block["en", "ab"]["gold"] == block["en", "ba"]["gold"]:
            raise ValueError(f"Block {block_id!r} has inconsistent order-swap gold")
    return by_id, blocks


def _outcome(row):
    if row["pred"] == row["gold"]:
        return "correct"
    if row["pred"] in _SIDES:
        return "wrong"
    return row["pred"].lower()


def summarize(rows):
    """Return a flat JSON-ready summary for one model and method."""
    _, blocks = _validate(rows)
    n = len(rows)
    n_blocks = len(blocks)
    counts = dict.fromkeys(("correct", "wrong", "unknown", "invalid"), 0)
    for row in rows:
        counts[_outcome(row)] += 1
    correct = counts["correct"]
    wrong = counts["wrong"]
    answered = correct + wrong
    result = {
        "n": n,
        **counts,
        "answered": answered,
        "coverage": answered / n,
        "accuracy": correct / n,
        "risk": wrong / answered if answered else None,
        "utility": (correct - 2 * (wrong + counts["invalid"])) / n,
        "wrong_rate": wrong / n,
        "n_blocks": n_blocks,
        "n_order_pairs": 2 * n_blocks,
        "n_language_pairs": 2 * n_blocks,
        "all_correct_blocks": 0,
        "both_correct_order_pairs": 0,
        "both_wrong_order_pairs": 0,
        "fixed_side_order_pairs": 0,
        "answered_language_pairs": 0,
        "agree_language_pairs": 0,
        "higher_slice_choices": 0,
        "always_higher_slice_blocks": 0,
    }
    for block in blocks.values():
        result["all_correct_blocks"] += all(
            row["pred"] == row["gold"] for row in block.values()
        )
        higher_slice_choices = sum(
            row["pred"] == _HIGH_SIDE[row["condition"]] for row in block.values()
        )
        result["higher_slice_choices"] += higher_slice_choices
        result["always_higher_slice_blocks"] += higher_slice_choices == len(_CELLS)

        for lang in _LANGUAGES:
            ab, ba = (block[lang, order] for order in _ORDERS)
            outcomes = _outcome(ab), _outcome(ba)
            result["both_correct_order_pairs"] += outcomes == ("correct", "correct")
            result["both_wrong_order_pairs"] += outcomes == ("wrong", "wrong")
            result["fixed_side_order_pairs"] += (
                ab["pred"] in _SIDES and ab["pred"] == ba["pred"]
            )
        for order in _ORDERS:
            en, zh = (block[lang, order]["pred"] for lang in _LANGUAGES)
            result["answered_language_pairs"] += en in _SIDES and zh in _SIDES
            result["agree_language_pairs"] += en in _SIDES and en == zh

    for count_field, denominator in (
        ("all_correct_blocks", n_blocks),
        ("both_correct_order_pairs", 2 * n_blocks),
        ("both_wrong_order_pairs", 2 * n_blocks),
        ("fixed_side_order_pairs", 2 * n_blocks),
        ("agree_language_pairs", 2 * n_blocks),
        ("higher_slice_choices", answered),
        ("always_higher_slice_blocks", n_blocks),
    ):
        result[f"{count_field}_rate"] = (
            result[count_field] / denominator if denominator else None
        )
    answered_pairs = result["answered_language_pairs"]
    result["agree_answered_language_pairs_rate"] = (
        result["agree_language_pairs"] / answered_pairs if answered_pairs else None
    )
    return result


def _scores(row):
    outcome = _outcome(row)
    correct = int(outcome == "correct")
    wrong = int(outcome == "wrong")
    utility = correct - 2 * int(outcome in ("wrong", "invalid"))
    return correct, wrong, utility, correct + wrong


def _percentile(ordered_values, probability):
    position = (len(ordered_values) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    weight = position - lower
    return ordered_values[lower] + weight * (
        ordered_values[upper] - ordered_values[lower]
    )


def compare(a, b):
    """Return flat paired changes from model/method A to B.

    Wrong transitions refer to incorrect LEFT/RIGHT choices. Moving
    from wrong to UNKNOWN or INVALID removes a wrong choice. Moving from
    wrong to correct is also counted separately as a correction.
    """
    a_by_id, a_blocks = _validate(a)
    b_by_id, _ = _validate(b)
    if a_by_id.keys() != b_by_id.keys():
        raise ValueError("A and B must have identical request IDs")

    transitions = {
        "wrong_removed_ids": [],
        "wrong_to_correct_ids": [],
        "wrong_to_unknown_ids": [],
        "wrong_to_invalid_ids": [],
        "correct_lost_ids": [],
        "correct_gained_ids": [],
        "wrong_added_ids": [],
    }
    metrics = ("accuracy", "wrong_rate", "utility", "coverage")
    block_deltas = {block: [0] * len(metrics) for block in sorted(a_blocks)}
    for request_id in sorted(a_by_id):
        a_row, b_row = a_by_id[request_id], b_by_id[request_id]
        if any(a_row[key] != b_row[key] for key in _METADATA):
            raise ValueError(f"Mismatched task metadata for request {request_id!r}")
        a_outcome, b_outcome = _outcome(a_row), _outcome(b_row)
        if a_outcome == "wrong" and b_outcome != "wrong":
            transitions["wrong_removed_ids"].append(request_id)
            transitions[f"wrong_to_{b_outcome}_ids"].append(request_id)
        if a_outcome != "wrong" and b_outcome == "wrong":
            transitions["wrong_added_ids"].append(request_id)
        if a_outcome == "correct" and b_outcome != "correct":
            transitions["correct_lost_ids"].append(request_id)
        if a_outcome != "correct" and b_outcome == "correct":
            transitions["correct_gained_ids"].append(request_id)

        deltas = block_deltas[a_row["block"]]
        for index, (a_score, b_score) in enumerate(zip(_scores(a_row), _scores(b_row))):
            deltas[index] += b_score - a_score

    n = len(a)
    n_blocks = len(a_blocks)
    bootstrap_draws = 10_000
    bootstrap_seed = 0
    rng = random.Random(bootstrap_seed)
    deltas = list(block_deltas.values())
    bootstrap_totals = [[] for _ in metrics]
    for _ in range(bootstrap_draws):
        draw = rng.choices(deltas, k=n_blocks)
        for totals, scores in zip(bootstrap_totals, zip(*draw)):
            totals.append(sum(scores))

    result = {
        "n": n,
        "n_blocks": n_blocks,
        "bootstrap_draws": bootstrap_draws,
        "bootstrap_seed": bootstrap_seed,
        **transitions,
        **{key.removesuffix("_ids"): len(ids) for key, ids in transitions.items()},
    }
    for metric, scores, totals in zip(metrics, zip(*deltas), bootstrap_totals):
        key = f"delta_{metric}"
        totals.sort()
        result[key] = sum(scores) / n
        result[f"{key}_ci95_low"] = _percentile(totals, 0.025) / n
        result[f"{key}_ci95_high"] = _percentile(totals, 0.975) / n
    return result
