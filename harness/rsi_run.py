"""Reader-specific revisions on cached challenge decisions and locked external evaluation."""

import argparse
import random
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from . import rsi_rules as rules
from .core import MODELS, ROOT, check, digest, dumps, read
from .cue_run import HOME as OLD
from .cue_run import MANIFEST, prompt
from .dual_io import fetch, frozen, identity, image_bytes, lock, parallel, parse

HOME = ROOT / "rsi07"
EXTERNAL = HOME / "udes"
BASE = prompt("none")
UDES_MANIFEST = "db0d588bd886362348064bd2727f01bf226e660960407c5264db546a55876631"


def layout(views, external=False):
    """One reproducible initial orientation per pair, selected without any gold value."""
    by = defaultdict(dict)
    for r in views:
        key = r["subject"], r["gap"]
        check(r["order"] not in by[key], "duplicate orientation")
        by[key][r["order"]] = r
    people = sorted({s for s, g in by})
    random.Random(71019).shuffle(people)
    dev = set(people[:60])
    check(len(people) == (112 if external else 108) and len(by) == 215, "cohort")
    check(
        {s for s, g in by if g == "near"} == set(people),
        "every participant needs a near pair",
    )
    check(all(g in ("near", "far") for _, g in by), "unexpected gap")
    rows = []
    for gap in ("near", "far"):
        ids = sorted(s for s, g in by if g == gap)
        random.Random((71057 if external else 71033) + int(gap == "far")).shuffle(ids)
        for i, s in enumerate(ids):
            order, back = (("ab", "ba"), ("ba", "ab"))[i % 2]
            pair = by[s, gap]
            check(set(pair) == {"ab", "ba"}, "missing reverse")
            a, b = pair[order], pair[back]
            check(
                a["gold"] == rules.OPPOSITE[b["gold"]] and a["sha"] != b["sha"],
                "panel mismatch",
            )
            rows.append(
                {
                    "subject": s,
                    "gap": gap,
                    "split": (
                        "external" if external else "dev" if s in dev else "validation"
                    ),
                    "view": a,
                    "back": b,
                }
            )
    return rows


def source(part):
    ext = part == "external"
    root = EXTERNAL if ext else OLD
    views = read(root / "views.json")
    check(
        digest(dumps(views)) == (UDES_MANIFEST if ext else MANIFEST),
        "view manifest mismatch",
    )
    return [r for r in layout(views, ext) if r["split"] == part]


def get(model, text, r, part, live=False):
    external = part == "external"
    work = EXTERNAL if external else OLD
    prior = not external and text == BASE
    return fetch(
        model,
        text,
        r["sha"],
        r["image"],
        live=live and not prior,
        home=OLD if prior else HOME,
        work=work,
    )


def batch(part, idx, texts, live, workers):
    records = source(part)
    root = EXTERNAL if part == "external" else OLD
    for row in records:
        for r in (row["view"], row["back"]):
            check(digest(image_bytes(r["image"], root)) == r["sha"], "image hash")
    jobs = {}
    for m in MODELS:
        for row in records:
            for role, text, side in texts[m]:
                r = row[side]
                key = identity(m, text, r["sha"])
                check(key not in jobs, "duplicated request")
                jobs[key] = (m, text, r, part)
    keys = sorted(jobs)
    random.Random(71083 + idx).shuffle(keys)
    frozen(
        HOME / "plans" / f"{part}-{idx}.json",
        {"jobs": keys, "prompts": texts_serial(texts)},
        live,
    )
    todo = []
    for key in keys:
        m, text, r, split = jobs[key]
        if (part != "external" and text == BASE) or (
            HOME / "readers" / m / (key + ".json")
        ).exists():
            get(m, text, r, split)
        else:
            todo.append(jobs[key])
    print(part, idx, "cached", len(jobs) - len(todo), "new", len(todo), flush=True)
    check(live or not todo, "offline cache incomplete")
    parallel(todo, lambda *args: get(*args, live=True), workers)


def texts_serial(texts):
    return {m: [list(t) for t in values] for m, values in texts.items()}


def primary():
    return {m: [("first", BASE, "view"), ("reverse", BASE, "back")] for m in MODELS}


def checks(policies):
    return {m: [("edited", rules.text_for(policies[m]), "back")] for m in MODELS}


def observations(part, m, policy=None):
    result = []
    for row in source(part):
        a, b = row["view"], row["back"]
        first = get(m, BASE, a, part)
        second = get(m, rules.text_for(policy) if policy else BASE, b, part)
        v, sv = parse(first["output"])
        if policy:
            g, sg, stability = rules.parse_check(second["output"])
        else:
            g, sg = parse(second["output"])
            stability = sg
        result.append(
            {
                "subject": row["subject"],
                "gap": row["gap"],
                "model": m,
                "order": a["order"],
                "gold": a["gold"],
                "v": v,
                "sv": sv,
                "g": rules.OPPOSITE[g],
                "sg": sg,
                "stability": stability,
                "first_key": first["key"],
                "second_key": second["key"],
            }
        )
    return result


def revise(m, policies, history, live):
    text = rules.edit_request(history, policies)
    a = fetch(m, text, live=live, home=HOME)
    p = rules.decode(a["output"], policies)
    frozen(
        HOME / "edits" / m / f"{len(history)}.json",
        {"key": a["key"], "policy": p, "history": history},
        live,
    )
    return p


def develop(live=False, workers=8):
    check(not list(HOME.rglob("*.pending")), "unresolved job")
    base = primary()
    batch("dev", 0, base, live, workers)
    policies = {m: [rules.SEED] for m in MODELS}
    history = {m: [rules.profiles(observations("dev", m), ("joint",))] for m in MODELS}
    for idx in rules.ROUNDS:
        with ThreadPoolExecutor(min(workers, 2)) as pool:
            jobs = {
                m: pool.submit(revise, m, policies[m], history[m], live) for m in MODELS
            }
            edited = {m: j.result() for m, j in jobs.items()}
        batch("dev", idx, checks(edited), live, workers)
        for m in MODELS:
            policies[m].append(edited[m])
            history[m].append(
                rules.profiles(observations("dev", m, edited[m]), rules.RULES)
            )
    selected = {m: rules.select(history[m]) for m in MODELS}
    frozen(
        HOME / "development.json",
        {"policies": policies, "history": history, "selected": selected},
        live,
    )
    best = {m: policies[m][selected[m]["round"]] for m in MODELS}
    batch("validation", 0, base, live, workers)
    batch("validation", 4, checks(best), live, workers)
    results = {}
    for m in MODELS:
        a = rules.profiles(observations("validation", m), ("joint",))["joint"]
        rule = selected[m]["rule"]
        b = rules.profiles(observations("validation", m, best[m]), (rule,))[rule]
        results[m] = {
            "baseline": a,
            "challenger": b,
            "guard": rules.guard(a, b),
            "policy": best[m],
            **selected[m],
        }
    frozen(HOME / "validation.json", results, live)
    print("Frozen candidates", digest(dumps(results)), flush=True)
    return results


def implementation():
    names = (
        "core",
        "cue_run",
        "dual_io",
        "hosted",
        "rsi_run",
        "rsi_rules",
        "rsi_stats",
        "rsi_eval",
        "udes_data",
        "udes_pairs",
        "cue_pairs",
        "data",
    )
    return {
        name: digest((ROOT / "harness" / (name + ".py")).read_bytes()) for name in names
    }


def external(freeze=False, live=False, workers=8):
    result = develop()
    views = read(EXTERNAL / "views.json")
    spec = {
        "views": digest(dumps(views)),
        "implementation": implementation(),
        "choices": digest(dumps(result)),
        "base": BASE,
        "protocol": digest((ROOT / "RSI07.md").read_bytes()),
        "layout": [[r["view"]["sha"], r["back"]["sha"]] for r in source("external")],
    }
    frozen(HOME / "external.json", spec, freeze)
    print("External lock", digest(dumps(spec)), flush=True)
    if freeze:
        return
    revised = checks({m: result[m]["policy"] for m in MODELS})
    batch("external", 5, {m: primary()[m] + revised[m] for m in MODELS}, live, workers)
    check(not list(HOME.rglob("*.pending")), "unresolved request")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    opt = p.add_mutually_exclusive_group()
    opt.add_argument("--develop", action="store_true")
    opt.add_argument("--freeze-external", action="store_true")
    opt.add_argument("--external", action="store_true")
    p.add_argument("--send-to-codex", action="store_true")
    p.add_argument("--workers", type=int, choices=range(1, 9), default=8)
    args = p.parse_args()
    check(
        not args.send_to_codex or args.develop or args.external,
        "choose an explicit live stage",
    )
    if args.develop or args.external or args.freeze_external:
        with lock(HOME):
            if args.develop:
                develop(args.send_to_codex, args.workers)
            else:
                external(args.freeze_external, args.send_to_codex, args.workers)
    else:
        print(
            "Offline status",
            len(list((HOME / "readers").glob("*/*.json"))),
            "image replies",
            len(list((HOME / "editors").glob("*/*.json"))),
            "edits",
            len(list(HOME.rglob("*.pending"))),
            "pending",
        )
