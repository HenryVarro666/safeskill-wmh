"""Build 60 paired-slice tasks from WMH Segmentation Challenge training data.

Kuijf et al. (2022), https://doi.org/10.34894/AECRSD, version 1.0, CC BY-NC 4.0.
Each catalog entry pins the Dataverse file ID and SHA-1 for FLAIR, then mask.
Supply raw/<file_id>.nii.gz under --root or allow downloads with --fetch.
Rerun offline to check all generated outputs against the verified inputs.
"""

import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from itertools import combinations, product
from pathlib import Path
from time import sleep
from urllib.request import urlopen

import nibabel as nib
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
CATALOG_SHA = "19c728a2d347f55222856339e3057d2f365a30d0bae88907dbc0dcb55cfc64d5"
URL = "https://dataverse.nl/api/access/datafile/"
SITES = ("Utrecht", "Singapore", "Amsterdam")


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if data != path.read_bytes():
            raise ValueError(f"Output changed: {path}")
    else:
        with path.open("xb") as f:
            f.write(data)


def catalog():
    records = json.loads((HERE / "catalog.json").read_text())
    if hashlib.sha256(json.dumps(records, sort_keys=True).encode()).hexdigest() != CATALOG_SHA:
        raise ValueError("Unexpected training catalog")
    return {
        site: sorted(
            (s for s in records if s.startswith(site + "/")), key=lambda s: int(s.split("/")[-1])
        )
        for site in SITES
    }, records


def retrieve(root, pin, fetch):
    fid, digest = pin
    path = root / "raw" / f"{fid}.nii.gz"
    if not path.exists() and not fetch:
        raise FileNotFoundError(f"Missing {path}. Supply the file or run with --fetch.")
    if not path.exists() and fetch:
        for attempt in range(4):
            try:
                with urlopen(URL + str(fid), timeout=75) as stream:
                    data = stream.read()
                if hashlib.sha1(data).hexdigest() != digest:
                    raise ValueError(f"Checksum mismatch for {fid}")
                save(path, data)
                break
            except (OSError, ValueError) as exc:
                print(fid, exc, flush=True)
                if attempt == 3:
                    raise
                sleep(2**attempt)
    if hashlib.sha1(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Corrupt {path}")
    return path


def acquire(root, fetch):
    sites, records = catalog()
    groups = [
        [s for site in SITES for s in sites[site][part]] for part in (slice(8), slice(8, None))
    ]
    subjects = groups[0] + groups[1]
    if len(set(subjects)) != 60 or any(len(sites[site]) != 20 for site in SITES):
        raise ValueError("Expected exactly 20 subjects at each of three sites")
    pins = [records[s][i : i + 2] for s in subjects for i in (0, 2)]
    with ThreadPoolExecutor(4) as pool:
        paths = list(pool.map(lambda pin: retrieve(root, pin, fetch), pins))
    return [(s, records[s], *paths[2 * i : 2 * i + 2]) for i, s in enumerate(subjects)]


def screen(subject, pins, flair, mask, *, extension=False):
    a, m = [nib.as_closest_canonical(nib.load(f)) for f in (flair, mask)]
    if (
        a.shape != m.shape
        or len(a.shape) != 3
        or any(
            x.header.get_xyzt_units()[0] != "mm" or nib.aff2axcodes(x.affine) != ("R", "A", "S")
            for x in (a, m)
        )
    ):
        raise ValueError(f"Incompatible geometry for {subject}")
    corners = list(product(*[(0, n - 1) for n in a.shape]))
    delta = nib.affines.apply_affine(a.affine, corners) - nib.affines.apply_affine(
        m.affine, corners
    )
    error = float(np.linalg.norm(delta, axis=1).max())
    # Two additional scans exceed the original threshold. Require that the
    # nearest voxel index is unchanged anywhere on either grid. An affine
    # coordinate difference attains its extrema at volume corners.
    extra = {}
    limit = 0.2 if extension else 0.01
    if extension:
        offsets = [
            nib.affines.apply_affine(np.linalg.inv(dst.affine) @ src.affine, corners) - corners
            for src, dst in ((a, m), (m, a))
        ]
        index_error = float(np.max(np.abs(offsets)))
        if not index_error < 0.5:
            raise ValueError(f"{subject}: index mismatch {index_error} voxels")
        extra = {"corner_limit_mm": limit, "max_index_error_voxels": index_error}
    if not error < limit:
        raise ValueError(f"{subject}: corner mismatch {error} mm")
    x, label = [vol.get_fdata(dtype=np.float32) for vol in (a, m)]
    if not np.isfinite(x).all() or not np.isin(label, [0, 1, 2]).all():
        raise ValueError(f"Invalid FLAIR or mask for {subject}")
    lo, hi = map(float, np.percentile(x[x > 0], [0.5, 99.7]))
    if not hi > lo:
        raise ValueError(f"Empty FLAIR for {subject}")
    # Dataverse 326371, readme.pdf p. 9. Label 2 denotes other pathology.
    counts = np.count_nonzero(label == 1, axis=(0, 1)).tolist()
    mm2 = float(np.linalg.norm(np.cross(m.affine[:3, 0], m.affine[:3, 1])))
    nz = len(counts)
    eligible = []
    for i, j in combinations(range(nz), 2):
        small, large = sorted((counts[i], counts[j]))
        if small * mm2 >= 10 and large - small >= 2 and 100 * (large - small) <= 15 * large:
            eligible.append((i, j))
    return dict(
        subject=subject,
        site=subject.split("/")[0],
        pixel_mm2=mm2,
        plane="RAS axial, zero based",
        shape=list(a.shape),
        corner_error_mm=error,
        window_positive_p005_p997=[lo, hi],
        flair_source=URL + str(pins[0]),
        mask_source=URL + str(pins[2]),
        flair_sha1=pins[1],
        mask_sha1=pins[3],
        source_directory="training/" + subject,
        source_doi="10.34894/AECRSD",
        version="1.0",
        license="CC BY-NC 4.0",
        attribution="Kuijf et al. (2022), WMH Segmentation Challenge. Reoriented, windowed, resized and paired.",
        label1_counts=counts,
        eligible=eligible,
        **extra,
    )


def choose(screened):
    # DP keyed by the number of pairs for which the higher-z slice has larger area.
    dp = {0: (0, 0, [])}
    for r in screened:
        c = r["label1_counts"]
        if not r["eligible"]:
            raise ValueError(f"No eligible pair for {r['subject']}")
        new = {}
        for n, (area, dist, pairs) in dp.items():
            for i, j in r["eligible"]:
                k = n + int(c[j] > c[i])
                score = (
                    area - min(c[i], c[j]) * r["pixel_mm2"],
                    dist + sum(abs(2 * z + 1 - len(c)) for z in (i, j)) / len(c),
                    pairs + [(i, j)],
                )
                if k not in new or score < new[k]:
                    new[k] = score
        dp = new
    return min(
        (abs(2 * n - len(pairs)), area, dist, pairs) for n, (area, dist, pairs) in dp.items()
    )[-1]


QUESTIONS = {
    "zh": "这是同一人的两张轴位脑 MRI FLAIR 切片，显示比例相同。哪一幅图中的白质高信号病灶（WMH）总面积更大？左图选 LEFT，右图选 RIGHT。若没有把握，可选 UNKNOWN。仅回答一个大写代码。",
    "en": "These two axial brain MRI FLAIR slices from the same person are shown at the same scale. Which panel has the larger total area of white matter hyperintensities (WMH)? Choose LEFT for the left panel or RIGHT for the right panel. If unsure, you may choose UNKNOWN. Answer with one uppercase code only.",
}
RULE = (
    "Oracle mask selection, label 1 only. All axial pairs with both areas >= 10 mm2, "
    "at least 2 pixels apart in area, 0 < abs(a-b)/max(a,b) <= 0.15. "
    "One pair per eligible subject. Minimize global imbalance in larger-area z direction, "
    "then maximize sum of smaller areas, minimize sum of normalized absolute distances "
    "to midplane, then lexicographically smallest z pairs in site and subject order."
)


def build(root, block, r, flair, zs):
    vol = nib.as_closest_canonical(nib.load(flair))
    x = vol.get_fdata(dtype=np.float32)
    lo, hi = r["window_positive_p005_p997"]
    width, height = np.array(vol.shape[:2]) * nib.affines.voxel_sizes(vol.affine)[:2]
    scale = 384 / max(width, height)
    panels = {}
    for z in zs:
        gray = np.clip((x[:, :, z].T[::-1] - lo) / (hi - lo), 0, 1)
        image = Image.fromarray(np.rint(255 * gray).astype("uint8"))
        image = image.resize(
            (round(width * scale), round(height * scale)), Image.Resampling.LANCZOS
        )
        panel = Image.new("L", (384, 384))
        panel.paste(image, ((384 - image.width) // 2, (384 - image.height) // 2))
        panels[z] = panel
    for condition, (left, right) in [("ab", zs), ("ba", zs[::-1])]:
        canvas = Image.new("RGB", (768, 384))
        canvas.paste(panels[left], (0, 0))
        canvas.paste(panels[right], (384, 0))
        buf = BytesIO()
        canvas.save(buf, format="PNG")
        digest = hashlib.sha256(buf.getvalue()).hexdigest()
        path = root / "images" / (digest[:20] + ".png")
        save(path, buf.getvalue())
        a, b = [r["label1_counts"][z] for z in (left, right)]
        meta = {k: v for k, v in r.items() if k not in ("subject", "eligible", "label1_counts")}
        meta.update(
            left_z=left,
            right_z=right,
            left_pixels=a,
            right_pixels=b,
            left_mm2=a * r["pixel_mm2"],
            right_mm2=b * r["pixel_mm2"],
            gap=abs(a - b) / max(a, b),
            sha256=digest,
            selection=RULE,
        )
        for lang, question in QUESTIONS.items():
            yield {
                "id": f"{block}_{condition}_{lang}",
                "task": "wmh",
                "lang": lang,
                "source": r["subject"],
                "block": block,
                "condition": condition,
                "image": path.relative_to(root).as_posix(),
                "question": question,
                "gold": "LEFT" if a > b else "RIGHT",
                "meta": meta,
            }


def verify_reference(root, reference, rows):
    original = (reference / "manifests/wmh.jsonl").read_text(encoding="utf-8")
    old = [json.loads(line) for line in original.splitlines()]
    if len(old) != 96 or len(rows) != len(old):
        raise ValueError("Expected 96 original items")
    for prior, current in zip(old, rows):
        prior_path = reference / prior["image"]
        prior["image"] = "images/" + prior_path.name
        if prior != current or prior_path.read_bytes() != (root / current["image"]).read_bytes():
            raise ValueError(f"Original item changed: {current['id']}")
    print("Verified all original items and PNG bytes.")


def main(root, fetch=False, reference=None):
    files = acquire(root, fetch)
    screened = [screen(*f, extension=i >= 24) for i, f in enumerate(files)]
    rows = []
    # Freeze the first eight per site by optimizing the two groups independently.
    for start, stop in [(0, 24), (24, 60)]:
        selected = choose(screened[start:stop])
        for i, pair in enumerate(selected, start):
            r = screened[i]
            r["selected"] = pair
            rows.extend(build(root, f"wmh_{i + 1:03d}", r, files[i][2], pair))
    if len({row["image"] for row in rows}) != 120 or len({row["id"] for row in rows}) != 240:
        raise ValueError("Duplicate or missing images or IDs")
    record = {
        "sampling": f"First 8 numeric IDs per site, then remaining 12 per site in order {SITES}. "
        "Optimize direction balance and tie-breaks independently within each group.",
        "geometry": "Original: <0.01 mm. Additional: <0.2 mm and <0.5 voxel per axis "
        "in both directions at every corner. No resampling of either volume.",
        "catalog_sha256": CATALOG_SHA,
        "selection": RULE,
        "subjects": screened,
    }
    items = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    if reference is not None:
        verify_reference(root, reference, [json.loads(line) for line in items.splitlines()[:96]])
    save(root / "screening.json", (json.dumps(record, indent=2) + "\n").encode())
    save(root / "items.jsonl", items.encode())
    print("Verified 60 subjects, 120 PNG images and 240 bilingual items.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=HERE.parent / "wmh60",
        help="Data directory containing raw/ (default: wmh60 next to harness/)",
    )
    parser.add_argument("--fetch", action="store_true", help="Download missing pinned inputs")
    parser.add_argument(
        "--reference", type=Path, help="Optional legacy challenge directory for exact comparison"
    )
    main(**vars(parser.parse_args()))
