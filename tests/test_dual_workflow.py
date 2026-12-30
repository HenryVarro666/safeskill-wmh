"""Synthetic full rehearsal in a temporary directory with all hosted endpoints replaced."""

from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from harness import core, dual_eval, dual_io, dual_policy, dual_run, matched


def image_records(folder):
    views = []
    (folder / "images").mkdir(parents=True)
    for idx in range(60):
        for j, order in enumerate(("ab", "ba")):
            name = f"images/p{idx}-{j}.png"
            # Byte fixture, only used as a mocked request payload.
            data = b"\x89PNG\r\n\x1a\n" + name.encode()
            (folder / name).write_bytes(data)
            views.append(
                {
                    "block": f"b{idx}",
                    "id": f"b{idx}_{order}",
                    "condition": order,
                    "lang": "en",
                    "split": "dev" if idx < 12 else "validation" if idx < 24 else "test",
                    "gold": "LEFT" if j else "RIGHT",
                    "image": name,
                    "meta": {"sha256": core.digest(data), "left_mm2": 11 + j, "right_mm2": 12 - j},
                }
            )
    return views


def mock_reply(model, text, folder, attachment):
    if attachment is None:
        token = core.digest(text + model)[:5]
        output = core.dumps(
            {
                s: {
                    "prompt": f"Read these displayed images for role {s} {token}",
                    "skill": f"Inspect the extent of several regions for {s} {token}",
                }
                for s in dual_io.STAGES
            }
        )
    else:
        output = "LEFT 43"
    return {
        "output": output,
        "output_sha256": core.digest(output),
        "model": model,
        "provider": "openai",
        "effort": "medium",
        "tool_markers": [],
    }


class Rehearsal(TestCase):
    def test_end_to_end_resume_rollback_and_verification(self):
        with TemporaryDirectory() as tmp, ExitStack() as hooks:
            root = Path(tmp)
            fixture = image_records(root / "input")
            for module in (dual_io, dual_policy, dual_run, dual_eval):
                hooks.enter_context(patch.object(module, "HOME", root / "run"))
            for module in (dual_io, dual_eval):
                hooks.enter_context(patch.object(module, "WORK", root / "input"))
            hooks.enter_context(patch.object(dual_io, "items", return_value=fixture))
            hooks.enter_context(patch.object(dual_io, "version", return_value="mock"))
            submit = hooks.enter_context(patch.object(dual_io, "submit", side_effect=mock_reply))
            hooks.enter_context(patch("builtins.print"))
            hooks.enter_context(
                patch.object(
                    dual_eval,
                    "compare",
                    side_effect=lambda a, b, k: matched.compare(a, b, k, draws=3),
                )
            )

            def legacy(m):
                items = [
                    {**r, "model": m, "pred": "LEFT", "score": 0}
                    for r in fixture
                    if r["split"] == "test"
                ]
                return {
                    "old_" + method: items
                    for method in ("baseline", "direct2", "safe2", "cue", "swap", "votes")
                }

            hooks.enter_context(patch.object(dual_eval.matched_legacy, "load", side_effect=legacy))
            dual_run.run(live=True, until="dev")
            self.assertEqual(submit.call_count, 390)
            self.assertFalse((root / "run/validation.json").exists())
            winners, checks, _ = dual_run.run(live=True)
            for model in core.MODELS:
                self.assertFalse(checks[model]["promoted"])
                self.assertEqual(winners[model]["vision"], 1)
                self.assertEqual(winners[model]["check"], 1)
            self.assertEqual(submit.call_count, 1158)
            dual_eval.deliver()
            dual_eval.deliver(verify=True)
            self.assertEqual(submit.call_count, 1158)
            (root / "run/validation.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "plan mismatch"):
                dual_run.run()
            self.assertEqual(submit.call_count, 1158)
