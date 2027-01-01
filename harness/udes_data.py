"""Retrieve and verify UDES2 V1. Offline unless --fetch is requested.

Kuijf & Biessels (2023), https://doi.org/10.34894/KG5WBO, CC BY-NC 4.0.
Each original filename prefix maps to FLAIR ID, SHA-1, mask ID, SHA-1.
The original MRI and manual WMH masks are kept in the local data directory.
"""

import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .external_data import ACCESS, ROOT, acquire, get, require, save, snapshot

HOME = ROOT / "rsi07" / "udes"
DOI = "doi:10.34894/KG5WBO"
METADATA = (
    "https://dataverse.nl/api/datasets/:persistentId/versions/1.0?persistentId=" + DOI
)
PIN = "a4a38ff2323b1cec697a2e49bd6cdd629bc89bbb8c0e41f3bee0d6938d7c917c"
SIZES_PIN = "17e5a652a36c92820c7155e625f383391bb2bc979d396546fbc1ebbe8a15739c"
README = (338248, "715bdb60466a3ee167f337fb5b5ee8070381e40e")
SUFFIXES = ("_FLAIR.nii.gz", "_FLAIR.wmh.nii.gz")


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def extract(version):
    """Reject changes in identity, licensing, public availability and filename pairs."""
    identity = (
        version["datasetPersistentId"],
        version["versionNumber"],
        version["versionMinorNumber"],
        version["versionState"],
        version["license"]["name"],
    )
    require(
        identity == (DOI, 1, 0, "RELEASED", "CC-BY-NC-4.0"), "Unexpected UDES2 release"
    )
    files = {}
    sizes = {}
    for entry in version["files"]:
        name = entry["label"]
        info = entry["dataFile"]
        require(
            entry["restricted"] is False
            and not entry.get("directoryLabel")
            and not info.get("directoryLabel")
            and info["filename"] == name
            and info["checksum"]["type"] == "SHA-1"
            and name not in files,
            f"Restricted or inconsistent file: {name}",
        )
        files[name] = (info["id"], info["checksum"]["value"])
        sizes[name] = info["filesize"]
    require(files.pop("readme.pdf", None) == README, "Unexpected README")
    prefixes = [{k.removesuffix(s) for k in files if k.endswith(s)} for s in SUFFIXES]
    require(
        len(files) == 228 and prefixes[0] == prefixes[1] and len(prefixes[0]) == 114,
        "Expected 114 complete subject pairs",
    )
    records = {
        k: [value for suffix in SUFFIXES for value in files[k + suffix]]
        for k in sorted(prefixes[0])
    }
    require(
        digest(records) == PIN and digest(sizes) == SIZES_PIN, "UDES2 catalog drift"
    )
    return records, sizes


def _prepare(root, fetch, verify):
    require(not (fetch and verify), "--verify cannot download")
    path = root / "metadata.json"
    require(not path.is_symlink(), "Linked metadata")
    if path.is_file():
        version = json.loads(path.read_bytes())
    elif fetch:
        version = json.loads(get(METADATA))["data"]
    else:
        raise FileNotFoundError(f"Missing {path}. Supply it or run with --fetch.")
    records, sizes = extract(version)
    if not path.exists():
        snapshot(path, version, verify)
    snapshot(root / "catalog.json", records, verify)
    return records, sizes


def catalog(root=HOME, fetch=False, verify=False):
    return _prepare(root, fetch, verify)[0]


def main(root=HOME, fetch=False, verify=False):
    records, sizes = _prepare(root, fetch, verify)
    pdf = root / "readme.pdf"
    if not pdf.exists() and fetch:
        save(pdf, get(ACCESS + str(README[0]), README[1]))
    require(pdf.is_file() and not pdf.is_symlink(), "Missing regular readme.pdf")
    require(
        pdf.stat().st_size == sizes["readme.pdf"]
        and hashlib.sha1(pdf.read_bytes()).hexdigest() == README[1],
        "README checksum mismatch",
    )
    pins = [
        (row[2 * i : 2 * i + 2], sizes[k + suffix])
        for k, row in records.items()
        for i, suffix in enumerate(SUFFIXES)
    ]

    def checked(job):
        pin, size = job
        result = acquire(root, pin, fetch)
        require(result["bytes"] == size, f"Size mismatch: {pin[0]}")
        return result

    with ThreadPoolExecutor(max_workers=4) as pool:
        files = list(pool.map(checked, pins))
    inventory = {
        "metadata": METADATA,
        "catalog_sha256": PIN,
        "license": "CC BY-NC 4.0",
        "subjects": len(records),
        "readme": {"id": README[0], "sha1": README[1], "bytes": sizes["readme.pdf"]},
        "file_count": len(files),
        "total_bytes": sum(f["bytes"] for f in files),
        "files": files,
    }
    snapshot(root / "inventory.json", inventory, verify)
    print(f"Verified {len(records)} pairs, {len(files)} NIfTI files and readme.pdf.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=HOME)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--fetch", action="store_true", help="Download missing public inputs"
    )
    mode.add_argument(
        "--verify", action="store_true", help="Read-only offline integrity check"
    )
    main(**vars(parser.parse_args()))
