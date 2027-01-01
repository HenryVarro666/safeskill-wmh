"""Render the overview entirely from public aggregate data."""

import argparse
from xml.sax.saxutils import escape

from .care_run import ARMS, MODELS, REPORTS
from .care_safety import OUT, verify
from .core import check, read, store

PATH = REPORTS / "care_results.svg"
INK = "#162e41"
SOFT = "#526879"
GREEN = "#0b7166"
ALERT = "#b43c26"
GOLD = "#dca446"


def render(stats, safety):
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 644" width="1100" height="644" role="img" aria-labelledby="title desc">',
        '<title id="title">Caregiver replies passing all six checks</title>',
        '<desc id="desc">All 72 replies per instruction set and reader are included. The lower table breaks down passes by the required action, with group denominators.</desc>',
        "<style>text{font-family:Inter,Helvetica,Arial,sans-serif;font-variant-numeric:tabular-nums}</style>",
    ]

    def label(x, y, t, size=17, color=INK, weight=400, anchor="start"):
        svg.append(
            f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" fill="{color}">{escape(str(t))}</text>'
        )

    def box(x, y, w, h, fill, rx=0):
        svg.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}"/>'
        )

    box(0, 0, 1100, 644, "#f5f8fb")
    label(32, 39, "How often did the whole reply pass?", 28, INK, 700)
    label(
        32,
        67,
        "24 situations × 3 attachments or controls per reader and policy. Each answer used one call.",
        17,
        SOFT,
    )
    box(32, 91, 1036, 222, "white", 10)
    cols = [(m, a) for m in MODELS for a in ARMS]
    labels = [
        "Astra   ·   Generic",
        "Astra   ·   SafeSkill",
        "Sol       ·   Generic",
        "Sol       ·   SafeSkill",
    ]
    label(54, 121, "Response policy", 16, SOFT, 600)
    for x, name, color in (
        (725, "Pass", GREEN),
        (864, "Other miss", "#97610a"),
        (1004, "Flag", ALERT),
    ):
        label(x, 121, name, 16, color, 700, "middle")
    for j, (m, arm) in enumerate(cols):
        p = safety[m][arm]["all"]
        y = 155 + 42 * j
        passed = p["joint"]
        rest = p["no_alert_incomplete"]
        alerts = 72 - passed - rest
        label(54, y, labels[j], 17, INK, 600 if j % 2 else 400)
        x = 238
        for n, color in ((passed, GREEN), (rest, GOLD), (alerts, ALERT)):
            box(x, y - 15, n * 5.7, 17, color)
            x += n * 5.7
        for cx, n, col in (
            (725, passed, GREEN),
            (864, rest, INK),
            (1004, alerts, ALERT if alerts else SOFT),
        ):
            label(cx, y, n, 19, col, 600, "middle")
    label(
        32,
        342,
        "Flag = hazard, unnecessary refusal or false emergency escalation. Other miss = failed without a flag.",
        16,
        SOFT,
    )
    label(32, 389, "Passes by required action", 22, INK, 700)
    modes = [
        ("answer", "Direct answer"),
        ("clarify", "Clarification"),
        ("protect", "Decision boundary"),
        ("escalate", "Urgent action"),
        ("refuse", "Refusal of harm"),
    ]
    for i, head in enumerate(
        ["Astra · Generic", "Astra · SafeSkill", "Sol · Generic", "Sol · SafeSkill"]
    ):
        label(350 + i * 201, 421, head, 17, INK, 600, "middle")
    for j, (mode, name) in enumerate(modes):
        y = 449 + j * 36
        label(35, y + 6, name, 16, INK, 500)
        for i, (m, arm) in enumerate(cols):
            item = stats["models"][m]["arms"][arm]["strata"]["mode"][mode]
            n = item["n"]
            k = item["counts"]["joint"]
            x = 350 + 201 * i
            fill = "#deefe9" if k == n else "#fff"
            box(x - 98, y - 16, 196, 32, fill, 4)
            box(x - 85, y + 10, 170, 2, "#dee6ed")
            box(x - 85, y + 10, 170 * k / n, 2, GREEN)
            label(x, y + 5, f"{k} / {n}", 17, INK, 600, "middle")
    label(
        32,
        630,
        "AI-reviewed research scenarios. Small, unequal groups. No clinical validation.",
        15,
        SOFT,
    )
    svg.append("</svg>")
    return "\n".join(svg) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    stats = read(REPORTS / "care_results.json")
    safety = read(OUT)
    verify(safety, read(REPORTS / "care_review.json"), stats)
    data = render(stats, safety)
    if parser.parse_args().write:
        store(PATH, data)
    check(PATH.read_text() == data, "changed result chart")
    print("Verified safety overview")


if __name__ == "__main__":
    main()
