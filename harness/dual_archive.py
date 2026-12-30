"""Verify the private RSI04 ZIP and its checksum. Only --create writes a snapshot."""

import argparse
import hashlib
import os
import stat
import subprocess
import tempfile
import zipfile
from pathlib import Path

from .core import ROOT, check

NAME = "RSI04_local.zip"
SUMS = "SHA256SUMS"
OLD_DIRS = ("images", "overlays", "edits", "results", "plans")
REQUIRED = {"rsi04/complete.json", "wmh60/items.jsonl"}


def _ignored(part):
    return (
        part.startswith(".")
        or part == "__pycache__"
        or part.endswith(("~", ".pyc", ".pyo", ".tmp", ".temp", ".part", ".swp", ".lock"))
    )


def _safe(name):
    path = Path(name)
    check(
        bool(path.parts)
        and not path.is_absolute()
        and ".." not in path.parts
        and path.as_posix() == name
        and not any(c in name for c in "\r\n\\:\0"),
        f"Unsafe archive path: {name!r}",
    )
    check(not name.endswith(".pending"), f"Unresolved request: {name}")
    return path


def _member(name):
    path = _safe(name)
    check(not any(_ignored(part) for part in path.parts), f"Temporary member: {name}")
    check(
        name != SUMS and not name.lower().endswith((".zip", ".zip.sha256")),
        f"Nested archive or reserved name: {name}",
    )
    if path.parts[0] == "wmh60":
        check(
            name == "wmh60/items.jsonl" or (len(path.parts) > 2 and path.parts[1] in OLD_DIRS),
            f"Unexpected old data: {name}",
        )


def _inventory(root):
    paths = set()

    def add(path):
        name = path.relative_to(root).as_posix()
        _member(name)
        check(path.resolve(strict=True) == path and path.is_file(), f"Linked or invalid: {name}")
        paths.add(name)

    def visit(directory, ignored=False):
        check(
            directory.resolve(strict=True) == directory and directory.is_dir(),
            f"Linked or invalid directory: {directory}",
        )
        for child in directory.iterdir():
            check(not child.name.endswith(".pending"), f"Unresolved request: {child}")
            skip = ignored or _ignored(child.name)
            if child.is_symlink():
                check(skip, f"Linked input: {child}")
                continue
            if child.is_dir():
                # Pending markers also block creation inside excluded directories.
                visit(child, skip)
            elif not skip and not child.name.lower().endswith((".zip", ".zip.sha256")):
                add(child)

    for name in REQUIRED:
        add(root / name)
    visit(root / "rsi04")
    for folder in OLD_DIRS:
        visit(root / "wmh60" / folder)
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    for name in tracked.decode("utf-8").split("\0"):
        if not name:
            continue
        path = _safe(name)
        if (
            path.parts[0] in ("wmh60", "rsi04")
            or any(_ignored(x) for x in path.parts)
            or name.lower().endswith((".zip", ".zip.sha256"))
        ):
            continue
        add(root / path)
    _required(paths)
    return sorted(paths)


def _required(names):
    check(REQUIRED.issubset(names), "Missing completion marker or old manifest")
    for folder in OLD_DIRS:
        check(any(n.startswith(f"wmh60/{folder}/") for n in names), f"Missing {folder}")


def _digest(stream):
    return hashlib.file_digest(stream, "sha256").hexdigest()


def _sha(path):
    check(not path.is_symlink() and path.is_file(), f"Not a regular file: {path}")
    with path.open("rb") as stream:
        return _digest(stream)


def _manifest(entries):
    return "".join(f"{sha}  {name}\n" for name, sha in entries).encode("utf-8")


def _validate(path):
    with zipfile.ZipFile(path) as archive:
        names = set()
        entries = []
        for info in archive.infolist():
            name = info.filename
            check(
                name not in names and info.orig_filename == name, f"Duplicate or truncated: {name}"
            )
            names.add(name)
            check(
                not info.is_dir() and stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG),
                f"Nonregular member: {name}",
            )
            if name != SUMS:
                _member(name)
                with archive.open(info) as stream:
                    entries.append((name, _digest(stream)))
        _required(names)
        check(
            SUMS in names and archive.read(SUMS) == _manifest(sorted(entries)),
            "Member checksum manifest mismatch",
        )
        return len(entries)


def verify(root=ROOT):
    """Read only the ZIP and its adjacent checksum, even outside the source tree."""
    path = root / NAME
    sidecar = root / (NAME + ".sha256")
    check(not sidecar.is_symlink() and sidecar.is_file(), "Missing or linked checksum")
    check(sidecar.read_bytes() == _manifest([(NAME, _sha(path))]), "Archive checksum mismatch")
    return _validate(path)


def create(root=ROOT):
    root = root.resolve(strict=True)
    archive = root / NAME
    sidecar = root / (NAME + ".sha256")
    check(not any(os.path.lexists(p) for p in (archive, sidecar)), "Refusing to overwrite snapshot")
    names = _inventory(root)
    with tempfile.TemporaryDirectory(dir=root, prefix=".rsi04-") as directory:
        temp = Path(directory) / NAME
        with zipfile.ZipFile(temp, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=5) as out:
            entries = []
            for name in names:
                source = root / name
                check(source.resolve(strict=True) == source, f"Linked input: {name}")
                entries.append((name, _sha(source)))
                compression = (
                    zipfile.ZIP_STORED if source.suffix in (".png", ".gz") else zipfile.ZIP_DEFLATED
                )
                out.write(source, name, compress_type=compression)
            out.writestr(SUMS, _manifest(entries))
        checksum = Path(directory) / sidecar.name
        checksum.write_bytes(_manifest([(NAME, _sha(temp))]))
        count = verify(Path(directory))
        for name, expected in entries:
            source = root / name
            check(
                source.resolve(strict=True) == source and _sha(source) == expected,
                f"Input changed during archiving: {name}",
            )
        check(_inventory(root) == names, "Inputs changed during archiving")
        os.chmod(temp, 0o600)
        os.link(temp, archive)
        try:
            os.link(checksum, sidecar)
        except OSError:
            if not archive.is_symlink() and archive.samefile(temp):
                archive.unlink()
            raise
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", action="store_true", help="Create once after the run completes")
    count = create() if parser.parse_args().create else verify()
    print(f"Verified {count} private snapshot files in {NAME}.")
