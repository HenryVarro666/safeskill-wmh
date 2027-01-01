"""Near-only risk, coverage and paired retention changes for Study 08."""

from . import rsi_stats
from .rsi_rules import weights


_COVERAGE = (50, 75, 90, 100)


def _performance(kept, wrong):
    retained = sum(kept)
    errors = sum(weight for weight, is_wrong in zip(kept, wrong) if is_wrong)
    return {
        "coverage": float(retained / len(wrong)),
        "retained": float(retained),
        "errors": float(errors),
        "risk": float(errors / retained),
    }


def _turnover(baseline, challenger, wrong):
    result = dict.fromkeys(("error_removed", "error_added", "correct_lost", "correct_recovered"), 0)
    for before, after, is_wrong in zip(baseline, challenger, wrong):
        if after < before:
            field = "error_removed" if is_wrong else "correct_lost"
            result[field] += before - after
        elif after > before:
            field = "error_added" if is_wrong else "correct_recovered"
            result[field] += after - before
    return {key: float(mass) for key, mass in result.items()}


def summarize(rows, draws=10_000, seed=81071):
    """Report paired risks, coverage curves and 75% turnover for one reader.

    Each row carries one subject, the fixed error indicator of the first
    answer and method scores. Coverage points keep the exact target with
    uniform fractional weights at the boundary. Turnover is the change
    in each row's retention probability under challenger versus baseline.
    """
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("Expected a list of observation dictionaries")
    near = [{**row, "gap": "near"} for row in rows]
    stats = rsi_stats.summarize(near, draws=draws, seed=seed)["near"]
    methods = ["baseline", *stats["methods"]]
    wrong = [row["wrong"] for row in rows]
    scores = {method: [row["scores"][method] for row in rows] for method in methods}
    by_quota = {
        pct: {method: weights(values, pct) for method, values in scores.items()}
        for pct in _COVERAGE
    }
    stats["curve"] = {
        str(pct): {method: _performance(kept, wrong) for method, kept in quota.items()}
        for pct, quota in by_quota.items()
    }
    main = by_quota[75]
    stats["turnover"] = _turnover(main["baseline"], main["challenger"], wrong)
    return stats
