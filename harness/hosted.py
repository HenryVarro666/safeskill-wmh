"""Only live path. One isolated hosted Codex CLI session per new request."""

import argparse
import datetime
import fcntl
import random
import re
import subprocess
import tempfile
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import ExitStack
from pathlib import Path

from .core import (
    MODELS,
    WORK,
    answer,
    check,
    digest,
    dumps,
    items,
    path_for,
    request,
    save,
    store,
    verify_reply,
)


def submit(model, text, folder, attachment=None):
    check(model in MODELS, "backend not allowed")
    cmd = [
        "codex",
        "exec",
        "--ephemeral",
        "--skip-git-repo-check",
        "--sandbox",
        "read-only",
        "--no-subagents",
        "--model",
        model,
        "-c",
        'model_reasoning_effort="medium"',
        "--color",
        "never",
    ]
    if attachment is not None:
        x = Path(folder) / "image.png"
        x.write_bytes(attachment)
        cmd.extend(["--image", str(x)])
    start = time.monotonic()
    at = datetime.datetime.now(datetime.UTC).isoformat()
    p = subprocess.run(
        cmd + ["-"],
        cwd=folder,
        input=text,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    if p.returncode:
        hints = [
            s
            for s in (
                "usage limit",
                "rate limit",
                "quota",
                "429",
                "timeout",
                "503",
                "disconnect",
                "401",
                "overloaded",
                "unsupported",
                "not supported",
            )
            if s in p.stderr.lower()
        ]
        raise RuntimeError(f"CLI exit {p.returncode} {hints}")
    for name, value in [("model", model), ("provider", "openai"), ("reasoning effort", "medium")]:
        h = re.search(r"^" + name + r":\s*(\S+)", p.stderr, re.MULTILINE)
        check(h and h[1] == value, "check header " + name)
    tools = re.findall(r"(?m)^(exec|tool |web search|collab |spawn_agent)", p.stderr)
    check(p.stdout.strip(), "empty answer")
    return {
        "model": model,
        "provider": "openai",
        "effort": "medium",
        "at": at,
        "elapsed_s": round(time.monotonic() - start, 3),
        "output": p.stdout,
        "output_sha256": digest(p.stdout),
        "tool_markers": tools,
    }


def job(q, m, version):
    dst = path_for(q, m)
    if dst.exists():
        answer(q, m)
        return
    image = (WORK / q["image"]).read_bytes()
    check(digest(image) == q["image_sha256"], "changed image")
    meta = {k: q[k] for k in ("id", "key", "prompt_sha256", "image_sha256", "method")}
    marker = dst.with_suffix(".pending")
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="wmh-") as folder:
        with marker.open("x") as f:
            f.write(dumps(meta))
        if dst.exists():
            answer(q, m)
            marker.unlink()
            return
        record = dict(**meta, cli=version, **submit(m, q["prompt"], folder, image))
        save(dst, record)
        verify_reply(q, m, record)
        marker.unlink()


def batch(spec, live=False, workers=8):
    with ExitStack() as locks:
        if live:
            WORK.mkdir(exist_ok=True, parents=True)
            for token in sorted({":".join(pair) for pair in spec}):
                check(re.fullmatch(r"[a-z0-9]+:(dev|validation|test)", token), "invalid batch name")
                lock = locks.enter_context(
                    (WORK / ("." + token.replace(":", "_") + ".lock")).open("a")
                )
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return _collect(spec, live, workers)


def _collect(spec, live, workers):
    tasks = []
    keys = set()
    for method, split in spec:
        allowed = {
            "dev": {"baseline", "direct1", "safe1"},
            "validation": {"baseline", "direct2", "safe2"},
            "test": {"baseline", "cue", "direct2", "safe2"},
        }
        check(method in allowed.get(split, set()), "arm outside protocol")
        if method in ("direct2", "safe2"):
            from .run import freeze

            freeze()
        rows = [request(r, method) for r in items() if r["split"] == split]
        check(len(rows) == {"test": 144, "dev": 48, "validation": 48}[split], "split count")
        random.Random(314159).shuffle(rows)
        f = WORK / "plans" / (method + "-" + split + ".jsonl")
        plan = "".join(dumps(q) + "\n" for q in rows)
        if live:
            store(f, plan)
        if f.exists():
            check(f.read_text() == plan, "frozen plan conflict")
        for q in rows:
            check(q["key"] not in keys, "duplicate prompt-image request across requested arms")
            keys.add(q["key"])
            for m in MODELS:
                dst = path_for(q, m)
                check(not dst.with_suffix(".pending").exists(), "unresolved: " + str(dst))
                if dst.exists():
                    answer(q, m)
                else:
                    tasks.append((q, m))
    print("cached", 2 * len(keys) - len(tasks), "missing", len(tasks), flush=True)
    if not live or not tasks:
        return
    random.Random(6262).shuffle(tasks)
    version = subprocess.check_output(["codex", "--version"], text=True).strip()
    with ThreadPoolExecutor(workers) as pool:
        pending = {}
        cursor = iter(tasks)
        failed = done = 0
        while True:
            while not failed and len(pending) < workers:
                task = next(cursor, None)
                if task is None:
                    break
                pending[pool.submit(job, *task, version)] = task
            if not pending:
                break
            for f in wait(pending, return_when=FIRST_COMPLETED).done:
                q, m = pending.pop(f)
                try:
                    f.result()
                except (
                    OSError,
                    ValueError,
                    KeyError,
                    RuntimeError,
                    subprocess.SubprocessError,
                ) as exc:
                    failed += 1
                    msg = (
                        str(exc)
                        if isinstance(exc, (RuntimeError, ValueError))
                        else type(exc).__name__
                    )
                    print("STOP", m, q["id"], msg, flush=True)
                else:
                    done += 1
                    print(done, len(tasks), q["method"], m, q["id"], flush=True)
        check(not failed, "inspect pending submissions before continuing")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("spec", nargs="+", help="method:split")
    ap.add_argument("--send-to-codex", action="store_true")
    ap.add_argument("--workers", type=int, choices=range(1, 9), default=8)
    args = ap.parse_args()
    batch([x.split(":") for x in args.spec], args.send_to_codex, args.workers)
