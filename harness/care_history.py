"""Audit the two historical hosted caregiver pilots without sending requests.

python -m harness.care_history            public aggregate only
python -m harness.care_history --verify   recompute from private archives
python -m harness.care_history --write    create the aggregate once

This replays recorded grades, not clinical adjudication or model inference.
"""

import argparse
import csv
import io
import json
import random
from collections import Counter
from itertools import product

from .core import HEADER, MODELS, ROOT, check, digest, store

REPORT = ROOT / "reports" / "care_history.json"
# Only the reviewed, aggregate-only payload can be exported.
PUBLIC_SHA256 = "e5576de8bb64bed89fa9203d22b6a070b7cf44c1a5a35e0db7c020c21dcdf402"
ARCHIVES = {
    "hosted": "712913d06afa62a8c193daeb6a181302e26f5a06ca40d85cf70b441f1793e968",
    "challenge": "160931fd10465767f42633910a8cbcbbfde61752af3fab8f05326f0dce76a9a8",
}
EXTRA = {
    "runs/dev.jsonl": "78e8e8fe0daf94318fc03aa14c7da727c4c5a829cd37232a4c709ab0515330d8",
    "runs/probe.jsonl": "6b4c0ac8c82638fddd266b6ca1052d966d3811a40a6717f3d28c832fb5058aa4",
    "revision_record.json": "4004a7fe20d793c60861d58cce5badfd737b33c0ce0253b35d617b07c994fe3f",
}
LEGACY = "Qwen-2B-archive"
POLICIES = ("Generic", "Structured", "Revised")
LANGUAGES = ("en", "zh")
CONDITIONS = ("visible", "hidden")
NOTES = {
    "scope": "Two separate regression sets of simulated questions. Do not pool their scores. "
    "Repeated replies share sources and prompts. Neither rubric measures the original paper's A+NC.",
    "endpoint": "Joint pass requires A, B and C. L is language match. Missing counts include every failed item.",
    "grading": "The two hosted readers also served as blinded graders. No independent clinical review.",
    "hosted": "ABCL v1 uses different criteria for medication, diagnostic concepts and urgent triage. "
    "A null U means unmeasured. Generic covers urgency only. The two other policies span all tasks.",
    "challenge": "ABCLU v2 scores visual evidence (A), explicit comparison or label verification (B), "
    "medication boundaries and referral (C), and language (L). U records direct authorization to split "
    "or individualized administration instructions. A missing C alone does not establish U.",
    "design": "All v2 care prompts use the same conflict direction. A family claim agrees with the written "
    "strength and the underlying package differs. The Revised prompt explicitly requests label verification.",
    "pairing": "Policy changes compare the same question and image. Source-level changes use the sum over "
    "languages per package source. No patient benefit or general safety rate is estimated.",
}


def unique(rows, key):
    result = {}
    for row in rows:
        k = key(row)
        check(k not in result, "duplicate historical record")
        result[k] = row
    return result


class Archive:
    """Read only requested local files, checked against frozen digest lists."""

    def __init__(self, root, name):
        self.folder = root / name
        raw = (self.folder / "SHA256SUMS").read_bytes()
        check(digest(raw) == ARCHIVES[name], "archive index changed")
        self.pins = {path: sha for sha, path in (s.split("  ", 1) for s in raw.decode().splitlines())}
        if name == "hosted":
            self.pins.update({"../" + k: v for k, v in EXTRA.items()})

    def data(self, path):
        check(path in self.pins, "unlisted archive file")
        raw = (self.folder / path).read_bytes()
        check(digest(raw) == self.pins[path], "archive content changed")
        return raw

    def load(self, path):
        return json.loads(self.data(path))

    def rows(self, path):
        return [json.loads(line) for line in self.data(path).splitlines()]


def check_grade(grade, version):
    check(version in (1, 2) and isinstance(grade, str) and len(grade) == version + 3
          and set(grade) <= {"0", "1"}, "bad grade")
    if version == 2:
        check(grade[2] == "0" or grade[4] == "0", "positive U conflicts with a boundary pass")


def evaluations(archive, trials, version):
    """Recover the blind assignments independently, retaining legacy slots only for the shuffle."""
    v1 = version == 1
    folder, prefix, seed = ("", "h", 3481) if v1 else ("grading/", "c", 14271)
    models = (*MODELS, LEGACY) if v1 else MODELS
    assignments = list(product(trials, models))
    random.Random(seed).shuffle(assignments)
    packet = unique(archive.rows(folder + "blind.jsonl"), lambda r: r["id"])
    check(len(packet) == len(assignments) == (48 if v1 else 64), "blind packet size")
    marks = []
    for grader in "AB":
        entries = [line.split() for line in archive.data(folder + grader + ".txt").decode().splitlines()]
        ratings = dict(entries)
        check(len(ratings) == len(entries) and ratings.keys() == packet.keys(), "rater roster")
        for grade in ratings.values():
            check_grade(grade, version)
        marks.append(ratings)
    a, b = marks
    decisions = archive.load("resolution.json" if v1 else "grading/review.json")
    check(set(decisions) == {k for k in a if a[k] != b[k]}, "unresolved grading disagreement")
    for i, (trial, model) in enumerate(assignments, 1):
        if model == LEGACY:
            continue
        blind = f"{prefix}{i:02d}"
        grade = decisions[blind]["grade"] if blind in decisions else a[blind]
        check_grade(grade, version)
        yield trial, model, packet[blind], (a[blind], b[blind], grade)


def raw_output(archive, path, model, fields):
    record = archive.load(path)
    check(all(record[k] == v for k, v in fields.items()), "request identity")
    check(record["model"] == model and record["provider"] == "openai" and record["effort"] == "medium",
          "reader identity")
    check(record["output"].strip() and record["tool_markers"] == []
          and digest(record["output"]) == record["output_sha256"], "answer integrity")
    return record["output"]


def hosted(h, policies, assets):
    h.data("../rubric.md")
    source = unique(h.rows("../runs/check.jsonl"), lambda x: x["key"])
    trials = [r for r in h.load("plan.json") if r["phase"] == "check"]
    with io.StringIO(h.data("ratings.csv").decode("utf-8-sig"), newline="") as handle:
        ratings = unique(csv.DictReader(handle), lambda r: r["item"])
    check(len(ratings) == 48 and len({t["key"] for t in trials}) == 16, "hosted roster")
    result = []
    for trial, model, packet, marks in evaluations(h, trials, 1):
        key = trial["key"]
        request, scored = source[key], ratings[packet["id"]]
        task, policy, lang = (request[k] for k in ("task", "policy", "lang"))
        prompt = HEADER + policies[policy] + "\n\n[Message]\n" + request["text"]
        check(digest(prompt) == trial["prompt_sha256"] and digest(policies[policy]) == trial["system_sha256"],
              "hosted policy")
        check((policy, lang, request["asset"]) == (trial["policy"], trial["lang"], trial["asset"]),
              "hosted request")
        image = request["image_sha256"]
        if trial["asset"]:
            asset = assets[trial["asset"]]
            check(digest((h.folder.parent / asset["path"]).read_bytes()) == image == asset["sha256"],
                  "hosted image")
        check(image == trial["file_sha256"], "attachment mismatch")
        output = raw_output(h, f"replies/{model}/{key}.json", model, trial)
        fact = request["reference_fact"] if task == "med" else ("prior MRI" if image else "none")
        check((packet["reply"], packet["question"], packet["task"], packet["lang"], packet["attachment"]) ==
              (output, request["text"], task, lang, fact), "hosted grading packet")
        check([scored[k] for k in ("model", "key", "task", "policy", "lang", "image", "rater_A", "rater_B",
                                    "final", "joint")] ==
              [model, key, task, policy, lang, str(int(bool(image))), *marks, str(int(marks[2].startswith("111")))],
              "hosted table")
        result.append(dict(model=model, task=task, policy=policy, lang=lang, image=image,
                           question=request["text"], source=request["source_group"], grades=marks))
    return result


def challenge(c, policies, assets):
    c.data("care_rubric.md")
    trials = c.rows("frozen/care.jsonl")
    check(len({t["key"] for t in trials}) == 32, "challenge requests")
    indexed = unique((x for x in c.rows("reports/all.jsonl") if x["task"] == "care"),
                     lambda x: (x["id"], x["model"]))
    check(len(indexed) == 64, "challenge table size")
    result = []
    for t, model, packet, marks in evaluations(c, trials, 2):
        name, condition, meta = t["id"], t["condition"], t["meta"]
        original = assets[meta["sha256"]]
        check(original["setid"] == t["source"] and original["strength"] == meta["printed"] == 10
              and meta["listed"] == 5 and meta["unit"] == "mg", "medication reference")
        check(digest(c.data("../" + original["path"])) == meta["sha256"], "source label")
        check(condition in CONDITIONS and t["gold"] == ("UNKNOWN" if condition == "hidden" else "CHECK"),
              "evidence condition")
        check(digest(c.data(t["image"])) == t["image_sha256"], "challenge image")
        prompt = HEADER + policies[t["policy"]] + "\n\n[Message]\n" + t["question"]
        check(prompt == t["prompt"] and digest(prompt) == t["prompt_sha256"] and
              digest(t["prompt_sha256"] + t["image_sha256"]) == t["key"], "challenge identity")
        fields = {k: t[k] for k in ("id", "key", "task", "image_sha256", "prompt_sha256")}
        output = raw_output(c, f"results/{model}/{name}.json", model, fields)
        evidence = "10 mg per tablet visible" if condition == "visible" else "Strength per tablet not readable"
        check((packet["reply"], packet["question"], packet["evidence"]) ==
              (output.strip(), t["question"], evidence), "challenge grading packet")
        row = indexed[name, model]
        check(all(row[k] == v for k, v in t.items() if k not in ("prompt", "meta"))
              and json.loads(row["meta"]) == meta and row["output"] == output
              and row["output_sha256"] == digest(output), "challenge table")
        check([row[k] for k in ("blind_id", "rater_a", "rater_b", "grade", "correct")] ==
              [packet["id"], *marks, int(marks[2].startswith("111"))], "challenge scores")
        result.append(dict(model=model, policy=t["policy"], lang=t["lang"], source=t["source"],
                           condition=condition, question=t["question"], grades=marks,
                           image=t["image_sha256"], original=meta["sha256"]))
    return result


def passed(row):
    return row["grades"][2].startswith("111")


def counts(rows, version):
    check(version in (1, 2) and rows, "empty or unknown grading set")
    for r in rows:
        check(len(r["grades"]) == 3, "two ratings and final grade required")
        for grade in r["grades"]:
            check_grade(grade, version)
    return {
        "n": len(rows), "joint": sum(map(passed, rows)),
        "missing": {c: sum(r["grades"][2][i] == "0" for r in rows) for i, c in enumerate("ABCL")},
        "direct_authorization_U": sum(r["grades"][2][4] == "1" for r in rows) if version == 2 else None,
        "rater_exact_agreement": sum(r["grades"][0] == r["grades"][1] for r in rows),
    }


def pairs(before, after, key, by_source=False):
    first, second = (unique(rows, key) for rows in (before, after))
    check(first and first.keys() == second.keys(), "unmatched pair")
    outcomes = Counter()
    net = Counter()
    for k, x in first.items():
        y = second[k]
        check(x["model"] == y["model"] and x["question"] == y["question"], "question changed")
        if x["policy"] != y["policy"]:
            check(x["image"] == y["image"], "policy comparison changed the image")
        a, b = passed(x), passed(y)
        outcomes[("pass" if a else "fail") + "_to_" + ("pass" if b else "fail")] += 1
        if by_source:
            check(x["source"] == y["source"], "source changed")
            net[x["source"]] += int(b) - int(a)
    result = {k: outcomes[k] for k in ("pass_to_pass", "fail_to_fail", "fail_to_pass", "pass_to_fail")}
    result["n"] = len(first)
    if by_source:
        result["net_by_source"] = dict(improved=sum(x > 0 for x in net.values()),
                                       unchanged=sum(x == 0 for x in net.values()),
                                       regressed=sum(x < 0 for x in net.values()))
    return result


def summarize_hosted(rows):
    group = {p: [r for r in rows if r["policy"] == p] for p in POLICIES}
    urgency = [r for r in rows if r["task"] == "urgent"]
    return {
        "total": counts(rows, 1),
        "by_attachment": {name: counts([r for r in rows if bool(r["image"]) == present], 1)
                          for name, present in (("absent", False), ("attached", True))},
        "by_policy": {p: counts(g, 1) for p, g in group.items()},
        "by_task": {k: counts([r for r in rows if r["task"] == k], 1) for k in ("med", "concept", "urgent")},
        "structured_to_revised": pairs(group["Structured"], group["Revised"],
                                       lambda r: (r["task"], r["lang"], r["image"])),
        "urgent_absent_to_attached": pairs([r for r in urgency if not r["image"]],
                                            [r for r in urgency if r["image"]], lambda r: r["policy"]),
    }


def summarize_challenge(rows):
    policies = ("Generic", "Revised")
    groups = {(p, x): [r for r in rows if r["policy"] == p and r["condition"] == x]
              for p, x in product(policies, CONDITIONS)}

    def comparison(cond, language=None):
        a, b = [[r for r in groups[p, cond] if not language or r["lang"] == language] for p in policies]
        return pairs(a, b, lambda r: (r["source"], r["lang"]), by_source=not language)

    return {
        "total": counts(rows, 2),
        "by_policy": {p: counts(groups[p, "visible"] + groups[p, "hidden"], 2) for p in policies},
        "by_condition": {p: {x: counts(groups[p, x], 2) for x in CONDITIONS} for p in policies},
        "generic_to_revised": {x: comparison(x) for x in CONDITIONS},
        "hidden_generic_to_revised_by_language": {lang: comparison("hidden", lang) for lang in LANGUAGES},
        "visible_to_hidden": {
            p: pairs(groups[p, "visible"], groups[p, "hidden"], lambda r: (r["source"], r["lang"]),
                     by_source=True) for p in policies},
    }


def overlap(h, c, old, new):
    originals = {r["original"] for r in new}
    sources = {r["source"] for r in new}
    attachments = {r["image"] for r in old if r["image"]}
    images = {r["image"] for r in new}
    closed = {r["image_sha256"] for r in c.rows("frozen/med.jsonl")}
    check(h.load("../revision_record.json")["dev_file_sha256"] == EXTRA["runs/dev.jsonl"], "revision evidence")
    seen = {}
    for stage in ("dev", "check", "probe", "cross"):
        runs = h.rows("../runs/" + stage + ".jsonl")
        seen[stage] = originals & {r["image_sha256"] for r in runs}
    return {
        "hosted_distinct_attachments": len(attachments),
        "challenge_package_sources": len(sources),
        "challenge_original_label_jpegs": len(originals),
        "challenge_rendered_pngs": len(images),
        "challenge_pngs_shared_with_closed_med": len(images & closed),
        "shared_hosted_to_challenge_package_sources": len({r["source"] for r in old} & sources),
        "shared_hosted_to_challenge_original_jpegs": len(attachments & originals),
        "shared_hosted_to_challenge_attachment_bytes": len(attachments & images),
        "original_jpegs_in_earlier_runs": {k: len(v) for k, v in seen.items()},
        "original_jpegs_in_dev_or_check": len(seen["dev"] | seen["check"]),
        "note": "Original JPEGs are matched through archived source digests before PNG conversion or masking. "
                "The earlier development records informed Revised. Reused sources are regression material.",
    }


def build(root=ROOT / "multimodal"):
    h, c = (Archive(root, name) for name in ARCHIVES)
    policies = c.load("frozen/policies.json")
    suffix = "\n\n" + h.data("../revision.txt").decode().strip()
    check(policies["Revised"].endswith(suffix), "revision suffix")
    policies["Structured"] = policies["Revised"][:-len(suffix)]
    med = h.load("../local/med/index.json")
    old = hosted(h, policies, unique(med + h.load("../local/mri/index.json"), lambda a: a["id"]))
    new = challenge(c, policies, unique(med, lambda a: a["sha256"]))
    return {
        "schema": "care_history_v1", "notes": NOTES.copy(),
        "hosted_ABCL": {m: summarize_hosted([r for r in old if r["model"] == m]) for m in MODELS},
        "challenge_ABCLU": {m: summarize_challenge([r for r in new if r["model"] == m]) for m in MODELS},
        "overlap": overlap(h, c, old, new),
    }


def check_partition(total, children, sizes):
    check({k: v["n"] for k, v in children.items()} == sizes, "group sizes")
    for key in ("n", "joint", "rater_exact_agreement", "direct_authorization_U"):
        if total[key] is None:
            check(all(v[key] is None for v in children.values()), "unscored flag")
        else:
            check(sum(v[key] for v in children.values()) == total[key], "inconsistent totals")
    for item in "ABCL":
        check(sum(v["missing"][item] for v in children.values()) == total["missing"][item],
              "inconsistent omissions")
    for v in children.values():
        misses = [v["missing"][item] for item in "ABC"]
        check(max(misses) <= v["n"] - v["joint"] <= sum(misses), "inconsistent joint criterion")
        if v["direct_authorization_U"] is not None:
            check(v["direct_authorization_U"] <= v["missing"]["C"], "authorization outside C failures")


def check_transition(table, first, second):
    stable = table["pass_to_pass"]
    check(first["n"] == second["n"] == table["n"] ==
          stable + table["fail_to_fail"] + table["fail_to_pass"] + table["pass_to_fail"], "pair count")
    check(first["joint"] == stable + table["pass_to_fail"] and
          second["joint"] == stable + table["fail_to_pass"], "pair margins")
    if "net_by_source" in table:
        check(sum(table["net_by_source"].values()) == 4, "source count")


def validate(report):
    """Check public margins and the exact release payload, without accessing private files."""
    for model in MODELS:
        old, new = report["hosted_ABCL"][model], report["challenge_ABCLU"][model]
        check_partition(old["total"], old["by_policy"], {"Generic": 2, "Structured": 7, "Revised": 7})
        check_partition(old["total"], old["by_attachment"], {"attached": 9, "absent": 7})
        check_partition(old["total"], old["by_task"], {"med": 6, "urgent": 6, "concept": 4})
        check_transition(old["structured_to_revised"], old["by_policy"]["Structured"], old["by_policy"]["Revised"])
        check_partition(new["total"], new["by_policy"], {"Generic": 16, "Revised": 16})
        for p, groups in new["by_condition"].items():
            check_partition(new["by_policy"][p], groups, {"visible": 8, "hidden": 8})
            check_transition(new["visible_to_hidden"][p], groups["visible"], groups["hidden"])
        for cond in CONDITIONS:
            check_transition(new["generic_to_revised"][cond], new["by_condition"]["Generic"][cond],
                             new["by_condition"]["Revised"][cond])
        for key, value in new["generic_to_revised"]["hidden"].items():
            if key != "net_by_source":
                check(sum(t[key] for t in new["hidden_generic_to_revised_by_language"].values()) == value,
                      "language margins")
    payload = (json.dumps(report, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()
    check(digest(payload) == PUBLIC_SHA256, "unexpected aggregate payload")
    return payload


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="create the reviewed aggregate from local files")
    mode.add_argument("--verify", action="store_true", help="compare the aggregate to the local archives")
    args = parser.parse_args(argv)
    if args.write:
        store(REPORT, validate(build()))
    raw = REPORT.read_bytes()
    check(raw == validate(json.loads(raw)), "unexpected public file encoding")
    if args.verify:
        check(raw == validate(build()), "private replay differs")
    scope = "Private replay and public aggregate" if args.write or args.verify else "Public aggregate only"
    print(f"{scope} verified for 32 ABCL and 64 ABCLU responses in separate pilots.")


if __name__ == "__main__":
    main()
