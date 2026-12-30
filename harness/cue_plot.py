"""Draw the two locked comparisons from public tables without external libraries."""

from html import escape

from .core import MODELS, ROOT, check, read

INK = "#18334a"
MUTED = "#4b6070"
COLORS = ("#006c69", "#994b16")


def svg(data):
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 480" width="1000" height="480" role="img" aria-labelledby="title desc">',
        '<title id="title">Text shifts and selective error by model</title>',
        '<desc id="desc">Net rightward change when the preliminary reading changes from left to right, near minus far. The second panel shows error with a blind check minus error with an informed check at 75 percent coverage.</desc>',
        '<rect width="100%" height="100%" fill="#f9fbfc"/>',
        '<g font-family="Arial, sans-serif">',
    ]

    def label(x, y, s, size=16, color=INK, bold=False, anchor="start"):
        out.append(
            f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{700 if bold else 400}" text-anchor="{anchor}" fill="{color}">{escape(s)}</text>'
        )

    def line(x, x2, y, y2, color, w=1):
        out.append(
            f'<path d="M{x:g} {y:g}L{x2:g} {y2:g}" stroke="{color}" stroke-width="{w}"/>'
        )

    def estimate(x):
        return f"{x * 100:+.2f}".replace("-", "−")

    for i, (title, subtitle, limit, hint) in enumerate(
        (
            (
                "A    Does the suggestion matter more for close pairs?",
                "Net shift toward the suggested side, near minus far  ·  107 participants  ·  97.5% intervals",
                20,
                "Positive values mean greater net movement toward the suggestion on close pairs.",
            ),
            (
                "B    Does hiding the suggestion from the verifier reduce error?",
                "Error among retained answers, blind minus informed check  ·  645 of 860 decisions  ·  95% intervals",
                4,
                "Negative values favor the blind check. Both policies keep the initial informed choice.",
            ),
        )
    ):
        y = i * 240
        center = 410
        scale = 258 / limit
        label(28, y + 32, title, 21, INK, True)
        label(28, y + 58, subtitle, 16, MUTED)
        for k in range(-2, 3):
            x = center + 129 * k
            line(
                x,
                x,
                y + 78,
                y + 169,
                "#82909b" if k == 0 else "#dae2e7",
                2 if k == 0 else 1,
            )
            label(
                x,
                y + 190,
                str(k * limit // 2).replace("-", "−"),
                14,
                MUTED,
                False,
                "middle",
            )
        label(724, y + 89, "Difference in percentage points", 15, MUTED)
        for j, m in enumerate(MODELS):
            h = y + 105 + 42 * j
            c = COLORS[j]
            label(30, h + 6, ("Astra", "Sol")[j], 18, c, True)
            if i == 0:
                d = data["effects"]["models"][m]["primary"]["near_minus_far"]
                a, l, u = (d[k] for k in ("estimate", "low", "high"))
            else:
                d = data["selection"]["models"][m]["both"]["paired_75"]
                a, l, u = (d[k] for k in ("risk_delta", "ci95_low", "ci95_high"))
            check(max(abs(l), abs(u), abs(a)) * 100 <= limit, "plot range")
            x, lo, hi = [center + z * 100 * scale for z in (a, l, u)]
            line(lo, hi, h, h, c, 3)
            for z in (lo, hi):
                line(z, z, h - 6, h + 6, c, 2)
            if j == 0:
                out.append(f'<circle cx="{x:g}" cy="{h}" r="7" fill="{c}"/>')
            else:
                out.append(
                    f'<rect x="{x - 6:g}" y="{h - 6}" width="12" height="12" fill="{c}"/>'
                )
            label(724, h + 12, estimate(a), 17, c, True)
            label(802, h + 12, f"[{estimate(l)}, {estimate(u)}]", 16)
        label(28, y + 221, hint, 15, MUTED)
    line(26, 974, 239, 239, "#bccbd6")
    return "\n".join([*out, "</g></svg>", ""])


if __name__ == "__main__":
    folder = ROOT / "reports"
    check(
        svg(read(folder / "cue_summary.json"))
        == (folder / "cue_effects.svg").read_text(encoding="utf8"),
        "chart mismatch",
    )
    print("Verified public cue effect chart.")
