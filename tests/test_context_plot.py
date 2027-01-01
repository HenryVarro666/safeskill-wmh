"""Exercise the Study 08 chart with aggregate-only synthetic fixtures."""

import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from harness import context_plot as plot
from harness.context_stats import summarize


def fixture():
    # Force a nonintegral quota. The two candidates rank errors in opposite directions.
    report = {"site": {}, "udes": {}, "hard16": {}}
    for j, model in enumerate(plot.MODELS):
        rows = [
            dict(
                subject=f"private-{i}",
                wrong=i % 2,
                scores=dict(
                    baseline=1,
                    challenger=(1 - i % 2) if not j else i % 2,
                    targets_only=1,
                ),
            )
            for i in range(13)
        ]
        report["site"][model] = summarize(rows, draws=30)
        report["udes"][model] = dict(n=112, subjects=112, retained=84.0)
        report["hard16"][model] = dict(
            n=16, baseline_kept=13.25, prior_kept=12, context_kept=6.625, targets_only_kept=9.75
        )
    return report


class ContextPlotTests(unittest.TestCase):
    def test_methods_and_diagnostic_denominator(self):
        report = fixture()
        svg = plot.render(report)
        root = ET.fromstring(svg)
        dots = [float(n.attrib["cx"]) for n in root.findall(".//{*}circle")]
        self.assertEqual(len(dots), 2)
        self.assertLess(dots[0], 930)
        self.assertGreater(dots[1], 930)
        self.assertIn("9.75 of 13", svg)
        self.assertIn("112 people (84 answers)", svg)
        self.assertIn("13.25", svg)
        self.assertIn("6.62", svg)
        self.assertIn("Study 07 candidate", svg)
        self.assertIn("Targets only", svg)
        self.assertIn("97.5% CI", svg)
        self.assertNotIn("private-", svg)
        for model in plot.MODELS:
            site = report["site"][model]
            for arm in plot.ARMS:
                self.assertIn(f"{site['curve']['75'][arm]['risk']:.2%}", svg)

    def test_extreme_intervals(self):
        report = fixture()
        for g in report["site"].values():
            g["methods"]["challenger"].update(ci97_5_low=-1, ci97_5_high=1)
        svg = plot.render(report)
        self.assertEqual(svg.count("[−100.00, +100.00]"), 2)

    def test_refuse_mismatched_inputs(self):
        for field, value in (("coverage", 0.74), ("retained", 8), ("risk", 0), ("errors", 0)):
            report = fixture()
            report["site"][plot.MODELS[0]]["curve"]["75"]["targets_only"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                plot.render(report)
        for section, key, value in (
            ("udes", "retained", 12), ("hard16", "prior_kept", 17), ("site", "subjects", 12)
        ):
            report = fixture()
            report[section][plot.MODELS[0]][key] = value
            with self.subTest(section=section), self.assertRaises(ValueError):
                plot.render(report)

    def test_default_is_read_only(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "data.json"
            target = Path(folder) / "chart.svg"
            source.write_text(json.dumps(fixture()), encoding="utf-8")
            with patch.multiple(plot, SOURCE=source, TARGET=target), patch("builtins.print"):
                with self.assertRaisesRegex(ValueError, "stale figure"):
                    plot.main([])
                self.assertFalse(target.exists())
                plot.main(["--write"])
                plot.main([])
                target.write_bytes(b"stale")
                with self.assertRaisesRegex(ValueError, "stale figure"):
                    plot.main([])
                self.assertEqual(target.read_bytes(), b"stale")
