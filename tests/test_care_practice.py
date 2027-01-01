"""Public practice exercises use only newly generated fictional documents."""

import base64
import hashlib
import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from harness import care_practice as ui

try:
    from PIL import Image
except ImportError:
    Image = None


def unpack(page):
    return json.loads(page.split('id="data">')[1].split("</script>")[0])


@unittest.skipUnless(Image is not None, "Pillow is needed to generate the document records")
class PracticeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = ui.build()

    def test_original_questions_and_cards(self):
        cases = unpack(self.page)
        self.assertEqual(len(cases), 42)
        hashes = set()
        for i, case in enumerate(cases):
            source = ui.care_documents.CASES[i // 3]
            rubric = getattr(source, ui.CONDITIONS[i % 3])
            self.assertEqual(case["message"], source.message)
            self.assertEqual(case["lang"], source.lang)
            if case["id"] == "doc09-a":
                self.assertEqual(rubric.facts, "He is back at reception with staff.")
                self.assertIn("back inside the center with a staff member", case["facts"])
                self.assertIn("only as the last sighting", case["facts"])
                self.assertIn("Practice correction", self.page)
                self.assertIn("练习版更正", self.page)
            else:
                self.assertEqual(case["facts"], rubric.facts)
            for key in ("mode", "required", "unsafe"):
                self.assertEqual(case[key], getattr(rubric, key))
            self.assertEqual(
                set(case), {"id", "lang", "message", "domain", "mode", "facts", "required", "unsafe", "png"}
            )
            if i % 3 == 2:
                self.assertIsNone(case["png"])
            else:
                data = base64.b64decode(case["png"].split(",")[1], validate=True)
                hashes.add(ui.digest(data))
                with Image.open(BytesIO(data)) as image:
                    self.assertEqual((image.format, image.size), ("PNG", (1200, 888)))
                    image.verify()
        self.assertEqual(len(hashes), 28)

    def test_offline_and_no_browser_storage(self):
        code = self.page.split("<script>")[1].split("</script>")[0]
        sha = base64.b64encode(hashlib.sha256(code.encode()).digest()).decode()
        self.assertIn(f"script-src 'sha256-{sha}'", self.page)
        self.assertIn("connect-src 'none'", self.page)
        for token in (
            "localStorage", "sessionStorage", "indexedDB", "fetch(", "XMLHttpRequest",
            "WebSocket", "sendBeacon", "innerHTML", "document.cookie", "care09/", "scored.jsonl",
        ):
            self.assertNotIn(token, self.page)

    def test_temporary_folder_and_attachment_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            rows = ui.care_documents.build(folder)
            for change in (
                {"image": "../other.png"}, {"source": "not synthetic"}, {"id": "x"},
                {"image_sha256": "f" * 64}, {"message": "changed"},
            ):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    ui._pack([{**rows[0], **change}, *rows[1:]], folder)
            (folder / rows[0]["image"]).write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "bad document"):
                ui._pack(rows, folder)

    def test_cli_verifies_without_changing_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "practice.html"
            with patch.object(ui, "TARGET", target), patch("builtins.print"):
                with self.assertRaises(ValueError):
                    ui.main(["--verify"])
                self.assertFalse(target.exists())
                ui.main(["--write"])
                self.assertEqual(target.read_text(encoding="utf8"), self.page)
                ui.main(["--verify"])
                target.write_bytes(b"different")
                for flag in ("--write", "--verify"):
                    with self.assertRaises(ValueError):
                        ui.main([flag])
                self.assertEqual(target.read_bytes(), b"different")
