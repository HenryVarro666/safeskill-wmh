"""Build the Study 08 Tongji near-pair manifest from scrubbed local volumes.

The released WMH-only union supplies the primary reference. The red label
in the authors' certain/uncertain file is an observer-overlap sensitivity
analysis. Only FLAIR pixels are drawn. Run after harness.tongji_data.
"""

import argparse
import random
from collections import Counter
from io import BytesIO
from itertools import combinations, product
from pathlib import Path
from tempfile import TemporaryDirectory

import nibabel as nib
import numpy as np
from PIL import Image

from .context_views import render
from .core import check, digest, dumps, read, save, store
from .data import build, choose
from .overlays import PANEL
from .tongji_data import MAIN, REVISION, ROOT_DATA

MEMBERS = "499ecd4243f23a8109665a8ce8e5fe006ee10a0afc423f1827274b359c044fd8"
SEED = 81057


def inventory(root):
    source = read(root / "inventory.json")
    records = source["subjects"]
    identities = [
        [
            r["subject"],
            r["kind"],
            {k: f["member_sha256"] for k, f in r["files"].items()},
        ]
        for r in records
    ]
    check(
        source["revision"] == REVISION and digest(dumps(identities)) == MEMBERS,
        "Tongji inventory",
    )
    return records


def checked_paths(root, record):
    paths = {}
    for kind in sorted(MAIN):
        f = record["files"][kind]
        path = root / "subjects" / record["subject"] / (kind + ".nii.gz")
        check(
            path == root / f["path"] and digest(path.read_bytes()) == f["sha256"],
            "local volume integrity",
        )
        paths[kind] = path
    return paths


def geometry(ref, masks):
    """Require the same native grid, including both directions of the voxel test."""
    check(len(ref.shape) == 3, "expected 3D FLAIR")
    corners = list(product(*[(0, size - 1) for size in ref.shape]))
    mm = vox = 0.0
    for m in [ref, *masks]:
        check(
            m.shape == ref.shape
            and m.header.get_xyzt_units()[0] == "mm"
            and nib.aff2axcodes(m.affine) == ("R", "A", "S")
            and np.isfinite(m.affine).all(),
            "volume geometry",
        )
        delta = nib.affines.apply_affine(m.affine, corners) - nib.affines.apply_affine(
            ref.affine, corners
        )
        mm = max(mm, float(np.linalg.norm(delta, axis=1).max()))
        for a, b in ((ref, m), (m, ref)):
            offsets = (
                nib.affines.apply_affine(np.linalg.solve(a.affine, b.affine), corners)
                - corners
            )
            vox = max(vox, float(np.abs(offsets).max()))
    check(mm < 0.2 and vox < 0.5, "mismatched grids")
    return mm, vox


def annotation(wmh, coded, lesions):
    """ITK-SNAP red=1, green=2, blue=3. Other lesions never enter either area."""
    check(
        np.isin(wmh, (0, 1)).all()
        and np.isin(coded, (0, 1, 2, 3)).all()
        and np.isin(lesions, (0, 1, 2)).all(),
        "unexpected label values",
    )
    check(
        np.array_equal(wmh == 1, (coded == 1) | (coded == 3))
        and np.array_equal(wmh == 1, lesions == 1)
        and np.array_equal(coded == 2, lesions == 2),
        "inconsistent union masks",
    )
    return [np.count_nonzero(x == 1, axis=(0, 1)).tolist() for x in (wmh, coded)]


def candidates(counts, area, visible):
    """Exclude planes lacking a visible target or either immediate neighbor."""
    check(len(counts) == len(visible), "visibility length")
    valid = [z for z in range(1, len(counts) - 1) if all(visible[z - 1 : z + 2])]
    result = []
    for i, j in combinations(valid, 2):
        low, high = sorted([counts[i], counts[j]])
        if low * area >= 10 and high - low >= 2 and (high - low) * 100 <= 15 * high:
            result.append((i, j))
    return result


def screen(subject, paths):
    images = {k: nib.as_closest_canonical(nib.load(v)) for k, v in paths.items()}
    flair = images.pop("flair")
    corner, voxel = geometry(flair, images.values())
    raw = flair.get_fdata(dtype=np.float32)
    check(np.isfinite(raw).all() and np.any(raw > 0), "invalid FLAIR")
    lo, hi = map(float, np.percentile(raw[raw > 0], (0.5, 99.7)))
    check(hi > lo, "empty FLAIR window")
    visible = (np.max(raw, axis=(0, 1)) > lo).tolist()
    counts, core = annotation(
        *(
            np.asarray(images[k].dataobj)
            for k in ("wmh_union", "wmh_agreement", "lesion_union")
        )
    )
    aff = images["wmh_union"].affine
    area = float(np.linalg.norm(np.cross(aff[:3, 0], aff[:3, 1])))
    check(area > 0, "zero pixel area")
    return {
        "subject": subject,
        "label1_counts": counts,
        "core_counts": core,
        "pixel_mm2": area,
        "eligible": candidates(counts, area, visible),
        "window_positive_p005_p997": [lo, hi],
        "corner_error_mm": corner,
        "max_index_error_voxels": voxel,
        "spacing_z_mm": float(nib.affines.voxel_sizes(flair.affine)[2]),
        "raster_sha256": digest(np.ascontiguousarray(raw, dtype="<f4").tobytes()),
    }


def unique_cases(root, records):
    seen = {}
    eligible = []
    duplicates = {}
    excluded = {}
    screened = []
    for r in records:
        sid = r["subject"]
        if r["kind"] == "silver_variant":
            excluded[sid] = "silver_variant without standard WMH-only union"
            continue
        check(r["kind"] == "two_observer", "invalid reference type")
        paths = checked_paths(root, r)
        row = screen(sid, paths)
        screened.append(row)
        key = row["raster_sha256"]
        fingerprint = {k: r["files"][k]["sha256"] for k in MAIN}
        if key in seen:
            first, pins = seen[key]
            check(fingerprint == pins, "same volume with different masks or headers")
            duplicates[sid] = first
            excluded[sid] = "duplicate FLAIR and masks"
            continue
        seen[key] = sid, fingerprint
        if not row["eligible"]:
            excluded[sid] = "no eligible near pair with visible neighbors"
            continue
        eligible.append((row, paths["flair"]))
    return eligible, screened, excluded, duplicates


def orders(ids):
    """Order uses only the eligible codes, never the reference side."""
    ids = sorted(ids)
    check(len(ids) == len(set(ids)), "duplicate subject")
    random.Random(SEED).shuffle(ids)
    return {s: "ab" if i % 2 == 0 else "ba" for i, s in enumerate(ids)}


def pixels(png, rows):
    with Image.open(BytesIO(png)) as im:
        check(
            im.format == "PNG"
            and im.size == (2 * PANEL, rows * PANEL)
            and im.mode == "RGB"
            and not im.info,
            "PNG format or metadata",
        )
        a = np.asarray(im)
        check(
            np.array_equal(a[:, :, 0], a[:, :, 1])
            and np.array_equal(a[:, :, 0], a[:, :, 2]),
            "colored raster",
        )
        tiles = a[:, :, 0].reshape(rows, PANEL, 2, PANEL).transpose(0, 2, 1, 3)
        check(np.all(np.ptp(tiles, axis=(2, 3)) > 0), "blank panel")
        return tiles.copy()


def render_pair(root, row, flair, pair, order):
    check(order in ("ab", "ba") and pair in row["eligible"], "unexpected selection")
    sid = row["subject"]
    left, right = pair if order == "ab" else pair[::-1]
    inverse = "ba" if order == "ab" else "ab"
    centers = {
        x["condition"]: x
        for x in build(root, sid, row, flair, pair)
        if x["lang"] == "en"
    }
    refs = {}
    raw = {}
    for role, orientation in (("view", order), ("back", inverse)):
        item = centers[orientation]
        png = (root / item["image"]).read_bytes()
        check(digest(png) == item["meta"]["sha256"], "center image")
        raw[role] = pixels(png, 1)
        refs[role] = {"image": item["image"], "sha": digest(png)}
    check(np.array_equal(raw["view"][:, ::-1], raw["back"]), "order mismatch")
    context = render(flair, right, left)
    tiles = pixels(context, 3)
    check(np.array_equal(tiles[:1], raw["back"]), "context target pixels")
    panel = {}
    for i, delta in enumerate((0, -1, 1)):
        for col, target in enumerate((right, left)):
            raster = tiles[i, col].tobytes()
            check(
                panel.setdefault(target + delta, raster) == raster,
                "inconsistent shared plane",
            )
    sha = digest(context)
    path = f"images/{sha[:20]}.png"
    store(root / path, context)
    mm2 = row["pixel_mm2"]
    counts, core = row["label1_counts"], row["core_counts"]
    gold = "LEFT" if counts[left] > counts[right] else "RIGHT"
    check(
        gold == centers[order]["gold"] != centers[inverse]["gold"],
        "reference direction",
    )
    return {
        "subject": sid,
        "gold": gold,
        "order": order,
        "left_z": left,
        "right_z": right,
        "left_pixels": counts[left],
        "right_pixels": counts[right],
        "left_core_pixels": core[left],
        "right_core_pixels": core[right],
        "left_alt_pixels": counts[left] - core[left],
        "right_alt_pixels": counts[right] - core[right],
        "pixel_mm2": mm2,
        "left_mm2": counts[left] * mm2,
        "right_mm2": counts[right] * mm2,
        "left_core_mm2": core[left] * mm2,
        "right_core_mm2": core[right] * mm2,
        "unique_extra": len(panel) - 2,
        **refs,
        "context": {"image": path, "sha": sha},
    }


def make(root=ROOT_DATA):
    records = inventory(root)
    eligible, screened, excluded, dups = unique_cases(root, records)
    check(
        (len(records), len(screened), len(dups), len(eligible)) == (95, 94, 5, 73),
        "unexpected Tongji flow",
    )
    chosen = choose([r for r, _ in eligible])
    assignment = orders(r["subject"] for r, _ in eligible)
    with TemporaryDirectory(dir=root) as name:
        temp = Path(name)
        pairs = [
            render_pair(temp, r, flair, pair, assignment[r["subject"]])
            for (r, flair), pair in zip(eligible, chosen, strict=True)
        ]
        images = [case[k] for case in pairs for k in ("view", "back", "context")]
        check(len({im["sha"] for im in images}) == 3 * len(pairs), "nonunique display")
        for im in images:
            store(root / im["image"], (temp / im["image"]).read_bytes())
    states = Counter()
    for r in pairs:
        left, right = r["left_core_mm2"], r["right_core_mm2"]
        if left == right:
            states["tie"] += 1
        elif (left > right) == (r["gold"] == "LEFT"):
            states["same"] += 1
        else:
            states["reversed"] += 1
    flow = {
        "revision": REVISION,
        "records": len(records),
        "standard_records": len(screened),
        "duplicate_of": dups,
        "unique_standard": len(screened) - len(dups),
        "excluded": excluded,
        "eligible_people": len(pairs),
        "candidate_pairs": sum(len(r["eligible"]) for r, _ in eligible),
        "max_corner_mm": max(r["corner_error_mm"] for r in screened),
        "max_index_error": max(r["max_index_error_voxels"] for r in screened),
        "spacing_z_mm": [
            min(r["spacing_z_mm"] for r, _ in eligible),
            max(r["spacing_z_mm"] for r, _ in eligible),
        ],
        "reference": "WMH-only union. The observer overlap sensitivity uses red (1) in cerAndUncer, with single-observer blue (3) removed. Green (2) is other pathology.",
        "sensitivity": dict(states),
        "order_seed": SEED,
        "order": dict(Counter(r["order"] for r in pairs)),
        "larger_at_higher_z": sum(
            (r["order"] == "ab") == (r["gold"] == "RIGHT") for r in pairs
        ),
        "unique_extra": dict(Counter(str(r["unique_extra"]) for r in pairs)),
        "selected_ras_z_ab": {
            r["subject"]: list(pair)
            for (r, _), pair in zip(eligible, chosen, strict=True)
        },
        "manifest": digest(dumps(pairs)),
    }
    check(len(excluded) + len(pairs) == len(records), "flow count")
    save(root / "pairs.json", pairs)
    save(root / "flow.json", flow)
    print(
        f"Verified {len(pairs)} Tongji pairs, {len(images)} images, manifest {flow['manifest']}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT_DATA)
    make(parser.parse_args().root)
