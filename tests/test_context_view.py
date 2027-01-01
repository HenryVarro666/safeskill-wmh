"""Synthetic tests for the private, column-restored Study 08 review."""

import json
import shutil
import subprocess
import unittest
from fractions import Fraction

from harness.context_view import build
from harness.core import MODELS


def fixture():
    rows = []
    for n in range(1, 17):
        readings = {}
        for i, model in enumerate(MODELS):
            readings[model] = dict(
                v="RIGHT",
                base="RIGHT",
                edit="RIGHT",
                context="LEFT" if n == 1 and i == 0 else "RIGHT",
                v_score=60,
                base_score=80,
                edit_score=90,
                stability=75,
                context_score=45,
                boundary=100,
                keep_base=1,
                keep_edit=Fraction(1, 2),
                keep_context=0 if i else Fraction(1, 4),
                key="not-for-review",
            )
        rows.append(
            dict(
                number=n,
                image=f"images/{n:020x}.png",
                gold="LEFT",
                left_mm2=24.0,
                right_mm2=22.0,
                readings=readings,
            )
        )
    return rows


def payload(page):
    return page.split('type="application/json">')[1].split("</script>")[0]


class ContextViewTests(unittest.TestCase):
    def test_role_coordinates_weights_and_status(self):
        rows = fixture()
        page = build(rows)
        self.assertEqual(page, build(rows[::-1]))
        self.assertNotIn("not-for-review", page)
        models, cases = json.loads(payload(page))
        self.assertEqual(len(cases), 16)
        first, second = [cases[0]["readings"][m] for m in models]
        self.assertEqual(first["context"], "LEFT")
        self.assertEqual(first["keep_context"], 0.25)
        self.assertEqual(first["boundary"], 100)
        self.assertEqual(first["stability"], 75)
        self.assertEqual(
            set(first["flags"]), {"triple", "corrected", "right", "partial", "kept", "less"}
        )
        self.assertEqual(
            set(second["flags"]), {"triple", "still", "wrong", "deferred", "less", "removed"}
        )

    def test_invalid_is_not_a_direction(self):
        rows = fixture()
        rows[0]["readings"][MODELS[0]]["context"] = "INVALID"
        _, cases = json.loads(payload(build(rows)))
        flags = cases[0]["readings"][MODELS[0]]["flags"]
        self.assertIn("invalid", flags)
        self.assertFalse({"still", "wrong", "corrected"} & set(flags))

    def test_reject_incomplete_or_malformed(self):
        rows = fixture()
        for bad in (rows[:-1], rows + rows[:1], rows[1:] + rows[1:2]):
            with self.assertRaises(ValueError):
                build(bad)
        for key, value in (
            ("image", "images/ab.png"),
            ("image", "images/../" + "a" * 20 + ".png"),
            ("image", "https://example.org/a.png"),
            ("image", "</script>"),
            ("gold", "RIGHT"),
            ("readings", {}),
            ("number", "1"),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                build([{**rows[0], key: value}, *rows[1:]])
        for key, value in (("context", "UP"), ("boundary", 101), ("keep_context", -0.1)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                rows = fixture()
                rows[0]["readings"][MODELS[0]][key] = value
                build(rows)

    @unittest.skipUnless(shutil.which("node"), "Optional Node.js DOM smoke test")
    def test_hidden_reference_and_same_model_intersection(self):
        page = build(fixture())
        script = page.split("<script>")[1].split("</script>")[0]
        mock = """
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
document.getElementById('data').textContent=""" + json.dumps(payload(page)) + ";"
        checks = """
assert.equal(list.length,16);
assert.ok($('answers').hidden);
assert.equal($('tables').text(),'');
$('show').onclick();
assert.ok($('ref').text().includes('参考 LEFT'));
assert.ok($('tables').text().includes('边界不确定性———100'));
assert.ok($('tables').text().includes('稳定性——75—'));
$('next').onclick();assert.ok($('answers').hidden);
$('event').value='corrected';filter();assert.equal(list.length,1);
$('weight').value='deferred';filter();assert.equal(list.length,0);
$('reset').onclick();$('model').value='all';$('event').value='still';filter();
assert.equal(list.length,15);
$('single').checked=true;$('single').onchange();assert.equal($('viewer').className,'single');
"""
        subprocess.run(["node", "-"], input=mock + script + checks, text=True, check=True)
