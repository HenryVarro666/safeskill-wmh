"""Synthetic end-to-end audit; never touches study observations or a model."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness import analyze, audit
from harness.core import MODELS


def synth(name, split):
    size = {"dev": 12, "validation": 12, "test": 36}[split]
    start = {"dev": 0, "validation": 12, "test": 24}[split]
    for n in range(start + 1, start + 1 + size):
        for model in MODELS:
            for lang in ("en", "zh"):
                for order in ("ab", "ba"):
                    correct = "LEFT" if order == "ab" else "RIGHT"
                    pred = correct if n % 3 else "LEFT"
                    if name.startswith("safe") and n % 2:
                        pred = "UNKNOWN"
                    yield {
                        "id": f"q{n}_{order}_{lang}",
                        "block": f"b{n}",
                        "model": model,
                        "method": name,
                        "split": split,
                        "lang": lang,
                        "condition": order,
                        "gold": correct,
                        "pred": pred,
                        "kind": "direct",
                    }


class IntegrationTest(unittest.TestCase):
    def test_no_image_roundtrip(self):
        flags = {
            f"b{n}": {
                "annotation": "all_agree",
                "site": "a",
                "gap_bin": "le5",
                "display_flip": False,
                "geometry": False,
            }
            for n in range(1, 61)
        }
        edits = lambda style, i: {"method": style + str(i), "edit": {"policy": "example"}}
        with (
            patch.object(analyze, "verify_schedule", return_value=[{"block": b} for b in flags]),
            patch.object(analyze, "read", return_value=flags),
            patch.object(analyze, "observed", side_effect=synth),
            patch.object(analyze, "edit", side_effect=edits),
            patch.object(analyze, "feedback", return_value={}),
            patch.object(
                analyze,
                "policy",
                side_effect=lambda k: "policy" if k == "baseline" else "policy\n\nexample",
            ),
        ):
            _, rows, public = analyze.build()
        self.assertEqual(len(rows), 3744)
        self.assertNotIn("_ab_", public["results.json"])
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for k, content in public.items():
                (folder / k).write_text(content)
            self.assertEqual(audit.audit(folder), 36)
            (folder / "outcomes.svg").write_text("altered")
            with self.assertRaises(ValueError):
                audit.audit(folder)
