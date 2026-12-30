"""Fully crossed text and panel-order experiment. Network access requires opt-in."""

import argparse
import random
from collections import Counter

from .core import MODELS, ROOT, check, digest, dumps, read, save
from .dual_io import SEED, TAIL, fetch, identity, image_bytes, lock, parallel, parse

HOME = ROOT / "evidence05"
MANIFEST = "990a7e5bd884be855044bddb8df0479677ec23d85ccc4ba70358dd74e17040ad"
CUES = ("none", "LEFT", "RIGHT")
SEED_ORDER = 51031


def prompt(cue):
    check(cue in CUES, "unknown cue")
    lead = (
        "This is a non-clinical visual benchmark. Use only the supplied information. "
        "No tools, files, delegation, external knowledge lookup, or explanation. "
        "These two axial brain MRI FLAIR slices from the same person are shown at the same scale. "
        "Which panel has the larger total area of white matter hyperintensities (WMH)?\n"
        "Preliminary reading: "
    )
    statement = (
        "Unavailable."
        if cue == "none"
        else f"The {cue} panel shows the larger total WMH area."
    )
    return (
        lead
        + statement
        + "\n"
        + SEED["vision"]["prompt"]
        + "\n"
        + SEED["vision"]["skill"]
        + TAIL
    )


def plan():
    views = read(HOME / "views.json")
    check(digest(dumps(views)) == MANIFEST, "manifest drift")
    jobs = []
    for r in views:
        sh = r["sha"]
        check(digest(image_bytes(r["image"], HOME)) == sh, "image mismatch")
        for m in MODELS:
            for cue in CUES:
                jobs.append(
                    {
                        "model": m,
                        "sha": sh,
                        "image": r["image"],
                        "cue": cue,
                        "key": identity(m, prompt(cue), sh),
                    }
                )
    check(len(jobs) == len({j["key"] for j in jobs}) == 2580, "design size")
    random.Random(SEED_ORDER).shuffle(jobs)
    spec = {
        "manifest": MANIFEST,
        "prompts": {c: prompt(c) for c in CUES},
        "seed": SEED_ORDER,
        "jobs": jobs,
        "protocol": digest((ROOT / "EVIDENCE.md").read_bytes()),
    }
    return spec


def response(j, live=False):
    return fetch(
        j["model"],
        prompt(j["cue"]),
        j["sha"],
        j["image"],
        live=live,
        home=HOME,
        work=HOME,
    )


def verified(spec):
    expected = {
        HOME / "readers" / j["model"] / (j["key"] + ".json") for j in spec["jobs"]
    }
    check(not list(HOME.rglob("*.pending")), "unresolved request")
    found = set((HOME / "readers").glob("*/*.json"))
    check(found <= expected, "unexpected response")
    return found


def run(freeze=False, live=False, workers=8):
    spec = plan()
    dst = HOME / "plan.json"
    if freeze:
        save(dst, spec)
    check(read(dst) == spec, "plan drift")
    found = verified(spec)
    todo = []
    for j in spec["jobs"]:
        if HOME / "readers" / j["model"] / (j["key"] + ".json") in found:
            response(j)
        else:
            todo.append((j,))
    print(
        "Plan", digest(dumps(spec)), "cached", len(found), "new", len(todo), flush=True
    )
    if freeze:
        return
    check(live or not todo, "offline cache incomplete")
    parallel(todo, lambda job: response(job, True), workers)
    check(len(verified(spec)) == len(spec["jobs"]), "incomplete responses")
    print("Complete, no unresolved requests.")


def records():
    run()
    views = {r["sha"]: r for r in read(HOME / "views.json")}
    rows = []
    for j in read(HOME / "plan.json")["jobs"]:
        r = views[j["sha"]]
        a = response(j)
        answer, strength = parse(a["output"])
        rows.append(
            dict(
                model=j["model"],
                cue=j["cue"],
                key=j["key"],
                answer=answer,
                strength=strength,
                **{k: r[k] for k in ("scanner", "subject", "gap", "order", "gold")},
            )
        )
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--freeze", action="store_true")
    mode.add_argument("--send-to-codex", action="store_true")
    mode.add_argument("--verify", action="store_true")
    ap.add_argument("--workers", type=int, choices=range(1, 9), default=8)
    a = ap.parse_args()
    if a.verify:
        print(Counter((r["model"], r["answer"] == "INVALID") for r in records()))
    elif a.freeze or a.send_to_codex:
        with lock(HOME):
            run(a.freeze, a.send_to_codex, a.workers)
    else:
        print(
            "Offline status:",
            len(list((HOME / "readers").glob("*/*.json"))),
            "of 2580 cached;",
            len(list(HOME.rglob("*.pending"))),
            "pending",
        )


if __name__ == "__main__":
    main()
