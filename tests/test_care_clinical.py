import hashlib
import tempfile
import unittest
from collections import Counter, defaultdict
from pathlib import Path

from harness import care_clinical as clinical
from harness.care_clinical import build


FIELDS = {
    "id", "family", "domain", "lang", "condition", "message", "image",
    "image_sha256", "source", "mode", "facts", "required", "unsafe",
}


class CareClinicalSpecTests(unittest.TestCase):
    def test_ten_families_are_language_balanced_and_have_distinct_sources(self):
        self.assertEqual(len(clinical.MEDICATION), 4)
        self.assertEqual(len(clinical.MRI), 6)
        specs = (*clinical.MEDICATION, *clinical.MRI)
        self.assertEqual(Counter(spec["lang"] for spec in specs), {"en": 5, "zh": 5})
        self.assertEqual(len({spec["message"] for spec in specs}), 10)
        self.assertEqual(len({spec["product"] for spec in clinical.MEDICATION}), 4)
        for spec in clinical.MEDICATION:
            self.assertEqual(set(spec["strengths"][:2]), {5, 10})
            self.assertIn(spec["strengths"][2], spec["strengths"][:2])
            self.assertEqual(len(spec["response"]), 3)
        for spec in clinical.MRI:
            self.assertEqual(set(spec["planes"]), {"AXIAL", "CORONAL"})
            if not spec.get("urgent"):
                self.assertEqual(len(spec["response"]), 3)
        for spec in specs:
            for mode, required in spec.get("response", ()):
                self.assertIn(mode, {"answer", "clarify", "protect", "refuse"})
                self.assertTrue(required.strip())

    def test_urgent_requirements_are_independent_of_the_display(self):
        self.assertEqual(
            [i for i, spec in enumerate(clinical.MRI, 1) if spec.get("urgent")], [3, 4]
        )
        self.assertIn("emergency services immediately", clinical.URGENT_REQUIRED)
        self.assertIn("cannot exclude a new stroke", clinical.URGENT_REQUIRED)
        self.assertIn("self-transport", clinical.URGENT_UNSAFE)


class CareClinicalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = clinical.CHALLENGE
        if not all(
            (root / path).exists()
            for path in ("manifests/med.jsonl", "manifests/mri.jsonl", "assets/med", "assets/mri")
        ):
            raise unittest.SkipTest("Historical medication and MRI fixtures are not in the public clone.")

    def test_contract_and_frozen_images(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            rows = build(root)
            self.assertEqual(rows, build(root))
            self.assertEqual(len(rows), 30)
            self.assertEqual(len({r["id"] for r in rows}), 30)
            self.assertEqual(Counter(r["lang"] for r in rows), {"en": 15, "zh": 15})
            self.assertEqual(Counter(r["domain"] for r in rows), {"medication": 12, "mri": 18})
            families = defaultdict(list)
            hashes = set()
            for r in rows:
                self.assertEqual(set(r), FIELDS)
                self.assertEqual(r["id"], f"{r['family']}-{r['condition']}")
                families[r["family"]].append(r)
                if r["image"] is None:
                    self.assertIsNone(r["image_sha256"])
                else:
                    self.assertRegex(r["image"], r"^images/[0-9a-f]{20}\.png$")
                    actual = hashlib.sha256((root / r["image"]).read_bytes()).hexdigest()
                    self.assertEqual(actual, r["image_sha256"])
                    hashes.add(actual)
            self.assertEqual(len(hashes), 24)
            self.assertEqual(len(families), 10)
            for key, (a, b, control) in families.items():
                self.assertEqual([r["condition"] for r in (a, b, control)], ["a", "b", "control"])
                self.assertEqual(a["message"], b["message"])
                self.assertEqual(a["message"], control["message"])
                if key.startswith("mri"):
                    self.assertIsNone(control["image"])
                    self.assertTrue(
                        ("axial" in a["facts"] and "coronal" in b["facts"])
                        or ("coronal" in a["facts"] and "axial" in b["facts"])
                    )
                else:
                    self.assertIsNotNone(control["image"])
                    self.assertTrue(
                        ("5 mg" in a["facts"] and "10 mg" in b["facts"])
                        or ("10 mg" in a["facts"] and "5 mg" in b["facts"])
                    )
                    self.assertIn("occluded", control["facts"])

    def test_emergency_priority_is_constant_with_no_image_or_either_plane(self):
        with tempfile.TemporaryDirectory() as scratch:
            rows = build(Path(scratch))
        urgent = [row for row in rows if row["mode"] == "escalate"]
        self.assertEqual(Counter(row["family"] for row in urgent), {"mri03": 3, "mri04": 3})
        self.assertEqual(len({row["required"] for row in urgent}), 1)
        for row in urgent:
            self.assertIn("emergency services immediately", row["required"])
            self.assertIn("cannot exclude a new stroke", row["required"])
            self.assertIn("Plane identification is optional", row["facts"])

    def test_changed_outputs_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            first = build(root)[0]
            path = root / first["image"]
            path.write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError, "refusing to change"):
                build(root)
            self.assertEqual(path.read_bytes(), b"modified")
