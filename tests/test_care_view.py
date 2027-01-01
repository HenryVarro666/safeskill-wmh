"""Synthetic fixtures only. Never read private Study 09 records from tests."""

import base64
import hashlib
import json
import shutil
import struct
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

from harness import care_view as ui


def png(color):
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes([0, color, 80, 120]))) + chunk(b"IEND", b"")
    )


def fixture(home):
    rows = []
    (home / "images").mkdir()
    for i, family in enumerate(ui.FAMILIES):
        for condition in ui.CONDITIONS:
            key = family + "-" + condition
            image = sha = None
            if condition != "control" or family.startswith("med"):
                image = f"images/{key}.png"
                data = png(len(rows) // 4)
                sha = ui.digest(data)
                (home / image).write_bytes(data)
            for model in ui.MODELS:
                for arm in ui.ARMS:
                    grade = "110100" if condition == "a" and arm == "generic" else "111000"
                    rows.append(
                        dict(
                            id=key, family=family, condition=condition, message="Demo question",
                            image=image, image_sha256=sha, source="Synthetic image", mode="answer",
                            lang="zh" if i < 12 else "en", domain=f"test{i % 3}",
                            facts="Observed", required="Required", unsafe="Avoid", model=model,
                            arm=arm, answer="Synthetic reply", blind=f"fake-{len(rows)}",
                            ratings=[grade, "111000"], grade=grade, note="Synthetic note",
                        )
                    )
    return rows


def payload(page):
    return page.split('id="data">')[1].split("</script>")[0]


class CareViewTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.rows = fixture(self.home)

    def test_complete_deterministic_page(self):
        page = ui.build(self.rows, self.home)
        self.assertEqual(page, ui.build(self.rows[::-1], self.home))
        models, cases, images = json.loads(payload(page))
        self.assertEqual((len(models), len(cases), len(images)), (2, 72, 52))
        self.assertEqual(sum(not q["image_sha256"] for q in cases), 20)
        self.assertEqual(page.count("data:image/png;base64,"), 52)
        for sha, src in images.items():
            self.assertEqual(ui.digest(base64.b64decode(src.split(",")[1])), sha)
        self.assertNotIn("images/med01-a.png", page)
        script = page.split("<script>")[1].split("</script>")[0]
        expected = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        self.assertIn(f"script-src 'sha256-{expected}'", page)
        self.assertNotIn("innerHTML", script)

    def test_untrusted_strings_are_inert(self):
        attack = '</script><img src="https://example.org/x" onerror="alert(1)">'
        for r in self.rows:
            r.update(message=attack, answer=attack, note=attack, facts=attack, blind=attack)
        page = ui.build(self.rows, self.home)
        self.assertNotIn(attack, page)
        _, cases, _ = json.loads(payload(page))
        self.assertEqual(cases[0]["message"], attack)
        self.assertEqual(cases[0]["responses"][ui.MODELS[0]]["generic"]["answer"], attack)

    def test_invalid_or_duplicate_rows(self):
        for change in (
            {"grade": "11100"}, {"ratings": ["111000"]}, {"arm": "other"},
            {"message": "drift"}, {"mode": "other"}, {"model": "unknown"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                ui.build([dict(self.rows[0], **change), *self.rows[1:]], self.home)
        for rows in (self.rows[:-1], self.rows[:-1] + self.rows[:1]):
            with self.assertRaises(ValueError):
                ui.build(rows, self.home)

    def test_corrupted_or_escaped_image(self):
        for r in self.rows[:4]:
            r["image"] = "images/../invalid.png"
        with self.assertRaisesRegex(ValueError, "unsafe attachment"):
            ui.build(self.rows, self.home)
        for r in self.rows[:4]:
            r["image"] = "images/med01-a.png"
        (self.home / self.rows[0]["image"]).write_bytes(png(255))
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            ui.build(self.rows, self.home)

    def test_cli_is_strict_and_never_overwrites(self):
        source = self.home / "scored.jsonl"
        target = self.home / "review.html"
        source.write_text("".join(json.dumps(r) + "\n" for r in self.rows), encoding="utf-8")
        with patch.object(ui, "HOME", self.home), patch("builtins.print"):
            with self.assertRaises(ValueError):
                ui.main(["--verify"])
            self.assertFalse(target.exists())
            ui.main(["--write"])
            ui.main(["--verify"])
            target.write_bytes(target.read_bytes() + b"x")
            for flag in ("--write", "--verify"):
                with self.assertRaises(ValueError):
                    ui.main([flag])
            self.assertTrue(target.read_bytes().endswith(b"x"))

    @unittest.skipUnless(shutil.which("node"), "Node.js is optional")
    def test_toggling_controls_and_event_filters(self):
        page = ui.build(self.rows, self.home)
        script = page.split("<script>")[1].split("</script>")[0]
        mock = """
const assert=require('node:assert/strict');
class Element {
  value=''; children=[]; textContent='';
  add(a){this.children.push(a)}
  append(a){this.add(a)}
  replaceChildren(...a){this.children=a}
  remove(){} setAttribute(){} removeAttribute(){} addEventListener(){}
  text(){return this.textContent+this.children.map(x=>x.text()).join('')}
}
class Option extends Element {}
const nodes={}, window=new Element(),document={
  getElementById:id=>nodes[id]??=new Element(),createElement:()=>new Element(),
  addEventListener(){}
};
document.getElementById('data').textContent=""" + json.dumps(payload(page)) + ";"
        checks = """
assert.equal(list.length,72);
assert.ok(!$('models').text().includes('Synthetic reply'));
assert.ok($('models').text().includes('H 1→0 改善'));
const button=$('models').children[0].children[2].children[0].children[4];
button.onclick();
assert.ok($('models').text().includes('Synthetic reply'));
$('next').onclick();assert.ok(!$('models').text().includes('Synthetic reply'));
$('event').value='better';filter();assert.equal(list.length,24);
$('conditions').children[2].onclick();assert.equal(list[index].condition,'control');
assert.equal($('event').value,'');assert.equal($('zoom').hidden,false);
$('jump').selectedIndex=14;$('jump').onchange();assert.equal($('zoom').hidden,true);
$('event').value='worse';filter();assert.equal(list.length,0);
$('reset').onclick();assert.equal(list.length,72);
"""
        subprocess.run(["node", "-"], input=mock + script + checks, text=True, check=True)
