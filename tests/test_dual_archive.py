"""Exercise private snapshots entirely within disposable fixture trees."""

import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from harness import dual_archive as archive


class DualArchiveTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.zip = self.root / archive.NAME
        self.sidecar = self.zip.with_suffix(".zip.sha256")
        self.paths = {
            "harness/script.py",
            "reports/结果.md",
            "rsi04/complete.json",
            "rsi04/readers/reply.json",
            "wmh60/items.jsonl",
            "wmh60/images/image.png",
            "wmh60/overlays/mask.png",
            "wmh60/edits/edit.json",
            "wmh60/results/reply.json",
            "wmh60/plans/test.jsonl",
        }
        for name in self.paths | {
            "rsi04/.secret",
            "rsi04/a.tmp",
            "rsi04/.env/private",
            "rsi04/__pycache__/cache",
            "wmh60/raw/scan.nii.gz",
            "old.zip",
            "notes.txt",
            ".gitignore",
            "wmh60/private/a",
        }:
            self.write(name)
        tracked = "harness/script.py\0reports/结果.md\0.gitignore\0old.zip\0wmh60/raw/scan.nii.gz\0"
        git = patch.object(archive.subprocess, "check_output", return_value=tracked.encode())
        self.git = git.start()
        self.addCleanup(git.stop)

    def write(self, name):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(name.encode())

    def test_round_trip_and_standalone_verify(self):
        self.assertEqual(archive.create(self.root), len(self.paths))
        self.git.assert_called_with(["git", "ls-files", "-z"], cwd=self.root.resolve())
        with zipfile.ZipFile(self.zip) as z:
            self.assertEqual(set(z.namelist()), self.paths | {"SHA256SUMS"})
            expected = "".join(
                f"{hashlib.sha256(n.encode()).hexdigest()}  {n}\n" for n in sorted(self.paths)
            )
            self.assertEqual(z.read("SHA256SUMS"), expected.encode())
        (self.root / "rsi04/complete.json").unlink()
        self.git.side_effect = AssertionError("Verification should not need Git")
        self.assertEqual(archive.verify(self.root), len(self.paths))

    def test_pending_or_missing_data(self):
        for name in (
            "rsi04/readers/a.pending",
            "wmh60/results/.reply.pending",
            "rsi04/.env/a.pending",
        ):
            self.write(name)
            with self.assertRaises(ValueError):
                archive.create(self.root)
            (self.root / name).unlink()
        for name in ("rsi04/complete.json", "wmh60/items.jsonl", "wmh60/overlays/mask.png"):
            (self.root / name).unlink()
            with self.assertRaises((ValueError, FileNotFoundError)):
                archive.create(self.root)
            self.write(name)
        self.assertFalse(self.zip.exists())
        self.assertFalse(self.sidecar.exists())

    def test_reserved_targets(self):
        for target in (self.zip, self.sidecar):
            target.write_bytes(b"original")
            with self.assertRaises(ValueError):
                archive.create(self.root)
            self.assertEqual(target.read_bytes(), b"original")
            target.unlink()
        self.zip.symlink_to("missing")
        with self.assertRaises(ValueError):
            archive.create(self.root)
        self.assertFalse((self.root / "missing").exists())

    def test_linked_inputs(self):
        for name in ("rsi04/linked", "wmh60/images/linked", "harness/script.py"):
            path = self.root / name
            path.unlink(missing_ok=True)
            path.symlink_to(self.root / "notes.txt")
            with self.assertRaises(ValueError):
                archive.create(self.root)
            path.unlink()
        self.write("harness/script.py")
        (self.root / "rsi04/linked").symlink_to(self.root / "wmh60/raw", target_is_directory=True)
        with self.assertRaises(ValueError):
            archive.create(self.root)

    def test_inner_and_outer_integrity(self):
        archive.create(self.root)
        with zipfile.ZipFile(self.zip, "a") as z:
            z.writestr("extra", b"not in SHA256SUMS")
        with self.assertRaisesRegex(ValueError, "Archive checksum"):
            archive.verify(self.root)
        self.sidecar.write_text(
            f"{hashlib.sha256(self.zip.read_bytes()).hexdigest()}  {archive.NAME}\n"
        )
        with self.assertRaisesRegex(ValueError, "Member checksum"):
            archive.verify(self.root)

    def test_reject_traversal_and_symlink_members(self):
        symlink = zipfile.ZipInfo("rsi04/link")
        symlink.external_attr = 0o120777 << 16
        for name in ("../escape", "/absolute", "archive\\file", symlink):
            with zipfile.ZipFile(self.zip, "w") as z:
                z.writestr(name, b"target")
            with self.assertRaisesRegex(ValueError, "Unsafe|Nonregular"):
                archive._validate(self.zip)
