"""Render or verify Study 08's public SVG using only its aggregate report."""

import argparse
from html import escape
from math import ceil, isclose

from .core import MODELS, ROOT, check, read

SOURCE = ROOT / "reports/context_results.json"
TARGET = ROOT / "reports/context_risk.svg"
INK = "#142f46"
MUTED = "#455d71"
TEAL = "#006c60"
GRID = "#d5e1e9"
ARMS = ("baseline", "challenger", "targets_only")
MASS = ("baseline_kept", "prior_kept", "context_kept", "targets_only_kept")


def _extract(report, model):
    site = report["site"][model]
    c = site["methods"]["challenger"]
    n, retained = site["n"], site["retained"]
    check(n == site["subjects"] and n > 0 and retained == 0.75 * n, "invalid site quota")
    risks = (site["baseline_risk"], c["risk"], site["methods"]["targets_only"]["risk"])
    for name, risk in zip(ARMS, risks):
        point = site["curve"]["75"][name]
        check(0 <= risk <= 1 and point["coverage"] == 0.75, "invalid risk or coverage")
        check(point["retained"] == retained, "inconsistent quota")
        check(isclose(point["risk"], risk, abs_tol=1e-12), "inconsistent curve")
        check(isclose(point["errors"], risk * retained, abs_tol=1e-12), "inconsistent errors")
    delta, low, high = c["delta"], c["ci97_5_low"], c["ci97_5_high"]
    check(isclose(delta, risks[1] - risks[0], abs_tol=1e-12), "inconsistent risk difference")
    check(-1 <= low <= high <= 1 and c["draws"] > 0, "invalid interval")
    udes = report["udes"][model]
    hard = report["hard16"][model]
    check(udes["subjects"] == udes["n"] == 112 and udes["retained"] == 84, "UDES2 quota")
    check(hard["n"] == 16, "UDES2 diagnostic subset")
    counts = tuple(hard[key] for key in MASS)
    check(all(0 <= x <= hard["n"] for x in counts), "invalid retained count")
    return (n, retained, c["draws"]), risks, (delta, low, high), counts


def _pp(value):
    if abs(value) < 1e-12:
        return "0.00"
    if abs(value) < 0.00005:
        return "≈0 (+)" if value > 0 else "≈0 (−)"
    return f"{100*value:+.2f}".replace("-", "−")


def render(report) -> str:
    """Use common scales across readers and keep the diagnostic counts separate."""
    rows = [_extract(report, m) for m in MODELS]
    check(rows[0][0] == rows[1][0], "reader cohort mismatch")
    (n, retained, draws) = rows[0][0]
    ceiling = max(10, 10 * ceil(max(max(row[1]) for row in rows) * 10))
    span = max(2, 2 * ceil(max(abs(x) for row in rows for x in row[2]) * 50))
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1240" height="944" '
        'viewBox="0 0 1240 944" role="img" aria-labelledby="title desc">',
        '<title id="title">Study 08: WMH error at 75% coverage in Wuhan Tongji</title>',
        '<desc id="desc">Bars show retained error rates. Dots show the nominated context '
        'candidate minus two blind readings, with 97.5% paired intervals. The lower table '
        'uses a separate UDES2 subset and shows expected retained counts.</desc>',
        '<g font-family="Arial, Helvetica, sans-serif" style="font-variant-numeric:tabular-nums">',
    ]

    def rect(x, y, width, height, fill, radius=0):
        out.append(
            f'<rect x="{x}" y="{y}" width="{width:.3f}" height="{height}" '
            f'rx="{radius}" fill="{fill}"/>'
        )

    def label(x, y, content, size=18, color=INK, bold=False, anchor="start"):
        out.append(
            f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
            f'font-weight="{700 if bold else 400}" text-anchor="{anchor}">'
            f'{escape(str(content))}</text>'
        )

    def line(x1, y1, x2, y2, color=GRID, width=1):
        out.append(
            f'<line x1="{x1:.3f}" y1="{y1}" x2="{x2:.3f}" y2="{y2}" '
            f'stroke="{color}" stroke-width="{width}"/>'
        )

    def pos(value):
        return 930 + 224 * value * 100 / span

    rect(0, 0, 1240, 944, "#eff4f7")
    label(32, 35, "STUDY 08    /    WUHAN TONGJI    /    PRIMARY COMPARISON", 17, TEAL, True)
    label(32, 78, "Adjacent slices and retained error at 75% coverage", 33, bold=True)
    label(32, 112, f"{n} participants, one near pair each. Every method uses two image calls "
          "per decision and keeps the same first answer.", 18, MUTED)
    label(32, 139, f"Expected answers per method: {retained:g} of {n}. "
          "Ties share the remaining quota. Image sizes and token costs may differ.", 18, MUTED)
    label(40, 184, "Error among retained answers", 21, bold=True)
    label(650, 184, "Context − blind   /   percentage points", 21, bold=True)
    styles = (
        ("Two blind reads", "#546b82"),
        ("Context candidate", TEAL),
        ("Targets only", "#915b18"),
    )
    for y, model, (_, risks, contrast, _) in zip((200, 415), MODELS, rows):
        rect(20, y, 1200, 202, "#ffffff", 12)
        line(623, y+16, 623, y+186)
        label(40, y+34, model, 23, bold=True)
        for i in range(3):
            x = 230 + 133*i
            line(x, y+47, x, y+153)
            label(x, y+181, f"{ceiling*i//2}%", 16, MUTED, anchor="middle")
        for i, ((name, color), risk) in enumerate(zip(styles, risks)):
            cy = y+68+37*i
            label(40, cy, name, 18, color, True)
            rect(230, cy-17, 266*risk*100/ceiling, 21, color)
            label(600, cy, f"{risk:.2%}", 19, color, True, "end")
        delta, low, high = contrast
        label(650, y+37, f"Δ {_pp(delta)} pp", 22, bold=True)
        label(1194, y+37, f"97.5% CI  [{_pp(low)}, {_pp(high)}]", 19, MUTED, anchor="end")
        center = y+93
        line(706, center, 1154, center, GRID, 2)
        for k in range(-2, 3):
            x = 930 + 112*k
            tick = k * span // 2
            text = f"{tick:+d}".replace("-", "−") if k else "0"
            label(x, center+41, text, 16, MUTED, anchor="middle")
            if k:
                line(x, center-7, x, center+7, GRID, 2)
            else:
                line(x, center-28, x, center+20, MUTED, 2)
        line(pos(low), center, pos(high), center, INK, 4)
        for bound in (low, high):
            line(pos(bound), center-11, pos(bound), center+11, INK, 3)
        out.append(
            f'<circle cx="{pos(delta):.3f}" cy="{center}" r="8" fill="{TEAL}" '
            'stroke="#ffffff" stroke-width="2"/>'
        )
        label(650, y+175, "Lower with context", 16, TEAL, True)
        label(1194, y+175, "Lower with blind reads", 16, MUTED, True, "end")
    label(32, 648, "Targets only uses the same revised check and scoring rule without adjacent slices.",
          18, bold=True)
    label(32, 675, f"Intervals compare the nominated candidate with blind reads using {draws:,} "
          "paired bootstrap samples of participants.", 17, MUTED)
    rect(20, 701, 1200, 224, "#e1eaf1", 12)
    label(40, 734, "UDES2 diagnostic subset   /   Expected answers retained among 16 prior failures",
          22, bold=True)
    label(40, 764, "Both models missed all three readings per case in Study 07. "
          "Each policy applies its 75% quota to all 112 people (84 answers).", 17, MUTED)
    headers = ("Two blind reads", "Study 07 candidate", "Context candidate", "Targets only")
    for x, title in zip((365, 605, 845, 1085), headers):
        label(x, 804, title, 17, MUTED, True, "middle")
    line(40, 817, 1200, 817, "#becfdb")
    for y, model, row in zip((852, 897), MODELS, rows):
        label(40, y, model, 19, bold=True)
        for x, count in zip((365, 605, 845, 1085), row[3]):
            label(x, y, f"{count:.2f}", 20, INK, True, "middle")
    out.append("</g></svg>")
    return "\n".join(out) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="regenerate the aggregate SVG")
    args = parser.parse_args(argv)
    svg = render(read(SOURCE)).encode("utf-8")
    if args.write:
        TARGET.write_bytes(svg)
    check(TARGET.is_file() and TARGET.read_bytes() == svg, "stale figure: rerun with --write")
    print("Verified", TARGET.name)


if __name__ == "__main__":
    main()
