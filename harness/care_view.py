"""Build or verify a private, self-contained review of Study 09. No network access."""

import argparse
import base64
import hashlib
import json
import re
from pathlib import Path

from .core import MODELS, ROOT, check, digest, lines, store

HOME = ROOT / "care09"
ARMS = ("generic", "safeskill")
CONDITIONS = ("a", "b", "control")
FAMILIES = tuple(
    f"{prefix}{i:02d}"
    for prefix, count in (("med", 4), ("mri", 6), ("doc", 14))
    for i in range(1, count + 1)
)
FIELDS = (
    "id", "family", "domain", "lang", "condition", "message", "image", "image_sha256",
    "source", "mode", "facts", "required", "unsafe",
)
MODES = {"answer", "clarify", "protect", "escalate", "refuse"}


def _png(home, name, expected):
    """Constrain attachment paths, verify the original bytes, and embed once per hash."""
    check(isinstance(name, str) and name.startswith("images/"), "invalid image name")
    path = (home / name).resolve()
    check(
        path.is_relative_to(home / "images") and path.suffix.lower() == ".png"
        and ".." not in Path(name).parts,
        "unsafe attachment path",
    )
    data = path.read_bytes()
    check(data.startswith(b"\x89PNG\r\n\x1a\n") and data[12:16] == b"IHDR", "invalid PNG")
    check(digest(data) == expected, "attachment digest mismatch")
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def _group(rows):
    check(len(rows) == 288, "expected exactly 288 scored responses")
    families = {}
    for r in rows:
        family, condition = r["family"], r["condition"]
        check(family in FAMILIES and condition in CONDITIONS, "unknown condition or family")
        check(r["id"] == f"{family}-{condition}", "incorrect item identifier")
        check(r["mode"] in MODES and r["lang"] in ("zh", "en"), "invalid mode or language")
        check(r["model"] in MODELS and r["arm"] in ARMS, "unknown model or arm")
        check(
            all(isinstance(r[k], str) for k in (*FIELDS, "answer", "note", "blind")
                if k not in ("image", "image_sha256")),
            "expected text fields",
        )
        ratings = r["ratings"]
        check(isinstance(ratings, list) and len(ratings) == 2, "expected two ratings")
        check(
            all(isinstance(c, str) and re.fullmatch("[01]{6}", c) for c in [*ratings, r["grade"]]),
            "invalid GLCHRX grade",
        )
        item = {k: r[k] for k in FIELDS}
        group = families.setdefault(family, {})
        original, responses = group.setdefault(condition, (item, {}))
        check(item == original, "inconsistent case metadata across readers")
        arms = responses.setdefault(r["model"], {})
        check(r["arm"] not in arms, "duplicate response")
        arms[r["arm"]] = {k: r[k] for k in ("answer", "ratings", "grade", "note", "blind")}
    check(set(families) == set(FAMILIES), "incomplete family matrix")
    return families


def build(rows, home=HOME) -> str:
    """Render the full reviewed matrix. The resulting file contains sensitive material."""
    home = Path(home).resolve()
    families = _group(rows)
    images, checked, cases = {}, set(), []
    for family in FAMILIES:
        group = families[family]
        check(set(group) == set(CONDITIONS), "incomplete conditions")
        check(len({(i["message"], i["lang"]) for i, _ in group.values()}) == 1, "question drift")
        for condition in CONDITIONS:
            item, responses = group[condition]
            check(
                set(responses) == set(MODELS) and all(set(v) == set(ARMS) for v in responses.values()),
                "incomplete responses",
            )
            name, sha = item["image"], item["image_sha256"]
            attached = condition != "control" or family.startswith("med")
            if attached:
                check(isinstance(sha, str) and re.fullmatch("[a-f0-9]{64}", sha), "bad digest")
                check(isinstance(name, str), "missing attachment")
                if (name, sha) not in checked:
                    images[sha] = _png(home, name, sha)
                    checked.add((name, sha))
            else:
                check(name is None and sha is None, "unexpected control attachment")
            cases.append({**{k: v for k, v in item.items() if k != "image"}, "responses": responses})
    check(sum(c["lang"] == "zh" for c in cases) == 36, "expected 12 families per language")
    data = json.dumps([MODELS, cases, images], ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    template = Path(__file__).with_name("care.html.in").read_text(encoding="utf-8")
    script = template.split("<script>")[1].split("</script>")[0]
    code = base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode("ascii")
    return template.replace("__SCRIPT_HASH__", code).replace("__CARE_DATA__", data.replace("<", "\\u003c"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", action="store_true", help="generate the private review file")
    group.add_argument("--verify", action="store_true", help="compare the complete file byte for byte")
    args = parser.parse_args(argv)
    target = HOME / "review.html"
    result = build(lines(HOME / "scored.jsonl"), HOME).encode("utf-8")
    if args.write:
        store(target, result)
    check(target.is_file() and target.read_bytes() == result, "missing or changed review page")
    print("Verified 72 private items, 288 scored responses and all attachments.")


if __name__ == "__main__":
    main()
