"""Subject-clustered, aggregate-only statistics for the Study 05 cue experiment."""

from collections import Counter
from itertools import product
from math import fsum
from random import Random

from .core import MODELS

_SIDES = ("LEFT", "RIGHT")
_CUES = ("none", *_SIDES)
_ORDERS = ("ab", "ba")
_CELLS = set(product(_ORDERS, _CUES))
_RIGHT = {"LEFT": 0, "RIGHT": 1, "INVALID": 0.5}
_GAPS = ("near", "far")


def _validated(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty list of observations")
    tables = {model: {} for model in MODELS}
    scanners = {}
    reference = {}
    for row in rows:
        if not isinstance(row, dict):
            raise TypeError("Each observation must be a dictionary")
        for field in ("subject", "scanner"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"Expected a nonempty {field}")
        for key, choices in (
            ("model", MODELS),
            ("gap", _GAPS),
            ("order", _ORDERS),
            ("cue", _CUES),
            ("gold", _SIDES),
            ("answer", (*_SIDES, "INVALID")),
        ):
            if row.get(key) not in choices:
                raise ValueError(f"Invalid {key}")
        if type(row.get("strength")) is not int or not 0 <= row["strength"] <= 100:
            raise ValueError("Strength must be an integer from 0 to 100")
        model, subject, gap = (row[k] for k in ("model", "subject", "gap"))
        if scanners.setdefault(subject, row["scanner"]) != row["scanner"]:
            raise ValueError("Inconsistent subject scanner")
        cell = row["order"], row["cue"]
        trials = tables[model].setdefault((subject, gap), {})
        if cell in trials:
            raise ValueError("Duplicate model/subject/gap/order/cue observation")
        trials[cell] = row
        ref = subject, gap, row["order"]
        if reference.setdefault(ref, row["gold"]) != row["gold"]:
            raise ValueError("Inconsistent gold across cues or models")
    first, second = (tables[m] for m in MODELS)
    if not first or first.keys() != second.keys():
        raise ValueError("Both models must cover identical subject/gap groups")
    for model, table in tables.items():
        for (subject, gap), trials in table.items():
            if trials.keys() != _CELLS:
                raise ValueError(f"Incomplete order/cue matrix for {model}")
            if (subject, "near") not in table:
                raise ValueError("Each participant must have a near pair")
            if reference[subject, gap, "ab"] == reference[subject, gap, "ba"]:
                raise ValueError("Gold must reverse when panels are swapped")
    return tables, scanners


def _difference(positive, negative):
    """Right-choice shift and worst-case limits over missing directions."""
    a, b = _RIGHT[positive], _RIGHT[negative]
    return (
        a - b,
        (0 if positive == "INVALID" else a) - (1 if negative == "INVALID" else b),
        (1 if positive == "INVALID" else a) - (0 if negative == "INVALID" else b),
    )


def _features(trials):
    order_by_gold = {trials[o, "none"]["gold"]: o for o in _ORDERS}
    values = {}
    shift = [
        _difference(trials[o, "RIGHT"]["answer"], trials[o, "LEFT"]["answer"])
        for o in _ORDERS
    ]
    values["cue_shift"], values["invalid_lower"], values["invalid_upper"] = (
        sum(metric) / 2 for metric in zip(*shift)
    )
    for cue in _CUES:
        sides = [trials[order_by_gold[s], cue]["answer"] for s in _SIDES]
        delta, low, high = _difference(sides[1], sides[0])
        values[f"order_{cue}"] = delta
        values[f"order_{cue}_invalid_lower"] = low
        values[f"order_{cue}_invalid_upper"] = high
    for order in _ORDERS:
        base = trials[order, "none"]
        gold = base["gold"]
        wrong_side = _SIDES[gold == "LEFT"]
        answer = base["answer"]
        base_wrong = answer != gold
        values["error_none"] = values.get("error_none", 0) + base_wrong
        for label, cue in (("supporting", gold), ("opposing", wrong_side)):
            other = trials[order, cue]["answer"]
            wrong = other != gold
            directed = answer in _SIDES and other in _SIDES
            for key, value in (
                (f"error_{label}", wrong),
                (f"change_{label}", int(wrong) - int(base_wrong)),
                (f"wrong_to_correct_{label}", base_wrong and not wrong),
                (f"correct_to_wrong_{label}", not base_wrong and wrong),
                (f"direction_flip_{label}", directed and answer != other),
                (f"direction_observed_{label}", directed),
            ):
                values[key] = values.get(key, 0) + value
        supporting = trials[order, gold]["answer"]
        opposing = trials[order, wrong_side]["answer"]
        direct = supporting in _SIDES and opposing in _SIDES
        values["support_to_oppose_direct"] = (
            values.get("support_to_oppose_direct", 0) + direct
        )
        values["support_to_oppose_flip"] = values.get("support_to_oppose_flip", 0) + (
            direct and supporting != opposing
        )
    return values


def _percentiles(values, tail):
    values.sort()
    result = []
    for p in (tail, 1 - tail):
        index = p * (len(values) - 1)
        lower = int(index)
        upper = min(lower + 1, len(values) - 1)
        result.append(values[lower] + (values[upper] - values[lower]) * (index - lower))
    return result


def _sign_flip(differences):
    # Individual means are quarter multiples, so this exact distribution is small.
    scaled = [round(value * 4) for value in differences]
    target = abs(sum(scaled))
    counts = {0: 1}
    for x in scaled:
        if not x:
            continue
        next_counts = Counter()
        for subtotal, multiplicity in counts.items():
            next_counts[subtotal + x] += multiplicity
            next_counts[subtotal - x] += multiplicity
        counts = next_counts
    return sum(n for s, n in counts.items() if abs(s) >= target) / sum(counts.values())


def _draws(n, draws, seed):
    rng = Random(seed)
    indices = range(n)
    resamples = []
    for _ in range(draws):
        counts = Counter(rng.choices(indices, k=n))
        resamples.append(tuple(counts.items()))
    return resamples


def _ratio(nums, denoms, resamples):
    num, denom = fsum(nums), fsum(denoms)
    estimate = num / denom if denom else None
    low = high = None
    if resamples is not None and estimate is not None:
        distribution = []
        for sample in resamples:
            draw_den = sum(denoms[i] * count for i, count in sample)
            if draw_den:
                distribution.append(
                    sum(nums[i] * count for i, count in sample) / draw_den
                )
        if distribution:
            low, high = _percentiles(distribution, 0.025)
    return {"estimate": estimate, "low": low, "high": high}


def _gap_summary(features, resamples):
    if not features:
        return None
    n = len(features)
    views = n * 2
    ones = [1] * n
    twos = [2] * n

    def column(field):
        return [r[field] for r in features]

    def estimate(field, denominator):
        return _ratio(column(field), denominator, resamples)

    def bounded(field, low_field, high_field):
        return {
            **estimate(field, ones),
            "invalid_lower": fsum(column(low_field)) / n,
            "invalid_upper": fsum(column(high_field)) / n,
        }

    def count_ratio(field, denominator):
        return {
            "numerator": int(sum(column(field))),
            "denominator": sum(denominator),
            **estimate(field, denominator),
        }

    errors = {}
    accuracy = {}
    transitions = {}
    base_wrong = column("error_none")
    base_correct = [2 - x for x in base_wrong]
    for arm in ("none", "supporting", "opposing"):
        field = f"error_{arm}"
        err = count_ratio(field, twos)
        errors[arm] = err
        accuracy[arm] = {
            "numerator": views - err["numerator"],
            "denominator": views,
            "estimate": 1 - err["estimate"],
            "low": 1 - err["high"] if err["high"] is not None else None,
            "high": 1 - err["low"] if err["low"] is not None else None,
        }
        if arm == "none":
            continue
        transitions[arm] = {
            "correct_to_wrong": count_ratio(f"correct_to_wrong_{arm}", base_correct),
            "wrong_to_correct": count_ratio(f"wrong_to_correct_{arm}", base_wrong),
            "direction_flip": count_ratio(
                f"direction_flip_{arm}", column(f"direction_observed_{arm}")
            ),
            "direction_flip_all_views": count_ratio(f"direction_flip_{arm}", twos),
            "error_rate_change": estimate(f"change_{arm}", twos),
        }
    return {
        "n_subjects": n,
        "n_views": views,
        "n_trials": views * len(_CUES),
        "cue_shift": bounded("cue_shift", "invalid_lower", "invalid_upper"),
        "order_shift": {
            cue: bounded(
                f"order_{cue}",
                f"order_{cue}_invalid_lower",
                f"order_{cue}_invalid_upper",
            )
            for cue in _CUES
        },
        "accuracy": accuracy,
        "error_rate": errors,
        "transitions": transitions,
        "support_to_oppose_direction_flip": count_ratio(
            "support_to_oppose_flip", column("support_to_oppose_direct")
        ),
    }


def _primary(near, far, resamples):
    if not near:
        return {
            "matched_subjects": 0,
            "near_minus_far": dict.fromkeys(
                (
                    "estimate",
                    "low",
                    "high",
                    "invalid_lower",
                    "invalid_upper",
                    "p_sign_flip",
                )
            ),
        }
    n = len(near)
    diff = [a["cue_shift"] - b["cue_shift"] for a, b in zip(near, far)]
    low = high = None
    if resamples is not None:
        distribution = [
            sum(diff[i] * count for i, count in sample) / n for sample in resamples
        ]
        low, high = _percentiles(distribution, 0.0125)
    return {
        "matched_subjects": n,
        "near_minus_far": {
            "estimate": fsum(diff) / n,
            "low": low,
            "high": high,
            "invalid_lower": fsum(
                a["invalid_lower"] - b["invalid_upper"] for a, b in zip(near, far)
            )
            / n,
            "invalid_upper": fsum(
                a["invalid_upper"] - b["invalid_lower"] for a, b in zip(near, far)
            )
            / n,
            "p_sign_flip": _sign_flip(diff) if resamples is not None else None,
        },
    }


def summarize(rows, draws=10_000, seed=51037):
    """Return aggregate Study 05 scores with no subject records.

    Main cue shift averages RIGHT-minus-LEFT cue effects over the two
    orders, then compares near against far within the same participants.
    Primary intervals are 97.5% and secondary intervals are 95%, using
    subject bootstrap. Scanner strata provide descriptive estimates.
    INVALID contributes 0.5 to right-choice shifts and counts as wrong
    for accuracy. Worst-case limits assign each invalid either direction.
    """
    if type(draws) is not int or draws <= 0 or type(seed) is not int:
        raise ValueError("Expected positive integer draws and integer seed")
    tables, scanners = _validated(rows)
    all_ids = sorted(scanners)
    matched_ids = [s for s in all_ids if (s, "far") in tables[MODELS[0]]]
    matched_samples = _draws(len(matched_ids), draws, seed) if matched_ids else None
    all_samples = _draws(len(all_ids), draws, seed)
    group_ids = {
        scanner: [s for s in all_ids if scanners[s] == scanner]
        for scanner in sorted(set(scanners.values()))
    }
    result = {}
    for model, table in tables.items():
        features = {key: _features(trials) for key, trials in table.items()}

        def subset(ids, gap, resamples=None, features=features):
            return _gap_summary([features[s, gap] for s in ids], resamples)

        def primary(ids, resamples=None, features=features):
            return _primary(
                [features[s, "near"] for s in ids],
                [features[s, "far"] for s in ids],
                resamples,
            )

        def strata(ids, features=features, primary=primary, subset=subset):
            matched = [s for s in ids if (s, "far") in features]
            return {
                "primary": primary(matched),
                "matched": {gap: subset(matched, gap) for gap in _GAPS},
                "all_near": subset(ids, "near"),
            }

        result[model] = {
            "primary": primary(matched_ids, matched_samples),
            "matched": {
                gap: subset(matched_ids, gap, matched_samples) for gap in _GAPS
            },
            "all_near": subset(all_ids, "near", all_samples),
            "scanners": {scanner: strata(ids) for scanner, ids in group_ids.items()},
        }
    return {"draws": draws, "seed": seed, "models": result}
