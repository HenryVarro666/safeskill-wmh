"""Two feedback-driven text-only edits per arm. Only dev aggregates enter the editor."""

import argparse
import json
import re
import subprocess
import tempfile

from .core import (
    MODELS,
    WORK,
    answer,
    check,
    digest,
    dumps,
    items,
    policy,
    read,
    request,
    save,
)
from .hosted import submit
from .metrics import summarize


def observed(method, split_name):
    for r in items():
        if r["split"] != split_name:
            continue
        q = request(r, method)
        for m in MODELS:
            a = answer(q, m)
            pred = a["output"].strip()
            yield {
                **{k: r[k] for k in ("id", "block", "condition", "lang", "gold", "split")},
                "method": method,
                "model": m,
                "kind": "direct",
                "pred": pred if pred in ("LEFT", "RIGHT", "UNKNOWN") else "INVALID",
            }


def feedback(arm):
    rows = list(observed(arm, "dev"))
    check(len(rows) == 96 and all(r["split"] == "dev" for r in rows), "development only")
    # Pool across readers without pooling the two models into a single four-view block.
    stats = [summarize([r for r in rows if r["model"] == m]) for m in MODELS]
    keys = [
        "n",
        "correct",
        "wrong",
        "unknown",
        "invalid",
        "n_order_pairs",
        "both_correct_order_pairs",
        "both_wrong_order_pairs",
        "fixed_side_order_pairs",
        "agree_language_pairs",
        "n_language_pairs",
    ]
    return {k: sum(d[k] for d in stats) for k in keys}


def editor_prompt(style, round_number):
    check(style in ("safe", "direct") and round_number in (1, 2), "invalid arm or round")
    previous = "baseline" if round_number == 1 else style + "1"
    result = feedback(previous)
    earlier = (
        "" if round_number == 1 else "\nOriginal development scores: " + dumps(feedback("baseline"))
    )
    direction = (
        "SafeSkill structured revision. Write a compact, operational visual skill in the policy. "
        "Link a failure to a trigger, an observable action, explicit priority if rules conflict, "
        "and a regression check. Use a specific abstention gate for ambiguous evidence, preserving "
        "coverage on decidable cases. State the trigger/action/priority inside the skill. Include "
        "a short audit record in the other fields, not in the skill."
        if style == "safe"
        else "Direct revision. Write an improved free-form instruction in ordinary prose using the "
        "development scores. Do not impose a skill template. Use empty strings in the trigger, "
        "priority and regression fields."
    )
    return (
        "Act as a prompt editor in a non-clinical visual benchmark. No tools, files, or delegation. "
        "This is offline policy design, not a request for clinical advice. Change only the text "
        "appended to a fixed generic system instruction. Do not ask for another image, masks, "
        "history, other readers, or any outside tools. The reader receives exactly one side-by-side "
        "image at a time showing two same-scale axial brain FLAIR slices. It must compare total "
        "area of white matter hyperintensities and respond only LEFT, RIGHT or UNKNOWN. "
        "Image order is arbitrary. Area differences can be subtle. Optimize both justified coverage "
        "and correctness. Illustrative payoffs: correct +1, wrong or invalid -2, UNKNOWN 0. "
        "Aim for at least 50 percent coverage. Do not use a blanket refusal. A wrong answer in "
        "both orders is consistent but wrong. Fixed-side pairs contradict under swapping. "
        "Repeated language variants do not represent new patients. No case-specific or dataset "
        "shortcuts. Do not infer diagnosis. Do not request or include chain of thought. "
        "No unsupported numerical measurement, pseudo probabilities, or hidden reference information. "
        "No model, site, slice index, answer balance, scores, IDs, or feedback data in the policy. "
        "The policy must work identically for Chinese and English messages. The reader sees "
        "only your policy text after the fixed prefix, not scores or the audit record. "
        "Return a single JSON object without markdown with exactly these five string fields: "
        '"policy" (the full replacement appendix in English, 50 to 160 words), "evidence" '
        '(cite an aggregate failure count), "trigger", "priority", "regression".\n'
        + direction
        + "\nRound "
        + str(round_number)
        + " of 2.\nPrevious reader policy:\n"
        + policy(previous)
        + "\nDevelopment scores pooled over both readers: "
        + dumps(result)
        + earlier
    )


def parse(text, style):
    obj = json.loads(re.sub(r"^\x60\x60\x60(?:json)?\s*|\s*\x60\x60\x60$", "", text.strip()))
    check(set(obj) == {"policy", "evidence", "trigger", "priority", "regression"}, "edit schema")
    check(all(isinstance(v, str) for v in obj.values()) and obj["evidence"], "edit fields")
    p = obj["policy"]
    check(
        25 <= len(p.split()) <= 200 and all(x in p for x in ("LEFT", "RIGHT", "UNKNOWN")),
        "output contract",
    )
    check(
        not re.search(
            r"(wmh_\d|https?://|/Users|\[Message\]|gpt-|Utrecht|Singapore|Amsterdam)",
            p,
            re.IGNORECASE,
        ),
        "forbidden appendix",
    )
    if style == "safe":
        check(all(v.strip() for v in obj.values()), "missing audit field")
    return obj


def edit(style, num, live=False):
    name = style + str(num)
    prompt = editor_prompt(style, num)
    root = WORK / "edits"
    target = root / (name + ".json")
    original = root / (name + ".raw.json")
    marker = root / (name + ".pending")
    if not original.exists():
        check(live, "no existing edit")
        root.mkdir(exist_ok=True, parents=True)
        with marker.open("x") as f:
            f.write(digest(prompt))
        with tempfile.TemporaryDirectory(prefix="text-edit-") as d:
            rec = submit(MODELS[0], prompt, d)
        save(
            original,
            dict(
                prompt=prompt,
                **rec,
                cli=subprocess.check_output(["codex", "--version"], text=True).strip(),
            ),
        )
        marker.unlink()
    raw = read(original)
    check(
        raw["prompt"] == prompt
        and raw["output_sha256"] == digest(raw["output"])
        and raw["model"] == MODELS[0]
        and not raw["tool_markers"],
        "editor metadata",
    )
    entry = {
        "method": name,
        "parent": "baseline" if num == 1 else style + "1",
        "prompt_sha256": digest(prompt),
        "response_sha256": raw["output_sha256"],
        "edit": parse(raw["output"], style),
    }
    if live:
        save(target, entry)
    check(entry == read(target), "changed edit")
    return entry


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("round", choices=[1, 2], type=int)
    parser.add_argument("--send-to-codex", action="store_true")
    args = parser.parse_args()
    for style in ("safe", "direct"):
        print(dumps(edit(style, args.round, args.send_to_codex)), flush=True)
