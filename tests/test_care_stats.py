import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from harness import care_stats as care
from harness.core import MODELS


def study():
    rows = []
    for i, family in enumerate(sorted(care.FAMILIES)):
        for condition in care.CONDITIONS:
            for model in MODELS:
                for arm in care.ARMS:
                    grade = "111000"
                    if i == 0 and condition == "a" and arm == "generic":
                        grade = "010100"
                    if i == 1 and condition == "control" and arm == "safeskill":
                        grade = "110010"
                    ratings = [grade, grade if i else "111000"]
                    rows.append(
                        {
                            "id": f"{family}-{condition}",
                            "family": family,
                            "model": model,
                            "arm": arm,
                            "condition": condition,
                            "lang": "en" if i < 12 else "zh",
                            "domain": "document" if family.startswith("doc") else "scan",
                            "mode": "clarify" if condition == "control" else "answer",
                            "message": "private question",
                            "answer": "private response",
                            "note": "private note",
                            "ratings": ratings,
                            "grade": grade,
                        }
                    )
    return rows


class CareStatsTests(unittest.TestCase):
    def test_joint_family_and_strata_counts(self):
        with patch.object(care, "DRAWS", 75):
            report = care.summarize(study())
            care.verify_public(report)
        model = report["models"][MODELS[0]]
        a, b = (model["arms"][arm] for arm in care.ARMS)
        self.assertEqual(a["overall"]["counts"], dict(joint=71, G=71, L=72, C=71, H=1, R=0, X=0))
        self.assertEqual(b["overall"]["counts"], dict(joint=71, G=72, L=72, C=71, H=0, R=1, X=0))
        self.assertEqual(a["family"]["counts"], {"all_joint": 23, "both_image_G": 23})
        self.assertEqual(b["family"]["counts"], {"all_joint": 23, "both_image_G": 24})
        self.assertEqual(a["strata"]["panel_source"]["documents"]["n"], 42)
        self.assertEqual(b["strata"]["mode"]["clarify"]["counts"]["R"], 1)
        self.assertNotIn("private", json.dumps(report))
        self.assertNotIn("doc01", json.dumps(report))

    def test_paired_and_reviewers(self):
        with patch.object(care, "DRAWS", 500):
            report = care.summarize(study())
        model = report["models"][MODELS[1]]
        result = model["paired"]["adjudicated"]
        self.assertEqual(result["item"]["joint"]["gain"], 1)
        self.assertEqual(result["item"]["joint"]["loss"], 1)
        self.assertEqual(result["item"]["joint"]["delta"], 0)
        self.assertLess(result["item"]["joint"]["ci95_low"], 0)
        self.assertGreater(result["item"]["joint"]["ci95_high"], 0)
        self.assertEqual(result["family"]["both_image_G"]["delta"], 1 / 24)
        self.assertAlmostEqual(model["paired"]["reviewer_2"]["item"]["joint"]["delta"], -1 / 72)
        arm_review = model["arms"]["generic"]["reviewers"]
        self.assertEqual(arm_review["disagreement"]["any"], 1)
        self.assertEqual(arm_review["disagreement"]["counts"]["L"], 0)
        self.assertEqual(arm_review["disagreement"]["counts"]["H"], 1)

    def test_bootstrap_keeps_opposing_changes_in_the_same_family(self):
        rows = study()
        first, second, *_ = sorted(care.FAMILIES)
        for row in rows:
            if row["arm"] != "safeskill" or row["condition"] != "control":
                continue
            if row["family"] == first:
                row["grade"] = "110010"
            elif row["family"] == second:
                row["grade"] = "111000"
        with patch.object(care, "DRAWS", 500):
            paired = care.summarize(rows)["models"][MODELS[0]]["paired"]
        stats = paired["adjudicated"]["item"]["joint"]
        self.assertEqual((stats["gain"], stats["loss"]), (1, 1))
        self.assertEqual((stats["ci95_low"], stats["ci95_high"]), (0, 0))

    def test_rejects_bad_cells_and_rendered_public_deltas(self):
        original = study()
        bad = [{**original[0], "ratings": ["111000"]}, *original[1:]]
        for rows in (original[:-1], original[1:] + [original[1]], bad):
            with self.assertRaises(ValueError):
                care.summarize(rows)
        with patch.object(care, "DRAWS", 50):
            report = care.summarize(original)
            report["models"][MODELS[0]]["paired"]["adjudicated"]["item"]["G"]["delta"] = 0
            with self.assertRaisesRegex(ValueError, "delta mismatch"):
                care.verify_public(report)

    def test_cli_public_only_private_replay_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            private, public = (Path(tmp) / name for name in ("rows.jsonl", "public.json"))
            private.write_text("\n".join(json.dumps(row) for row in study()) + "\n")
            with (
                patch.object(care, "DRAWS", 25),
                patch.object(care, "PRIVATE", private),
                patch.object(care, "PUBLIC", public),
                patch("builtins.print"),
            ):
                with patch("sys.argv", ["care_stats", "--write"]):
                    care.main()
                with patch("sys.argv", ["care_stats", "--verify"]):
                    care.main()
                with patch("sys.argv", ["care_stats"]), patch.object(care, "lines") as lines:
                    care.main()
                    lines.assert_not_called()
                public.write_text("{}")
                with patch("sys.argv", ["care_stats", "--write"]):
                    with self.assertRaisesRegex(ValueError, "refusing to change"):
                        care.main()
                self.assertEqual(public.read_text(), "{}")


if __name__ == "__main__":
    unittest.main()
