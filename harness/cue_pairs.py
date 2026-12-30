"""Select test pairs and render unlabeled PNGs with the original pipeline."""

from collections import Counter

from .core import ROOT, check, digest, dumps, save
from .data import build, choose, screen
from .data import catalog as train_catalog
from .external_data import acquire, catalog

HOME = ROOT / "evidence05"
RULE = (
    "Near as in experiment 03, with the direction balance optimized in the new cohort. "
    "Far uses the same larger slice and the highest eligible smaller area at gap >=60% "
    "(then smallest z). Both areas >=10 mm2; difference >=2 native pixels."
)


def far(r, pair):
    c = r["label1_counts"]
    anchor = max(pair, key=c.__getitem__)
    ok = [
        z
        for z, n in enumerate(c)
        if n * r["pixel_mm2"] >= 10 and c[anchor] - n >= 2 and 5 * n <= 2 * c[anchor]
    ]
    if ok:
        return tuple(sorted((anchor, min(ok, key=lambda z: (-c[z], z)))))


def make(root=HOME):
    test = catalog(root, verify=True)
    train = train_catalog()[1]
    check(
        not {s.split("/")[-1] for s in test}.intersection(
            s.split("/")[-1] for s in train
        ),
        "overlapping source IDs",
    )
    check(
        not {x for p in test.values() for x in p[1::2]}.intersection(
            x for p in train.values() for x in p[1::2]
        ),
        "overlapping source hashes",
    )
    eligible, excluded, unpaired = [], {}, []
    for s, pins in test.items():
        paths = [
            root / "raw" / f"{acquire(root, pins[i : i + 2], False)['id']}.nii.gz"
            for i in (0, 2)
        ]
        try:
            r = screen(s, pins, *paths, extension=True)
        except ValueError as exc:
            if str(exc).startswith((s + ": corner mismatch", s + ": index mismatch")):
                excluded[s] = str(exc)
                continue
            raise
        if not r["eligible"]:
            excluded[s] = "no eligible near pair"
            continue
        r.update(
            site=s.split("/")[1], source_directory=s, scanner=s[5:].rsplit("/", 1)[0]
        )
        eligible.append(r)
    rows, scanners = [], Counter()
    for i, (r, pair) in enumerate(zip(eligible, choose(eligible), strict=True)):
        s = r["subject"]
        flair = root / "raw" / f"{test[s][0]}.nii.gz"
        for gap, zs in (("near", pair), ("far", far(r, pair))):
            if not zs:
                unpaired.append(s)
                continue
            scanners[r["scanner"], gap] += 1
            for item in build(root, f"test{i:03}_{gap}", r, flair, zs):
                if item["lang"] == "en":
                    m = item["meta"]
                    m["selection"] = RULE
                    rows.append(
                        {
                            "subject": s,
                            "scanner": r["scanner"],
                            "gap": gap,
                            "order": item["condition"],
                            "image": item["image"],
                            "sha": m["sha256"],
                            "gold": item["gold"],
                            "meta": m,
                        }
                    )
    check(len({r["sha"] for r in rows}) == len(rows), "duplicate stimulus")
    flow = {
        "screened": len(test),
        "excluded": excluded,
        "near_only": unpaired,
        "near": len(eligible),
        "far": len(eligible) - len(unpaired),
        "views": len(rows),
        "scanners": {
            s: {g: scanners[s, g] for g in ("near", "far")}
            for s in sorted({r["scanner"] for r in rows})
        },
        "manifest_sha256": digest(dumps(rows)),
    }
    save(root / "views.json", rows)
    save(root / "flow.json", flow)
    print(flow)


if __name__ == "__main__":
    make()
