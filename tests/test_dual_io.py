import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness import dual_io, dual_run


class DualIOTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = root / "rsi04"
        self.work = root / "wmh60"
        self.image = "images/input.png"
        source = self.work / self.image
        source.parent.mkdir(parents=True)
        self.image_bytes = b"\x89PNG\r\n\x1a\nsynthetic image payload"
        source.write_bytes(self.image_bytes)
        self.sha = dual_io.digest(self.image_bytes)
        self.model = dual_io.MODELS[0]
        self.text = dual_io.prompt("vision", dual_io.SEED["vision"])
        self.cache = (
            self.home
            / "readers"
            / self.model
            / (dual_io.identity(self.model, self.text, self.sha) + ".json")
        )
        self.pending = self.cache.with_suffix(".pending")
        self.enterContext(patch.object(dual_io, "HOME", self.home))
        self.enterContext(patch.object(dual_io, "WORK", self.work))
        self.version = self.enterContext(patch.object(dual_io, "version", return_value="test-cli"))
        self.submit = self.enterContext(patch.object(dual_io, "submit"))
        self.submit.return_value = self.reply()

    def reply(self, **changes):
        return {
            "model": self.model,
            "provider": "openai",
            "effort": "medium",
            "output": "LEFT 74",
            "output_sha256": dual_io.digest("LEFT 74"),
            "tool_markers": [],
            **changes,
        }

    def fetch(self, live=False):
        return dual_io.fetch(self.model, self.text, self.sha, self.image, live=live)

    def test_offline_cache_miss_does_not_submit_or_create_files(self):
        with self.assertRaisesRegex(ValueError, "no cached response"):
            self.fetch()
        self.assertFalse(self.home.exists())
        self.submit.assert_not_called()
        self.version.assert_not_called()

    def test_live_response_is_reused_offline_and_live(self):
        def inspect(model, text, folder, attachment):
            self.assertEqual((model, text, attachment), (self.model, self.text, self.image_bytes))
            self.assertEqual(list(Path(folder).iterdir()), [])
            self.assertFalse(Path(folder).is_relative_to(self.work))
            self.assertTrue(self.pending.is_file())
            return self.reply()

        self.submit.side_effect = inspect
        record = self.fetch(live=True)
        self.assertEqual(record["cli"], "test-cli")
        self.assertEqual(self.fetch(), record)
        self.assertEqual(self.fetch(live=True), record)
        self.assertFalse(self.pending.exists())
        self.submit.assert_called_once()
        self.version.assert_called_once()

    def test_tampered_cache_is_rejected_without_resubmission(self):
        original = self.fetch(live=True)
        for field, value, error in (
            ("prompt", "different prompt", "metadata mismatch"),
            ("provider", "different provider", "model"),
            ("output", "RIGHT 74", "response integrity"),
            ("tool_markers", ["exec"], "response integrity"),
        ):
            with self.subTest(field=field):
                self.cache.write_text(json.dumps(original | {field: value}), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, error):
                    self.fetch(live=True)
        self.submit.assert_called_once()

    def test_submission_exception_keeps_pending_and_blocks_retry(self):
        self.submit.side_effect = TimeoutError("unknown remote outcome")
        with self.assertRaises(TimeoutError):
            self.fetch(live=True)
        self.assertTrue(self.pending.is_file())
        self.assertFalse(self.cache.exists())
        for live in (False, True):
            with self.assertRaisesRegex(ValueError, "unresolved"):
                self.fetch(live=live)
        self.submit.assert_called_once()

    def test_modified_image_is_rejected_before_submission(self):
        (self.work / self.image).write_bytes(b"\x89PNG\r\n\x1a\nother bytes")
        with self.assertRaisesRegex(ValueError, "input mismatch"):
            self.fetch(live=True)
        self.submit.assert_not_called()
        self.assertFalse(self.pending.exists())

    def test_live_invalid_reply_is_kept_for_review_and_cannot_be_reused(self):
        self.submit.return_value = self.reply(tool_markers=["exec"])
        with self.assertRaisesRegex(ValueError, "response integrity"):
            self.fetch(live=True)
        self.assertTrue(self.pending.is_file())
        self.assertEqual(
            json.loads(self.cache.read_text(encoding="utf-8"))["tool_markers"], ["exec"]
        )
        for live in (False, True):
            with self.assertRaisesRegex(ValueError, "unresolved"):
                self.fetch(live=live)
        self.submit.assert_called_once()

    def test_rejects_non_png_and_path_escapes_even_with_matching_digest(self):
        external = self.work / "outside.png"
        external.write_bytes(self.image_bytes)
        (self.work / "images" / "linked.png").symlink_to(external)
        (self.work / "images" / "wrong-extension.jpg").write_bytes(self.image_bytes)
        (self.work / "images" / "invalid.png").write_bytes(b"not a PNG")
        cases = (
            ("outside.png", self.sha),
            ("images/../outside.png", self.sha),
            (external, self.sha),
            ("images/linked.png", self.sha),
            ("images/wrong-extension.jpg", self.sha),
            ("images/invalid.png", dual_io.digest(b"not a PNG")),
        )
        for image, sha in cases:
            with self.subTest(image=image), self.assertRaises(ValueError):
                dual_io.fetch(self.model, self.text, sha, image, live=True)
        self.submit.assert_not_called()
        self.assertFalse(self.pending.exists())

    def test_text_only_editor_call_has_no_attachment(self):
        dual_io.fetch(self.model, "synthetic aggregate feedback", live=True)
        model, text, _, attachment = self.submit.call_args.args
        self.assertEqual((model, text), (self.model, "synthetic aggregate feedback"))
        self.assertIsNone(attachment)

    def test_blind_plan_omits_source_metadata_from_reader_request(self):
        row = {
            "id": "synthetic_ab_en",
            "image": self.image,
            "gold": "PRIVATE_REFERENCE",
            "source": "PRIVATE_SOURCE",
            "meta": {"sha256": self.sha, "slice": "PRIVATE_SLICE"},
        }
        with patch.object(dual_io, "cohort", return_value=[row]):
            args = dual_io.plan("dev", self.model, "vision", 0, dual_io.SEED["vision"], live=True)
        self.assertEqual(args, [(self.model, self.text, self.sha, self.image)])
        manifest = next((self.home / "plans" / self.model).glob("*.json"))
        saved = json.loads(manifest.read_text(encoding="utf-8"))
        self.assertEqual(set(saved["input"][0]), {"id", "image", "sha", "key"})
        self.assertNotIn("PRIVATE_", manifest.read_text(encoding="utf-8"))
        self.submit.assert_not_called()

    def test_parses_only_supported_tokens_and_scores(self):
        for answer, expected in {
            "LEFT 0": ("LEFT", 0),
            "RIGHT 50\n": ("RIGHT", 50),
            "LEFT 100": ("LEFT", 100),
        }.items():
            with self.subTest(answer=answer):
                self.assertEqual(dual_io.parse(answer), expected)
        for answer in (
            "",
            "UNKNOWN 50",
            "left 50",
            "LEFT -1",
            "LEFT 101",
            "RIGHT 01",
            "RIGHT 50%",
            "RIGHT 50 because",
            '{"choice":"RIGHT"}',
        ):
            with self.subTest(answer=answer):
                self.assertEqual(dual_io.parse(answer), ("INVALID", 0))

    def test_cli_status_default_never_starts_workflow(self):
        with (
            patch.object(dual_run, "HOME", self.home),
            patch.object(dual_run, "run") as run,
            patch("sys.argv", ["harness.dual_run"]),
            patch("builtins.print") as report,
        ):
            dual_run.main()
        run.assert_not_called()
        report.assert_any_call("Offline status. No submissions.")
        self.submit.assert_not_called()
