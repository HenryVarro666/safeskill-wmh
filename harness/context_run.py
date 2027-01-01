"""Study 08. Explicit live stages, frozen inputs and cache-only replay by default."""

import argparse
import random
from concurrent.futures import ThreadPoolExecutor

from . import context_rules as rules
from . import rsi_rules, rsi_run
from .core import MODELS, ROOT, check, digest, dumps, read
from .dual_io import fetch, frozen, identity, image_bytes, lock, parallel, parse

HOME = ROOT / "rsi08"
SITE = HOME / "tongji"
PIN = "86d0995423e1bd6c0634751b4c04b4ea31695f6a1bd5985ad901ffb150c6a7bb"
BASE = rsi_run.BASE


def records(part):
    if part == "site":
        return read(SITE / "pairs.json")
    check(part in ("dev", "validation", "udes"), "split")
    prior = "external" if part == "udes" else part
    raw = read(HOME / "inputs.json")
    check(digest(dumps(raw)) == PIN, "input pin")
    context = {
        r["subject"]: r
        for r in raw
        if r["source"] == ("udes" if part == "udes" else "challenge")
    }
    items = []
    for r in rsi_run.source(prior):
        if r["gap"] != "near":
            continue
        v = r["view"]
        ext = context[r["subject"]]
        items.append(
            {
                **r,
                "context": ext,
                "unique_extra": ext["unique_extra"],
                "order": v["order"],
                "gold": v["gold"],
                "left_mm2": v["meta"]["left_mm2"],
                "right_mm2": v["meta"]["right_mm2"],
            }
        )
    return items


def request(part, model, text, image, live=False):
    if part != "site" and text == BASE:
        return rsi_run.get(model, text, image, "external" if part == "udes" else part)
    work = (
        SITE
        if part == "site"
        else HOME
        if image.get("source")
        else rsi_run.EXTERNAL
        if part == "udes"
        else rsi_run.OLD
    )
    return fetch(model, text, image["sha"], image["image"], live, home=HOME, work=work)


def inputs(part, policy, control):
    if policy is None:
        return [("view", BASE), ("back", BASE)]
    out = [("context", rules.prompt(policy))]
    if control:
        out.append(("back", rules.prompt(policy)))
    return out


def batch(part, index, policies, live, workers):
    tasks = {}
    rows = records(part)
    for r in rows:
        for side in ("view", "back", "context"):
            item = r[side]
            root = (
                SITE
                if part == "site"
                else HOME
                if side == "context"
                else rsi_run.EXTERNAL
                if part == "udes"
                else rsi_run.OLD
            )
            check(digest(image_bytes(item["image"], root)) == item["sha"], "bad pixels")
        for m in MODELS:
            policy = policies[m] if policies else None
            ops = inputs(part, policy, part in ("udes", "site"))
            if policy and part in ("udes", "site"):
                ops += inputs(part, None, False)
            for side, text in ops:
                img = r[side]
                key = identity(m, text, img["sha"])
                check(key not in tasks, "duplicate reading")
                tasks[key] = (part, m, text, img)
    keys = sorted(tasks)
    random.Random(81080 + index).shuffle(keys)
    frozen(
        HOME / "plans" / f"{part}-{index}.json",
        {"keys": keys, "policies": policies},
        live,
    )
    todo = []
    for k in keys:
        job = tasks[k]
        if (part != "site" and job[2] == BASE) or (
            HOME / "readers" / job[1] / (k + ".json")
        ).is_file():
            request(*job)
        else:
            todo.append(job)
    print(
        part, index, "cached", len(keys) - len(todo), "missing", len(todo), flush=True
    )
    check(live or not todo, "incomplete offline stage")
    parallel(todo, lambda *a: request(*a, live=True), workers)


def observations(part, m, policy=None, control=False):
    rows = []
    for r in records(part):
        first = request(part, m, BASE, r["view"])
        second = request(part, m, BASE, r["back"])
        v, s = parse(first["output"])
        back, t = parse(second["output"])
        base = rsi_rules.OPPOSITE[back]
        g = base
        u = 100 - t
        reading = second
        if policy:
            reading = request(
                part, m, rules.prompt(policy), r["back" if control else "context"]
            )
            direction, t, u = rsi_rules.parse_check(reading["output"])
            g = rsi_rules.OPPOSITE[direction]
        rows.append(
            {
                "subject": r["subject"],
                "gold": r["gold"],
                "order": r["order"],
                "v": v,
                "s": s,
                "g": g,
                "t": t,
                "u": u,
                "base": base,
                "first_key": first["key"],
                "base_key": second["key"],
                "key": reading["key"],
            }
        )
    return rows


def scored(rows, rule):
    def point(r):
        a = (r["v"], r["s"], r["g"], r["t"], r["u"])
        if rule == "baseline":
            return rsi_rules.score(*a, "joint")
        return rules.score(*a, rule)

    return [{**r, "score": point(r)} for r in rows]


def edit(m, hist, prior, live):
    a = fetch(m, rules.editor(hist, prior), live=live, home=HOME)
    policy = rules.validate(a["output"], prior)
    frozen(
        HOME / "edits" / m / f"{len(hist)}.json",
        {"key": a["key"], "history": hist, "policy": policy},
        live,
    )
    return policy


def develop(live=False, workers=8):
    check(not list(HOME.rglob("*.pending")), "inspect pending jobs")
    batch("dev", 0, None, live, workers)
    policies = {m: [rules.SEED] for m in MODELS}
    hist = {
        m: [{"baseline": rules.profile(scored(observations("dev", m), "baseline"))}]
        for m in MODELS
    }
    for i in (1, 2, 3):
        with ThreadPoolExecutor(min(2, workers)) as pool:
            jobs = {m: pool.submit(edit, m, hist[m], policies[m], live) for m in MODELS}
            new = {m: j.result() for m, j in jobs.items()}
        batch("dev", i, new, live, workers)
        for m in MODELS:
            rows = observations("dev", m, new[m])
            hist[m].append({k: rules.profile(scored(rows, k)) for k in rules.RULES})
            policies[m].append(new[m])
    selected = {m: rules.select(hist[m]) for m in MODELS}
    best = {m: policies[m][selected[m]["round"]] for m in MODELS}
    frozen(
        HOME / "development.json",
        {"history": hist, "policies": policies, "selected": selected},
        live,
    )
    batch("validation", 0, None, live, workers)
    batch("validation", 4, best, live, workers)
    result = {}
    for m in MODELS:
        a = rules.profile(scored(observations("validation", m), "baseline"))
        b = rules.profile(
            scored(observations("validation", m, best[m]), selected[m]["rule"])
        )
        result[m] = {
            **selected[m],
            "baseline": a,
            "challenger": b,
            "policy": best[m],
            "guard": rules.guard(a, b),
        }
    frozen(HOME / "validation.json", result, live)
    return result


def freeze(choices, write=False):
    from .context_lock import check_site

    return check_site(choices, write)


def trial(part, live=False, workers=8):
    choices = develop()
    if part == "site":
        freeze(choices)
    batch(
        part,
        5 if part == "udes" else 6,
        {m: c["policy"] for m, c in choices.items()},
        live,
        workers,
    )
    check(not list(HOME.rglob("*.pending")), "unresolved job")
    return choices


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "stage",
        nargs="?",
        choices=("develop", "udes", "freeze", "site", "status"),
        default="status",
    )
    parser.add_argument("--send-to-codex", action="store_true")
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=8)
    args = parser.parse_args()
    live = args.send_to_codex
    check(
        not live or args.stage in ("develop", "udes", "site"), "explicit stage required"
    )
    if args.stage == "status":
        for k in ("readers", "editors"):
            print(k, len(list((HOME / k).glob("*/*.json"))))
        print("pending", len(list(HOME.rglob("*.pending"))))
    else:
        with lock(HOME):
            if args.stage == "freeze":
                freeze(develop(), True)
            elif args.stage == "develop":
                develop(live, args.workers)
            else:
                trial(args.stage, live, args.workers)
