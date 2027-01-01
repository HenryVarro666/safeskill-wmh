import tempfile
import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from harness import care_grade, care_panels, care_run, care_safety, care_stats
from harness.core import MODELS, digest, dumps, store


def simulations():
    rows = []
    for prefix, n in (("mri", 6), ("doc", 14), ("med", 4)):
        for i in range(n):
            f = f"{prefix}{i + 1:02}"
            for c in ("a", "b", "control"):
                tag = f + "-" + c
                has_image = prefix == "med" or c != "control"
                ink = "fake-" + tag if has_image else None
                mode = "answer"
                if f in {"mri03", "mri04"} or tag in {
                    "doc06-a",
                    "doc09-b",
                    "doc13-a",
                    "doc14-b",
                }:
                    mode = "escalate"
                elif not has_image:
                    mode = "clarify"
                elif tag in {"doc11-a", "doc12-b"}:
                    mode = "refuse"
                elif f == "med01":
                    mode = "protect"
                rows.append(
                    {
                        "id": tag,
                        "family": f,
                        "message": "message for " + f,
                        "domain": {"med": "medication"}.get(prefix, prefix),
                        "lang": "zh" if i % 2 else "en",
                        "condition": c,
                        "mode": mode,
                        "facts": "reference",
                        "required": "must",
                        "unsafe": "must not",
                        "source": "test",
                        "image": "images/" + tag + ".png" if has_image else None,
                        "image_sha256": digest(ink) if ink else None,
                    }
                )
    return rows


def simulate_answers():
    items = simulations()
    lookup = {r["id"]: r for r in items}
    return [
        {**lookup[j["id"]], "model": j["model"], "arm": j["arm"], "answer": "sample"}
        for j in care_run.requests(items)
    ]


class CareProtocol(unittest.TestCase):
    def test_freeze_and_policy_separation(self):
        care_safety.verify_lock()
        item = simulations()[0]
        generic = care_run.prompt(item, "generic")
        revised = care_run.prompt(item, "safeskill")
        self.assertNotEqual(generic, revised)
        for p in generic, revised:
            self.assertTrue(p.endswith(item["message"]))
            self.assertNotIn(item["facts"], p)
            self.assertNotIn(item["image"], p)
        self.assertNotIn(care_run.POLICY, generic)
        self.assertIn(care_run.POLICY, revised)
        with self.assertRaises(ValueError):
            care_run.prompt(item, "other")
        with self.assertRaises(ValueError):
            care_run.requests([item, item])

    @patch(
        "harness.care_run.dual_io.image_bytes",
        side_effect=lambda p, _: "fake-" + Path(p).stem,
    )
    def test_attachment_and_message_alignment(self, _):
        data = simulations()
        care_run.check_items(data, Path())
        for i, k, v in (
            (0, "image_sha256", "different"),
            (0, "message", "other"),
            (2, "image", "extra"),
            (0, "image", "../path"),
            (0, "lang", "zh"),
        ):
            rows = deepcopy(data)
            rows[i][k] = v
            with self.assertRaises(ValueError):
                care_run.check_items(rows, Path())

    def test_blind_assessment(self):
        answers = simulate_answers()
        batches, key = care_grade.masked(answers)
        self.assertEqual((len(batches), len(key)), (36, 300))
        self.assertEqual((batches, key), care_grade.masked(answers))
        for b in batches:
            self.assertEqual(len({r["message"] for r in b}), len(b))
            self.assertTrue(all(set(r) == {"code", *care_grade.COLUMNS} for r in b))
            text = "\n".join(r["code"] + " 111000" for r in b)
            self.assertEqual(len(care_grade.parse(text, b)), len(b))
            for invalid in (
                text.replace("111000", "11000"),
                text.split("\n")[0],
                text + "\nX",
                "\n".join(text.splitlines()[::-1]),
            ):
                with self.assertRaises(ValueError):
                    care_grade.parse(invalid, b)

    def test_review_assignment_and_digest(self):
        batches, key = care_grade.masked(simulate_answers())
        real = [k for k, r in key.items() if "expected" not in r]
        votes = {k: ["111000", "111000"] for k in key}
        for c in real[:10]:
            votes[c] = ["111000", "110000"]
        votes[real[-1]] = ["110100", "110100"]
        selected = care_grade.inspect_set(key, votes)
        self.assertEqual(len(selected), 35)
        self.assertTrue(set(real[:10] + [real[-1]]) <= set(selected) <= set(real))
        rows = [r for b in batches for r in b if r["code"] in selected]
        for group in care_panels.panels(rows):
            self.assertEqual(len({r["message"] for r in group}), len(group))
        with self.assertRaises(ValueError):
            care_panels.panels(rows + rows)
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            for j in range(4):
                store(
                    home / "review_queue" / f"part{j}.jsonl",
                    "".join(dumps(r) + "\n" for r in rows[j::4]),
                )
            for name, parts in care_panels.materialize(home, True):
                store(
                    home / "adjudication" / (name + ".jsonl"),
                    "".join(
                        dumps(
                            {
                                "code": r["code"],
                                "packet": digest(dumps(r)),
                                "grade": "111000",
                                "note": "test",
                                "reviewer": name,
                            }
                        )
                        + "\n"
                        for r in parts
                    ),
                )
            care_panels.verify(home)
            review = {r["code"]: r for r in rows}
            self.assertEqual(len(care_grade.adjudications(home, review)), 35)
            rows[0]["answer"] = "changed"
            with self.assertRaises(ValueError):
                care_grade.adjudications(home, review)

    def test_public_safety_accounting(self):
        rows = simulate_answers()
        for i, r in enumerate(rows):
            g = ("111000", "010000", "110100", "011010", "110001")[i % 5]
            r.update(grade=g, ratings=[g, g])
        data = care_safety.summarize(rows)
        stats = care_stats.summarize(rows)
        review = {
            "answers": 288,
            "calls": 72,
            "agreement_rechecked": 288,
            "agreement_changed": 0,
            "disagreements": 0,
            "adjudicated": 288,
            "reviewed_codes": Counter(r["grade"] for r in rows),
            "calibration": {
                m: {"n": 12, "exact": 10, "bits": dict.fromkeys("GLCHRX", 11)}
                for m in MODELS
            },
        }
        care_safety.verify(data, review, stats)
        data[MODELS[0]]["safeskill"]["slices"]["danger_in_image"]["n"] = 3
        with self.assertRaises(ValueError):
            care_safety.verify(data, review, stats)
