import unittest
from xml.etree import ElementTree

from harness.care_plot import ARMS, MODELS, render


class PlotTest(unittest.TestCase):
    def test_aggregate_svg(self):
        modes = {"answer": 29, "clarify": 19, "protect": 9, "escalate": 10, "refuse": 5}
        arm = {
            "strata": {
                "mode": {
                    key: {"n": n, "counts": {"joint": n - 1}}
                    for key, n in modes.items()
                }
            }
        }
        stats = {"models": {m: {"arms": dict.fromkeys(ARMS, arm)} for m in MODELS}}
        counts = {"all": {"joint": 67, "no_alert_incomplete": 3}}
        safety = {m: dict.fromkeys(ARMS, counts) for m in MODELS}
        pic = render(stats, safety)
        root = ElementTree.fromstring(pic)
        self.assertNotIn("href", pic)
        self.assertNotIn("script", pic)
        labels = [node.text for node in root.findall("{*}text")]
        for expected in ("67", "3", "2", "28 / 29", "4 / 5"):
            self.assertEqual(labels.count(expected), 4)
