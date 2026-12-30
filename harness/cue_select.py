"""Study 05. Selective risk pooled over both cue directions, with subject resampling."""

from collections import defaultdict
from fractions import Fraction
from random import Random

from .core import MODELS, check

_FLIP = {"LEFT": "RIGHT", "RIGHT": "LEFT", "INVALID": "INVALID"}
_ORDERS = {"ab": "ba", "ba": "ab"}
_CELLS = {(order, cue) for order in _ORDERS for cue in ("none", "LEFT", "RIGHT")}
_PRIMARY = "safeskill_reverse_blind"
_CONTROL = "reverse_informed"
_GROUPS = ("overall", "wrong_cue", "right_cue")


def _index(rows):
    """Store labels separately from the readings available to a selector."""
    check(isinstance(rows, list) and rows, "expected a nonempty list")
    tables = defaultdict(dict)
    labels, scanners = {}, {}
    for r in rows:
        model, subject, gap = r["model"], r["subject"], r["gap"]
        order, cue, scanner = r["order"], r["cue"], r["scanner"]
        gold, answer, strength = r["gold"], r["answer"], r["strength"]
        check(model in MODELS and gap in ("near", "far"), "invalid model or gap")
        check(
            all(isinstance(x, str) and x.strip() for x in (subject, scanner)),
            "bad identity",
        )
        check(scanners.setdefault(subject, scanner) == scanner, "scanner mismatch")
        check((order, cue) in _CELLS and gold in ("LEFT", "RIGHT"), "bad view")
        check(
            answer in _FLIP and type(strength) is int and 0 <= strength <= 100,
            "bad reading",
        )
        check(
            answer != "INVALID" or strength == 0,
            "invalid reading requires zero strength",
        )
        ab_gold = gold if order == "ab" else _FLIP[gold]
        key = subject, gap
        check(labels.setdefault(key, ab_gold) == ab_gold, "inconsistent reference")
        table = tables[model].setdefault(key, {})
        check((order, cue) not in table, "duplicate reading")
        table[order, cue] = answer, strength
    for cases in tables.values():
        check(cases.keys() == labels.keys(), "unmatched models")
        for (subject, _), table in cases.items():
            check(
                (subject, "near") in cases and table.keys() == _CELLS,
                "incomplete subject",
            )
    return tables, labels


def _reverse(reading):
    side, strength = reading
    return _FLIP[side], strength


def _joint(first, second):
    side, strength = first
    other, support = second
    if "INVALID" in (side, other):
        return (0, 0)
    if side == other:
        return (2, min(strength, support))
    return (1, strength - support)


def _rank(table, order, cue):
    """This function sees only answers, display order, cue and integer strengths."""
    reverse = _ORDERS[order]
    informed = table[order, cue]
    blind = table[order, "none"]
    blind_back = _reverse(table[reverse, "none"])
    informed_back = _reverse(table[reverse, _FLIP[cue]])
    side, strength = informed
    valid = int(side != "INVALID")
    return {
        _PRIMARY: (side, _joint(informed, blind_back)),
        _CONTROL: (side, _joint(informed, informed_back)),
        "same_order_blind": (side, _joint(informed, blind)),
        "informed_random": (side, (valid, 0)),
        "informed_strength": (side, (valid, strength)),
        "informed_cue_agreement": (side, (valid, int(side == cue))),
        "blind_strength": (blind[0], (int(blind[0] != "INVALID"), blind[1])),
        "blind_swap": (blind[0], _joint(blind, blind_back)),
    }


def _trials(cases, labels, gap):
    methods = defaultdict(list)
    for (subject, kind), table in sorted(cases.items()):
        if gap != "both" and gap != kind:
            continue
        for order in _ORDERS:
            gold = labels[subject, kind]
            if order == "ba":
                gold = _FLIP[gold]
            for cue in ("LEFT", "RIGHT"):
                for name, (answer, score) in _rank(table, order, cue).items():
                    methods[name].append(
                        (score, subject, int(answer != gold), cue == gold)
                    )
    return methods


def _curve(trials):
    # Each score tier stores counts and errors for misleading and correct cues.
    tiers = defaultdict(lambda: [0, 0, 0, 0])
    for score, _, wrong, right_cue in trials:
        start = 2 * right_cue
        tiers[score][start] += 1
        tiers[score][start + 1] += wrong
    ordered = [tiers[s] for s in sorted(tiers, reverse=True)]
    points = {}
    for pct in (50, 75, 90, 100):
        remaining = Fraction(len(trials) * pct, 100)
        totals = [Fraction(0)] * 4
        for tier in ordered:
            size = tier[0] + tier[2]
            take = min(remaining, size)
            for i in range(4):
                totals[i] += Fraction(take, size) * tier[i]
            remaining -= take
            if not remaining:
                break
        a, b, c, d = totals
        point = {}
        for key, (kept, errors) in zip(_GROUPS, ((a + c, b + d), (a, b), (c, d))):
            n = len(trials) if key == "overall" else len(trials) // 2
            point[key] = {
                "n": n,
                "retained": float(kept),
                "wrong": float(errors),
                "coverage": float(kept / n),
                "risk": float(errors / kept) if kept else None,
                "wrong_over_all": float(errors / n),
            }
        points[str(pct)] = point
    return points


def _tiers(trials, index):
    # Compress by score and person once. Multiplicities change on every draw.
    tiers = defaultdict(dict)
    for score, subject, wrong, _ in trials:
        i = index[subject]
        n, e = tiers[score].get(i, (0, 0))
        tiers[score][i] = n + 1, e + wrong
    return [
        [(i, n, e) for i, (n, e) in tiers[s].items()]
        for s in sorted(tiers, reverse=True)
    ]


def _risk(tiers, copies, k):
    left, errors = k, 0
    for tier in tiers:
        n = e = 0
        for i, count, wrong in tier:
            n += copies[i] * count
            e += copies[i] * wrong
        if n >= left:
            return (errors * n + left * e) / (k * n)
        left -= n
        errors += e
    raise ValueError("insufficient trials")


def _paired(methods, draws, seed):
    subjects = sorted({t[1] for t in methods[_PRIMARY]})
    index = {s: i for i, s in enumerate(subjects)}
    # Each near or far case contributes 4 views, so the 75% quota is integral.
    quotas = [0] * len(index)
    for _, subject, _, _ in methods[_PRIMARY]:
        quotas[index[subject]] += 1
    a, b = (_tiers(methods[name], index) for name in (_PRIMARY, _CONTROL))

    def delta(copies, n):
        k = 3 * n // 4
        return _risk(a, copies, k) - _risk(b, copies, k)

    rng = Random(seed)
    values = []
    for _ in range(draws):
        copies = [0] * len(index)
        n = 0
        for i in rng.choices(range(len(index)), k=len(index)):
            copies[i] += 1
            n += quotas[i]
        values.append(delta(copies, n))
    values.sort()

    def percentile(p):
        pos = (draws - 1) * p
        lo = int(pos)
        return values[lo] + (pos - lo) * (values[min(lo + 1, draws - 1)] - values[lo])

    return {
        "method": _PRIMARY,
        "reference": _CONTROL,
        "risk_delta": delta([1] * len(index), sum(quotas)),
        "ci95_low": percentile(0.025),
        "ci95_high": percentile(0.975),
        "draws": draws,
        "seed": seed,
    }


def summarize(rows, draws=5000, seed=51371):
    """Pool decisions, including both gaps when available. No participant IDs are exported."""
    check(
        type(draws) is int and draws > 0 and type(seed) is int,
        "invalid bootstrap settings",
    )
    tables, labels = _index(rows)
    models = {}
    for model in sorted(tables):
        models[model] = {}
        for gap in ("near", "far", "both"):
            methods = _trials(tables[model], labels, gap)
            trials = methods.get(_PRIMARY, [])
            models[model][gap] = {
                "subjects": len({t[1] for t in trials}),
                "decisions": len(trials),
                "methods": {name: _curve(ts) for name, ts in methods.items()},
                "paired_75": _paired(methods, draws, seed) if trials else None,
            }
    return {
        "primary": "both, 75% coverage, safeskill_reverse_blind minus reverse_informed risk",
        "pooling": "One common ranking per model and gap pool across orders and both cue directions. "
        "Each included pair contributes four decisions. Subjects with both gaps contribute eight.",
        "metrics": "Retained and wrong are expected counts under uniform boundary ties. "
        "Risk is wrong / retained. Coverage and wrong_over_all use all decisions in each stratum. "
        "An empty retained set has null risk.",
        "answers": "Only blind_strength and blind_swap use the blind answer, repeated for both cues. "
        "All other methods keep the informed answer. An invalid answer is a lowest-ranked error. "
        "An invalid check gives lowest rank without changing the first answer.",
        "ranking": "Agreement first, then minimum strength. Disagreements use first minus check "
        "strength. informed_cue_agreement is binary. informed_random ties all valid answers.",
        "bootstrap": "Paired subject percentile interval. Resample subjects in the indicated pool "
        "with replacement, keeping all their decisions. Recompute the pooled 75% quota and ranking.",
        "models": models,
    }
