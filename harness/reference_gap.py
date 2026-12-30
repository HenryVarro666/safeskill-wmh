"""Audit reference direction on frozen near-gap and anchored large-gap pairs."""

import argparse
import math
from collections import Counter

import nibabel as nib
import numpy as np

from . import core, data, observers, overlays

MIN_AREA_MM2 = 10
MIN_DIFFERENCE_PIXELS = 2
MIN_GAP_PERCENT = 60
CATEGORIES = ("agree", "opposite", "tie")
DRAWS = 10_000
SEED = 0


def select_partner(counts, pixel_mm2, anchor_z):
    """Use the largest eligible smaller slice, with lower z breaking ties."""
    anchor = counts[anchor_z]
    candidates = [
        z
        for z, count in enumerate(counts)
        if count * pixel_mm2 >= MIN_AREA_MM2
        and anchor - count >= MIN_DIFFERENCE_PIXELS
        and 100 * (anchor - count) >= MIN_GAP_PERCENT * anchor
    ]
    return min(candidates, key=lambda z: (-counts[z], z), default=None)


def evaluate_pair(flair, source, files, zs, counts, pixel_mm2):
    left_z, right_z = sorted(zs)
    left, right = counts[left_z], counts[right_z]
    pair = {
        "left_z": left_z,
        "right_z": right_z,
        "left_pixels": left,
        "right_pixels": right,
        "left_mm2": left * pixel_mm2,
        "right_mm2": right * pixel_mm2,
        "gap": abs(left - right) / max(left, right),
        "gold": "LEFT" if left > right else "RIGHT",
    }
    for observer in observers.OBSERVERS:
        folder = f"additional_annotations/observer_{observer}/training/{source}"
        pair[observer] = observers.compare(flair, folder, files, pair)
    return pair


def read_evidence(root):
    blocks = overlays.read_blocks(root / "items.jsonl", 60)
    files = observers.annotations(root / "observers", fetch=False)
    records = data.catalog()[1]
    subjects = {}
    sources = set()
    for block, rows in sorted(blocks.items()):
        ab, _ = overlays.ordered_rows(rows)
        meta = ab["meta"]
        source = ab["source"]
        if source in sources:
            raise ValueError(f"Repeated training source: {block}")
        sources.add(source)
        pin = records[source]
        if (meta["flair_sha1"], meta["mask_sha1"]) != (pin[1], pin[3]):
            raise ValueError(f"Source checksum pin differs for {block}")
        paths = [data.retrieve(root, pin[i : i + 2], fetch=False) for i in (0, 2)]
        screened = data.screen(source, pin, *paths, extension="corner_limit_mm" in meta)
        counts = screened["label1_counts"]
        area = screened["pixel_mm2"]
        zs = (meta["left_z"], meta["right_z"])
        if (
            zs not in screened["eligible"]
            or screened["shape"] != meta["shape"]
            or not math.isclose(area, meta["pixel_mm2"], rel_tol=1e-9)
            or any(
                counts[z] != meta[f"{side}_pixels"]
                for side, z in zip(("left", "right"), zs)
            )
        ):
            raise ValueError(
                f"Frozen near pair differs from source annotation: {block}"
            )
        anchor = max(zs, key=counts.__getitem__)
        partner = select_partner(counts, area, anchor)
        flair = nib.as_closest_canonical(nib.load(paths[0]))
        near = evaluate_pair(flair, source, files, zs, counts, area)
        if near["gold"] != ab["gold"] or not math.isclose(
            near["gap"], meta["gap"], rel_tol=1e-9
        ):
            raise ValueError(f"Frozen near pair direction or gap differs: {block}")
        large = (
            None
            if partner is None
            else evaluate_pair(flair, source, files, (anchor, partner), counts, area)
        )
        subjects[block] = {
            "source": source,
            "anchor_z": anchor,
            "near": near,
            "large": large,
        }
    if sources != set(records):
        raise ValueError("Expected all challenge training subjects")
    return subjects


def joint_status(pair):
    return "/".join(pair[obs]["agreement"] for obs in observers.OBSERVERS)


def summarize(pairs):
    result = {"n": len(pairs)}
    for obs in observers.OBSERVERS:
        counts = Counter(pair[obs]["agreement"] for pair in pairs)
        result[obs] = {category: counts[category] for category in CATEGORIES}
    joint = Counter(map(joint_status, pairs))
    result["joint"] = {
        f"{a}/{b}": joint[f"{a}/{b}"] for a in CATEGORIES for b in CATEGORIES
    }
    result["both_agree"] = joint["agree/agree"]
    return result


def indicators(pair):
    values = {
        f"{observer}_{category}": int(pair[observer]["agreement"] == category)
        for observer in observers.OBSERVERS
        for category in CATEGORIES
    }
    values["both_agree"] = int(joint_status(pair) == "agree/agree")
    return values


def paired_change(near, large, *, draws=DRAWS, seed=SEED):
    if len(near) != len(large):
        raise ValueError(
            "Paired comparison requires equal numbers of near and large pairs"
        )
    if not near:
        return {}
    before = [indicators(pair) for pair in near]
    after = [indicators(pair) for pair in large]
    indices = np.random.default_rng(seed).integers(len(near), size=(draws, len(near)))
    changes = {}
    for metric in before[0]:
        delta = np.array([b[metric] - a[metric] for a, b in zip(before, after)])
        lo, hi = np.percentile(delta[indices].mean(axis=1), (2.5, 97.5))
        changes[metric] = {
            "gained": int(np.count_nonzero(delta == 1)),
            "lost": int(np.count_nonzero(delta == -1)),
            "difference_pp": float(delta.mean() * 100),
            "ci95_pp": [float(lo * 100), float(hi * 100)],
        }
    return changes


def report(subjects):
    all_near = [item["near"] for item in subjects.values()]
    matched = [item for item in subjects.values() if item["large"] is not None]
    near, large = ([item[gap] for item in matched] for gap in ("near", "large"))
    return {
        "scope": "Original challenge training subjects. Additional annotations O3/O4.",
        "definitions": {
            "near": "Frozen AB pair.",
            "large": "Hold the larger main-annotation slice fixed and choose the largest "
            "eligible smaller slice. Break ties by lower RAS axial index.",
            "minimum_smaller_area_mm2": MIN_AREA_MM2,
            "minimum_difference_pixels": MIN_DIFFERENCE_PIXELS,
            "minimum_relative_gap_percent": MIN_GAP_PERCENT,
            "agreement": "Direction relative to each pair's main-annotation direction.",
            "joint": "O3/O4 categories in that order.",
            "paired_change": "Large minus near on matched subjects only. "
            "95% percentile bootstrap over subjects in percentage points.",
        },
        "bootstrap": {"draws": DRAWS, "seed": SEED},
        "near_all": summarize(all_near),
        "near_matched": summarize(near),
        "large_matched": summarize(large),
        "no_large_pair": len(all_near) - len(large),
        "paired_change": paired_change(near, large),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    subjects = read_evidence(core.WORK)
    core.save(core.ROOT / "evidence05/references.json", subjects)
    core.save(core.ROOT / "reports/reference_gap.json", report(subjects))
    print(f"Verified and saved the reference gap audit for {len(subjects)} subjects.")


if __name__ == "__main__":
    main()
