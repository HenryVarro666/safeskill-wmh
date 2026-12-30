"""Standalone SVG for the held-out WMH evaluation, with no external resources."""

from html import escape
from math import isfinite

_MODELS = ("gpt-6.3-astra", "gpt-6.2-sol")
_DIRECT = ("baseline", "cue", "direct2", "safe2")
_OFFLINE = ("swap", "majority", "unanimity", "fallback", "triage3", "pool12", "defer")
_COLORS = {"correct": "#14766d", "wrong": "#ae422e", "unknown": "#c6d3e1", "invalid": "#6b4fa1"}
_INK = "#172f43"
_MUTED = "#485f72"


def _pct(value):
    if value is None:
        return "—"
    if not isfinite(value) or not 0 <= value <= 1:
        raise ValueError("Expected a fraction in [0, 1]")
    return f"{value:.1%}"


def render(stats) -> str:
    """Show per-question outcomes, conditional error rate and response coverage."""
    test = stats["test"]
    out = [
        (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1300 776" '
            'width="1300" height="776" role="img" aria-labelledby="title desc">'
        ),
        '<title id="title">WMH test set: answers by model and method</title>',
        (
            '<desc id="desc">Bars show shares of all questions. Direct model responses '
            "are separate from decisions computed offline from existing responses. "
            "Risk is the error rate among directional answers.</desc>"
        ),
        '<g font-family="Arial, Helvetica, sans-serif" style="font-variant-numeric:tabular-nums">',
    ]

    def rect(x, y, w, h, fill, radius=0):
        out.append(
            f'<rect x="{x:.3f}" y="{y}" width="{w:.3f}" height="{h}" rx="{radius}" fill="{fill}"/>'
        )

    def label(x, y, text, size=18, color=_INK, weight=400, anchor="start"):
        out.append(
            f'<text x="{x:.3f}" y="{y}" fill="{color}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(text))}</text>'
        )

    rect(0, 0, 1300, 776, "#f0f4f8")
    label(32, 44, "WMH  /  Held-out test set", 30, weight=700)
    label(
        32,
        77,
        "Each bar represents all questions for one method. Numbers inside bars are counts.",
        18,
        _MUTED,
    )
    for x, outcome in zip((761, 892, 1015, 1170), _COLORS):
        rect(x, 28, 18, 18, _COLORS[outcome], 3)
        label(x + 26, 44, "Abstained" if outcome == "unknown" else outcome.capitalize())

    for origin, model in zip((20, 660), _MODELS):
        scores = {m: test[model][m]["scores"] for m in _DIRECT + _OFFLINE}
        n = scores["baseline"]["n"]
        rect(origin, 100, 620, 602, "#ffffff", 14)
        label(origin + 18, 137, model, 25, weight=700)
        label(origin + 600, 136, f"{n} questions", 18, _MUTED, anchor="end")
        for heading, y, methods in (
            ("DIRECT RESPONSES", 176, _DIRECT),
            ("OFFLINE COMBINATIONS", 390, _OFFLINE),
        ):
            rect(origin + 10, y - 23, 600, 32, "#e9eff5", 5)
            label(origin + 18, y, heading, 16, _MUTED, 700)
            label(origin + 492, y, "Risk", 17, _MUTED, 700, "end")
            label(origin + 600, y, "Coverage", 17, _MUTED, 700, "end")
            for i, method in enumerate(methods):
                s = scores[method]
                counts = [s[k] for k in _COLORS]
                if (
                    s["n"] != n
                    or n <= 0
                    or sum(counts) != n
                    or any(not isinstance(c, int) or c < 0 for c in counts)
                ):
                    raise ValueError(f"Inconsistent counts in {model}/{method}")
                risk, coverage = _pct(s["risk"]), _pct(s["coverage"])
                details = ", ".join(f"{v} {k}" for k, v in zip(_COLORS, counts))
                out.append(
                    f"<g><title>{model} / {method}: {details}. "
                    f"Risk {risk}, coverage {coverage}.</title>"
                )
                row = y + 36 + i * 41
                label(origin + 18, row, method, 19)
                x = origin + 131
                for outcome, count in zip(_COLORS, counts):
                    width = 274 * count / n
                    if count:
                        rect(x, row - 18, width, 25, _COLORS[outcome])
                        if width >= 10 * len(str(count)) + 10:
                            color = _INK if outcome == "unknown" else "#ffffff"
                            label(x + width / 2, row, count, 16, color, 700, "middle")
                    x += width
                label(origin + 492, row, risk, 19, weight=700, anchor="end")
                label(origin + 600, row, coverage, 19, anchor="end")
                out.append("</g>")

    label(
        32,
        732,
        "Risk = wrong / answered. Coverage = answered / all questions. Only LEFT and RIGHT count as answers.",
        18,
    )
    label(
        32,
        759,
        "A dash means no directional answers. Narrow segments omit count labels. Offline methods reuse existing model responses.",
        17,
        _MUTED,
    )
    out.append("</g></svg>")
    return "\n".join(out)
