"""Prepare local, numbered NIfTI files from the authors' Tongji WMH archive."""

import argparse
import gzip
import hashlib
import io
import json
import math
import re
import struct
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath

from .core import ROOT, check, store

REPO = "haohaohuang-tj/WMH"
REVISION = "83a171074761a9c04b305ad3062644c5686b5907"
ROOT_DATA = ROOT / "rsi08" / "tongji"
SUFFIXES = {
    "flair": "_t2flair_rmskull.nii.gz",
    "wmh_union": "_WMH1_union_rmskull_onlyWMHlabel.nii.gz",
    "wmh_agreement": "_cerAndUncer_rmskull.nii.gz",
    "lesion_union": "_WMH1_union_rmskull.nii.gz",
    "silver_one": "_silverOne_rmskull.nii.gz",
    "silver_two": "_silverTwo_rmskull.nii.gz",
}
MAIN = {"flair", "wmh_union", "wmh_agreement", "lesion_union"}
SILVER = {"flair", "silver_one", "silver_two"}
ARCHIVE_NAME = re.compile(r"WMH\s*\((\d+)\)\.zip")


def download(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Tongji dataset reproducibility audit"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def fetch(root):
    endpoints = json.loads(download(f"https://api.github.com/repos/{REPO}/contents?ref={REVISION}"))

    def get(entry):
        name = entry["name"]
        match = ARCHIVE_NAME.fullmatch(name)
        if name == "README.md":
            target = root / "README.upstream.md"
        elif match and 1 <= int(match[1]) <= 20:
            target = root / "archives" / f"archive-{int(match[1]):02d}.zip"
        else:
            return None
        data = target.read_bytes() if target.exists() else download(entry["download_url"])
        blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        check(blob == entry["sha"] and len(data) == entry["size"], "Upstream file differs")
        store(target, data)
        return [target.relative_to(root).as_posix(), name, blob, len(data)]

    with ThreadPoolExecutor(4) as pool:
        files = sorted(item for item in pool.map(get, endpoints) if item)
    check(len(files) == 21, "Expected README and 20 labeled archives")
    record = {"repo": REPO, "revision": REVISION, "files": files}
    store(root / "upstream.json", json.dumps(record, indent=2) + "\n")


def scrub_nifti(data):
    """Remove NIfTI-1 text header fields and extensions without changing voxels or geometry."""
    original = gzip.decompress(data)
    check(len(original) >= 352 and original[344:348] == b"n+1\0", "Expected single-file NIfTI-1")
    little = struct.unpack_from("<i", original)[0] == 348
    endian = "<" if little else ">"
    check(struct.unpack_from(endian + "i", original)[0] == 348, "Invalid NIfTI header")
    offset = struct.unpack_from(endian + "f", original, 108)[0]
    check(math.isfinite(offset) and offset.is_integer() and 352 <= offset < len(original), "Invalid NIfTI offset")
    clean = bytearray(original)
    for start, stop in ((4, 32), (148, 252), (328, 344), (348, int(offset))):
        clean[start:stop] = bytes(stop - start)
    output = io.BytesIO()
    with gzip.GzipFile(filename="", fileobj=output, mode="wb", compresslevel=6, mtime=0) as stream:
        stream.write(clean)
    return output.getvalue()


def parts(archive):
    records = {}
    for item in archive.infolist():
        if item.is_dir():
            continue
        name = PurePosixPath(item.filename.replace("\\", "/"))
        for role, suffix in SUFFIXES.items():
            if name.name.endswith(suffix):
                by_role = records.setdefault(name.parent, {})
                check(role not in by_role, "Duplicate role in one subject")
                by_role[role] = item
    return [records[key] for key in sorted(records)]


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def prepare(root):
    upstream = json.loads((root / "upstream.json").read_text())
    check(upstream["repo"] == REPO and upstream["revision"] == REVISION, "Unexpected source revision")
    source = {r[0]: r for r in upstream["files"]}
    expected = {"README.upstream.md", *(f"archives/archive-{i:02d}.zip" for i in range(1, 21))}
    check(source.keys() == expected and len(upstream["files"]) == len(expected), "Unexpected file inventory")
    records = []
    archives = []
    for path in sorted(source):
        src = root / path
        data = src.read_bytes()
        _, _, blob, n = source[path]
        check(len(data) == n and hashlib.sha1(f"blob {n}\0".encode() + data).hexdigest() == blob, "Archive hash mismatch")
        archives.append({"path": path, "sha256": sha256(data)})
        if src.suffix != ".zip":
            continue
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for group in parts(archive):
                if MAIN <= group.keys():
                    kind = "two_observer"
                elif SILVER <= group.keys():
                    kind = "silver_variant"
                else:
                    raise ValueError(f"Incomplete image/mask group in {path}")
                subject = f"{len(records) + 1:03d}"
                record = {"subject": subject, "kind": kind, "archive": path, "files": {}}
                for role, member in sorted(group.items()):
                    raw = archive.read(member)
                    clean = scrub_nifti(raw)
                    dst = root / "subjects" / subject / (role + ".nii.gz")
                    store(dst, clean)
                    record["files"][role] = {
                        "path": dst.relative_to(root).as_posix(),
                        "member_sha256": sha256(raw),
                        "sha256": sha256(clean),
                    }
                records.append(record)
    manifest = {"repo": REPO, "revision": REVISION, "files": archives, "subjects": records}
    store(root / "inventory.json", json.dumps(manifest, indent=2) + "\n")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Get archives from the author's pinned repository")
    parser.add_argument("--root", type=Path, default=ROOT_DATA)
    args = parser.parse_args()
    args.root.mkdir(parents=True, exist_ok=True, mode=0o700)
    args.root.chmod(0o700)
    if args.fetch:
        fetch(args.root)
    manifest = prepare(args.root)
    print(f"Prepared or verified {len(manifest['subjects'])} numbered subjects.")


if __name__ == "__main__":
    main()
