"""Check Study 07 SVG rendering against synthetic aggregate reports only."""

import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from harness import rsi_plot as plot


def fixture():
    report = {"models": {}}
    for m, wins, losses in zip(plot.MODELS, (2.25, 1), (1.5, 2.5)):
        delta = (losses - wins) / 30
        c = {
            "risk": 0.25 + delta,
            "delta": delta,
            "ci97_5_low": delta - 0.05,
            "ci97_5_high": delta + 0.05,
            "paired_wins": wins,
            "paired_losses": losses,
            "draws": 2000,
        }
        near = {
            "n": 40,
            "subjects": 40,
            "retained": 30.0,
            "baseline_risk": 0.25,
            "methods": {"challenger": c, "guarded": {"risk": 0.9999}},
            "audit": {"error_removed": wins, "error_added": losses},
        }
        report["models"][m] = {"near": near, "far": {}, "pooled": {}}
    return report


class RsiPlotTests(unittest.TestCase):
    def test_candidate_only_and_axes(self):
        svg = plot.render(fixture())
        root = ET.fromstring(svg)
        self.assertEqual(len(root.findall(".//{*}circle")), 2)
        x1, x2 = (float(c.attrib["cx"]) for c in root.findall(".//{*}circle"))
        self.assertLess(x1, 905)
        self.assertGreater(x2, 905)
        self.assertIn("30 of 40", svg)
        self.assertIn("22.50%", svg)
        self.assertIn("Δ −2.50 pp", svg)
        self.assertIn("Δ +5.00 pp", svg)
        self.assertIn("97.5% CI  [−7.50, +2.50]", svg)
        self.assertIn("Errors removed   2.25", svg)
        self.assertIn("Errors added   1.50", svg)
        self.assertNotIn("99.99%", svg)
        self.assertNotIn("95% CI", svg)

    def test_zero_and_extreme_intervals(self):
        report = fixture()
        for m, risk in zip(plot.MODELS, (0, 1)):
            g = report["models"][m]["near"]
            g.update(baseline_risk=risk, audit={"error_removed": 0, "error_added": 0})
            g["methods"]["challenger"].update(
                risk=risk,
                delta=0,
                paired_wins=0,
                paired_losses=0,
                ci97_5_low=-1,
                ci97_5_high=1,
            )
        svg = plot.render(report)
        self.assertEqual(svg.count("Δ 0.00 pp"), 2)
        self.assertIn("100.00%", svg)
        self.assertIn("[−100.00, +100.00]", svg)
        for dot in ET.fromstring(svg).findall(".//{*}circle"):
            self.assertEqual(float(dot.attrib["cx"]), 905)

    def test_inconsistent_summary(self):
        for key, value in (
            ("delta", -0.1),
            ("ci97_5_low", 0.3),
            ("risk", float("nan")),
            ("paired_losses", -1),
            ("draws", 0),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                report = fixture()
                report["models"][plot.MODELS[0]]["near"]["methods"]["challenger"][
                    key
                ] = value
                plot.render(report)

    def test_default_only_checks(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "report.json"
            target = Path(folder) / "figure.svg"
            source.write_text(json.dumps(fixture()), encoding="utf-8")
            with (
                patch.multiple(plot, SOURCE=source, TARGET=target),
                patch("builtins.print"),
            ):
                with self.assertRaisesRegex(ValueError, "stale figure"):
                    plot.main([])
                self.assertFalse(target.exists())
                plot.main(["--write"])
                plot.main([])
                target.write_bytes(b"stale")
                with self.assertRaisesRegex(ValueError, "stale figure"):
                    plot.main([])
                self.assertEqual(target.read_bytes(), b"stale")
