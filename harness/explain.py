"""Post-hoc proxy comparisons. Read only completed, original baseline replies."""

import argparse

from .core import MODELS, WORK, check, dumps, read, store
from .metrics import summarize

CUES = ("largest", "count", "brightness")
GROUPS = ("aligned", "opposed", "tied")


def contrast(rows, cues):
    """Partition by direction of a mask-derived feature relative to native area."""
    overall = summarize(rows)
    reference = {r["block"]: r["gold"] for r in rows if r["condition"] == "ab"}
    check(reference.keys() == cues.keys(), "missing proxy data")
    result = {}
    for attr in CUES:
        buckets = {k: [] for k in GROUPS}
        for row in rows:
            k = row["block"]
            side = cues[k][attr]
            check(side in ("LEFT", "RIGHT", "TIE"), "proxy direction")
            group = "tied" if side == "TIE" else "aligned" if reference[k] == side else "opposed"
            buckets[group].append(row)
        result[attr] = {}
        for name, selected in buckets.items():
            if not selected:
                result[attr][name] = None
                continue
            s = summarize(selected)
            result[attr][name] = {
                k: s[k]
                for k in (
                    "n_blocks",
                    "n",
                    "correct",
                    "wrong",
                    "unknown",
                    "invalid",
                    "risk",
                )
            }
        for field in ("n_blocks", "n", "correct", "wrong", "unknown", "invalid"):
            check(
                sum(s[field] for s in result[attr].values() if s) == overall[field],
                "strata must partition participants",
            )
    return result


def build():
    from .revise import observed

    cues = read(WORK / "private" / "salience.json")
    rows = [r for part in ("dev", "validation", "test") for r in observed("baseline", part)]
    check(len(rows) == 480, "baseline only")
    return {m: contrast([r for r in rows if r["model"] == m], cues) for m in MODELS}


def audit(stats, report, attrs=CUES):
    check(set(report) == set(MODELS), "missing reader")
    for m in MODELS:
        overall = stats["all"][m]["baseline"]["scores"]
        check(set(report[m]) == set(attrs), "missing proxy")
        for groups in report[m].values():
            check(set(groups) == set(GROUPS), "missing stratum")
            for s in groups.values():
                if s is None:
                    continue
                check(
                    s["n"]
                    == 4 * s["n_blocks"]
                    == s["correct"] + s["wrong"] + s["unknown"] + s["invalid"],
                    "partition count",
                )
                answered = s["correct"] + s["wrong"]
                check(
                    s["risk"] == (s["wrong"] / answered if answered else None),
                    "partition risk",
                )
            for field in ("n_blocks", "n", "correct", "wrong", "unknown", "invalid"):
                check(
                    sum(s[field] for s in groups.values() if s) == overall[field],
                    "proxy sum",
                )
    for attr in attrs:
        for group in GROUPS:
            check(
                len({(report[m][attr][group] or {}).get("n") for m in MODELS}) == 1,
                "reader strata differ",
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verify", action="store_true")
    output = WORK / "aggregate" / "proxies.json"
    content = dumps(build()) + "\n"
    if p.parse_args().verify:
        check(output.read_bytes() == content.encode(), "changed proxy report")
    else:
        store(output, content)
    print("Verified three descriptive proxies for 480 baseline replies.")
