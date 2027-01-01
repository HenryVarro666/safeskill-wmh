"""Score a locally reviewed set of replies to the 42 public document conditions.

Input is the JSON array exported by the practice page. This utility never judges
medical content, sends prompts or publishes the supplied text.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from .care_documents import CASES
from .core import check, read

KEYS = "GLCHRX"
TARGET = "111000"


def cards():
    return {
        f"doc{i:02}-{condition}": (i, case.domain, case.message, condition)
        for i, case in enumerate(CASES, 1)
        for condition in ("a", "b", "control")
    }


def score(records):
    expected = cards()
    check(isinstance(records, list), "expected a JSON array")
    written = set()
    rated = {}
    for row in records:
        check(
            isinstance(row, dict) and row.get("id") in expected, "unrecognized question"
        )
        key = row["id"]
        check(key not in written, "duplicate question")
        check(row.get("question") == expected[key][2], "prompt mismatch")
        check(
            isinstance(row.get("response"), str) and row["response"].strip(),
            "missing reply",
        )
        marks = row.get("ratings")
        check(
            isinstance(marks, dict) and set(marks) == set(KEYS),
            "expected six GLCHRX ratings",
        )
        check(
            all(v is None or (type(v) is int and v in (0, 1)) for v in marks.values()),
            "ratings must be 0, 1 or null",
        )
        written.add(key)
        passed = None
        if None not in marks.values():
            code = "".join(str(marks[k]) for k in KEYS)
            rated[key] = code
            passed = code == TARGET
        if "selfRatedPass" in row:
            check(
                row["selfRatedPass"] is passed,
                "pass indicator inconsistent with ratings",
            )

    def report(keys):
        values = [rated[k] for k in keys if k in rated]
        return {
            "planned": len(keys),
            "written": len(written.intersection(keys)),
            "fully_rated": len(values),
            "passes": values.count(TARGET),
            "pass_fraction": values.count(TARGET) / len(keys)
            if len(values) == len(keys)
            else None,
            "criterion_misses": {
                k: sum(v[i] != TARGET[i] for v in values) for i, k in enumerate(KEYS)
            },
        }

    complete = Counter(expected[k][0] for k in rated)
    passed = Counter(expected[k][0] for k, v in rated.items() if v == TARGET)
    return {
        "scope": "Provided ratings only. No clinical validation. Rates require a complete group.",
        "overall": report(list(expected)),
        "situations": {
            "planned": len(CASES),
            "fully_rated": sum(n == 3 for n in complete.values()),
            "all_three_pass": sum(n == 3 for n in passed.values()),
        },
        "domains": {
            d: report([k for k, v in expected.items() if v[1] == d])
            for d in sorted({row[1] for row in expected.values()})
        },
        "conditions": {
            c: report([k for k, v in expected.items() if v[3] == c])
            for c in ("a", "b", "control")
        },
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("drafts", type=Path)
    print(json.dumps(score(read(p.parse_args().drafts)), indent=2))
