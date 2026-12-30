"""Build the private, offline paired review. Never publish the generated page."""

import json
from pathlib import Path

from .viewer import _png


def render(rows, root) -> str:
    """Group model outputs by question, embedding one input and optional mask per image."""
    root = Path(root).resolve()
    questions, images = {}, {}
    fields = ("id", "block", "condition", "image", "gold", "left_mm2", "right_mm2")
    for row in rows:
        q = {k: row[k] for k in fields}
        key, image = q["id"], q["image"]
        entry, models = questions.setdefault(key, (q, {}))
        if entry != q or row["model"] in models:
            raise ValueError(f"Duplicate model or mismatched question: {key}")
        if image not in images:
            path = Path(image)
            if path.parent != Path("images"):
                raise ValueError("Expected a PNG in images/")
            overlay = root / "overlays" / path.name
            images[image] = [
                _png(root, root / path),
                _png(root, overlay) if overlay.is_file() else None,
            ]
        models[row["model"]] = {}
        for name, arm in row["arms"].items():
            if arm["keep"] is not None and type(arm["keep"]) is not bool:
                raise ValueError(f"Expected a boolean or null keep flag: {key}/{name}")
            if arm["weight"] is not None and not 0 <= arm["weight"] <= 1:
                raise ValueError(f"Invalid expected weight: {key}/{name}")
            models[row["model"]][name] = {k: arm[k] for k in ("pred", "score", "keep", "weight")}

    data = [[dict(q, models=models) for q, models in questions.values()], images]
    payload = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    template = Path(__file__).with_name("paired.html.in").read_text(encoding="utf-8")
    return template.replace("__PAIRED_DATA__", payload.replace("<", "\\u003c"))
