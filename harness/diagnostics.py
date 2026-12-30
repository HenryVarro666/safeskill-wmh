"""Image and annotation sensitivity checks. No model calls and no policy editing."""

from collections import Counter

from .core import WORK, check, items, read, save
from .metrics import summarize


def features():
    from pathlib import Path

    from PIL import Image

    annotations = {r["block"]: r for r in read(WORK / "observer_checks.json")["subjects"]}
    blocks = {}
    for r in items():
        if (r["condition"], r["lang"]) != ("ab", "en"):
            continue
        a = annotations[r["block"]]
        m = r["meta"]
        check(
            (a["left_z"], a["right_z"], a["gold"]) == (m["left_z"], m["right_z"], r["gold"]),
            "unmatched observer data",
        )
        other = [a[t]["direction"] for t in ("o3", "o4")]
        check(all(x in ("LEFT", "RIGHT", "TIE") for x in other), "observer direction")
        with Image.open(WORK / "overlays" / Path(r["image"]).name) as overlay:
            check(overlay.size == (768, 384), "overlay dimensions")
            alpha = overlay.getchannel("A")
            left, right = [
                384 * 384 - alpha.crop((x, 0, x + 384, 384)).histogram()[0] for x in (0, 384)
            ]
        displayed = "TIE" if left == right else "LEFT" if left > right else "RIGHT"
        if all(x == r["gold"] for x in other):
            status = "all_agree"
        elif other[0] == other[1] and "TIE" not in other:
            status = "both_opposite"
        elif "TIE" in other:
            status = "any_tie"
        else:
            status = "one_opposite"
        blocks[r["block"]] = {
            "annotation": status,
            "geometry": m["corner_error_mm"] >= 0.01,
            "display_flip": displayed != r["gold"],
            "site": m["site"],
            "gap": m["gap"],
            "gap_bin": "le5"
            if m["gap"] <= 0.05
            else "gt5_le10"
            if m["gap"] <= 0.10
            else "gt10_le15",
        }
    check(len(blocks) == len(annotations) == 60, "missing observer comparison")
    save(WORK / "diagnostics.json", blocks)
    return blocks


def strata(rows, blocks):
    result = {}

    def subset(key, condition):
        part = [r for r in rows if condition(blocks[r["block"]])]
        if not part:
            result[key] = None
            return
        s = summarize(part)
        result[key] = {
            field: s[field]
            for field in (
                "n_blocks",
                "n",
                "correct",
                "wrong",
                "unknown",
                "invalid",
                "coverage",
                "accuracy",
                "risk",
                "utility",
            )
        }

    for attr in ("annotation", "gap_bin", "site"):
        for v in sorted({x[attr] for x in blocks.values()}):
            subset(v, lambda d, attr=attr, v=v: d[attr] == v)
    subset("any_disagreement", lambda d: d["annotation"] != "all_agree")
    subset("original_geometry", lambda d: not d["geometry"])
    subset("display_preserved", lambda d: not d["display_flip"])
    subset("both_checks", lambda d: not d["geometry"] and not d["display_flip"])
    per_block = {}
    for r in rows:
        c = per_block.setdefault(r["block"], Counter())
        c[
            "correct"
            if r["pred"] == r["gold"]
            else "wrong"
            if r["pred"] in ("LEFT", "RIGHT")
            else "other"
        ] += 1
    result["four_wrong"] = sum(c["wrong"] == 4 for c in per_block.values())
    result["four_wrong_despite_agreement"] = sum(
        c["wrong"] == 4 and blocks[k]["annotation"] == "all_agree" for k, c in per_block.items()
    )
    result["two_orders_and_languages_all_abstained"] = sum(
        c["other"] == 4 for c in per_block.values()
    )
    return result


if __name__ == "__main__":
    print("Reference strata:", Counter(v["annotation"] for v in features().values()))
