"""Audit fixed AB slice pairs against additional manual annotations, offline by default.

Kuijf et al. (2022), WMH Segmentation Challenge, doi:10.34894/AECRSD V1,
CC BY-NC 4.0. Dataverse readme.pdf (326371), p. 9, defines WMH as label 1
and describes the two additional peer-reviewed observers. These derived
slice comparisons are distinct from observer judgments of displayed images.
"""

import argparse
import hashlib
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
from urllib.request import urlopen

import nibabel as nib
import numpy as np

if __package__:
    from .data import URL, catalog, retrieve, save
    from .overlays import ordered_rows, read_blocks
else:
    from data import URL, catalog, retrieve, save
    from overlays import ordered_rows, read_blocks

DOI = "doi:10.34894/AECRSD"
API = "https://dataverse.nl/api/datasets/:persistentId/versions/1.0?persistentId=" + DOI
PIN = "d8378972ef85a156444a89d40db9eb93e983b71cacd7a62b1a199ab8b37868e0"
OBSERVERS = ("o3", "o4")


def annotations(directory, fetch):
    cache = directory / "version.json"
    if cache.exists():
        version = json.loads(cache.read_bytes())
    elif fetch:
        with urlopen(API, timeout=75) as response:
            version = json.load(response)["data"]
    else:
        raise FileNotFoundError(f"Supply {cache} or use --fetch")
    if (
        version["datasetPersistentId"],
        version["versionNumber"],
        version["versionMinorNumber"],
        version["versionState"],
    ) != (DOI, 1, 0, "RELEASED"):
        raise ValueError("Unexpected dataset version")
    files = {}
    for entry in version["files"]:
        folder = entry.get("directoryLabel", "")
        if not folder.startswith("additional_annotations/"):
            continue
        info = entry["dataFile"]
        if (
            folder in files
            or entry["restricted"] is not False
            or info["directoryLabel"] != folder
            or info["filename"] != "result.nii.gz"
            or info["checksum"]["type"] != "SHA-1"
        ):
            raise ValueError(f"Unexpected annotation entry: {folder}")
        files[folder] = [info["id"], info["checksum"]["value"]]
    if (
        len(files) != 120
        or hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest() != PIN
    ):
        raise ValueError("Unexpected annotation catalog")
    if not cache.exists():
        save(cache, json.dumps(version).encode())
    with ThreadPoolExecutor(4) as pool:
        paths = pool.map(lambda pin: retrieve(directory, pin, fetch), files.values())
        return {key: (files[key], path) for key, path in zip(files, paths)}


def check_grid(flair, mask):
    if (
        len(flair.shape) != 3
        or flair.shape != mask.shape
        or any(
            v.header.get_xyzt_units()[0] != "mm" or nib.aff2axcodes(v.affine) != ("R", "A", "S")
            for v in (mask, flair)
        )
    ):
        raise ValueError(f"Incompatible geometry: {mask.get_filename()}")
    corners = list(product(*[(0, n - 1) for n in flair.shape]))
    a, b = [nib.affines.apply_affine(v.affine, corners) for v in (flair, mask)]
    error = float(np.max(np.linalg.norm(a - b, axis=1)))
    if not error < 0.01:
        raise ValueError(f"{mask.get_filename()}: corner error {error} mm")
    return error


def compare(flair, folder, files, item):
    (fid, sha1), path = files[folder]
    mask = nib.as_closest_canonical(nib.load(path))
    error = check_grid(flair, mask)
    labels = np.asarray(mask.dataobj)
    if not np.isin(labels, [0, 1]).all():
        raise ValueError(f"Expected binary mask: {folder}")
    left, right = [
        int(np.count_nonzero(labels[:, :, item[side]] == 1)) for side in ("left_z", "right_z")
    ]
    direction = "LEFT" if left > right else "RIGHT" if right > left else "TIE"
    agreement = (
        "tie" if direction == "TIE" else "agree" if direction == item["gold"] else "opposite"
    )
    return {
        "left_pixels": left,
        "right_pixels": right,
        "direction": direction,
        "agreement": agreement,
        "corner_error_mm": error,
        "directory": folder,
        "url": URL + str(fid),
        "sha1": sha1,
    }


def main(root, fetch=False):
    blocks = read_blocks(root / "items.jsonl", 60)
    records = catalog()[1]
    files = annotations(root / "observers", fetch)
    subjects = []
    for block in sorted(blocks):
        ab, ba = ordered_rows(blocks[block])
        meta = ab["meta"]
        source = ab["source"]
        pin = records[source][:2]
        flair = nib.as_closest_canonical(nib.load(retrieve(root, pin, False)))
        left, right = meta["left_pixels"], meta["right_pixels"]
        gold = "LEFT" if left > right else "RIGHT"
        if (
            left == right
            or ab["gold"] != gold
            or ba["gold"] != ("RIGHT" if gold == "LEFT" else "LEFT")
            or meta["flair_sha1"] != pin[1]
            or list(flair.shape) != meta["shape"]
            or not 0 <= meta["left_z"] < meta["right_z"] < flair.shape[2]
        ):
            raise ValueError(f"Inconsistent fixed pair: {block}")
        item = {
            "block": block,
            "source": source,
            "left_z": meta["left_z"],
            "right_z": meta["right_z"],
            "gold": gold,
            "left_pixels": left,
            "right_pixels": right,
        }
        for obs in OBSERVERS:
            folder = f"additional_annotations/observer_{obs}/training/{source}"
            item[obs] = compare(flair, folder, files, item)
        subjects.append(item)
    if {item["source"] for item in subjects} != set(records):
        raise ValueError("Expected all 60 distinct training subjects")
    summary = {obs: dict(Counter(item[obs]["agreement"] for item in subjects)) for obs in OBSERVERS}
    summary["joint_o3_o4"] = dict(
        Counter(item["o3"]["agreement"] + "/" + item["o4"]["agreement"] for item in subjects)
    )
    report = {
        "api": API,
        "catalog_sha256": PIN,
        "condition": "ab",
        "label": 1,
        "description": "Fixed ascending RAS axial indices. No pair reselection or resampling.",
        "summary": summary,
        "subjects": subjects,
    }
    save(root / "observer_checks.json", (json.dumps(report, indent=2) + "\n").encode())
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1] / "wmh60")
    parser.add_argument(
        "--fetch", action="store_true", help="Download missing catalog and observer masks"
    )
    main(**vars(parser.parse_args()))
