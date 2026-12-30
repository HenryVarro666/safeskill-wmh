"""Exploratory analyses, separate from the locked primary and selection estimands."""

from collections import Counter, defaultdict
from math import isclose
from random import Random

from .core import MODELS, check
from .cue_select import _CONTROL, _PRIMARY, _index, _risk, _tiers, _trials

EQUAL_BUDGET = (_PRIMARY, _CONTROL, "same_order_blind", "blind_swap")
COMPARISONS = (
    _CONTROL,
    "blind_swap",
    "informed_strength",
    "blind_strength",
    "same_order_blind",
)


def _rate(a, b):
    return a / b if b else None


def _fixed(ts):
    # This explicitly uses no quotas or target answers in the decision.
    n = len(ts)
    taken = [t for t in ts if t[0][0] == 2]
    e = sum(t[2] for t in taken)
    wrong = sum(t[2] for t in ts)
    return {
        "n": n,
        "answered": len(taken),
        "unknown": n - len(taken),
        "wrong": e,
        "correct": len(taken) - e,
        "coverage": _rate(len(taken), n),
        "risk": _rate(e, len(taken)),
        "wrong_among_all_errors": _rate(e, wrong),
        "wrong_over_all": _rate(e, n),
        "correct_lost": n - wrong - len(taken) + e,
    }


def _mixture(ts, reliability):
    """Standardize the marginal reliability of the synthetic cue, recalculating the 75% quota."""
    counts = defaultdict(lambda: [0, 0, 0, 0])
    for score, _, wrong, aligns in ts:
        weight = reliability if aligns else 100 - reliability
        j = int(aligns) * 2
        counts[score][j] += weight
        counts[score][j + 1] += weight * wrong
    # Each physical view has exactly one of each cue.
    total = len(ts) * 50
    target = 0.75 * total
    left = target
    a = b = c = d = 0.0
    for score in sorted(counts, reverse=True):
        k, w, l, v = counts[score]
        if k + l:
            take = min(left, k + l)
            fraction = take / (k + l)
            left -= take
            a += fraction * k
            b += fraction * w
            c += fraction * l
            d += fraction * v
        if left == 0:
            break
    check(isclose(a + c, target), "mixture coverage")
    return {
        "risk": (b + d) / target,
        "opposing_coverage": _rate(a, (100 - reliability) * len(ts) / 2),
        "aligned_coverage": _rate(c, reliability * len(ts) / 2),
        "opposing_risk": _rate(b, a),
        "aligned_risk": _rate(d, c),
    }


def _paired_comparisons(methods, draws, seed):
    # Each comparator uses the same resampled subjects as both locked selectors.
    sizes = Counter(t[1] for t in methods[_PRIMARY])
    subjects = sorted(sizes)
    lookup = {s: i for i, s in enumerate(subjects)}
    methods_tiers = {m: _tiers(methods[m], lookup) for m in (_PRIMARY, *COMPARISONS)}
    weights = [sizes[s] for s in subjects]

    def compare(counts):
        k = 3 * sum(c * n for c, n in zip(counts, weights)) // 4
        p = _risk(methods_tiers[_PRIMARY], counts, k)
        return {m: p - _risk(methods_tiers[m], counts, k) for m in COMPARISONS}

    diffs = compare([1] * len(subjects))
    samples = defaultdict(list)
    rng = Random(seed)
    for _ in range(draws):
        counts = [0] * len(subjects)
        for i in rng.choices(range(len(subjects)), k=len(subjects)):
            counts[i] += 1
        for m, d in compare(counts).items():
            samples[m].append(d)

    def q(xs, p):
        k = (len(xs) - 1) * p
        i = int(k)
        return xs[i] + (k - i) * (xs[min(i + 1, len(xs) - 1)] - xs[i])

    result = {}
    for m, values in samples.items():
        values.sort()
        result[m] = {
            "delta": diffs[m],
            "low": q(values, 0.025),
            "high": q(values, 0.975),
        }
    return result


def _discrimination(rows):
    """Pairwise C statistic of reported support for correctness, half credit for ties."""
    good = Counter(r["strength"] for r in rows if r["answer"] == r["gold"])
    bad = Counter(r["strength"] for r in rows if r["answer"] != r["gold"])
    n_ok = sum(good.values())
    n_bad = sum(bad.values())
    concordant = sum(
        n * m * ((s > t) + 0.5 * (s == t))
        for s, n in good.items()
        for t, m in bad.items()
    )
    return {
        "n": len(rows),
        "wrong": n_bad,
        "invalid": sum(r["answer"] == "INVALID" for r in rows),
        "auc_correct": _rate(concordant, n_ok * n_bad),
        "mean_correct": _rate(sum(k * v for k, v in good.items()), n_ok),
        "mean_wrong": _rate(sum(k * v for k, v in bad.items()), n_bad),
    }


def summarize(rows, draws=5000, seed=51371):
    tables, labels = _index(rows)
    check(tables.keys() == set(MODELS), "incomplete comparison")
    out = {}
    for m in MODELS:
        methods = _trials(tables[m], labels, "both")
        groups = {}
        for gap in ("near", "far", "both"):
            tests = _trials(tables[m], labels, gap)
            if not tests:
                continue
            raw = [r for r in rows if r["model"] == m and gap in (r["gap"], "both")]
            groups[gap] = {
                "agreements": {
                    name: {
                        "overall": _fixed(tests[name]),
                        "opposing": _fixed([t for t in tests[name] if not t[3]]),
                        "aligned": _fixed([t for t in tests[name] if t[3]]),
                    }
                    for name in EQUAL_BUDGET
                },
                "support": {
                    "none": _discrimination([r for r in raw if r["cue"] == "none"]),
                    "aligned": _discrimination(
                        [r for r in raw if r["cue"] == r["gold"]]
                    ),
                    "opposing": _discrimination(
                        [r for r in raw if r["cue"] not in ("none", r["gold"])]
                    ),
                },
            }
        out[m] = {
            "groups": groups,
            "risk_delta_75": _paired_comparisons(methods, draws, seed),
            "reweighted_75": {
                str(p): {name: _mixture(ts, p) for name, ts in methods.items()}
                for p in (0, 10, 25, 50, 75, 90, 100)
            },
        }
    return {
        "estimand": "Exploratory. Fixed agreement answers only when both directions are valid and agree. "
        "Support is ordinal. AUC for correctness pools views, with half credit for ties, without inferential intervals.",
        "mixture": "Scenario percentages indicate how often the suggestion aligns with the reference. "
        "Vary joint weights, retain 75% of weighted decisions at each setting. These are synthetic scenarios.",
        "contrast": "Pooled 75% risk difference, SafeSkill minus comparator, paired nominal 95% intervals.",
        "draws": draws,
        "seed": seed,
        "models": out,
    }
