"""Standalone SVG for the matched-coverage risk comparison."""

from collections import defaultdict
from html import escape
from math import ceil, isfinite

from .core import MODELS

COVERAGES = (36, 48, 54, 60, 72)
TOTAL = 72
METHODS = {
    "seed": ("Initial two-stage", "#44546a", "9 4"),
    "challenger": ("Dev-selected challenger", "#945b0c", "3 4"),
    "guarded": ("After validation guard", "#136c62", ""),
    "self": ("Same guarded vision, self rating", "#684298", "10 4 2 4"),
    "swap": ("Same guarded vision, reverse check", "#245bb0", "12 5"),
    "old_safe2": ("Prior skill", "#a84742", "2 4"),
}
INK = "#183149"
MUTED = "#435d70"


def render(rows) -> str:
    """Plot the same answered counts and risk scale for both models."""
    data = defaultdict(dict)
    for row in rows:
        model, method = row["model"], row["method"]
        if model not in MODELS or method not in METHODS:
            continue
        k, risk = row["k"], row["risk"]
        scores = data[model, method]
        if row["n"] != TOTAL or k not in COVERAGES or k in scores:
            raise ValueError(f"Inconsistent matched-coverage row for {model}/{method}")
        if risk is not None and (not isfinite(risk) or not 0 <= risk <= 1):
            raise ValueError(f"Invalid risk for {model}/{method}")
        scores[k] = risk

    largest = max(
        (r for series in data.values() for r in series.values() if r is not None), default=0
    )
    limit = max(0.2, ceil(largest * 5) / 5)
    plot_top, plot_bottom = 148, 394
    out = [
        (
            '<svg xmlns="http://www.w3.org/2000/svg" width="1060" height="732" viewBox="0 0 1060 732"'
            ' role="img" aria-labelledby="title desc">'
        ),
        '<title id="title">Risk at matched coverage by model</title>',
        (
            '<desc id="desc">Two panels compare error rates when methods answer the same number of'
            " questions. The highlighted column marks 54 of 72 answered. A table compares risks"
            " at that coverage and lists methods whose full curves coincide.</desc>"
        ),
        '<g font-family="Arial, Helvetica, sans-serif" style="font-variant-numeric:tabular-nums">',
    ]

    def label(x, y, content, size=16, fill=INK, weight=400, anchor="start"):
        out.append(
            f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(content)}</text>'
        )

    def box(x, y, width, height, fill, stroke="none", radius=0):
        out.append(
            f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{radius}" '
            f'fill="{fill}" stroke="{stroke}"/>'
        )

    def line(x1, y1, x2, y2, color, width=1, dash=""):
        out.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" '
            f'stroke-width="{width}" stroke-dasharray="{dash or "none"}" stroke-linecap="round"/>'
        )

    def y_at(risk):
        return round(plot_bottom - (plot_bottom - plot_top) * risk / limit, 2)

    box(0, 0, 1060, 732, "#f0f4f8")
    label(28, 42, "Risk at matched coverage", 30, weight=700)
    label(28, 70, "Risk = fraction of directional answers that are wrong.", fill=MUTED)

    coincident = {}
    for origin, model in zip((24, 542), MODELS):
        box(origin, 92, 494, 359, "#ffffff", "#d1dce5", radius=10)
        label(origin + 20, 125, model, 22, weight=700)

        def x_at(k, origin=origin):
            return round(origin + 61 + (k - COVERAGES[0]) / (TOTAL - COVERAGES[0]) * 409, 2)

        highlight = x_at(54)
        box(highlight - 14, plot_top, 28, plot_bottom - plot_top, "#e0f2ee")
        for i in range(6):
            risk = i * limit / 5
            y = y_at(risk)
            line(x_at(36), y, x_at(72), y, "#d4dfe8")
            label(origin + 51, y + 5, f"{risk:.0%}", 14, MUTED, anchor="end")
        for k in COVERAGES:
            x = x_at(k)
            line(x, plot_bottom, x, plot_bottom + 4, "#879dae")
            label(
                x,
                417,
                f"{k / TOTAL:.0%}",
                14,
                "#136c62" if k == 54 else MUTED,
                700 if k == 54 else 400,
                "middle",
            )
        label(origin + 265, 438, "Coverage", 14, MUTED, anchor="middle")

        groups = defaultdict(list)
        for method in METHODS:
            series = tuple(data.get((model, method), {}).get(k) for k in COVERAGES)
            if any(risk is not None for risk in series):
                groups[series].append(method)
        coincident[model] = [methods for methods in groups.values() if len(methods) > 1]

        points = defaultdict(list)
        for scores, methods in groups.items():
            representative = "guarded" if "guarded" in methods else methods[0]
            _, color, dash = METHODS[representative]
            previous = None
            for k, risk in zip(COVERAGES, scores):
                if risk is None:
                    previous = None
                    continue
                x, y = x_at(k), y_at(risk)
                if previous is not None:
                    line(*previous, x, y, color, 2.5, dash)
                previous = (x, y)
                points[k, risk].extend(methods)

        for (k, risk), methods in points.items():
            x, y = x_at(k), y_at(risk)
            color = METHODS[methods[0]][1] if len(methods) == 1 else INK
            title = f"{k}/{TOTAL} answered, {risk:.1%} risk: " + ", ".join(methods)
            out.append(f"<g><title>{escape(title)}</title>")
            if k == 54:
                box(x - 4, y - 4, 8, 8, "#ffffff", color, radius=1)
            else:
                out.append(
                    f'<circle cx="{x}" cy="{y}" r="3" fill="{color}" stroke="#ffffff" stroke-width="1"/>'
                )
            out.append("</g>")

    box(24, 466, 1012, 240, "#ffffff", "#d1dce5", radius=10)
    label(44, 497, "Risk at 75% coverage", 21, weight=700)
    label(296, 497, "54 of 72 questions answered", 15, MUTED)
    for x, model in zip((727, 992), MODELS):
        label(x, 497, model, 16, weight=700, anchor="end")
    line(44, 509, 1016, 509, "#d4dfe8")
    for i, (method, (name, color, dash)) in enumerate(METHODS.items()):
        y = 530 + 23 * i
        line(45, y - 5, 78, y - 5, color, 2.5, dash)
        label(89, y, f"{method}  /  {name}", 15)
        for x, model in zip((727, 992), MODELS):
            risk = data.get((model, method), {}).get(54)
            label(x, y, "Unavailable" if risk is None else f"{risk:.1%}", 15, anchor="end")

    for i, model in enumerate(MODELS):
        groups = coincident[model]
        details = ", ".join(" = ".join(methods) for methods in groups) if groups else "None"
        label(44, 670 + i * 20, f"Overlapping curves for {model}: {details}", 14, MUTED)
    out.extend(("</g>", "</svg>"))
    return "\n".join(out) + "\n"
