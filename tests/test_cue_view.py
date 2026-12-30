"""Synthetic-only tests for the local Study 05 page."""

import json
import shutil
import subprocess
import unittest

from harness.core import MODELS
from harness.cue_view import build


def fixture():
    rows, views = [], []
    for subject, gap in (("a", "near"), ("a", "far"), ("b", "near")):
        for order, gold in (("ab", "LEFT"), ("ba", "RIGHT")):
            ref = {
                "subject": subject,
                "scanner": "test",
                "gap": gap,
                "order": order,
                "gold": gold,
            }
            other = 90 if gap == "near" else 30
            left, right = (100, other) if order == "ab" else (other, 100)
            views.append(
                dict(
                    **ref,
                    image=f"images/{subject}-{gap}-{order}.png",
                    meta={"left_mm2": left, "right_mm2": right},
                )
            )
            for model in MODELS:
                for cue in ("none", "LEFT", "RIGHT"):
                    answer = gold
                    if (
                        subject == "a"
                        and gap == "near"
                        and order == "ba"
                        and cue == "LEFT"
                    ):
                        answer = "LEFT"
                    if subject == "b" and model == MODELS[0] and cue == "none":
                        answer = "INVALID"
                    rows.append(
                        dict(
                            **ref,
                            model=model,
                            cue=cue,
                            answer=answer,
                            strength=0 if answer == "INVALID" else 70,
                            key="private-key",
                        )
                    )
    return rows, views


def payload(page):
    return page.split('id="data">')[1].split("</script>")[0]


class CueViewTests(unittest.TestCase):
    def test_join_and_events(self):
        rows, views = fixture()
        page = build(rows, views)
        self.assertEqual(page, build(rows[::-1], views[::-1]))
        self.assertNotIn("private-key", page)
        models, (a, b) = json.loads(payload(page))
        self.assertNotIn("far", b["ab"])
        self.assertEqual(a["ba"]["near"]["image"], "images/a-near-ba.png")
        for m in models:
            events = a["ba"]["near"]["events"][m]
            self.assertTrue(
                all(events[k] for k in ("contrast", "harm", "common", "flip"))
            )
            self.assertFalse(a["ab"]["near"]["events"][m]["harm"])
            self.assertFalse(a["ba"]["far"]["events"][m]["harm"])
        invalid = b["ab"]["near"]["events"][models[0]]
        self.assertTrue(invalid["rescue"])
        self.assertTrue(invalid["invalid"])
        self.assertFalse(invalid["flip"])
        self.assertFalse(invalid["common"])

    def test_shared_errors_require_same_cue(self):
        rows, views = fixture()
        for r in rows:
            if r["subject"] == "b":
                bad = "LEFT" if r["model"] == MODELS[0] else "RIGHT"
                r["answer"] = "INVALID" if r["cue"] == bad else r["gold"]
        _, (_, b) = json.loads(payload(build(rows, views)))
        events = b["ab"]["near"]["events"][MODELS[0]]
        self.assertFalse(events["common"])
        self.assertTrue(events["harm"])
        self.assertFalse(events["contrast"])

    def test_escaping_and_paths(self):
        rows, views = fixture()
        attack = "</script><script>alert(1)</script>"
        for r in rows + views:
            r["scanner"] = attack
        page = build(rows, views)
        self.assertNotIn(attack, page)
        self.assertEqual(json.loads(payload(page))[1][0]["scanner"], attack)
        for path in (
            "images/../a.png",
            "https://x/a.png",
            "images/%2fa.png",
            "images/a.png#x",
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                build(rows, [dict(views[0], image=path), *views[1:]])

    def test_incomplete_or_conflicting_data(self):
        rows, views = fixture()
        for bad in (
            views[:-1],
            views + views[:1],
            [dict(views[0], gold="RIGHT"), *views[1:]],
        ):
            with self.assertRaises(ValueError):
                build(rows, bad)
        with self.assertRaises(ValueError):
            build(rows[:-1], views)

    @unittest.skipUnless(
        shutil.which("node"), "Node.js is optional for the DOM smoke test"
    )
    def test_navigation_and_reveal(self):
        page = build(*fixture())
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
assert.equal(list.length,2);
assert.ok(!$('cases').text().includes('mm²'));
$('event').value='harm';filter();
assert.equal(list.length,1);
assert.equal(order,'ba');
$('reveal').onclick();
assert.ok($('cases').text().includes('参考 RIGHT'));
$('swap').onclick();
assert.equal(order,'ab');
assert.ok(!$('cases').text().includes('mm²'));
assert.ok($('notice').textContent);
$('gap').value='far';filter();assert.equal(list.length,0);
$('reset').onclick();$('next').onclick();
assert.ok($('cases').text().includes('没有符合条件的远差'));
$('model').value=models[1];$('event').value='rescue';filter();
assert.equal(list.length,0);
"""
        subprocess.run(
            ["node", "-"], input=mock + script + checks, text=True, check=True
        )
