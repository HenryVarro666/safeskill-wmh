"""Exploratory, same-participant triplets matched on absolute axial distance."""

import random
from collections import defaultdict

from .core import ROOT, check, digest, dumps, read, save
from .cue_run import HOME as SOURCE
from .cue_run import MANIFEST
from .data import build, screen
from .external_data import acquire, catalog

HOME = ROOT / "distance06"


def triplets(c, area):
    """Index i is the larger slice, j a near partner, and k a far partner."""
    for i, n in enumerate(c):
        for j, m in enumerate(c):
            k = 2 * i - j
            if (
                0 <= k < len(c)
                and n - m >= 2
                and 100 * (n - m) <= 15 * n
                and n - c[k] >= 2
                and 5 * c[k] <= 2 * n
                and min(m, c[k]) * area >= 10
            ):
                yield i, j, k


def select(pool):
    """Optimize balance in anatomical direction, reuse, partner areas and distance."""
    dp = {0: (0, 0, 0, [])}
    for _, v in sorted(pool.items()):
        new = {}
        c, area, old = v["label1_counts"], v["pixel_mm2"], v["previous"]
        for n, (cost, size, dist, path) in dp.items():
            for i, j, k in v["options"]:
                key = n + (i > j)
                saved = sum(tuple(sorted((i, z))) in old for z in (j, k))
                score = (
                    cost - saved,
                    size - (c[j] + c[k]) * area,
                    dist + abs(i - j),
                    path + [(i, j, k)],
                )
                if key not in new or score < new[key]:
                    new[key] = score
        dp = new
    return min((abs(2 * n - len(pool)), *v) for n, v in dp.items())[-1]


def sides(ids, pool):
    rng = random.Random(60171)
    groups = defaultdict(list)
    for s in ids:
        groups[pool[s]["scanner"]].append(s)
    out = {}
    first = 0
    for scanner in sorted(groups):
        group = sorted(groups[scanner])
        rng.shuffle(group)
        for s in group:
            out[s] = ("LEFT", "RIGHT")[first % 2]
            first += 1
    return out


def make():
    old = read(SOURCE / "views.json")
    check(digest(dumps(old)) == MANIFEST, "study 05 drift")
    pins = catalog(SOURCE, verify=True)
    study = {r["subject"] for r in old if r["gap"] == "far"}
    previous = defaultdict(set)
    for r in old:
        if r["order"] == "ab":
            previous[r["subject"]].add((r["meta"]["left_z"], r["meta"]["right_z"]))
    pool = {}
    paths = {}
    for s in sorted(study):
        paths[s] = [
            SOURCE
            / "raw"
            / f"{acquire(SOURCE, pins[s][i : i + 2], False)['id']}.nii.gz"
            for i in (0, 2)
        ]
        meta = screen(s, pins[s], *paths[s], extension=True)
        opts = list(triplets(meta["label1_counts"], meta["pixel_mm2"]))
        if opts:
            meta.update(
                site=s.split("/")[1],
                source_directory=s,
                scanner=s[5:].rsplit("/", 1)[0],
                previous=previous[s],
                options=opts,
            )
            pool[s] = meta
    chosen = select(pool)
    layout = sides(sorted(pool), pool)
    rows = []
    for s, (i, j, k) in zip(sorted(pool), chosen, strict=True):
        r = pool[s]
        for gap, z in (("near", j), ("far", k)):
            pair = (i, z) if layout[s] == "LEFT" else (z, i)
            for item in build(HOME, gap, r, paths[s][0], pair):
                if item["condition"] == "ab" and item["lang"] == "en":
                    check(item["gold"] == layout[s], "misaligned anchor")
                    rows.append(
                        {
                            "subject": s,
                            "scanner": r["scanner"],
                            "gap": gap,
                            "anchor": i,
                            "partner": z,
                            "gold": item["gold"],
                            "distance": abs(i - z),
                            "sha": item["meta"]["sha256"],
                            "image": item["image"],
                            "area_gap": item["meta"]["gap"],
                        }
                    )
    check(len(rows) == len({r["sha"] for r in rows}) == 172, "stimuli")
    save(HOME / "views.json", rows)
    print(
        "Eligible",
        len(pool),
        "of",
        len(study),
        "reused",
        len({r["sha"] for r in rows} & {r["sha"] for r in old}),
        "superior near anchor",
        sum(i > j for i, j, _ in chosen),
        "digest",
        digest(dumps(rows)),
    )


if __name__ == "__main__":
    make()
