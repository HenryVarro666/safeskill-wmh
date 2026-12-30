"""Orchestrate the hosted experiment. No model is started or downloaded locally."""

import argparse
import fcntl

from .calibrate import POLICIES, thresholds
from .core import (
    MODELS,
    PREVIOUS,
    WORK,
    check,
    digest,
    import_previous,
    policy,
    read,
    save,
)
from .hosted import batch
from .revise import edit, observed


def freeze(live=False):
    frozen = {
        k: digest(policy(k)) for k in ("baseline", "cue", "direct1", "safe1", "direct2", "safe2")
    }
    p = WORK / "plans/frozen-policies.json"
    if live:
        save(p, frozen)
    check(frozen == read(p), "policy lock changed")
    return frozen


def run(args):
    if args.import_previous or (args.send_to_codex and (PREVIOUS / "frozen/wmh.jsonl").exists()):
        import_previous()
    if not args.send_to_codex:
        print("No requests sent. Local cache status by method and reader:")
        for method in ("baseline", "cue", "direct1", "safe1", "direct2", "safe2"):
            print(
                method,
                {m: len(list((WORK / "results" / method / m).glob("*.json"))) for m in MODELS},
            )
        return
    # Locks here and per-request exclusive markers protect resumes.
    WORK.mkdir(exist_ok=True)
    lock = (WORK / ".orchestrator.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def collect(*spec):
        batch([x.split(":") for x in spec], True, args.workers)

    collect("baseline:dev", "baseline:validation")
    for step in (1, 2):
        for style in ("safe", "direct"):
            revision = edit(style, step, True)
            print(style, step, revision["response_sha256"], flush=True)
        if step == 1:
            collect("direct1:dev", "safe1:dev")
    freeze(True)
    collect("direct2:validation", "safe2:validation")
    save(
        WORK / "plans/vote_thresholds.json",
        thresholds({p: list(observed(p, "validation")) for p in POLICIES}),
    )
    collect("baseline:test", "cue:test", "direct2:test", "safe2:test")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--import-previous",
        action="store_true",
        help="Verify and reuse the optional prior archive in multimodal/challenge",
    )
    p.add_argument(
        "--send-to-codex",
        action="store_true",
        help="Authorize hosted transmission, including images",
    )
    p.add_argument("--workers", default=4, type=int, choices=range(1, 9))
    run(p.parse_args())
