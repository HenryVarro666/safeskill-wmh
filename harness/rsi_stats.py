"""Paired selective risk at 75% coverage with uniform boundary ties."""

from fractions import Fraction
from math import isclose
from random import Random


def _validate(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty list of observations")
    keys = set()
    methods = None
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Each observation must be a dictionary")
        subject, gap = row.get("subject"), row.get("gap")
        if not isinstance(subject, str) or not subject.strip() or gap not in ("near", "far"):
            raise ValueError("Expected a nonempty subject and a near/far gap")
        if (subject, gap) in keys:
            raise ValueError("Duplicate subject/gap observation")
        keys.add((subject, gap))
        if type(row.get("wrong")) is not int or row["wrong"] not in (0, 1):
            raise ValueError("wrong must be 0 or 1")
        scores = row.get("scores")
        if not isinstance(scores, dict) or not {"baseline", "challenger"} <= scores.keys():
            raise ValueError("Scores must include baseline and challenger")
        if any(not isinstance(k, str) or not k.strip() or type(v) is not int for k, v in scores.items()):
            raise ValueError("Scores require nonempty method names and integer values")
        if methods is None:
            methods = set(scores)
        elif scores.keys() != methods:
            raise ValueError("Every observation must score the same methods")
    if any((subject, "near") not in keys for subject, _ in keys):
        raise ValueError("Every subject must have a near observation")
    return ["baseline", "challenger", *sorted(methods - {"baseline", "challenger"})]


def _groups(rows, method):
    tiers = {}
    for i, row in enumerate(rows):
        tiers.setdefault(row["scores"][method], []).append(i)
    return [tiers[score] for score in sorted(tiers, reverse=True)]


def _weights(tiers, n):
    retained = Fraction(3 * n, 4)
    weights = [Fraction(0)] * n
    for tier in tiers:
        take = min(retained, len(tier))
        fraction = take / len(tier)
        for index in tier:
            weights[index] = fraction
        retained -= take
        if not retained:
            break
    return weights


def _compile(tiers, subject_indices, wrong):
    result = []
    for tier in tiers:
        counts = {}
        for index in tier:
            subject = subject_indices[index]
            size, errors = counts.get(subject, (0, 0))
            counts[subject] = (size + 1, errors + wrong[index])
        result.append(tuple((subject, n, errors) for subject, (n, errors) in counts.items()))
    return result


def _risk(tiers, copies, retained):
    remaining = retained
    errors = 0
    for tier in tiers:
        count = wrong = 0
        for index, group_size, group_errors in tier:
            multiplicity = copies[index]
            count += group_size * multiplicity
            wrong += group_errors * multiplicity
        if count >= remaining:
            return (errors + wrong * remaining / count) / retained
        remaining -= count
        errors += wrong
    raise ValueError("Bootstrap draw has insufficient observations")


def _quantile(values, probability):
    position = (len(values) - 1) * probability
    left = int(position)
    right = min(left + 1, len(values) - 1)
    return values[left] + (values[right] - values[left]) * (position - left)


def _changes(before, after, wrong):
    paired = [b - a for a, b, error in zip(before, after, wrong) if error]
    wins = sum(-value for value in paired if value < 0)
    losses = sum(value for value in paired if value > 0)
    return wins, losses


def _method(risk=None, delta=None, wins=None, losses=None, identical=None, values=None):
    if values is None:
        return {
            "risk": None,
            "delta": None,
            "ci97_5_low": None,
            "ci97_5_high": None,
            "ci95_low": None,
            "ci95_high": None,
            "paired_wins": None,
            "paired_losses": None,
            "degeneracy": {
                "identical_weights": None, "no_wrong_weight_change": None, "constant_bootstrap": None
            },
            "draws": 0,
        }
    values.sort()
    return {
        "risk": float(risk),
        "delta": float(delta),
        "ci97_5_low": _quantile(values, 0.0125),
        "ci97_5_high": _quantile(values, 0.9875),
        "ci95_low": _quantile(values, 0.025),
        "ci95_high": _quantile(values, 0.975),
        "paired_wins": float(wins),
        "paired_losses": float(losses),
        "degeneracy": {
            "identical_weights": identical,
            "no_wrong_weight_change": wins == losses == 0,
            "constant_bootstrap": isclose(values[0], values[-1], abs_tol=1e-15, rel_tol=0),
        },
        "draws": len(values),
    }


def _subgroup(rows, methods, draws, seed):
    n = len(rows)
    subjects = sorted({row["subject"] for row in rows})
    retained = Fraction(3 * n, 4)
    result = {"subjects": len(subjects), "n": n, "retained": float(retained)}
    if not rows:
        return {**result, "baseline_risk": None, "methods": {m: _method() for m in methods[1:]}}

    index = {subject: i for i, subject in enumerate(subjects)}
    subject_indices = [index[row["subject"]] for row in rows]
    subject_sizes = [0] * len(subjects)
    for i in subject_indices:
        subject_sizes[i] += 1
    wrong = [row["wrong"] for row in rows]
    ordered = [_groups(rows, m) for m in methods]
    weights = [_weights(tiers, n) for tiers in ordered]
    compiled = [_compile(tiers, subject_indices, wrong) for tiers in ordered]
    baseline = sum(w for w, is_wrong in zip(weights[0], wrong) if is_wrong) / retained

    distributions = [[] for _ in methods[1:]]
    rng = Random(seed)
    indices = range(len(subjects))
    for _ in range(draws):
        copies = [0] * len(subjects)
        for i in rng.choices(indices, k=len(subjects)):
            copies[i] += 1
        draw_retained = 0.75 * sum(size * count for size, count in zip(subject_sizes, copies))
        reference = _risk(compiled[0], copies, draw_retained)
        for tiers, distribution in zip(compiled[1:], distributions):
            distribution.append(_risk(tiers, copies, draw_retained) - reference)

    result["baseline_risk"] = float(baseline)
    comparisons = {}
    for name, w, distribution in zip(methods[1:], weights[1:], distributions):
        wins, losses = _changes(weights[0], w, wrong)
        delta = (losses - wins) / retained
        comparisons[name] = _method(baseline + delta, delta, wins, losses, w == weights[0], distribution)
    result["methods"] = comparisons
    return result


def summarize(rows, draws=10_000, seed=71071):
    """Return near, far and pooled risk differences versus baseline.

    The target keeps 75% of the observations in each original or
    resampled group. Score ties share the marginal retention weight,
    including at nonintegral quotas. Resampling draws subjects with
    replacement and keeps all of their observations for the group.
    Paired wins and losses are sums of the absolute change in retention
    probability over wrong observations, split by decrease or increase.
    A negative risk difference favors the challenger; the intervals are
    percentile intervals from a common set of subject draws per group.
    """
    if type(draws) is not int or draws < 1 or type(seed) is not int:
        raise ValueError("Expected positive integer draws and integer seed")
    methods = _validate(rows)
    ordered = sorted(rows, key=lambda row: (row["subject"], row["gap"]))
    return {
        group: _subgroup([r for r in ordered if group == "pooled" or r["gap"] == group], methods, draws, seed)
        for group in ("near", "far", "pooled")
    }
