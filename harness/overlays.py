"""Render and verify local WMH label-1 review overlays.

Each output shares the model input's filename and panel geometry. Raw
annotations and outputs are local review material.
"""

import argparse
import hashlib
import json
import math
from collections import defaultdict
from io import BytesIO
from itertools import product
from pathlib import Path

import nibabel as nib
import numpy as np
from PIL import Image

PROJECT = Path(__file__).resolve().parents[1]
PANEL = 384
SIDE_FIELDS = ("z", "pixels", "mm2")
SOURCE_FIELDS = (
    "flair_source",
    "mask_source",
    "flair_sha1",
    "mask_sha1",
    "shape",
    "pixel_mm2",
    "window_positive_p005_p997",
)


def read_blocks(manifest, subjects):
    blocks = defaultdict(dict)
    for line in manifest.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        key = (row["condition"], row["lang"])
        block = blocks[row["block"]]
        if key in block:
            raise ValueError(f"Duplicate condition and language in {row['block']}")
        block[key] = row
    if len(blocks) != subjects:
        raise ValueError(f"Expected {subjects} subjects, found {len(blocks)}")
    return blocks


def ordered_rows(block):
    if set(block) != set(product(("ab", "ba"), ("en", "zh"))):
        raise ValueError("Expected both panel orders in both languages")
    ab, ba = [block[condition, "en"] for condition in ("ab", "ba")]
    for row in (ab, ba):
        translated = block[row["condition"], "zh"]
        if any(row[key] != translated[key] for key in ("image", "meta", "gold", "source")):
            raise ValueError(f"Language variants disagree in {row['block']}")
    ab_meta, ba_meta = ab["meta"], ba["meta"]
    geometry_fields = ("corner_error_mm", "corner_limit_mm", "max_index_error_voxels")
    if ab["source"] != ba["source"] or any(
        ab_meta.get(key) != ba_meta.get(key) for key in (*SOURCE_FIELDS, *geometry_fields)
    ):
        raise ValueError(f"Source volume changes between orders in {ab['block']}")
    for side, opposite in (("left", "right"), ("right", "left")):
        if any(
            ab_meta[f"{side}_{field}"] != ba_meta[f"{opposite}_{field}"] for field in SIDE_FIELDS
        ):
            raise ValueError(f"Panels do not reverse in {ab['block']}")
    if ab_meta["left_z"] >= ab_meta["right_z"]:
        raise ValueError(f"Expected ascending axial indices in AB for {ab['block']}")
    return ab, ba


def load_volume(meta, kind, raw_dirs):
    filename = meta[f"{kind}_source"].rsplit("/", 1)[-1] + ".nii.gz"
    for directory in raw_dirs:
        candidate = directory / filename
        if candidate.is_file():
            with candidate.open("rb") as handle:
                digest = hashlib.file_digest(handle, "sha1").hexdigest()
            if digest != meta[f"{kind}_sha1"]:
                raise ValueError(f"Source checksum differs: {candidate}")
            return nib.as_closest_canonical(nib.load(candidate))
    raise FileNotFoundError(f"No local {kind} volume for {filename}")


def render_panels(meta, raw_dirs):
    flair = load_volume(meta, "flair", raw_dirs)
    mask = load_volume(meta, "mask", raw_dirs)
    for vol in (flair, mask):
        if (
            len(vol.shape) != 3
            or list(vol.shape) != meta["shape"]
            or nib.aff2axcodes(vol.affine) != ("R", "A", "S")
            or vol.header.get_xyzt_units()[0] != "mm"
        ):
            raise ValueError("Source geometry differs from manifest")
    corners = list(product(*[(0, n - 1) for n in flair.shape]))
    delta = nib.affines.apply_affine(flair.affine, corners) - nib.affines.apply_affine(
        mask.affine, corners
    )
    corner_error = float(np.linalg.norm(delta, axis=1).max())
    if not math.isclose(corner_error, meta["corner_error_mm"], rel_tol=1e-8, abs_tol=1e-8):
        raise ValueError("World-space corner error differs from manifest")
    corner_limit = meta.get("corner_limit_mm", 0.01)
    if not 0 <= corner_error < corner_limit:
        raise ValueError(f"FLAIR and annotation corners disagree by at least {corner_limit} mm")
    if "max_index_error_voxels" in meta:
        index_error = max(
            float(
                np.abs(
                    nib.affines.apply_affine(np.linalg.solve(target.affine, source.affine), corners)
                    - corners
                ).max()
            )
            for source, target in ((flair, mask), (mask, flair))
        )
        if not math.isclose(
            index_error, meta["max_index_error_voxels"], rel_tol=1e-8, abs_tol=1e-8
        ):
            raise ValueError("Voxel-space corner error differs from manifest")
        if not index_error < 0.5:
            raise ValueError("FLAIR and annotation differ by at least half a voxel along one axis")
    elif corner_limit != 0.01:
        raise ValueError("Missing voxel-space corner error for expanded geometry tolerance")

    pixel_mm2 = float(np.linalg.norm(np.cross(mask.affine[:3, 0], mask.affine[:3, 1])))
    if not math.isclose(meta["pixel_mm2"], pixel_mm2, rel_tol=1e-9):
        raise ValueError("Source pixel area differs from manifest")
    physical_size = np.array(flair.shape[:2]) * nib.affines.voxel_sizes(flair.affine)[:2]
    scale = PANEL / max(physical_size)
    size = tuple(round(length * scale) for length in physical_size)
    offset = tuple((PANEL - length) // 2 for length in size)

    intensities = flair.get_fdata(dtype=np.float32)
    labels = mask.get_fdata(dtype=np.float32)
    lo, hi = meta["window_positive_p005_p997"]
    if not hi > lo or not np.isfinite((lo, hi)).all():
        raise ValueError("Invalid FLAIR window")

    panels = {}
    for side in ("left", "right"):
        z = meta[f"{side}_z"]
        if not 0 <= z < flair.shape[2]:
            raise ValueError(f"Axial index exceeds source volume: {z}")
        axial = labels[:, :, z].T[::-1]
        if not np.isin(axial, (0, 1, 2)).all():
            raise ValueError(f"Unexpected annotation label on slice {z}")
        wmh = axial == 1
        count = int(np.count_nonzero(wmh))
        if count != meta[f"{side}_pixels"]:
            raise ValueError(f"Label-1 pixel count differs on slice {z}")
        if not math.isclose(count * pixel_mm2, meta[f"{side}_mm2"], rel_tol=1e-9):
            raise ValueError(f"Label-1 area differs on slice {z}")

        alpha = Image.new("L", (PANEL, PANEL))
        alpha.paste(
            Image.fromarray(np.uint8(wmh) * 144).resize(size, Image.Resampling.NEAREST), offset
        )
        if set(np.unique(np.asarray(alpha))) != {0, 144}:
            raise ValueError(f"Empty or interpolated annotation on slice {z}")
        overlay = Image.new("RGBA", alpha.size, (255, 0, 0, 0))
        overlay.putalpha(alpha)

        gray = np.clip((intensities[:, :, z].T[::-1] - lo) / (hi - lo), 0, 1)
        panel = Image.new("L", alpha.size)
        panel.paste(
            Image.fromarray(np.rint(255 * gray).astype("uint8")).resize(
                size, Image.Resampling.LANCZOS
            ),
            offset,
        )
        panels[z] = panel, overlay
    return panels


def render_order(row, panels, dataset):
    meta = row["meta"]
    left, right = meta["left_pixels"], meta["right_pixels"]
    if left == right or row["gold"] != ("LEFT" if left > right else "RIGHT"):
        raise ValueError(f"Gold answer disagrees with source area in {row['id']}")
    if min(meta["left_mm2"], meta["right_mm2"]) < 10 or abs(left - right) < 2:
        raise ValueError(f"Source areas do not meet the minimums in {row['id']}")
    if 100 * abs(left - right) > 15 * max(left, right):
        raise ValueError(f"Source areas differ by more than 15% in {row['id']}")
    if not math.isclose(abs(left - right) / max(left, right), meta["gap"], rel_tol=1e-9):
        raise ValueError(f"Relative area gap differs in {row['id']}")
    image_path = dataset / row["image"]
    if hashlib.sha256(image_path.read_bytes()).hexdigest() != meta["sha256"]:
        raise ValueError(f"Input checksum differs: {image_path}")

    display = Image.new("RGB", (2 * PANEL, PANEL))
    overlay = Image.new("RGBA", display.size)
    for side, x in (("left", 0), ("right", PANEL)):
        panel, mask = panels[meta[f"{side}_z"]]
        display.paste(panel, (x, 0))
        overlay.paste(mask, (x, 0))
    with Image.open(image_path) as frozen:
        if (frozen.mode, frozen.size, frozen.tobytes()) != (
            display.mode,
            display.size,
            display.tobytes(),
        ):
            raise ValueError(f"Re-rendered FLAIR pixels differ: {image_path}")
    return image_path.name, overlay


def build(dataset, raw_dirs, subjects, reference_dir=None):
    blocks = read_blocks(dataset / "items.jsonl", subjects)
    overlays = {}
    legacy_matches = 0
    order_changes = 0
    sources = set()
    for block in blocks.values():
        ab, ba = ordered_rows(block)
        source_pair = tuple(ab["meta"][f"{kind}_sha1"] for kind in ("flair", "mask"))
        if source_pair in sources:
            raise ValueError(f"Repeated source pair in {ab['block']}")
        sources.add(source_pair)
        panels = render_panels(ab["meta"], raw_dirs)
        for row in (ab, ba):
            filename, overlay = render_order(row, panels, dataset)
            if filename in overlays:
                raise ValueError(f"Repeated input filename: {filename}")
            legacy_path = reference_dir / filename if reference_dir is not None else None
            if legacy_path is not None and legacy_path.is_file():
                with Image.open(legacy_path) as legacy:
                    if (legacy.mode, legacy.size, legacy.tobytes()) != (
                        overlay.mode,
                        overlay.size,
                        overlay.tobytes(),
                    ):
                        raise ValueError(f"Legacy overlay pixels differ: {legacy_path}")
                legacy_matches += 1
            alpha = np.asarray(overlay.getchannel("A"))
            display_left = np.count_nonzero(alpha[:, :PANEL])
            display_right = np.count_nonzero(alpha[:, PANEL:])
            display_gold = "UNKNOWN"
            if display_left != display_right:
                display_gold = "LEFT" if display_left > display_right else "RIGHT"
            if display_gold != row["gold"]:
                order_changes += 1
            buffer = BytesIO()
            overlay.save(buffer, format="PNG")
            overlays[filename] = buffer.getvalue()

    if reference_dir is not None:
        legacy_names = {path.name for path in reference_dir.glob("*.png")}
        if not legacy_names or legacy_names - overlays.keys():
            raise ValueError("Missing legacy reference overlays")
    output_dir = dataset / "overlays"
    output_dir.mkdir(exist_ok=True)
    for filename, data in overlays.items():
        output = output_dir / filename
        if output.exists() and output.read_bytes() == data:
            continue
        output.write_bytes(data)
    print(f"Verified {4 * len(blocks)} items and wrote {len(overlays)} overlays.")
    if reference_dir is not None:
        print(f"Matched {legacy_matches} legacy overlays pixel for pixel.")
    print(
        f"Display rasterization changes or ties the area order in {order_changes} ordered panel pairs."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=PROJECT / "wmh60")
    parser.add_argument(
        "--raw-dir", type=Path, action="append", help="Additional local volume directory"
    )
    parser.add_argument("--subjects", type=int, default=60)
    parser.add_argument(
        "--reference-dir", type=Path, help="Compare existing reference PNGs pixel for pixel"
    )
    args = parser.parse_args()
    raw_dirs = [
        args.dataset / "raw",
        *(args.raw_dir or []),
        PROJECT / "multimodal/local/wmh",
        PROJECT / "multimodal/challenge/assets/wmh/raw",
    ]
    build(args.dataset, raw_dirs, args.subjects, args.reference_dir)


if __name__ == "__main__":
    main()
