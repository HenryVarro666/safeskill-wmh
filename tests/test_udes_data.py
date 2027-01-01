"""Synthetic, offline acquisition tests for the UDES2 catalog and verification path."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness import udes_data as udes


class UdesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.data = {}
        self.version = {
            "datasetPersistentId": udes.DOI,
            "versionNumber": 1,
            "versionMinorNumber": 0,
            "versionState": "RELEASED",
            "license": {"name": "CC-BY-NC-4.0"},
            "files": [],
        }
        sizes = {}
        pairs = {}

        def add(name):
            fid = len(self.data) + 1
            payload = name.encode()
            self.data[fid] = payload
            sizes[name] = len(payload)
            value = hashlib.sha1(payload).hexdigest()
            info = {
                "filename": name,
                "id": fid,
                "filesize": len(payload),
                "checksum": {"type": "SHA-1", "value": value},
            }
            self.version["files"].append(
                {"label": name, "restricted": False, "dataFile": info}
            )
            return fid, value

        pdf = add("readme.pdf")
        for i in range(114):
            name = f"subject_{i}"
            pairs[name] = [
                *add(name + "_FLAIR.nii.gz"),
                *add(name + "_FLAIR.wmh.nii.gz"),
            ]
        self.pairs = pairs
        self.enterContext(
            patch.multiple(
                udes, README=pdf, PIN=udes.digest(pairs), SIZES_PIN=udes.digest(sizes)
            )
        )

    def fake_get(self, url, expected=None):
        if url == udes.METADATA:
            return json.dumps({"data": self.version}).encode()
        self.assertTrue(url.startswith(udes.ACCESS))
        payload = self.data[int(url.rsplit("/", 1)[1])]
        self.assertEqual(hashlib.sha1(payload).hexdigest(), expected)
        return payload

    def test_fresh_cache_and_read_only(self):
        with (
            patch("harness.external_data.get", self.fake_get),
            patch.object(udes, "get", self.fake_get),
        ):
            udes.main(self.root, fetch=True)
        with (
            patch("harness.external_data.get", side_effect=AssertionError),
            patch.object(udes, "get", side_effect=AssertionError),
        ):
            udes.main(self.root, verify=True)
            udes.main(self.root, fetch=True)
            self.assertEqual(
                list(udes.catalog(self.root, verify=True)), sorted(self.pairs)
            )
            victim = self.root / "raw/2.nii.gz"
            victim.write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError, "Corrupt"):
                udes.main(self.root, verify=True)
            self.assertEqual(victim.read_bytes(), b"corrupt")

    def test_offline_never_fills_missing_cache(self):
        with patch.object(udes, "get", side_effect=AssertionError):
            with self.assertRaises(FileNotFoundError):
                udes.main(self.root)
            with self.assertRaises(ValueError):
                udes.main(self.root, fetch=True, verify=True)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_file_restriction_and_version(self):
        self.version["files"][1]["restricted"] = True
        with self.assertRaisesRegex(ValueError, "Restricted"):
            udes.extract(self.version)
        self.version["versionMinorNumber"] = 1
        with self.assertRaisesRegex(ValueError, "release"):
            udes.extract(self.version)

    def test_missing_pair_or_changed_checksum(self):
        self.version["files"][1]["dataFile"]["checksum"]["value"] = "f" * 40
        with self.assertRaisesRegex(ValueError, "drift"):
            udes.extract(self.version)
        self.version["files"].pop()
        with self.assertRaisesRegex(ValueError, "complete"):
            udes.extract(self.version)

    def test_duplicate_label(self):
        self.version["files"].append(self.version["files"][-1])
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            udes.extract(self.version)
