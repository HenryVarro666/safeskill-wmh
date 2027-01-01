"""Synthetic tests for Study 07 review generation and navigation."""

import json
import shutil
import subprocess
import unittest
from fractions import Fraction

from harness.core import MODELS
from harness.rsi_view import build


def fixture():
    rows = []
    for i, (subject, gap) in enumerate(
        [("private-a", "near"), ("private-a", "far"), ("private-b", "near")]
    ):
        for j, model in enumerate(MODELS):
            wrong = i == 0 or (i == 1 and j == 0)
            row = {
                "subject": subject,
                "scanner": "demo",
                "model": model,
                "gap": gap,
                "order": "ab" if i != 1 else "ba",
                "image": f"udes/images/{i}.png",
                "gold": "LEFT",
                "left_mm2": 100,
                "right_mm2": 90 if gap == "near" else 35,
                "v": "RIGHT" if wrong else "LEFT",
                "base": "RIGHT",
                "edit": "RIGHT" if j == 0 else "LEFT",
                "v_score": 77,
                "base_score": 98,
                "edit_score": 81,
                "stability": 65,
                "keep_base": Fraction(1, 2) if i == 0 else 0,
                "keep_edit": 1 if j == 0 else 0,
                "key": "private-key",
            }
            if i == 2 and j == 1:
                row.update(keep_base=1, keep_edit=0)
            rows.append(row)
    return rows


def payload(page):
    return page.split('type="application/json">')[1].split("</script>")[0]


class RsiViewTests(unittest.TestCase):
    def test_retention_changes(self):
        rows = fixture()
        page = build(rows)
        self.assertEqual(page, build(rows[::-1]))
        self.assertNotIn("private-", page)
        (m, n), (a, b) = json.loads(payload(page))
        near = a["pairs"]["near"]["ab"]["readings"]
        self.assertEqual(near[m]["keep_base"], 0.5)
        self.assertEqual(
            set(near[m]["events"]), {"old", "new", "both", "tie", "regress", "added"}
        )
        self.assertEqual(set(near[n]["events"]), {"old", "tie", "avoid", "reject"})
        near_b = b["pairs"]["near"]["ab"]["readings"]
        self.assertEqual(near_b[m]["events"], ["rescue"])
        self.assertEqual(set(near_b[n]["events"]), {"regress", "lost"})
        self.assertNotIn("far", b["pairs"])

    def test_invalid_is_never_same_direction(self):
        rows = fixture()
        rows[0].update(v="INVALID", edit="INVALID", base="INVALID")
        _, (a, _) = json.loads(payload(build(rows)))
        events = a["pairs"]["near"]["ab"]["readings"][MODELS[0]]["events"]
        self.assertEqual(set(events), {"invalid", "tie", "regress", "added"})

    def test_reject_bad_input(self):
        rows = fixture()
        for bad in ([], rows[:-1], rows + rows[:1], rows[2:]):
            with self.assertRaises(ValueError):
                build(bad)
        for change in (
            {"image": "udes/images/../a.png"},
            {"image": "https://example.org/0.png"},
            {"keep_base": -0.1},
            {"stability": 102},
            {"gold": "RIGHT"},
            {"right_mm2": 60},
            {"scanner": "changed"},
            {"base": "UNKNOWN"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                build([dict(rows[0], **change), *rows[1:]])

    def test_escape(self):
        attack = "</script><script>alert(1)</script>"
        page = build([dict(r, scanner=attack) for r in fixture()])
        self.assertNotIn(attack, page)
        self.assertEqual(json.loads(payload(page))[1][0]["scanner"], attack)

    @unittest.skipUnless(shutil.which("node"), "Optional Node.js DOM smoke test")
    def test_filters_and_reveal(self):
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
assert.ok(!text().includes('参考')&&!text().includes('错误'));
assert.ok(text().includes('50%')&&text().includes('稳定性 65'));
$('reveal').onclick();
assert.ok(text().includes('参考 LEFT')&&text().includes('错误降至拒答'));
$('next').onclick();
assert.ok(!text().includes('参考')&&text().includes('没有远差'));
$('model').value='all';$('event').value='old';filter();assert.equal(list.length,1);
$('event').value='new';filter();assert.equal(list.length,0);
$('model').value=models[0];filter();assert.equal(list.length,1);
$('gap').value='near';$('event').value='reject';filter();assert.equal(list.length,0);
$('model').value=models[1];filter();assert.equal(list.length,1);
$('reset').onclick();assert.equal(list.length,2);
"""
        subprocess.run(
            ["node", "-"], input=mock + script + checks, text=True, check=True
        )
