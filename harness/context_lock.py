"""Freeze all decisions and input hashes before evaluating the independent center."""

import random

from . import context_run as run
from .core import MODELS, ROOT, check, digest, dumps, read
from .dual_io import frozen, image_bytes
from .rsi_eval import REPORTS, formatted, output

MANIFEST = "3dc05c704343186e4ab6c86ca25308f87f9993edc6bb6cebf0d9144562a90a36"
PLAN = "d10a25c97987f48d967213ca3564bc51afe80b1f"


def implementation():
    modules = (
        "context_run",
        "context_rules",
        "context_views",
        "context_stats",
        "context_eval",
        "context_lock",
        "overlays",
        "udes_pairs",
        "tongji_data",
        "tongji_pairs",
        "data",
        "dual_io",
        "core",
        "hosted",
        "cue_run",
        "rsi_rules",
        "rsi_run",
        "rsi_eval",
        "rsi_stats",
    )
    return {
        name: digest((ROOT / "harness" / (name + ".py")).read_bytes())
        for name in modules
    }


def check_site(choices, write=False):
    pairs = run.records("site")
    check(digest(dumps(pairs)) == MANIFEST, "site manifest")
    check((run.HOME / "plan.commit").read_text().strip() == PLAN, "protocol commit")
    ids = sorted(r["subject"] for r in pairs)
    check(len(set(ids)) == len(ids) == 73, "site cohort")
    random.Random(81057).shuffle(ids)
    orders = {s: ("ab", "ba")[i % 2] for i, s in enumerate(ids)}
    hashes = set()
    for row in pairs:
        check(row["order"] == orders[row["subject"]], "layout")
        a, b = (row[k + "_pixels"] for k in ("left", "right"))
        check(row["gold"] == ("LEFT" if a > b else "RIGHT"), "reference")
        check(
            min(a, b) * row["pixel_mm2"] >= 10 and 2 <= abs(a - b) <= 0.15 * max(a, b),
            "pair eligibility",
        )
        for role in ("view", "back", "context"):
            img = row[role]
            check(
                digest(image_bytes(img["image"], run.SITE)) == img["sha"],
                "external pixels",
            )
            hashes.add(img["sha"])
    check(len(hashes) == 3 * len(ids), "duplicate PNG")
    data = {
        "plan_commit": PLAN,
        "protocol_sha256": digest((ROOT / "RSI08.md").read_bytes()),
        "implementation_sha256": implementation(),
        "n_site": len(ids),
        "development": read(run.HOME / "development.json"),
        "validation": choices,
        "prompts": {m: run.rules.prompt(c["policy"]) for m, c in choices.items()},
        "baseline_prompt": run.BASE,
    }
    check(set(choices) == set(MODELS), "reader set")
    private = {**data, "site_manifest": MANIFEST, "historical_manifest": run.PIN}
    frozen(run.HOME / "freeze.json", private, write)
    public = {**data, "external_sha256": digest(dumps(private))}
    output(REPORTS / "context_lock.json", formatted(public), not write)
    print("Study 08 lock", public["external_sha256"], flush=True)
    return public
