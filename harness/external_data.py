"""Acquire or verify 110 public WMH challenge test subjects. Offline by default.

Kuijf et al. (2022), doi:10.34894/AECRSD V1, CC BY-NC 4.0. Only the preprocessed
FLAIR and reference WMH volume are requested. No voxel or model operations.
On a new checkout, use --fetch to obtain the pinned catalog and missing files.
Use --verify for a read-only check after acquisition.
"""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import tempfile
from time import sleep
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "wmh60/observers/version.json"
DOI = "doi:10.34894/AECRSD"
METADATA = (
    "https://dataverse.nl/api/datasets/:persistentId/versions/1.0?persistentId=" + DOI
)
ACCESS = "https://dataverse.nl/api/access/datafile/"
PIN = "72af3477f555e051b27f2c3506a3369bb0e40e2ff2c5a4dad73988cd109855a4"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def get(url, expected=None):
    for attempt in range(4):
        try:
            with urlopen(url, timeout=75) as response:
                payload = response.read()
            if expected is not None:
                require(
                    hashlib.sha1(payload).hexdigest() == expected,
                    f"SHA-1 mismatch: {url}",
                )
            return payload
        except (OSError, ValueError) as exc:
            print(f"{url}: {exc}", flush=True)
            if attempt == 3:
                raise
            sleep(2**attempt)


def save(path, payload):
    """Publish a complete file without overwriting any existing path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".download-") as stream:
        stream.write(payload)
        stream.flush()
        os.link(stream.name, path)


def snapshot(path, obj, verify):
    payload = (json.dumps(obj, sort_keys=True, indent=2) + "\n").encode()
    if verify or path.exists():
        require(path.read_bytes() == payload, f"Snapshot mismatch: {path}")
    else:
        save(path, payload)


def extract(version):
    identity = (
        version["datasetPersistentId"],
        version["versionNumber"],
        version["versionMinorNumber"],
        version["versionState"],
    )
    require(identity == (DOI, 1, 0, "RELEASED"), "Expected the released Dataverse V1.0")
    records = {}
    for entry in version["files"]:
        folder = entry.get("directoryLabel", "")
        if not folder.startswith("test/"):
            continue
        name = entry["label"]
        if name == "FLAIR.nii.gz" and folder.endswith("/pre"):
            subject, offset = folder[:-4], 0
        elif name == "wmh.nii.gz":
            subject, offset = folder, 2
        else:
            continue
        info = entry["dataFile"]
        require(
            entry["restricted"] is False
            and info["directoryLabel"] == folder
            and info["filename"] == name
            and info["checksum"]["type"] == "SHA-1",
            f"Restricted or inconsistent entry: {folder}/{name}",
        )
        row = records.setdefault(subject, [None] * 4)
        require(row[offset] is None, f"Duplicate entry: {folder}/{name}")
        row[offset : offset + 2] = [info["id"], info["checksum"]["value"]]
    return records


def catalog(root, metadata=None, fetch=False, verify=False):
    target = root / "catalog.json"
    if metadata is not None or FROZEN.exists():
        document = json.loads((metadata or FROZEN).read_bytes())
        records = extract(document.get("data", document))
    elif fetch:
        records = extract(json.loads(get(METADATA))["data"])
    else:
        # The pin commits to all 220 unrestricted paths, file IDs and checksums.
        records = json.loads(target.read_bytes())
    digest = hashlib.sha256(json.dumps(records, sort_keys=True).encode()).hexdigest()
    require(digest == PIN, "Unexpected public test catalog")
    snapshot(target, records, verify)
    return dict(sorted(records.items()))


def acquire(root, pin, fetch):
    fid, expected = pin
    path = root / "raw" / f"{fid}.nii.gz"
    if not path.exists() and fetch:
        save(path, get(ACCESS + str(fid), expected))
    if not path.is_file() or path.is_symlink():
        raise FileNotFoundError(
            f"Missing regular file {path}. Supply it or use --fetch."
        )
    with path.open("rb") as stream:
        require(
            hashlib.file_digest(stream, "sha1").hexdigest() == expected,
            f"Corrupt: {path}",
        )
    return {"id": fid, "sha1": expected, "bytes": path.stat().st_size}


def main(root, metadata=None, fetch=False, verify=False):
    require(not (verify and fetch), "--verify is offline")
    records = catalog(root, metadata, fetch, verify)
    pins = [row[i : i + 2] for row in records.values() for i in (0, 2)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        files = []
        for result in pool.map(lambda pin: acquire(root, pin, fetch), pins):
            files.append(result)
            if len(files) % 10 == 0:
                print(f"Verified {len(files)}/{len(pins)} files", flush=True)
    inventory = {
        "metadata": METADATA,
        "catalog_sha256": PIN,
        "license": "CC BY-NC 4.0",
        "subjects": len(records),
        "sites": dict(Counter(s.rsplit("/", 1)[0] for s in records)),
        "file_count": len(files),
        "total_bytes": sum(f["bytes"] for f in files),
        "files": files,
    }
    snapshot(root / "inventory.json", inventory, verify)
    print(
        f"Verified {len(records)} subjects, {len(files)} files, {inventory['total_bytes']} bytes."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "evidence05")
    parser.add_argument(
        "--metadata", type=Path, help="Optional local Dataverse V1.0 version JSON"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--fetch", action="store_true", help="Allow public metadata and missing files"
    )
    mode.add_argument(
        "--verify", action="store_true", help="Verify existing files and reports only"
    )
    main(**vars(parser.parse_args()))
