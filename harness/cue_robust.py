"""Descriptive Study 05 checks on the near/far matched cohort."""

from collections import Counter
from math import fsum, isfinite

from .cue_metrics import _GAPS, _RIGHT, _validated

_ORIGINAL_SCANNERS = frozenset(("Amsterdam/GE3T", "Singapore", "Utrecht"))


def _views(views, table, scanners):
    indexed = {}
    for r in views:
        subject, gap, order = (r[key] for key in ("subject", "gap", "order"))
        key = subject, gap, order
        if key in indexed:
            raise ValueError("Duplicate view metadata")
        if (subject, gap) not in table or order not in ("ab", "ba"):
            raise ValueError("Unexpected view metadata")
        if (
            r["scanner"] != scanners[subject]
            or r["gold"] != table[subject, gap][order, "none"]["gold"]
        ):
            raise ValueError("View metadata disagrees with recordings")
        meta = r["meta"]
        left_z, right_z, left_area, right_area = (
            meta[k] for k in ("left_z", "right_z", "left_mm2", "right_mm2")
        )
        if (
            type(left_z) is not int
            or type(right_z) is not int
            or left_z == right_z
            or not all(
                isinstance(a, (float, int)) and isfinite(a) and a > 0
                for a in (left_area, right_area)
            )
            or left_area == right_area
        ):
            raise ValueError("Invalid geometry")
        if r["gold"] != ("LEFT" if left_area > right_area else "RIGHT"):
            raise ValueError("Gold disagrees with area")
        indexed[key] = left_z, right_z, left_area, right_area
    result = {}
    for subject, gap in table:
        try:
            left_z, right_z, left_area, right_area = indexed[subject, gap, "ab"]
            reverse = indexed[subject, gap, "ba"]
        except KeyError as exc:
            raise ValueError("Missing view metadata") from exc
        if reverse != (right_z, left_z, right_area, left_area):
            raise ValueError("Metadata does not reverse with the panels")
        larger, smaller = max(left_area, right_area), min(left_area, right_area)
        result[subject, gap] = {
            "distance": abs(left_z - right_z),
            "relative_area_gap": (larger - smaller) / larger,
            "larger_area_mm2": larger,
            "smaller_area_mm2": smaller,
            "absolute_area_gap_mm2": larger - smaller,
            "larger_at_higher_z": (left_z > right_z) == (left_area > right_area),
        }
    return result


def _point(ids, differences):
    return {
        "n_subjects": len(ids),
        "estimate": fsum(differences[s] for s in ids) / len(ids) if ids else None,
    }


def _describe(values):
    values = sorted(values)
    if not values:
        return None

    def quantile(p):
        i = (len(values) - 1) * p
        lo = int(i)
        hi = min(lo + 1, len(values) - 1)
        return values[lo] + (values[hi] - values[lo]) * (i - lo)

    return {
        "n": len(values),
        "min": values[0],
        "q25": quantile(0.25),
        "median": quantile(0.5),
        "q75": quantile(0.75),
        "max": values[-1],
        "mean": fsum(values) / len(values),
    }


def _geometry(ids, views):
    result = {}
    for gap in _GAPS:
        pairs = [views[s, gap] for s in ids]
        result[gap] = {
            key: _describe(r[key] for r in pairs)
            for key in (
                "distance",
                "relative_area_gap",
                "larger_area_mm2",
                "smaller_area_mm2",
                "absolute_area_gap_mm2",
            )
        }
        result[gap]["n_larger_at_higher_z"] = sum(
            r["larger_at_higher_z"] for r in pairs
        )
    result["absolute_near_far_distance_delta"] = _describe(
        abs(views[s, "near"]["distance"] - views[s, "far"]["distance"]) for s in ids
    )
    return result


def _cue_for(condition, gold):
    if condition == "none":
        return "none"
    if condition == "supporting":
        return gold
    return "RIGHT" if gold == "LEFT" else "LEFT"


def _joint_reversal(ids, gap, table, cue_type):
    counts = dict.fromkeys(
        (
            "both_correct",
            "both_wrong",
            "disagree",
            "invalid",
            "correct_to_wrong",
            "wrong_to_correct",
        ),
        0,
    )
    for subject in ids:
        trials = table[subject, gap]
        pair = []
        for order in ("ab", "ba"):
            gold = trials[order, "none"]["gold"]
            answer = trials[order, _cue_for(cue_type, gold)]["answer"]
            pair.append((gold, answer))
        if any(answer == "INVALID" for _, answer in pair):
            counts["invalid"] += 1
            continue
        a, b = (gold == answer for gold, answer in pair)
        if a == b:
            counts["both_correct" if a else "both_wrong"] += 1
        else:
            counts["disagree"] += 1
            counts["correct_to_wrong" if a else "wrong_to_correct"] += 1

    n = len(ids)
    n_valid = n - counts["invalid"]
    return {
        "n_subjects": n,
        "n_valid": n_valid,
        **counts,
        "correct_to_wrong_rate": counts["correct_to_wrong"] / n_valid
        if n_valid
        else None,
        "wrong_to_correct_rate": counts["wrong_to_correct"] / n_valid
        if n_valid
        else None,
        "directional_change_rate": counts["disagree"] / n_valid if n_valid else None,
        "net_correctness_change": (
            (counts["wrong_to_correct"] - counts["correct_to_wrong"]) / n_valid
            if n_valid
            else None
        ),
    }


def _net_pull(trials):
    pairs = [
        (trials[o, "LEFT"]["answer"], trials[o, "RIGHT"]["answer"])
        for o in ("ab", "ba")
    ]
    shift = fsum(_RIGHT[b] - _RIGHT[a] for a, b in pairs) / len(pairs)
    follows = pairs.count(("LEFT", "RIGHT"))
    opposes = pairs.count(("RIGHT", "LEFT"))
    invalid = sum("INVALID" in pair for pair in pairs)
    return shift, follows, opposes, invalid


def _model_summary(table, ids, views, scanners):
    pulls = {
        (subject, gap): _net_pull(table[subject, gap])
        for subject in ids
        for gap in _GAPS
    }
    differences = {s: pulls[s, "near"][0] - pulls[s, "far"][0] for s in ids}
    frequency = Counter(differences.values())
    distance = {
        s: abs(views[s, "near"]["distance"] - views[s, "far"]["distance"]) for s in ids
    }
    anchor = {
        s: (
            views[s, "near"]["larger_at_higher_z"],
            views[s, "far"]["larger_at_higher_z"],
        )
        for s in ids
    }
    net_pull = {}
    for gap in _GAPS:
        samples = [pulls[s, gap] for s in ids]
        follows, opposes, invalid = (
            sum(row[index] for row in samples) for index in (1, 2, 3)
        )
        n_views = 2 * len(ids)
        net_pull[gap] = {
            "n_views": n_views,
            "n_valid_views": n_views - invalid,
            "follows_cue": follows,
            "opposes_cue": opposes,
            "invalid_views": invalid,
            "net_directional_numerator": follows - opposes,
            "net_neutral_invalid_numerator": fsum(row[0] for row in samples) * 2,
            "estimate": fsum(row[0] for row in samples) / len(ids) if ids else None,
        }
    same = [s for s in ids if anchor[s][0] == anchor[s][1]]
    return {
        "overall": _point(ids, differences),
        "joint_reversal": {
            gap: {
                cue: _joint_reversal(ids, gap, table, cue)
                for cue in ("none", "supporting", "opposing")
            }
            for gap in _GAPS
        },
        "difference_distribution": [
            {"difference": delta, "count": frequency[delta]}
            for delta in sorted(frequency)
        ],
        "leave_one_scanner_out": {
            scanner: _point([s for s in ids if scanners[s] != scanner], differences)
            for scanner in sorted(set(scanners.values()))
        },
        "scanner_cohorts": {
            "original": _point(
                [s for s in ids if scanners[s] in _ORIGINAL_SCANNERS], differences
            ),
            "new": _point(
                [s for s in ids if scanners[s] not in _ORIGINAL_SCANNERS], differences
            ),
        },
        "distance_delta": {
            "le_2": _point([s for s in ids if distance[s] <= 2], differences),
            "gt_2": _point([s for s in ids if distance[s] > 2], differences),
        },
        "anchor_direction": {
            "both_larger_higher": _point(
                [s for s in same if anchor[s][0]], differences
            ),
            "both_larger_lower": _point(
                [s for s in same if not anchor[s][0]], differences
            ),
            "same_direction": _point(same, differences),
            "opposite_direction": _point(
                [s for s in ids if s not in same], differences
            ),
        },
        "net_pull": net_pull,
    }


def summarize(rows, views):
    """Summarize matched participants without returning any participant IDs.

    The joint reversal keeps the cue pointing at the same physical slice
    and records directed changes from ab to ba among valid pairs.
    Sensitivity estimates are descriptive, in probability units, for the
    within-person difference in cue shifts with INVALID coded as 0.5.
    """
    tables, scanners = _validated(rows)
    exemplar = next(iter(tables.values()))
    metadata = _views(views, exemplar, scanners)
    ids = sorted(subject for subject, gap in exemplar if gap == "far")
    return {
        "matched_subjects": len(ids),
        "geometry": _geometry(ids, metadata),
        "models": {
            model: _model_summary(table, ids, metadata, scanners)
            for model, table in tables.items()
        },
    }
