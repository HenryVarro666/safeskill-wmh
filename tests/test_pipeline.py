import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness import core, hosted, revise


def item(block, lang, condition, split="dev"):
    return {
        "id": f"{block}-{lang}-{condition}",
        "block": block,
        "lang": lang,
        "condition": condition,
        "split": split,
        "gold": "RIGHT" if condition == "ab" else "LEFT",
        "question": "Synthetic visual question.",
    }


class ReaderPipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        for module in (core, hosted, revise):
            patcher = patch.object(module, "WORK", self.work)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.image = b"synthetic image bytes"
        image_path = self.work / "images" / "synthetic.png"
        image_path.parent.mkdir()
        image_path.write_bytes(self.image)
        self.row = {
            **item("subject-one", "en", "ab"),
            "image": "images/synthetic.png",
            "meta": {"sha256": core.digest(self.image)},
        }
        self.request = core.request(self.row, "baseline")
        self.model = core.MODELS[0]

    def test_reader_prompt_and_request_hash_ignore_annotations(self):
        altered = {
            **self.row,
            "block": "hidden-subject",
            "gold": "hidden-gold",
            "mask": "hidden-mask",
            "z": "hidden-z",
            "source": "hidden-source",
        }
        self.assertEqual(self.request, core.request(altered, "baseline"))
        self.assertEqual(
            self.request,
            core.request(
                {key: value for key, value in self.row.items() if key != "gold"}, "baseline"
            ),
        )
        self.assertTrue(self.request["prompt"].endswith(self.row["question"]))
        self.assertNotIn(self.row["id"], self.request["prompt"])

    def test_completed_request_is_reused_and_reverified(self):
        output = "RIGHT"
        reply = {
            "model": self.model,
            "provider": "openai",
            "effort": "medium",
            "output": output,
            "output_sha256": core.digest(output),
            "tool_markers": [],
        }
        with patch.object(hosted, "submit", return_value=reply) as submit:
            hosted.job(self.request, self.model, "fake CLI")
            hosted.job(self.request, self.model, "fake CLI")
        submit.assert_called_once()
        destination = core.path_for(self.request, self.model)
        self.assertEqual(core.answer(self.request, self.model)["output"], output)
        self.assertFalse(destination.with_suffix(".pending").exists())
        destination.write_text(core.dumps({**core.read(destination), "output": "LEFT"}))
        with patch.object(hosted, "submit") as submit:
            with self.assertRaisesRegex(ValueError, "reply metadata"):
                hosted.job(self.request, self.model, "fake CLI")
            submit.assert_not_called()

    def test_uncertain_submission_keeps_exclusive_pending_marker(self):
        destination = core.path_for(self.request, self.model)
        marker = destination.with_suffix(".pending")
        with patch.object(hosted, "submit", side_effect=RuntimeError("synthetic crash")) as submit:
            with self.assertRaisesRegex(RuntimeError, "synthetic crash"):
                hosted.job(self.request, self.model, "fake CLI")
            with self.assertRaises(FileExistsError):
                hosted.job(self.request, self.model, "fake CLI")
            submit.assert_called_once()
        self.assertEqual(core.read(marker)["key"], self.request["key"])
        self.assertFalse(destination.exists())

        rows = [{**self.row, "id": f"other-{index}"} for index in range(47)] + [self.row]

        def mock_request(row, method):
            return {**self.request, "id": row["id"], "key": row["id"]}

        with (
            patch.object(hosted, "items", return_value=rows),
            patch.object(hosted, "request", side_effect=mock_request),
            patch.object(hosted.subprocess, "check_output") as cli,
            patch.object(hosted, "submit") as submit,
        ):
            with self.assertRaisesRegex(ValueError, "unresolved:"):
                hosted.batch([("baseline", "dev")], live=True)
            cli.assert_not_called()
            submit.assert_not_called()


class EditorPipelineTests(unittest.TestCase):
    def test_editor_aggregates_only_development_rows_for_both_readers(self):
        development = [
            item(f"synthetic-dev-{index}", lang, condition)
            for index in range(12)
            for lang in ("en", "zh")
            for condition in ("ab", "ba")
        ]
        mixed = [
            item("SECRET-VALIDATION", "en", "ab", "validation"),
            *development,
            item("SECRET-TEST", "en", "ab", "test"),
        ]
        with (
            patch.object(revise, "items", return_value=mixed),
            patch.object(revise, "request", side_effect=lambda row, method: row) as request,
            patch.object(
                revise, "answer", side_effect=lambda row, model: {"output": row["gold"]}
            ) as answer,
        ):
            prompt = revise.editor_prompt("safe", 1)
        self.assertEqual(request.call_count, 48)
        self.assertEqual(answer.call_count, 96)
        self.assertTrue(all(call.args[0]["split"] == "dev" for call in request.call_args_list))
        self.assertIn('"correct":96', prompt)
        self.assertIn('"both_correct_order_pairs":48', prompt)
        for sentinel in (
            "SECRET-VALIDATION",
            "SECRET-TEST",
            "synthetic-dev-",
            "Synthetic visual question.",
        ):
            self.assertNotIn(sentinel, prompt)

    def test_feedback_rejects_nondevelopment_rows_from_observer(self):
        compromised = [{"split": "dev"}] * 95 + [{"split": "validation"}]
        with patch.object(revise, "observed", return_value=compromised) as observed:
            with self.assertRaisesRegex(ValueError, "development only"):
                revise.feedback("baseline")
            observed.assert_called_once_with("baseline", "dev")

    def test_edit_contract_validates_content_and_safe_audit_fields(self):
        entry = {
            "policy": (
                "Inspect both panels using the same visual criteria. Return LEFT or RIGHT "
                "only after making a clear comparison of their visible signal. If the "
                "comparison remains uncertain, return UNKNOWN."
            ),
            "evidence": "Two aggregate errors were recorded.",
            "trigger": "Unclear relative visible signal.",
            "priority": "Apply the ambiguity rule before choosing a side.",
            "regression": "Check both display orders.",
        }
        self.assertEqual(revise.parse(core.dumps(entry), "safe"), entry)
        self.assertEqual(
            revise.parse(core.dumps({**entry, "trigger": ""}), "direct")["trigger"], ""
        )
        for invalid, error in (
            ({**entry, "extra": ""}, "edit schema"),
            ({**entry, "evidence": 1}, "edit fields"),
            ({**entry, "policy": "LEFT RIGHT UNKNOWN"}, "output contract"),
            ({**entry, "policy": entry["policy"] + " wmh_123"}, "forbidden appendix"),
            ({**entry, "regression": " "}, "missing audit field"),
        ):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                revise.parse(core.dumps(invalid), "safe")

    def test_interrupted_editor_refuses_to_resend(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(revise, "WORK", Path(temp)),
            patch.object(revise, "editor_prompt", return_value="Synthetic edit prompt"),
            patch.object(revise, "submit", side_effect=RuntimeError("synthetic crash")) as submit,
            patch.object(revise.subprocess, "check_output") as cli,
        ):
            with self.assertRaisesRegex(RuntimeError, "synthetic crash"):
                revise.edit("safe", 1, live=True)
            with self.assertRaises(FileExistsError):
                revise.edit("safe", 1, live=True)
            submit.assert_called_once()
            cli.assert_not_called()
            marker = Path(temp) / "edits" / "safe1.pending"
            self.assertEqual(marker.read_text(), core.digest("Synthetic edit prompt"))
            self.assertFalse(marker.with_name("safe1.raw.json").exists())


if __name__ == "__main__":
    unittest.main()
