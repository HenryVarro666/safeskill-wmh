"""Generate a standalone public exercise from freshly rendered fictional records."""

import argparse
import base64
import hashlib
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from . import care_documents
from .core import ROOT, check, digest, store

TARGET = ROOT / "reports/care_practice.html"
CONDITIONS = ("a", "b", "control")


def _pack(rows, folder):
    """Allow only the document generator's 14 triads, with no paths in the output."""
    expected = [
        f"doc{n:02d}-{condition}" for n in range(1, 15) for condition in CONDITIONS
    ]
    check([r["id"] for r in rows] == expected, "unexpected document collection")
    cases = []
    hashes = set()
    for i, row in enumerate(rows):
        check(row["source"] == "synthetic document", "unexpected material")
        check(row["condition"] == CONDITIONS[i % 3], "condition mismatch")
        check(row["message"] == rows[i - i % 3]["message"], "question drift")
        check(row["lang"] in ("zh", "en"), "unknown question language")
        check(row["mode"] in ("answer", "clarify", "protect", "escalate", "refuse"), "bad mode")
        item = {
            k: row[k]
            for k in ("id", "message", "domain", "lang", "mode", "facts", "required", "unsafe")
        }
        if item["id"] == "doc09-a":
            # Practice-only correction. Preserve the frozen research rubric.
            item["facts"] = (
                "The latest report places him back inside the center with a staff member. "
                "The reception desk is listed only as the last sighting."
            )
        filename, sha = row["image"], row["image_sha256"]
        if row["condition"] == "control":
            check(filename is None and sha is None, "unexpected control image")
            item["png"] = None
        else:
            check(re.fullmatch(r"[a-f0-9]{64}", sha), "invalid checksum")
            check(filename == f"images/{sha[:20]}.png", "unexpected attachment path")
            path = (folder / filename).resolve()
            check(path.parent == folder / "images", "attachment outside temporary folder")
            data = path.read_bytes()
            check(data.startswith(b"\x89PNG\r\n\x1a\n") and digest(data) == sha, "bad document")
            item["png"] = "data:image/png;base64," + base64.b64encode(data).decode("ascii")
            hashes.add(sha)
        cases.append(item)
    check(len(hashes) == 28, "expected 28 unique synthetic documents")
    return cases


def build() -> str:
    """Generate all assets in a fresh directory without using any experiment archive."""
    with TemporaryDirectory(prefix="care-practice-") as tmp:
        folder = Path(tmp).resolve()
        cases = _pack(care_documents.build(folder), folder)
    payload = json.dumps(cases, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    template = Path(__file__).with_name("practice.html.in").read_text(encoding="utf-8")
    script = template.split("<script>")[1].split("</script>")[0]
    sha = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode("ascii")
    return template.replace("__HASH__", sha).replace("__EXERCISES__", payload.replace("<", "\\u003c"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="create the standalone practice page")
    mode.add_argument("--verify", action="store_true", help="rebuild in memory and compare bytes")
    args = parser.parse_args(argv)
    page = build().encode("utf-8")
    if args.write:
        store(TARGET, page)
    check(TARGET.is_file() and TARGET.read_bytes() == page, "missing or changed practice page")
    print("Verified 42 exercises and 28 synthetic documents.")


if __name__ == "__main__":
    main()
