"""Matched-coverage selective risk for paired two-view subject blocks."""

from collections import Counter
from hashlib import sha256
from math import isfinite
from random import Random

_SIDES = ("LEFT", "RIGHT")
_PREDICTIONS = (*_SIDES, "UNKNOWN", "INVALID")
_HARD_PREFIX = "20261230|"


def _positive_integer(value, name):
    if type(value) is not int or value < 1:
        raise ValueError(f"{name} must be a positive integer")


def _index(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty list of records")
    by_id = {}
    blocks = Counter()
    for row in rows:
        if not isinstance(row, dict):
            raise TypeError("Each record must be a dictionary")
        request_id, block = row.get("id"), row.get("block")
        if not isinstance(request_id, str) or not request_id.strip():
            raise ValueError("Each record requires a nonempty string id")
        if not isinstance(block, str) or not block.strip():
            raise ValueError("Each record requires a nonempty string block")
        if request_id in by_id:
            raise ValueError(f"Duplicate request id {request_id!r}")
        if row.get("gold") not in _SIDES or row.get("pred") not in _PREDICTIONS:
            raise ValueError(f"Invalid gold or prediction for {request_id!r}")
        score = row.get("score")
        if not (type(score) is int or (type(score) is float and isfinite(score))):
            raise ValueError(f"Expected a finite numeric score for {request_id!r}")
        by_id[request_id] = row
        blocks[block] += 1
    if any(count != 2 for count in blocks.values()):
        raise ValueError("Each block must have exactly two views")
    return by_id, sorted(blocks)


def _hard_order(request_id):
    return sha256((_HARD_PREFIX + request_id).encode("utf-8")).digest(), request_id


def summarize(rows, k):
    """Report selective risk at exactly k retained rows.

    The final score tier contributes its expected errors under uniform
    tie selection. Hard selection is a separate, deterministic audit.
    UNKNOWN and INVALID are ineligible irrespective of their scores.
    """
    _positive_integer(k, "k")
    by_id, _ = _index(rows)
    eligible = [row for row in by_id.values() if row["pred"] in _SIDES]
    n_eligible = len(eligible)
    result = {
        "n": len(rows),
        "k": k,
        "eligible": n_eligible,
        "risk": None,
        "errors": None,
        "tie_n": 0,
        "tie_take": 0,
        "weights": {},
        "hard_ids": [],
        "hard_errors": None,
    }
    if n_eligible < k:
        return result

    eligible.sort(key=lambda row: (-row["score"], _hard_order(row["id"])))
    cutoff = eligible[k - 1]["score"]
    above = [row for row in eligible if row["score"] > cutoff]
    tied = [row for row in eligible if row["score"] == cutoff]
    take = k - len(above)
    fraction = take / len(tied)
    errors = sum(row["pred"] != row["gold"] for row in above)
    errors += fraction * sum(row["pred"] != row["gold"] for row in tied)
    weights = dict.fromkeys(by_id, 0.0)
    weights.update((row["id"], 1.0) for row in above)
    weights.update((row["id"], fraction) for row in tied)
    hard = eligible[:k]
    result.update(
        risk=errors / k,
        errors=errors,
        tie_n=len(tied),
        tie_take=take,
        weights=weights,
        hard_ids=[row["id"] for row in hard],
        hard_errors=sum(row["pred"] != row["gold"] for row in hard),
    )
    return result


def _tiers(by_id, blocks):
    """Compile each score tier into its per-subject counts and errors."""
    block_index = {block: index for index, block in enumerate(blocks)}
    tiers = {}
    for row in by_id.values():
        if row["pred"] in _SIDES:
            tier = tiers.setdefault(row["score"], {})
            index = block_index[row["block"]]
            count, wrong = tier.get(index, (0, 0))
            tier[index] = count + 1, wrong + int(row["pred"] != row["gold"])
    return [
        [(index, count, wrong) for index, (count, wrong) in tiers[score].items()]
        for score in sorted(tiers, reverse=True)
    ]


def _risk(tiers, copies, k):
    remaining = k
    errors = 0
    for tier in tiers:
        count = wrong = 0
        for index, tier_count, tier_wrong in tier:
            n = copies[index]
            count += tier_count * n
            wrong += tier_wrong * n
        if count >= remaining:
            return (errors + wrong * (remaining / count)) / k
        remaining -= count
        errors += wrong
    return None


def _percentile(ordered, probability):
    position = (len(ordered) - 1) * probability
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (position - lower) * (ordered[upper] - ordered[lower])


def compare(a, b, k, draws=10_000, seed=20261230):
    """Return B minus A risk and paired subject bootstrap percentiles.

    Each sample draws the original number of subjects with replacement,
    including both views whenever a subject is drawn. Score tiers are
    rebuilt by sample multiplicity and the same absolute k is used.
    Samples with fewer than k directional answers in either arm do not
    contribute to the interval. Their count is draws minus valid_draws.
    """
    _positive_integer(k, "k")
    _positive_integer(draws, "draws")
    a_by_id, blocks = _index(a)
    b_by_id, _ = _index(b)
    if a_by_id.keys() != b_by_id.keys():
        raise ValueError("Both arms must have identical request IDs")
    for request_id, row in a_by_id.items():
        other = b_by_id[request_id]
        if row["block"] != other["block"] or row["gold"] != other["gold"]:
            raise ValueError(f"Paired metadata mismatch for {request_id!r}")

    a_tiers, b_tiers = _tiers(a_by_id, blocks), _tiers(b_by_id, blocks)
    block_count = len(blocks)
    full = [1] * block_count
    a_risk, b_risk = _risk(a_tiers, full, k), _risk(b_tiers, full, k)
    delta = b_risk - a_risk if a_risk is not None and b_risk is not None else None

    rng = Random(seed)
    indices = range(block_count)
    differences = []
    for _ in range(draws):
        copies = [0] * block_count
        for index in rng.choices(indices, k=block_count):
            copies[index] += 1
        a_risk = _risk(a_tiers, copies, k)
        if a_risk is None:
            continue
        b_risk = _risk(b_tiers, copies, k)
        if b_risk is not None:
            differences.append(b_risk - a_risk)

    low = high = None
    if delta is not None and differences:
        differences.sort()
        low = _percentile(differences, 0.025)
        high = _percentile(differences, 0.975)
    return {
        "delta": delta,
        "low": low,
        "high": high,
        "valid_draws": len(differences),
        "draws": draws,
    }
