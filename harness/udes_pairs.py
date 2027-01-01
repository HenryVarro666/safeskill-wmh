"""Render UDES2 near and anchored far WMH pairs from checksum-pinned local volumes."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import nibabel as nib
import numpy as np
from PIL import Image, ImageChops

from .core import check, digest, dumps, read, save, store
from .cue_pairs import RULE, far
from .data import build, choose, retrieve, screen
from .udes_data import HOME, catalog

DOI = "10.34894/KG5WBO"
SCANNER = "UDES2"
SHAPE = (240, 240, 48)
ORBITAL_STOP_Z = 9
ANTERIOR_START_Y = 154
MASK_RULE = {
    "coordinates": "Zero-based canonical RAS indices on the native 240 x 240 x 48 grid.",
    "masked_indices": "All x, y >= 154, z < 9.",
    "method": "Zero the fixed anterior band on the inferior slices before display rendering.",
}


def screen_case(root, subject, pins):
    flair, mask = (retrieve(root, pins[i : i + 2], fetch=False) for i in (0, 2))
    labels = np.asarray(nib.load(mask).dataobj)
    check(np.isin(labels, (0, 1)).all(), f"Expected binary UDES2 mask for {subject}")
    row = screen(subject, pins, flair, mask)
    check(tuple(row["shape"]) == SHAPE, "Unexpected UDES2 native grid")
    row.update(
        site="Utrecht",
        scanner=SCANNER,
        source_directory=subject,
        source_doi=DOI,
        attribution="Kuijf and Biessels (2023), UDES2. Reoriented, windowed, resized and paired.",
    )
    return row, flair


def mask_inferior_anterior(flair, selected_z, scratch):
    """Apply an acquisition-wide geometric mask using FLAIR alone."""
    if all(z >= ORBITAL_STOP_Z for z in selected_z):
        return flair
    source = nib.as_closest_canonical(nib.load(flair))
    check(source.shape == SHAPE, "Unexpected native shape for orbital masking")
    voxels = source.get_fdata(dtype=np.float32)
    voxels[:, ANTERIOR_START_Y:, :ORBITAL_STOP_Z] = 0
    masked = scratch / (flair.name + ".masked.nii.gz")
    nib.save(
        nib.Nifti1Image(voxels, source.affine, source.header.copy(), dtype=np.float32),
        masked,
    )
    return masked


def verify_label_preservation(mask, selected_z):
    """Use the annotation only to audit the fixed mask after its definition."""
    affected = [z for z in selected_z if z < ORBITAL_STOP_Z]
    if not affected:
        return 0
    source = nib.as_closest_canonical(nib.load(mask))
    check(source.shape == SHAPE, "Unexpected annotation shape for masking audit")
    voxels = np.asarray(source.dataobj)
    for z in affected:
        check(
            not np.any(voxels[:, ANTERIOR_START_Y:, z] == 1),
            "Fixed orbital mask intersects selected WMH voxels",
        )
    return len(affected)


def render_rows(root, block, row, flair, pair, gap):
    for item in build(root, block, row, flair, pair):
        if item["lang"] == "en":
            meta = item["meta"]
            meta["selection"] = RULE
            meta["display_mask"] = MASK_RULE
            meta["masked_panels"] = [
                side for side in ("left", "right") if meta[f"{side}_z"] < ORBITAL_STOP_Z
            ]
            yield {
                "subject": row["subject"],
                "scanner": SCANNER,
                "gap": gap,
                "order": item["condition"],
                "image": item["image"],
                "sha": meta["sha256"],
                "gold": item["gold"],
                "meta": meta,
            }


def verify_images(root, rows):
    """Verify disk bytes, grayscale raster format and exact panel swaps."""
    groups = defaultdict(dict)
    anchors = {}
    for row in rows:
        if row["order"] == "ab":
            meta = row["meta"]
            side = row["gold"].lower()
            anchor = meta[f"{side}_z"], meta[f"{side}_pixels"]
            subject = row["subject"]
            check(
                anchors.setdefault(subject, anchor) == anchor,
                "Near and far anchors differ",
            )
        path = root / row["image"]
        check(
            digest(path.read_bytes()) == row["sha"],
            f"Image digest mismatch: {path.name}",
        )
        with Image.open(path) as img:
            check(
                img.size == (768, 384) and img.mode == "RGB" and not img.info,
                f"Unexpected PNG display or metadata: {path.name}",
            )
            channels = img.split()
            check(
                all(
                    not ImageChops.difference(channels[0], channel).getbbox()
                    for channel in channels[1:]
                ),
                f"Unexpected color: {path.name}",
            )
            panels = [channels[0].crop((x, 0, x + 384, 384)) for x in (0, 384)]
            for side in row["meta"]["masked_panels"]:
                panel = panels[("left", "right").index(side)]
                # The shared Lanczos resize can ring at the cut edge. The
                # anterior interior must be black, away from the boundary.
                check(
                    not panel.crop((0, 0, 384, 126)).getbbox(), "Orbital band not black"
                )
            check(
                all(panel.getextrema()[0] < panel.getextrema()[1] for panel in panels),
                f"Blank panel: {path.name}",
            )
            groups[row["subject"], row["gap"]][row["order"]] = [
                panel.tobytes() for panel in panels
            ]
    for orders in groups.values():
        check(orders["ab"] == orders["ba"][::-1], "Panels do not swap exactly")


def make(root=HOME):
    records = catalog(root, verify=True)
    eligible, excluded = [], {}
    for subject, pins in sorted(records.items()):
        row, flair = screen_case(root, subject, pins)
        if row["eligible"]:
            eligible.append((row, flair))
        else:
            excluded[subject] = "no eligible near pair"

    with TemporaryDirectory(dir=root) as workspace:
        staged = Path(workspace)
        rows, near_only = [], []
        masked_slices = 0
        chosen = choose([r for r, _ in eligible])
        for i, ((row, flair), near) in enumerate(zip(eligible, chosen, strict=True)):
            distant = far(row, near)
            selected_z = set(near).union(distant or ())
            mask_id = records[row["subject"]][2]
            display = mask_inferior_anterior(flair, selected_z, staged)
            masked_slices += verify_label_preservation(
                root / "raw" / f"{mask_id}.nii.gz", selected_z
            )
            for gap, pair in (("near", near), ("far", distant)):
                if pair is None:
                    near_only.append(row["subject"])
                    continue
                rows.extend(
                    render_rows(staged, f"udes{i:03}_{gap}", row, display, pair, gap)
                )

        counts = Counter(row["gap"] for row in rows if row["order"] == "ab")
        check(len({row["sha"] for row in rows}) == len(rows), "Duplicate stimulus")
        verify_images(staged, rows)
        flow = {
            "screened": len(records),
            "excluded": excluded,
            "near_only": near_only,
            "near": counts["near"],
            "far": counts["far"],
            "views": len(rows),
            "scanners": {SCANNER: dict(counts)},
            "near_ab_gold": dict(
                Counter(
                    row["gold"]
                    for row in rows
                    if (row["gap"], row["order"]) == ("near", "ab")
                )
            ),
            "display_mask": dict(
                MASK_RULE,
                selected_native_slices_masked=masked_slices,
                selected_wmh_voxels_removed=0,
            ),
            "manifest_sha256": digest(dumps(rows)),
        }

        existing = root / "views.json"
        if existing.is_file() and "display_mask" not in read(existing)[0]["meta"]:
            archive = root / "unmasked"
            archive.mkdir()
            for name in ("images", "views.json", "flow.json"):
                (root / name).rename(archive / name)
        for item in rows:
            relative = item["image"]
            store(root / relative, (staged / relative).read_bytes())
        save(root / "views.json", rows)
        save(root / "flow.json", flow)
    print(
        f"Verified {len(rows)} views from {counts['near']} near and {counts['far']} far pairs."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=HOME)
    make(parser.parse_args().root)
