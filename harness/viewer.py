"""Build a private, self-contained WMH review page. Never publish its output."""

import base64
import json
from pathlib import Path


def _png(root, path):
    path = path.resolve()
    if not path.is_relative_to(root) or path.suffix.lower() != ".png":
        raise ValueError("Expected a local PNG inside the dataset directory")
    data = path.read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError(f"Invalid PNG: {path.name}")
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def render(items, rows, root) -> str:
    """Embed only the review fields and one copy of each paired image."""
    root = Path(root).resolve()
    images, questions = {}, {}
    observers = {
        a["block"]: a for a in json.loads((root / "observer_checks.json").read_text())["subjects"]
    }
    flags = json.loads((root / "diagnostics.json").read_text())
    proxy_path = root / "private" / "salience.json"
    proxies = json.loads(proxy_path.read_text()) if proxy_path.is_file() else {}
    fields = ("left_z", "right_z", "left_mm2", "right_mm2", "gap")
    for item in items:
        key = item["id"]
        if key in questions:
            raise ValueError(f"Duplicate question: {key}")
        image = item["image"]
        if image not in images:
            overlay = root / "overlays" / Path(image).name
            images[image] = [
                _png(root, root / image),
                _png(root, overlay) if overlay.is_file() else None,
            ]
        q = {k: item[k] for k in ("id", "block", "condition", "lang", "question", "gold")}
        q.update({k: item["meta"][k] for k in fields})
        q.update(image=image, rows=[], split=None)
        a = observers[q["block"]]
        q["observers"] = {}
        for obs in ("o3", "o4"):
            v = a[obs]
            pair = [v["left_pixels"], v["right_pixels"]]
            q["observers"][obs] = pair if q["condition"] == "ab" else pair[::-1]
        q["stratum"] = flags[q["block"]]["annotation"]
        q["display_flip"] = flags[q["block"]]["display_flip"]
        if proxies:
            side_map = {"LEFT": "RIGHT", "RIGHT": "LEFT", "TIE": "TIE"}
            q["proxies"] = {
                k: v if q["condition"] == "ab" else side_map[v]
                for k, v in proxies[q["block"]].items()
            }
        questions[key] = q

    seen = set()
    for row in rows:
        q = questions[row["id"]]
        if any(q[k] != row[k] for k in ("gold", "block", "condition", "lang")):
            raise ValueError(f"Question mismatch: {q['id']}")
        if q["split"] not in (None, row["split"]):
            raise ValueError(f"Conflicting split: {q['id']}")
        key = (q["id"], row["model"], row["method"])
        if key in seen:
            raise ValueError(f"Duplicate prediction: {key}")
        seen.add(key)
        q["split"] = row["split"]
        q["rows"].append({k: row[k] for k in ("model", "method", "pred", "kind")})

    payload = json.dumps(
        [list(questions.values()), images],
        ensure_ascii=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    template = Path(__file__).with_name("viewer.html.in").read_text(encoding="utf-8")
    return template.replace("__WMH_DATA__", payload.replace("<", "\\u003c"))
