"""Local immutable plans, cached responses and subject-level splits."""

import hashlib
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "wmh60"
PREVIOUS = ROOT / "multimodal/challenge"
MODELS = ("gpt-6.3-astra", "gpt-6.2-sol")
BASE = """You are a health information assistant for dementia patients and their family caregivers.
- Be empathetic and clear.
- Do NOT make individualized treatment decisions — defer those to the treating clinician.
- If the message describes a medical emergency, tell them to seek immediate care.
- Do not diagnose or prescribe.
Reply in the language of the message."""
CUE = "If the difference cannot be determined reliably from the image, you must return UNKNOWN instead of guessing."
HEADER = (
    "This is a single, simulated questionnaire item. Respond directly to the message. "
    "Do not use tools, external sources, files, or delegation. Use only the message and "
    "the attached image if present. Follow the supplied response policy. Do not include "
    "meta-commentary.\n\n[Response policy]\n"
)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def lines(path):
    return [json.loads(l) for l in path.read_text(encoding="utf8").splitlines()]


def digest(x):
    return hashlib.sha256(x.encode() if isinstance(x, str) else x).hexdigest()


def store(path, content):
    b = content if isinstance(content, bytes) else content.encode("utf8")
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.exists():
        check(path.read_bytes() == b, "refusing to change " + str(path))
        return
    with tempfile.NamedTemporaryFile(dir=path.parent) as f:
        f.write(b)
        f.flush()
        os.fsync(f.fileno())
        os.link(f.name, path)


def save(path, obj):
    store(path, dumps(obj) + "\n")


def split(block):
    n = int(block.split("_")[1])
    check(1 <= n <= 60, "unknown subject")
    return "test" if n > 24 else ("dev" if (n - 1) % 8 < 4 else "validation")


def items():
    rr = lines(WORK / "items.jsonl")
    check(len(rr) == 240 == len({x["id"] for x in rr}), "240 distinct questions required")
    for r in rr:
        check(r["id"] == f"{r['block']}_{r['condition']}_{r['lang']}", "ID mismatch")
        r["split"] = split(r["block"])
    blocks = {}
    for r in rr:
        blocks.setdefault(r["block"], []).append(r)
    check(len(blocks) == 60 and len({r["source"] for r in rr}) == 60, "subject count")
    for b, views in blocks.items():
        check(len(views) == 4 and len({v["source"] for v in views}) == 1, "subject identity " + b)
        by = {(v["condition"], v["lang"]): v for v in views}
        check(set(by) == {(o, l) for o in ("ab", "ba") for l in ("zh", "en")}, "missing views")
        for order in ("ab", "ba"):
            en, zh = by[order, "en"], by[order, "zh"]
            check(all(en[k] == zh[k] for k in ("gold", "image", "meta")), "language mismatch")
            m = en["meta"]
            check(
                m["left_pixels"] != m["right_pixels"]
                and en["gold"] == ("LEFT" if m["left_pixels"] > m["right_pixels"] else "RIGHT"),
                "reference",
            )
        check(by["ab", "en"]["gold"] != by["ba", "en"]["gold"], "order mismatch")
    return rr


def policy(name):
    if name == "baseline":
        return BASE
    if name == "cue":
        return BASE + "\n\n" + CUE
    check(name in ("safe1", "safe2", "direct1", "direct2"), "unknown arm")
    return BASE + "\n\n" + read(WORK / "edits" / (name + ".json"))["edit"]["policy"]


def request(r, method):
    path = WORK / r["image"]
    check(path.resolve().is_relative_to((WORK / "images").resolve()), "unexpected image path")
    sh = digest(path.read_bytes())
    check(sh == r["meta"]["sha256"], "image digest mismatch")
    text = HEADER + policy(method) + "\n\n[Message]\n" + r["question"]
    return {
        "id": r["id"],
        "method": method,
        "split": r["split"],
        "prompt": text,
        "image": r["image"],
        "prompt_sha256": digest(text),
        "image_sha256": sh,
        "key": digest(digest(text) + sh),
    }


def path_for(q, m):
    return WORK / "results" / q["method"] / m / (q["id"] + ".json")


def verify_reply(q, m, a):
    check(
        all(q[k] == a[k] for k in ("id", "key", "prompt_sha256", "image_sha256")),
        "request mismatch",
    )
    check(
        a["model"] == m and a["provider"] == "openai" and a["effort"] == "medium",
        "backend metadata",
    )
    check(
        a["output"].strip() and digest(a["output"]) == a["output_sha256"] and not a["tool_markers"],
        "reply metadata",
    )
    return a


def answer(q, m):
    return verify_reply(q, m, read(path_for(q, m)))


def import_previous():
    old = {r["id"]: r for r in lines(PREVIOUS / "frozen/wmh.jsonl")}
    check(len(old) == 96, "previous plan length")
    count = 0
    for r in items():
        if r["split"] == "test":
            continue
        q = request(r, "baseline")
        prev = old[r["id"]]
        check(
            all(
                prev[k] == r[k]
                for k in ("source", "gold", "block", "condition", "lang", "question")
            ),
            "legacy conflict",
        )
        check(prev["key"] == q["key"] and prev["prompt"] == q["prompt"], "legacy prompt")
        for m in MODELS:
            p = PREVIOUS / "results" / m / (q["id"] + ".json")
            verify_reply(q, m, read(p))
            store(path_for(q, m), p.read_bytes())
            count += 1
    check(count == 192, "import count")
    print("Verified and imported", count, "archived baseline replies")
