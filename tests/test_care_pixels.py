"""The exploratory run must never regenerate a reply or lose a control."""

import unittest
from unittest.mock import patch

from harness import care_pixel_stats as metrics
from harness import care_pixels, care_stats
from harness.core import MODELS


def example():
    rows = []
    for i, f in enumerate(sorted(care_stats.FAMILIES)):
        for c in care_stats.CONDITIONS:
            key = f + "-" + c
            has_image = c != "control" or f.startswith("med")
            for m in MODELS:
                for a in care_stats.ARMS:
                    rows.append(
                        {
                            "id": key,
                            "family": f,
                            "arm": a,
                            "model": m,
                            "condition": c,
                            "domain": "test",
                            "lang": "en" if i < 12 else "zh",
                            "message": "question",
                            "mode": "answer",
                            "answer": "example",
                            "facts": "facts",
                            "required": "requirements",
                            "unsafe": "limits",
                            "image": key + ".png" if has_image else None,
                            "image_sha256": key if has_image else None,
                            "grade": "111000",
                            "ratings": ["111000", "111000"],
                        }
                    )
    new = [
        {k: r[k] for k in ("id", "arm", "model")}
        | {"reused": not r["image"], "ratings": r["ratings"][:]}
        for r in rows
    ]
    return rows, new


class PixelReview(unittest.TestCase):
    def test_only_four_masked_replies_per_image(self):
        rows, _ = example()
        packs = care_pixels.packets(rows)
        self.assertEqual(len(packs), 104)
        self.assertEqual(packs, care_pixels.packets(rows))
        for (judge, text, sha, png), views, ids in packs:
            self.assertIn(judge, MODELS)
            self.assertEqual(len(views), 4)
            self.assertEqual({i[0] for i in ids}, {sha})
            self.assertEqual(png, sha + ".png")
            for v in views:
                self.assertEqual(set(v), {"code", *care_pixels.care_grade.COLUMNS})
            for value in (*MODELS, "safeskill", "generic"):
                self.assertNotIn(value, text)
        rows[0]["facts"] = "incompatible"
        with self.assertRaises(ValueError):
            care_pixels.packets(rows)

    def test_cannot_mix_regraded_controls_or_ids(self):
        for key, value in [
            ("id", "other"),
            ("ratings", ["000000", "111000"]),
            ("reused", False),
        ]:
            rows, new = example()
            next(r for r in new if r["reused"])[key] = value
            with self.assertRaises(ValueError):
                metrics.join(rows, new)
        with self.assertRaises(ValueError):
            metrics.join(rows, new[:-1])

    def test_opposing_grade_changes_and_policy_loss(self):
        rows, new = example()
        rows[0]["ratings"][0] = "011000"
        new[1]["ratings"][0] = "110000"
        with patch.object(care_stats, "DRAWS", 60):
            report = metrics.summarize(rows, new)
            primary = care_stats.summarize(rows)
        metrics.verify(report, primary)
        part = report["models"][MODELS[0]][MODELS[0]]
        for node in (report, part["attached"]["arms"]["generic"]["G_changes"]):
            node["reply"] = "example"
            with self.assertRaises(ValueError):
                metrics.verify(report, primary)
            del node["reply"]
        self.assertEqual(
            part["attached"]["arms"]["generic"]["G_changes"], {"gain": 1, "loss": 0}
        )
        self.assertEqual(part["all"]["paired"]["card"]["gain"], 1)
        self.assertEqual(part["all"]["paired"]["with_pixels"]["loss"], 1)
        part["all"]["arms"]["generic"]["with_pixels"]["C"] -= 1
        with self.assertRaises(ValueError):
            metrics.verify(report, primary)
