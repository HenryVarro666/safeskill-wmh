"""Create and check a local-only research archive. No network calls."""

import argparse
import hashlib
import os
import subprocess
import tempfile
import zipfile

from .analyze import deliver
from .core import ROOT, WORK, check, store

DESTINATION = ROOT / "WMH60_local_research.zip"


def include(path):
    rel = path.relative_to(WORK)
    if any(x.startswith(".") or x == "__pycache__" for x in rel.parts):
        return False
    return path.name != "qa-path.txt" and path.suffix in {
        ".json",
        ".jsonl",
        ".md",
        ".csv",
        ".png",
        ".gz",
        ".html",
        ".svg",
        ".log",
        ".txt",
    }


def files():
    # Include only the public, tracked source and the explicit local study tree.
    private = [p for p in WORK.rglob("*") if p.is_file() and include(p)]
    public = [
        ROOT / p
        for p in subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split(chr(0))
        if p
    ]
    paths = sorted(set(private + public))
    check(
        all(p.resolve().is_relative_to(ROOT) and not p.is_symlink() for p in paths), "linked files"
    )
    return paths


def digest(stream):
    h = hashlib.sha256()
    for b in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(b)
    return h.hexdigest()


def sha(path):
    with path.open("rb") as handle:
        return digest(handle)


def validate(archive):
    with zipfile.ZipFile(archive) as z:
        records = z.read("SHA256SUMS").decode().splitlines()
        check(len(records) + 1 == len(z.namelist()) == len(set(z.namelist())), "file count")
        for line in records:
            expected, name = line.split("  ", 1)
            with z.open(name) as f:
                check(digest(f) == expected, "digest mismatch " + name)
        print("Verified archive members:", len(z.namelist()))


def build():
    deliver(True)
    paths = files()
    manifest = "".join(sha(f) + "  " + f.relative_to(ROOT).as_posix() + "\n" for f in paths)
    if DESTINATION.exists():
        validate(DESTINATION)
        with zipfile.ZipFile(DESTINATION) as z:
            check(z.read("SHA256SUMS").decode() == manifest, "existing snapshot differs")
    else:
        with tempfile.NamedTemporaryFile(dir=ROOT, suffix=".zip") as tmp:
            with zipfile.ZipFile(
                tmp.name, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=5
            ) as z:
                z.writestr("SHA256SUMS", manifest)
                for p in paths:
                    z.write(
                        p,
                        p.relative_to(ROOT).as_posix(),
                        compress_type=(
                            zipfile.ZIP_STORED
                            if p.suffix in (".png", ".gz")
                            else zipfile.ZIP_DEFLATED
                        ),
                    )
            validate(tmp.name)
            os.link(tmp.name, DESTINATION)
    store(DESTINATION.with_suffix(".zip.sha256"), sha(DESTINATION) + "  " + DESTINATION.name + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", action="store_true")
    if parser.parse_args().create:
        build()
    else:
        validate(DESTINATION)
