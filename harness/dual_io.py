"""Separate visual decisions from independent checks. Live access is opt-in."""

import fcntl
import random
import re
import subprocess
import tempfile
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import contextmanager
from functools import lru_cache

from .core import MODELS, ROOT, WORK, check, digest, dumps, items, read, save
from .hosted import submit

HOME = ROOT / "rsi04"
STAGES = ("vision", "check")
SEED = {
    "vision": {
        "prompt": "Compare the combined visible WMH area across both hemispheres. Make a best directional judgment even if the areas appear very close.",
        "skill": "Review both panels at the same scale. Consider both confluent regions and scattered foci. Compare total extent, excluding structures that are not white matter lesions. Rate the clarity of your directional choice.",
    },
    "check": {
        "prompt": "Independently assess which panel is better supported by the visual evidence. Rate how robust that direction is to plausible differences in lesion boundaries.",
        "skill": "Compare the total white matter hyperintensity footprints. Recheck the weaker regions and plausible margins. Use weak strength if the area ranking might reverse. Reserve strong support for an advantage that remains clear.",
    },
}
HEAD = (
    "This is a non-clinical visual benchmark. Use only the attached image. "
    "No tools, files, delegation, external knowledge lookup, or explanation. "
    "These two axial brain MRI FLAIR slices from the same person are shown at the same scale. "
    "Which panel has the larger total area of white matter hyperintensities (WMH)?\n"
)
TAIL = (
    "\nReturn exactly two tokens, LEFT or RIGHT followed by a space and an integer from "
    "0 to 100 indicating the strength of visual support. Choose a side even if uncertain. "
    "Use 0 for indistinguishable, 50 for moderate evidence, 100 for unmistakable. "
    "No other text or punctuation."
)


def prompt(stage, policy):
    check(stage in STAGES and set(policy) == {"prompt", "skill"}, "bad policy")
    return HEAD + policy["prompt"] + "\n" + policy["skill"] + TAIL


def parse(text):
    m = re.fullmatch(r"(LEFT|RIGHT)\s+(100|[1-9]?[0-9])", text.strip())
    return (m[1], int(m[2])) if m else ("INVALID", 0)


def image_bytes(image, work=None):
    work = work or WORK
    f = (work / image).resolve()
    check(f.parent == (work / "images").resolve() and f.suffix == ".png", "unexpected image path")
    b = f.read_bytes()
    check(b.startswith(b"\x89PNG\r\n\x1a\n"), "expected PNG")
    return b


def cohort(part):
    data = [r for r in items() if r["split"] == part and r["lang"] == "en"]
    check(len(data) == {"dev": 24, "validation": 24, "test": 72}[part], "part count")
    for r in data:
        check(digest(image_bytes(r["image"])) == r["meta"]["sha256"], "image hash")
    return data


@lru_cache(maxsize=1)
def version():
    return subprocess.check_output(["codex", "--version"], text=True).strip()


@contextmanager
def lock(home=None):
    home = home or HOME
    home.mkdir(exist_ok=True)
    with (home / ".lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def identity(model, text, sha):
    check(model in MODELS, "unexpected model")
    return digest(dumps([model, "medium", digest(text), sha]))


def fetch(model, text, sha=None, image=None, live=False, *, home=None, work=None):
    key = identity(model, text, sha)
    folder = (home or HOME) / ("readers" if sha else "editors") / model
    dst = folder / (key + ".json")
    marker = dst.with_suffix(".pending")
    check(not marker.exists(), "unresolved " + str(marker))
    meta = {"key": key, "prompt": text, "image_sha256": sha}
    created = False
    if not dst.exists():
        check(live, "no cached response " + key)
        attachment = image_bytes(image, work) if image else None
        check((digest(attachment) if attachment else None) == sha, "input mismatch")
        folder.mkdir(exist_ok=True, parents=True)
        cli = version()
        with marker.open("x") as h:
            h.write(dumps(meta))
        if not dst.exists():
            with tempfile.TemporaryDirectory(prefix="wmh-blind-") as job:
                reply = submit(model, text, job, attachment)
            save(dst, {**meta, **reply, "cli": cli})
        created = True
    r = read(dst)
    check(all(r[k] == v for k, v in meta.items()), "metadata mismatch")
    check(r["model"] == model and r["provider"] == "openai" and r["effort"] == "medium", "model")
    check(r["output_sha256"] == digest(r["output"]) and not r["tool_markers"], "response integrity")
    if created:
        marker.unlink()
    return r


def frozen(path, obj, live):
    if live:
        save(path, obj)
    check(read(path) == obj, "plan mismatch " + str(path))


def plan(part, model, stage, index, policy, live=False):
    text = prompt(stage, policy)
    spec = []
    for r in cohort(part):
        sha = r["meta"]["sha256"]
        spec.append(
            {"id": r["id"], "image": r["image"], "sha": sha, "key": identity(model, text, sha)}
        )
    frozen(
        HOME / "plans" / model / f"{part}-{stage}-{index}.json",
        {
            "model": model,
            "stage": stage,
            "round": index,
            "split": part,
            "prompt": text,
            "input": spec,
        },
        live,
    )
    return [(model, text, rec["sha"], rec["image"]) for rec in spec]


def parallel(work, fn, workers):
    check(1 <= workers <= 8, "worker count")
    pending = set()
    it = iter(work)
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while True:
            while len(pending) < workers:
                nxt = next(it, None)
                if nxt is None:
                    break
                pending.add(pool.submit(fn, *nxt))
            if not pending:
                break
            group, pending = wait(pending, return_when=FIRST_COMPLETED)
            for task in group:
                task.result()
                done += 1
                print(f"completed {done}/{len(work)}", flush=True)


def batch(part, specs, workers, live=False):
    tasks = {}
    for m, s, i, p in specs:
        for args in plan(part, m, s, i, p, live):
            key = identity(*args[:3])
            tasks[key] = args
    todo = []
    for key, args in tasks.items():
        path = HOME / "readers" / args[0] / (key + ".json")
        check(not path.with_suffix(".pending").exists(), "unresolved " + key)
        if path.exists():
            fetch(*args)
        else:
            todo.append(args)
    check(live or not todo, "incomplete offline cache")
    print(part, "cached", len(tasks) - len(todo), "new", len(todo), flush=True)
    random.Random(41017).shuffle(todo)
    parallel(todo, lambda *a: fetch(*a, live=live), workers)


def initial(live=False, workers=8):
    batch("dev", [(m, s, 0, SEED[s]) for m in MODELS for s in STAGES], workers, live)
