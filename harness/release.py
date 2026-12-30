"""Derive aggregate candidates for manual review. No upload or Git operations."""

import argparse
import re
from copy import deepcopy

from .core import MODELS, ROOT, WORK, check, dumps, read, store
from .explain import audit

PUBLIC_CUES = ("brightness", "count")
DIAGNOSTICS = (
    "all_agree",
    "both_opposite",
    "one_opposite",
    "any_disagreement",
    "gt10_le15",
    "gt5_le10",
    "le5",
)


def counts(row):
    """Omit stratum-specific abstentions and denominators that reveal them."""
    return {k: row[k] for k in ("n_blocks", "n", "wrong")} if row else None


def check_public(stats, public):
    check(set(public) == set(MODELS), "reader coverage")
    for m in MODELS:
        check(set(public[m]) == set(PUBLIC_CUES), "unexpected comparison")
        baseline = stats["all"][m]["baseline"]
        diag = baseline["diagnostics"]
        check(
            set(diag) == {*DIAGNOSTICS, "four_wrong", "four_wrong_despite_agreement"}, "diagnostics"
        )
        partitions = [
            [diag[k] for k in subset]
            for subset in (
                ("all_agree", "both_opposite", "one_opposite"),
                ("gt10_le15", "gt5_le10", "le5"),
                ("all_agree", "any_disagreement"),
            )
        ]
        for group in public[m].values():
            check(set(group) == {"aligned", "opposed", "tied"}, "unexpected group")
            partitions.append(list(group.values()))
        for rows in partitions:
            for r in filter(None, rows):
                check(
                    r == counts(r) and r["n"] == 4 * r["n_blocks"] and 0 <= r["wrong"] <= r["n"],
                    "check public diagnostic fields",
                )
                check(r["n_blocks"] >= 10, "small group")
            for k in ("n_blocks", "n", "wrong"):
                check(sum(r[k] for r in rows if r) == baseline["scores"][k], "partition total")


def reduce_tables(stats, proxies):
    """Keep the combined cohort diagnostics, suppress small subdivisions jointly."""
    stats = deepcopy(stats)
    public = {
        m: {k: {name: counts(row) for name, row in proxies[m][k].items()} for k in PUBLIC_CUES}
        for m in MODELS
    }
    for part in ("all", "test", "validation", "dev"):
        for m in MODELS:
            for record in stats[part][m].values():
                diagnostics = record.pop("diagnostics", {})
                if part == "all":
                    record["diagnostics"] = {k: counts(diagnostics[k]) for k in DIAGNOSTICS}
                    for k in ("four_wrong", "four_wrong_despite_agreement"):
                        record["diagnostics"][k] = diagnostics[k]
                del record["by_level"]
                if part in ("dev", "validation"):
                    record["scores"] = {
                        k: v for k, v in record["scores"].items() if "higher_slice" not in k
                    }

    def check_size(node):
        if isinstance(node, dict):
            if "n_blocks" in node:
                check(node["n_blocks"] >= 10, "small group")
            for v in node.values():
                check_size(v)
        elif isinstance(node, list):
            for v in node:
                check_size(v)

    check_size(stats)
    check_size(public)
    return stats, public


def package():
    src = WORK / "aggregate"
    stats, proxies = read(src / "results.json"), read(src / "proxies.json")
    audit(stats, proxies)
    summary, public = reduce_tables(stats, proxies)
    check_public(summary, public)
    files = {
        name: (src / name).read_bytes()
        for name in ("counts.csv", "outcomes.svg", "trajectory.json", "policies.json")
    }
    files["results.json"] = (dumps(summary) + "\n").encode()
    files["proxies.json"] = (dumps(public) + "\n").encode()
    for name, content in files.items():
        check(
            not re.search(
                rb"wmh_[0-9]|/Users/|/home/|@|data:image|\.nii\.gz|file://|_ids\"|"
                rb"\b(?:gh[pousr]_|sk-proj-|github_pat_)",
                content,
                re.IGNORECASE,
            ),
            "manual review required for " + name,
        )
    return files


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--verify", action="store_true", help="Compare the reviewed release to local data"
    )
    verify = ap.parse_args().verify
    for name, data in package().items():
        if verify:
            check((ROOT / "reports" / name).read_bytes() == data, "release differs: " + name)
        else:
            store(WORK / "release" / name, data)
    print(
        "Verified six release files."
        if verify
        else "Review the six local files under wmh60/release."
    )
