"""Render or verify the Study 07 figure from the public aggregate report alone."""

import argparse
from html import escape
from math import ceil, isclose, isfinite

from .core import MODELS, ROOT, check, read

SOURCE = ROOT / "reports/rsi07_results.json"
TARGET = ROOT / "reports/rsi07_risk.svg"
INK = "#132e46"
MUTED = "#415c72"
BLIND = "#586e86"
CANDIDATE = "#006d62"
GRID = "#d5e0e8"


def _near(group):
    """Check that conditional rates, the paired change and error counts agree."""
    c = group["methods"]["challenger"]
    n, retained = group["n"], group["retained"]
    base, candidate, delta = group["baseline_risk"], c["risk"], c["delta"]
    lo, hi = c["ci97_5_low"], c["ci97_5_high"]
    removed, added = group["audit"]["error_removed"], group["audit"]["error_added"]
    check(
        n == group["subjects"] and n > 0 and retained == n * 0.75, "invalid near quota"
    )
    check(all(0 <= p <= 1 for p in (base, candidate)), "invalid risk")
    check(-1 <= lo <= hi <= 1 and 0 < c["draws"], "invalid paired interval")
    check(isclose(candidate - base, delta, abs_tol=1e-12), "inconsistent paired delta")
    check(
        isclose((added - removed) / retained, delta, abs_tol=1e-12), "inconsistent flow"
    )
    for mass, key, risk in (
        (removed, "paired_wins", base),
        (added, "paired_losses", candidate),
    ):
        check(
            isfinite(mass) and 0 <= mass <= risk * retained + 1e-10,
            "invalid error mass",
        )
        check(isclose(mass, c[key], abs_tol=1e-12), "audit mismatch")
    return base, candidate, delta, lo, hi, removed, added


def _points(x):
    if abs(x) < 1e-12:
        return "0.00"
    if abs(x) < 0.00005:
        return "<0.01" if x > 0 else ">−0.01"
    return f"{100 * x:+.2f}".replace("-", "−")


def render(report) -> str:
    """Use shared zero-based risk axes and symmetric paired-change axes."""
    groups = [report["models"][model]["near"] for model in MODELS]
    rows = [_near(group) for group in groups]
    cohort = {
        (g["n"], g["retained"], g["methods"]["challenger"]["draws"]) for g in groups
    }
    check(len(cohort) == 1, "different sample sizes or bootstrap counts")
    n, retained, draws = cohort.pop()
    risk_max = max(10, 10 * ceil(max(max(r[:2]) for r in rows) * 10))
    extent = max(abs(x) for r in rows for x in r[2:5])
    limit = max(2, 2 * ceil(extent * 50))
    out = [
        (
            '<svg xmlns="http://www.w3.org/2000/svg" width="1220" height="682" '
            'viewBox="0 0 1220 682" role="img" aria-labelledby="title desc">'
        ),
        '<title id="title">Study 07: retained error on UDES2 near pairs at 75% coverage</title>',
        (
            '<desc id="desc">Two blind readings versus the nominated candidate. '
            "Horizontal bars show the fraction wrong among retained answers. "
            "Dots show candidate minus blind risk, with paired 97.5% intervals.</desc>"
        ),
        '<g font-family="Arial, Helvetica, sans-serif" style="font-variant-numeric:tabular-nums">',
    ]

    def rect(x, y, w, h, fill, radius=0):
        out.append(
            f'<rect x="{x}" y="{y}" width="{w:.3f}" height="{h}" '
            f'rx="{radius}" fill="{fill}"/>'
        )

    def text(x, y, value, size=18, color=INK, bold=False, anchor="start"):
        out.append(
            f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
            f'font-weight="{700 if bold else 400}" text-anchor="{anchor}">'
            f"{escape(str(value))}</text>"
        )

    def line(x1, y1, x2, y2, color=GRID, width=1):
        out.append(
            f'<line x1="{x1:.3f}" y1="{y1}" x2="{x2:.3f}" y2="{y2}" '
            f'stroke="{color}" stroke-width="{width}"/>'
        )

    def axis(x):
        return 905 + x * 100 * 234 / limit

    rect(0, 0, 1220, 682, "#f0f4f7")
    text(32, 38, "STUDY 07    /    UDES2    /    NEAR PAIRS", 17, CANDIDATE, True)
    text(32, 82, "Error among retained answers at 75% coverage", 34, bold=True)
    text(
        32,
        116,
        f"{retained:g} of {n} pairs retained per method. Both use two image calls per decision "
        "and share the initial answer.",
        19,
        MUTED,
    )
    text(42, 165, "Retained error rate", 21, bold=True)
    text(638, 165, "Candidate − blind   /   percentage points", 21, bold=True)
    for y, model, row in zip((181, 382), MODELS, rows):
        blind, candidate, delta, low, high, removed, added = row
        rect(20, y, 1180, 188, "#ffffff", 12)
        line(601, y + 15, 601, y + 173)
        text(42, y + 36, model, 23, bold=True)
        for i in range(3):
            x = 209 + 134 * i
            line(x, y + 51, x, y + 137)
            text(x, y + 161, f"{risk_max * i // 2}%", 16, MUTED, anchor="middle")
        bars = (("Two blind reads", blind, BLIND), ("Candidate", candidate, CANDIDATE))
        for offset, (name, risk, color) in zip((78, 121), bars):
            text(42, y + offset, name, 18, color, True)
            rect(209, y + offset - 19, 268 * risk * 100 / risk_max, 23, color)
            text(576, y + offset, f"{risk:.2%}", 19, color, True, "end")
        text(638, y + 36, f"Δ {_points(delta)} pp", 22, bold=True)
        text(
            1175,
            y + 36,
            f"97.5% CI  [{_points(low)}, {_points(high)}]",
            19,
            MUTED,
            anchor="end",
        )
        center = y + 82
        line(671, center, 1139, center, GRID, 2)
        for i in range(-2, 3):
            x = 905 + 117 * i
            tick = i * limit // 2
            label = str(tick).replace("-", "−") if tick <= 0 else f"+{tick}"
            if i == 0:
                line(x, center - 24, x, center + 17, MUTED, 2)
            else:
                line(x, center - 6, x, center + 6, GRID, 2)
            text(x, center + 38, label, 16, MUTED, anchor="middle")
        line(axis(low), center, axis(high), center, INK, 4)
        for x in (axis(low), axis(high)):
            line(x, center - 10, x, center + 10, INK, 3)
        out.append(
            f'<circle cx="{axis(delta):.3f}" cy="{center}" r="8" fill="{CANDIDATE}" '
            'stroke="#ffffff" stroke-width="2"/>'
        )
        text(638, y + 162, f"Errors removed   {removed:.2f}", 18, bold=True)
        text(1175, y + 162, f"Errors added   {added:.2f}", 18, bold=True, anchor="end")
    text(
        32,
        601,
        "Negative Δ favors the candidate. Each interval uses "
        f"{draws:,} paired bootstrap samples of participants.",
        18,
        bold=True,
    )
    text(
        32,
        631,
        "Counts are expected errors. Tied scores share the remaining places at the cutoff.",
        17,
        MUTED,
    )
    text(
        32,
        658,
        "The comparison uses the nominated candidate before any validation rollback.",
        17,
        MUTED,
    )
    out.append("</g></svg>")
    return "\n".join(out) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write", action="store_true", help="regenerate the aggregate SVG"
    )
    args = parser.parse_args(argv)
    svg = render(read(SOURCE)).encode("utf-8")
    if args.write:
        TARGET.write_bytes(svg)
    check(
        TARGET.is_file() and TARGET.read_bytes() == svg,
        "stale figure: rerun with --write",
    )
    print("Verified", TARGET.name)


if __name__ == "__main__":
    main()
