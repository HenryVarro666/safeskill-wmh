"""Compare annotation-derived salience proxies for the frozen AB slice pairs."""

import numpy as np

from . import core, overlays

NEIGHBORS = (
    (-1, -1),
    (-1, 0),
    (-1, 1),
    (0, -1),
    (0, 1),
    (1, -1),
    (1, 0),
    (1, 1),
)


def component_sizes(wmh):
    """Return each 2D 8-connected component's size in source voxels."""
    remaining = set(zip(*wmh.nonzero()))
    sizes = []
    while remaining:
        pending = [remaining.pop()]
        size = 0
        while pending:
            y, x = pending.pop()
            size += 1
            for dy, dx in NEIGHBORS:
                neighbor = (y + dy, x + dx)
                if neighbor in remaining:
                    remaining.remove(neighbor)
                    pending.append(neighbor)
        sizes.append(size)
    return sizes


def panel_proxies(annotation, intensity, expected_pixels, pixel_mm2):
    """Measure label-1 WMH on one native slice using unwindowed FLAIR."""
    wmh = annotation == 1
    sizes = component_sizes(wmh)
    if not sizes or sum(sizes) != expected_pixels:
        raise ValueError("Source label-1 count differs from the frozen slice")
    values = intensity[wmh]
    if not np.isfinite(values).all():
        raise ValueError("Nonfinite FLAIR intensity within the WMH annotation")
    return {
        "largest": max(sizes) * pixel_mm2,
        "count": len(sizes),
        "brightness": float(np.mean(values, dtype=np.float64)),
    }


def compare_panels(left, right):
    comparisons = {}
    for key, value in left.items():
        other = right[key]
        if value == other:
            comparisons[key] = "TIE"
        else:
            comparisons[key] = "LEFT" if value > other else "RIGHT"
    return comparisons


def main():
    raw_dirs = (
        core.WORK / "raw",
        core.PREVIOUS.parent / "local/wmh",
        core.PREVIOUS / "assets/wmh/raw",
    )
    blocks = overlays.read_blocks(core.WORK / "items.jsonl", subjects=60)
    result = {}
    for block, rows in blocks.items():
        ab, _ = overlays.ordered_rows(rows)
        meta = ab["meta"]
        # Reuse the source checksum, registration, area and frozen input checks.
        panels = overlays.render_panels(meta, raw_dirs)
        overlays.render_order(ab, panels, core.WORK)
        flair = overlays.load_volume(meta, "flair", raw_dirs).get_fdata()
        annotation = overlays.load_volume(meta, "mask", raw_dirs).get_fdata()
        measurements = []
        for side in ("left", "right"):
            z = meta[f"{side}_z"]
            measurements.append(
                panel_proxies(
                    annotation[:, :, z],
                    flair[:, :, z],
                    meta[f"{side}_pixels"],
                    meta["pixel_mm2"],
                )
            )
        result[block] = compare_panels(*measurements)
    core.save(core.WORK / "private/salience.json", result)
    print(f"Verified and saved salience comparisons for {len(result)} frozen AB pairs.")


if __name__ == "__main__":
    main()
