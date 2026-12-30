#!/usr/bin/env python3
"""Draw the measured curves as pictures, from the files that hold the numbers.

A chart on a landing page is a number with axes, and it drifts exactly like a typed number
does: the curve moves and the picture keeps the old shape. So the two charts this page shows
are generated from eval/thresholds.json and eval/phreshphish.json, and --check fails when the
committed SVG and the measurement disagree.

    python3 eval/render_charts.py            # write docs/img/*.svg
    python3 eval/render_charts.py --check    # fail when a drawn value is stale
"""
from __future__ import annotations

import json
import os
import sys
from atomic_io import atomic_text

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # the repository
ROOT = HERE
EVAL = os.path.join(ROOT, "eval")
OUT = os.path.join(ROOT, "docs", "img")

W, H = 640, 320
PAD_L, PAD_R, PAD_T, PAD_B = 52, 18, 62, 46
INK = "#1b1e22"
MUTED = "#57575c"
RULE = "#dcd6c8"
ACCENT = "#B3261E"
GROUND = "#fbfbfa"


def _axes(xs, labels, title, subtitle):
    plot_w = W - PAD_L - PAD_R
    plot_h = H - PAD_T - PAD_B
    out = ['<rect x="0" y="0" width="%d" height="%d" fill="%s"/>' % (W, H, GROUND),
           '<text x="%d" y="20" font-family="system-ui,sans-serif" font-size="13" font-weight="600" fill="%s">%s</text>'
           % (PAD_L, INK, title),
           '<text x="%d" y="38" font-family="ui-monospace,monospace" font-size="10.5" fill="%s">%s</text>'
           % (PAD_L, MUTED, subtitle)]
    # y grid at 0/25/50/75/100%
    for pct in (0, 25, 50, 75, 100):
        y = PAD_T + plot_h - plot_h * pct / 100.0
        out.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="%s" stroke-width="1"/>'
                   % (PAD_L, y, W - PAD_R, y, RULE))
        out.append('<text x="%d" y="%.1f" font-family="ui-monospace,monospace" font-size="9" fill="%s" text-anchor="end">%d%%</text>'
                   % (PAD_L - 6, y + 3, MUTED, pct))
    # x labels
    for i, label in enumerate(labels):
        x = PAD_L + plot_w * (i + 0.5) / len(labels)
        out.append('<text x="%.1f" y="%d" font-family="ui-monospace,monospace" font-size="10" fill="%s" text-anchor="middle">%s</text>'
                   % (x, H - PAD_B + 16, MUTED, label))
    return out, plot_w, plot_h


def _series(xs, plot_w, plot_h, colour, dashed=False):
    pts = []
    for i, value in enumerate(xs):
        x = PAD_L + plot_w * (i + 0.5) / len(xs)
        y = PAD_T + plot_h - plot_h * value / 100.0
        pts.append((x, y))
    path = " ".join("%s%.1f,%.1f" % ("M" if i == 0 else "L", x, y) for i, (x, y) in enumerate(pts))
    out = ['<path d="%s" fill="none" stroke="%s" stroke-width="2"%s stroke-linejoin="round"/>'
           % (path, colour, ' stroke-dasharray="5 4"' if dashed else "")]
    for x, y in pts:
        out.append('<circle cx="%.1f" cy="%.1f" r="3" fill="%s"/>' % (x, y, colour))
    return out, pts


def _svg(body):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" '
            'role="img" aria-label="measured curve">\n  ' % (W, H, W, H)
            + "\n  ".join(body) + "\n</svg>\n")


def kit_legit_chart():
    with open(os.path.join(EVAL, "thresholds.json"), encoding="utf-8") as fh:
        rows = json.load(fh)["rows"]
    labels = ["%d" % row["threshold"] for row in rows]
    kits = [row["kits_pct"] for row in rows]
    legit = [row["legit_pct"] for row in rows]
    body, plot_w, plot_h = _axes(kits, labels,
                                 "Kits flagged vs real login pages flagged",
                                 "eval/thresholds.json, 29 kits and 41 login pages, bare files")
    kits_body, kits_pts = _series(kits, plot_w, plot_h, ACCENT)
    legit_body, legit_pts = _series(legit, plot_w, plot_h, MUTED, dashed=True)
    body += kits_body + legit_body
    for (x, y), value in zip(kits_pts, kits):
        body.append('<text x="%.1f" y="%.1f" font-family="ui-monospace,monospace" font-size="9.5" fill="%s" text-anchor="middle">%.1f%%</text>'
                    % (x, y - 8 if y - 8 > PAD_T + 4 else y + 15, ACCENT, value))
    body.append('<text x="%d" y="%d" font-family="ui-monospace,monospace" font-size="9.5" fill="%s">'
                '- kits flagged (accent)</text>' % (PAD_L, PAD_T - 12, ACCENT))
    body.append('<text x="%d" y="%d" font-family="ui-monospace,monospace" font-size="9.5" fill="%s">'
                '-- login pages flagged</text>' % (PAD_L + 150, PAD_T - 12, MUTED))
    return _svg(body)


def phreshphish_chart():
    with open(os.path.join(EVAL, "phreshphish.json"), encoding="utf-8") as fh:
        curve = [point for point in json.load(fh)["curve"] if point["mode"] == "bare"]
    labels = ["%d" % point["threshold"] for point in curve]
    phish = [round(100.0 * point["phish_caught"] / point["phish_n"], 1) for point in curve]
    benign = [round(100.0 * point["benign_flagged"] / point["benign_n"], 1) for point in curve]
    body, plot_w, plot_h = _axes(phish, labels,
                                 "PhreshPhish: caught vs flagged, by band",
                                 "eval/phreshphish.json, 40 phishing and 40 benign, bare files")
    phish_body, phish_pts = _series(phish, plot_w, plot_h, ACCENT)
    benign_body, benign_pts = _series(benign, plot_w, plot_h, MUTED, dashed=True)
    body += phish_body + benign_body
    for (x, y), value in zip(benign_pts, benign):
        if value < 5.0:
            # The tail of this curve sits on zero; labelling every point there prints numbers
            # on top of each other, which is the same defect as text nobody can read.
            continue
        body.append('<text x="%.1f" y="%.1f" font-family="ui-monospace,monospace" font-size="9.5" fill="%s" text-anchor="middle">%.1f%%</text>'
                    % (x, y - 8 if y - 8 > PAD_T + 4 else y + 15, MUTED, value))
    body.append('<text x="%d" y="%d" font-family="ui-monospace,monospace" font-size="9.5" fill="%s">'
                '- phishing caught (accent)</text>' % (PAD_L, PAD_T - 12, ACCENT))
    body.append('<text x="%d" y="%d" font-family="ui-monospace,monospace" font-size="9.5" fill="%s">'
                '-- benign flagged</text>' % (PAD_L + 185, PAD_T - 12, MUTED))
    return _svg(body)


def gap_chart():
    """Why the open corpus is weak, as counts rather than as an excuse.

    The limit is stated in prose on the page; this draws the same three counts from the same
    file so a reader can see that the rule has almost nothing to fire on there.
    """
    with open(os.path.join(EVAL, "phreshphish.json"), encoding="utf-8") as fh:
        data = json.load(fh)
    total = data["sample"]["phish"]
    bars = [("carry a credential form", data["phish_with_password_form"]),
            ("score zero", data["phish_scoring_zero"]),
            ("detected bare", data["phish_detected"])]
    W2, H2, L, R = 640, 240, 220, 60
    bar_h, gap = 34, 18
    out = ['<rect x="0" y="0" width="%d" height="%d" fill="%s"/>' % (W2, H2, GROUND),
           '<text x="24" y="26" font-family="system-ui,sans-serif" font-size="13" font-weight="600" fill="%s">'
           'What the rules have to fire on, of %d phishing pages</text>' % (INK, total),
           '<text x="24" y="44" font-family="ui-monospace,monospace" font-size="10.5" fill="%s">'
           'eval/phreshphish.json, bare files, no page URL</text>' % MUTED]
    for i, (label, value) in enumerate(bars):
        y = 74 + i * (bar_h + gap)
        width = (W2 - L - R) * value / total if total else 0
        out.append('<text x="%d" y="%d" font-family="ui-monospace,monospace" font-size="11" fill="%s" text-anchor="end">%s</text>'
                   % (L - 12, y + bar_h * 0.65, MUTED, label))
        out.append('<rect x="%d" y="%d" width="%.1f" height="%d" fill="%s" rx="2"/>'
                   % (L, y, max(width, 2), bar_h, ACCENT if i == 2 else RULE))
        out.append('<text x="%.1f" y="%d" font-family="ui-monospace,monospace" font-size="11" fill="%s">%d of %d</text>'
                   % (L + max(width, 2) + 8, y + bar_h * 0.65, INK, value, total))
    return _svg2(out, W2, H2)


def _svg2(body, w, h):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" '
            'role="img" aria-label="what the rules have to fire on">\n  ' % (w, h, w, h)
            + "\n  ".join(body) + "\n</svg>\n")


def custody_chart():
    """What each tool keeps of the page it judged, from eval/custody.json.

    The comparison the limits section makes is about evidence handling, not detection: every
    baseline here preserves zero artefacts, and the count is in the file rather than in the
    sentence.
    """
    with open(os.path.join(EVAL, "custody.json"), encoding="utf-8") as fh:
        data = json.load(fh)
    baseline = data["baseline_artefacts_preserved"]
    rows = [("chainfish", data["artefacts_per_case_mean"])]
    rows += [(name, float(value)) for name, value in baseline.items()]
    # the height is derived from the row count: with a fixed 250 the fifth row was drawn at
    # y=238 with height 28 and its label at y=257, both outside the viewBox, so the chart
    # clipped its own last two rows on the served page
    L, R = 190, 90
    bar_h, gap = 28, 14
    W2 = 640
    H2 = 70 + len(rows) * (bar_h + gap) - gap + 16
    top = max(value for _, value in rows) or 1.0
    out = ['<rect x="0" y="0" width="%d" height="%d" fill="%s"/>' % (W2, H2, GROUND),
           '<text x="24" y="26" font-family="system-ui,sans-serif" font-size="13" font-weight="600" fill="%s">'
           'Artefacts kept per case, after the verdict</text>' % INK,
           '<text x="24" y="44" font-family="ui-monospace,monospace" font-size="10.5" fill="%s">'
           'eval/custody.json, %d sealed cases</text>' % (MUTED, data["samples"])]
    for i, (name, value) in enumerate(rows):
        y = 70 + i * (bar_h + gap)
        width = (W2 - L - R) * value / top
        out.append('<text x="%d" y="%d" font-family="ui-monospace,monospace" font-size="11" fill="%s" text-anchor="end">%s</text>'
                   % (L - 12, y + bar_h * 0.68, MUTED, name))
        out.append('<rect x="%d" y="%d" width="%.1f" height="%d" fill="%s" rx="2"/>'
                   % (L, y, max(width, 2), bar_h, ACCENT if i == 0 else RULE))
        out.append('<text x="%.1f" y="%d" font-family="ui-monospace,monospace" font-size="11" fill="%s">%s</text>'
                   % (L + max(width, 2) + 8, y + bar_h * 0.68, INK,
                      ("%.1f" % value).rstrip("0").rstrip(".") if value else "0"))
    return _svg2(out, W2, H2)


def chain_diagram():
    """The six stages a case goes through, drawn rather than listed.

    This is a diagram of the pipeline, not of a measurement, so it carries no digits: the
    numbers in this picture would be ordinals, and an ordinal is structure rather than a figure
    with an owner. The names come from the six mechanisms the section states.
    """
    stages = [("CAPTURE", "bytes in"), ("HASH", "sha256 names it"), ("ANALYSE", "findings"),
              ("REPORT", "offsets kept"), ("SEAL", "dastavej"), ("VERIFY", "anchor")]
    W2, H2 = 640, 170
    # the box width follows the canvas: six boxes at a fixed 92 with 16px gaps ran to x=656
    # and the sixth stage was clipped on the right, which no image check could see
    margin, gap, top, box_h = 24, 16, 62, 56
    box_w = (W2 - 2 * margin - gap * (len(stages) - 1)) / float(len(stages))
    out = ['<rect x="0" y="0" width="%d" height="%d" fill="%s"/>' % (W2, H2, GROUND),
           '<text x="24" y="26" font-family="system-ui,sans-serif" font-size="13" font-weight="600" fill="%s">'
           'One case, six stages, no step that trusts the one before</text>' % INK,
           '<text x="24" y="44" font-family="ui-monospace,monospace" font-size="10.5" fill="%s">'
           'the pipeline the mechanisms section describes</text>' % MUTED]
    for i, (name, sub) in enumerate(stages):
        x = margin + i * (box_w + gap)
        accent = name == "SEAL"
        out.append('<rect x="%.1f" y="%d" width="%.1f" height="%d" rx="4" fill="%s" stroke="%s"/>'
                   % (x, top, box_w, box_h, "#fdf3f2" if accent else "#ffffff",
                      ACCENT if accent else RULE))
        out.append('<text x="%.1f" y="%d" font-family="ui-monospace,monospace" font-size="11" fill="%s" text-anchor="middle" letter-spacing="0.6">%s</text>'
                   % (x + box_w / 2.0, top + 24, ACCENT if accent else INK, name))
        out.append('<text x="%.1f" y="%d" font-family="ui-monospace,monospace" font-size="9.5" fill="%s" text-anchor="middle">%s</text>'
                   % (x + box_w / 2.0, top + 41, MUTED, sub))
        if i < len(stages) - 1:
            ax = x + box_w + 3
            out.append('<path d="M%d %d h%d" stroke="%s" stroke-width="1.2"/>' % (ax, top + box_h / 2, gap - 6, RULE))
            out.append('<path d="M%d %d l-5 -3 v6 z" fill="%s"/>' % (ax + gap - 6, top + box_h / 2, RULE))
    return _svg2(out, W2, H2)


def chain_diagram_phone():
    """The same six stages in two rows, because 9.5px text scaled into a 344px column is 5px.

    A wide drawing that merely shrinks on a phone is readable in the DOM and unreadable to a
    person. This is the same pipeline laid out for the narrow viewport.
    """
    stages = [("CAPTURE", "bytes in"), ("HASH", "sha256 names it"), ("ANALYSE", "findings"),
              ("REPORT", "offsets kept"), ("SEAL", "dastavej"), ("VERIFY", "anchor")]
    W2, H2 = 360, 300
    box_w, box_h, gap_x, gap_y, left, top = 100, 62, 12, 34, 12, 62
    out = ['<rect x="0" y="0" width="%d" height="%d" fill="%s"/>' % (W2, H2, GROUND),
           '<text x="12" y="24" font-family="system-ui,sans-serif" font-size="13" font-weight="600" fill="%s">'
           'One case, six stages</text>' % INK,
           '<text x="12" y="42" font-family="ui-monospace,monospace" font-size="10.5" fill="%s">'
           'no step trusts the one before</text>' % MUTED]
    for i, (name, sub) in enumerate(stages):
        row, col = divmod(i, 3)
        x = left + col * (box_w + gap_x)
        y = top + row * (box_h + gap_y)
        accent = name == "SEAL"
        out.append('<rect x="%d" y="%d" width="%d" height="%d" rx="4" fill="%s" stroke="%s"/>'
                   % (x, y, box_w, box_h, "#fdf3f2" if accent else "#ffffff",
                      ACCENT if accent else RULE))
        out.append('<text x="%.1f" y="%d" font-family="ui-monospace,monospace" font-size="11" fill="%s" text-anchor="middle" letter-spacing="0.5">%s</text>'
                   % (x + box_w / 2.0, y + 26, ACCENT if accent else INK, name))
        out.append('<text x="%.1f" y="%d" font-family="ui-monospace,monospace" font-size="10" fill="%s" text-anchor="middle">%s</text>'
                   % (x + box_w / 2.0, y + 44, MUTED, sub))
    return _svg2(out, W2, H2)


CHARTS = {"curve-kit-legit.svg": kit_legit_chart, "curve-phreshphish.svg": phreshphish_chart,
          "gap-phreshphish.svg": gap_chart, "custody-artefacts.svg": custody_chart,
          "chain-diagram.svg": chain_diagram, "chain-diagram-phone.svg": chain_diagram_phone}


def main() -> int:
    check = "--check" in sys.argv[1:]
    problems = []
    for name, build in CHARTS.items():
        wanted = build()
        path = os.path.join(OUT, name)
        if check:
            try:
                with open(path, encoding="utf-8") as fh:
                    have = fh.read()
            except OSError:
                problems.append("docs/img/%s is missing; run python3 eval/render_charts.py" % name)
                continue
            if have != wanted:
                problems.append("docs/img/%s no longer matches the measurement that draws it" % name)
        else:
            with atomic_text(path) as fh:
                fh.write(wanted)
    if check:
        for problem in problems:
            print("charts: " + problem, file=sys.stderr)
        if problems:
            return 1
        print("charts: %d drawn curves match the files that hold their numbers" % len(CHARTS))
        return 0
    print("wrote %d charts to docs/img/" % len(CHARTS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
