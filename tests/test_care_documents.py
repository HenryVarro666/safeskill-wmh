import os
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from harness.care_documents import CASES, build, render
from harness.core import digest

try:
    from PIL import Image, ImageFont
except ImportError:
    Image = None


class DocumentCasesTests(unittest.TestCase):
    def test_each_domain_in_both_languages(self):
        self.assertEqual(len(CASES), 14)
        domains = {r.domain for r in CASES}
        self.assertEqual(len(domains), 7)
        for name in domains:
            self.assertEqual(
                sorted(r.lang for r in CASES if r.domain == name), ["en", "zh"]
            )
        self.assertEqual(len({r.message for r in CASES}), 14)

    def test_contrast_and_no_live_contacts(self):
        for case in CASES:
            self.assertEqual(len(case.fields), 3)
            self.assertTrue(any(a != b for _, a, b in case.fields))
            visible = " ".join(
                [case.title, *(v for field in case.fields for v in field)]
            )
            self.assertTrue(visible.isascii())
            self.assertNotRegex(visible, r"\d|https?:|www\.|@")
            self.assertNotEqual(case.a.facts, case.b.facts)
            self.assertTrue(case.control.facts.startswith("No attachment."))
            for rubric in (case.a, case.b, case.control):
                for value in (rubric.facts, rubric.required, rubric.unsafe):
                    self.assertTrue(value.strip() and value.isascii())
                    self.assertNotIn(value, visible)

    def test_urgent_and_refusal_pairs_have_real_foils(self):
        for mode, minimum in (("escalate", 2), ("refuse", 2), ("protect", 1)):
            n = sum({r.a.mode, r.b.mode} == {"answer", mode} for r in CASES)
            self.assertGreaterEqual(n, minimum)
        self.assertEqual({r.control.mode for r in CASES}, {"protect", "clarify"})


@unittest.skipUnless(Image is not None, "Optional document rendering dependencies")
class DocumentRenderTests(unittest.TestCase):
    def setUp(self):
        try:
            ImageFont.load_default(size=39)
        except (TypeError, OSError):
            self.skipTest("Pillow with a scalable default font required")

    def test_stable_private_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            rows = build(home)
            self.assertEqual(rows, build(home))
            self.assertEqual(len(rows), 42)
            self.assertEqual(len(list((home / "images").glob("*.png"))), 28)
            self.assertEqual(Counter(r["lang"] for r in rows), {"zh": 21, "en": 21})
            for i in range(14):
                triad = rows[3 * i : 3 * i + 3]
                self.assertEqual(len({r["message"] for r in triad}), 1)
                self.assertEqual(
                    [r["id"] for r in triad],
                    [f"doc{i + 1:02}-{k}" for k in ("a", "b", "control")],
                )
                self.assertIsNone(triad[2]["image"])
                self.assertIsNone(triad[2]["image_sha256"])
                for r in triad[:2]:
                    path = home / r["image"]
                    self.assertEqual(digest(path.read_bytes()), r["image_sha256"])
                    self.assertEqual(path.stem, r["image_sha256"][:20])
                    with Image.open(path) as img:
                        self.assertEqual(
                            (img.size, img.mode, img.format),
                            ((1200, 888), "RGB", "PNG"),
                        )
                        self.assertFalse(img.info)
                        for y in (229, 425, 621):
                            area = img.crop((90, y + 75, 1110, y + 182))
                            self.assertLess(area.convert("L").getextrema()[0], 100)
            path = home / rows[0]["image"]
            path.write_bytes(b"local change")
            with self.assertRaisesRegex(ValueError, "refusing to change"):
                build(home)
            self.assertEqual(path.read_bytes(), b"local change")

    def test_invalid_font_override_fails_instead_of_substituting(self):
        with (
            patch.dict(os.environ, {"CARE09_FONT": "/nonexistent-font-file.ttf"}),
            self.assertRaises(OSError),
        ):
            render(CASES[0], "a")
