"""Collect the distance sensitivity sample. Only --send-to-codex enables network access."""

import argparse
import random

from .core import MODELS, ROOT, check, digest, dumps, read, save
from .cue_run import HOME as SOURCE
from .cue_run import prompt
from .cue_run import run as verify_parent
from .dual_io import fetch, identity, image_bytes, lock, parallel, parse

HOME = ROOT / "distance06"
PIN = "3b8bf34554f43111f6ee699b245f046e1251e7a28131de103b6cb8fcc3cd9222"


def plan():
    verify_parent()
    views = read(HOME / "views.json")
    check(digest(dumps(views)) == PIN, "altered 06 views")
    old = {r["key"] for r in read(SOURCE / "plan.json")["jobs"]}
    jobs = []
    for r in views:
        check(digest(image_bytes(r["image"], HOME)) == r["sha"], "changed image")
        for m in MODELS:
            for cue in ("LEFT", "RIGHT"):
                key = identity(m, prompt(cue), r["sha"])
                jobs.append(
                    {
                        "key": key,
                        "model": m,
                        "cue": cue,
                        "sha": r["sha"],
                        "image": r["image"],
                        "reused": key in old,
                    }
                )
    random.Random(60173).shuffle(jobs)
    check(
        len({j["key"] for j in jobs}) == 688 and sum(j["reused"] for j in jobs) == 68,
        "06 matrix",
    )
    return {
        "views": PIN,
        "jobs": jobs,
        "protocol": digest((ROOT / "DISTANCE.md").read_bytes()),
    }


def reply(j, live=False):
    reused = j["reused"]
    return fetch(
        j["model"],
        prompt(j["cue"]),
        j["sha"],
        j["image"],
        live=live and not reused,
        home=SOURCE if reused else HOME,
        work=HOME,
    )


def run(freeze=False, live=False, workers=8):
    p = plan()
    dst = HOME / "plan.json"
    if freeze:
        save(dst, p)
    check(read(dst) == p, "plan drift")
    todo = []
    check(not list(HOME.rglob("*.pending")), "unresolved job")
    for j in p["jobs"]:
        path = HOME / "readers" / j["model"] / (j["key"] + ".json")
        if j["reused"] or path.exists():
            reply(j)
        else:
            todo.append((j,))
    print(
        "Distance",
        digest(dumps(p)),
        "reused",
        68,
        "cached",
        620 - len(todo),
        "new",
        len(todo),
        flush=True,
    )
    if freeze:
        return
    check(live or not todo, "partial cache")
    parallel(todo, lambda job: reply(job, True), workers)
    check(not list(HOME.rglob("*.pending")), "pending")
    check(
        len(list((HOME / "readers").glob("*/*.json"))) == 620,
        "unexpected 06 cache size",
    )


def records():
    run()
    views = {v["sha"]: v for v in read(HOME / "views.json")}
    rows = []
    for j in read(HOME / "plan.json")["jobs"]:
        side, strength = parse(reply(j)["output"])
        rows.append({**views[j["sha"]], **j, "answer": side, "strength": strength})
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--freeze", action="store_true")
    mode.add_argument("--send-to-codex", action="store_true")
    mode.add_argument("--verify", action="store_true")
    p.add_argument("--workers", type=int, choices=range(1, 9), default=8)
    a = p.parse_args()
    if a.freeze or a.send_to_codex:
        with lock(HOME):
            run(a.freeze, a.send_to_codex, a.workers)
    elif a.verify:
        print("Verified", len(records()), "readings.")
    else:
        print(
            "Cached new requests:",
            len(list((HOME / "readers").glob("*/*.json"))),
            "of 620",
        )
