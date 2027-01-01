"""Only synthetic rows and generated one-pixel PNGs are used here."""

import json
import runpy
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness import care_compare as ui


def fixture(home):
    make = runpy.run_path(str(Path(__file__).with_name("test_care_view.py")))["fixture"]
    rows = make(home)
    pixels = [
        {
            **{k: r[k] for k in ("id", "model", "arm")},
            "ratings": list(r["ratings"]),
            "reused": not r["image"],
        }
        for r in rows
    ]
    pixels[0]["ratings"][0] = "010100"
    rows[4]["ratings"][1] = "011000"
    rows[0]["answer"] = "</script><script>throw Error('unsafe')</script>"
    return rows, pixels


class CareCompareTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.rows, self.pixels = fixture(self.home)

    def test_join_and_protection(self):
        page = ui.build(self.rows, self.pixels, self.home)
        self.assertEqual(page, ui.build(self.rows[::-1], self.pixels[::-1], self.home))
        self.assertNotIn(self.rows[0]["answer"], page)
        script = page.split("<script>")[1].split("</script>")[0]
        self.assertIn("script-src 'sha256-" + ui._sha(script) + "'", page)
        _, cases, images = json.loads(page.split(ui.DATA)[1].split("</script>")[0])
        self.assertEqual((len(cases), len(images)), (72, 52))
        responses = [a for c in cases for m in c["responses"].values() for a in m.values()]
        self.assertEqual(sum(r["reused"] for r in responses), 80)
        self.assertEqual(sum(r["ratings"] != r["pixel"] for r in responses), 2)

    def test_reject_drift(self):
        p = self.pixels
        for bad in (
            p[:-1], p + p[:1], [{**p[0], "reused": True}, *p[1:]],
            [{**p[0], "ratings": ["111000", "invalid"]}, *p[1:]],
            [*p[:-1], {**p[-1], "ratings": ["000000", "000000"]}],
        ):
            with self.assertRaises(ValueError):
                ui.build(self.rows, bad, self.home)

    def test_cli(self):
        for name, data in (("scored", self.rows), ("pixel_ratings", self.pixels)):
            (self.home / f"{name}.jsonl").write_text(
                "".join(json.dumps(row) + "\n" for row in data), encoding="utf-8"
            )
        with patch.object(ui, "HOME", self.home), patch("builtins.print"):
            ui.main(["--write"])
            ui.main(["--verify"])
            (self.home / "compare.html").write_bytes(b"drift")
            with self.assertRaises(ValueError):
                ui.main(["--verify"])

    @unittest.skipUnless(shutil.which("node"), "Optional DOM smoke test")
    def test_filter_and_switch(self):
        page = ui.build(self.rows, self.pixels, self.home)
        payload = page.split(ui.DATA)[1].split("</script>")[0]
        mock = """
const assert=require('node:assert/strict');
class Element {
 value='';children=[];textContent='';
 add(a){this.children.push(a)} append(a){this.add(a)}
 replaceChildren(...a){this.children=a}
 remove(){} setAttribute(){} removeAttribute(){}
 text(){return this.textContent+this.children.map(x=>x.text()).join('')}
}
class Option extends Element {}
const nodes={},window={addEventListener(){}},document={
 getElementById:id=>nodes[id]??=new Element(),createElement:()=>new Element(),addEventListener(){}
};
document.getElementById('data').textContent=""" + json.dumps(payload) + ";"
        tests = """
assert.equal(list.length,72);
assert.ok(!$('models').text().includes('unsafe'));
$('event').value='g';filter();assert.equal(list.length,2);
$('event').value='up';filter();assert.equal(list[0].condition,'b');
$('event').value='down';filter();assert.equal(list[0].condition,'a');
assert.ok($('models').text().includes('G 1→0'));
$('version').value='p0';filter();assert.equal(selected(list[0],models[0]).generic.grade,'010100');
$('reset').onclick();go(14);assert.ok($('models').text().includes('仅文字'));
"""
        script = page.split("<script>")[1].split("</script>")[0]
        subprocess.run(["node", "-"], input=mock + script + tests, text=True, check=True)
