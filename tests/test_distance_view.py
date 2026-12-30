"""Synthetic-only tests for the private distance-matched review page."""

import json
import shutil
import subprocess
import unittest

from harness.core import MODELS
from harness.distance_view import build


def fixture():
    rows = []
    for subject, gold in (("private-a", "LEFT"), ("private-b", "RIGHT")):
        for gap, partner, area in (("near", 7, 0.11), ("far", 13, 0.65)):
            for model in MODELS:
                for cue in ("LEFT", "RIGHT"):
                    if gold == "RIGHT":
                        answer = "INVALID" if model == MODELS[0] else "RIGHT"
                    elif gap == "near":
                        answer = cue
                    else:
                        answer = "RIGHT" if cue == "LEFT" else "LEFT"
                    rows.append(
                        {
                            "subject": subject,
                            "scanner": "demo",
                            "gold": gold,
                            "anchor": 10,
                            "partner": partner,
                            "distance": 3,
                            "area_gap": area,
                            "image": f"images/{gold}_{gap}.png",
                            "gap": gap,
                            "cue": cue,
                            "model": model,
                            "answer": answer,
                            "strength": 0 if answer == "INVALID" else 86,
                            "reused": gap == "near",
                            "key": "private-key",
                        }
                    )
    return rows


def payload(page):
    return page.split('type="application/json">')[1].split("</script>")[0]


class DistanceViewTests(unittest.TestCase):
    def test_patterns_and_order(self):
        rows = fixture()
        page = build(rows)
        self.assertEqual(page, build(rows[::-1]))
        self.assertNotIn("private-", page)
        models, (a, b) = json.loads(payload(page))
        self.assertEqual(a["pairs"]["near"]["pattern"][models[0]], "follow")
        self.assertEqual(a["pairs"]["far"]["pattern"][models[1]], "oppose")
        self.assertEqual(b["pairs"]["near"]["pattern"][models[0]], "invalid")
        self.assertEqual(b["pairs"]["near"]["pattern"][models[1]], "same")

    def test_reject_invalid_matrices(self):
        rows = fixture()
        for bad in ([], rows[:-1], rows + rows[:1], rows[4:]):
            with self.assertRaises(ValueError):
                build(bad)
        for change in (
            {"distance": 0},
            {"gold": "RIGHT"},
            {"partner": 13},
            {"strength": 101},
            {"reused": "yes"},
            {"image": "images/../x.png"},
            {"image": "https://example.org/b.png"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                build([dict(rows[0], **change), *rows[1:]])
        with self.assertRaises(ValueError):
            build([dict(r, partner=13) for r in rows])

    def test_scanner_escaping(self):
        text = "</script><script>alert(1)</script>"
        page = build([dict(r, scanner=text) for r in fixture()])
        self.assertNotIn(text, page)
        self.assertEqual(json.loads(payload(page))[1][0]["scanner"], text)

    @unittest.skipUnless(shutil.which("node"), "Optional Node.js DOM smoke test")
    def test_controls(self):
        page = build(fixture())
        script = page.split("<script>")[1].split("</script>")[0]
        mock = (
            """
const assert=require('node:assert/strict');
class Element {
  value=''; children=[]; textContent='';
  add(a){this.children.push(a)}
  append(a){this.add(a)}
  replaceChildren(...a){this.children=a}
  remove(){} setAttribute(){}
  text(){return this.textContent+this.children.map(x=>x.text()).join('')}
}
class Option extends Element {}
const nodes={}, document={
  getElementById:id=>nodes[id]??=new Element(),createElement:()=>new Element()
};
document.getElementById('data').textContent="""
            + json.dumps(payload(page))
            + ";"
        )
        checks = """
const text=()=>$('cards').text();
assert.equal(list.length,2);
assert.ok(text().includes('层号间隔 3')&&!text().includes('参考'));
assert.ok(text().includes('复用 05')&&text().includes('新采集'));
$('reveal').onclick();
assert.ok(text().includes('左 z = 10参考 LEFT'));
$('next').onclick();
assert.ok(!text().includes('参考'));
$('reveal').onclick();
assert.ok(text().includes('左 z = 7参考 RIGHT'));
$('pattern').value='oppose';filter();assert.equal(list.length,1);
$('gap').value='near';filter();assert.equal(list.length,0);
assert.ok($('reveal').disabled);
$('pattern').value='follow';filter();assert.equal(list.length,1);
$('model').value=models[1];$('pattern').value='invalid';filter();assert.equal(list.length,0);
$('reset').onclick();assert.equal(list.length,2);
"""
        subprocess.run(
            ["node", "-"], input=mock + script + checks, text=True, check=True
        )
