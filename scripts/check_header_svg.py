#!/usr/bin/env python3
"""The figures drawn into the README header must be the figures the eval measured.

docs/img/chainfish-header.svg is the first thing anyone sees on the repository page
and on every page that embeds the README. Its numbers are drawn as text, so no page
guard reads them and no token sweep sees them: the header shipped saying "210 of 29
case packs verify" while eval/results.json said 29 of 29, and nothing failed.

This reads the figures out of the SVG's own text nodes, in the order they are drawn,
and compares each with the measurement that owns it. The README alt text carries the
same three figures for a reader who cannot see the image, so it is checked too.

    python3 scripts/check_header_svg.py
"""
from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SVG = os.path.join(ROOT, "docs", "img", "chainfish-header.svg")
README = os.path.join(ROOT, "README.md")
RESULTS = os.path.join(ROOT, "eval", "results.json")

# The labels the header draws under each figure, in the order it draws them. The
# label is what makes a figure's meaning unambiguous; a number alone could be any
# of the corpus counts.
LABELS = (
    ("CASE PACKS VERIFY", ("kits", "chainfish_verify_pass"), ("kits", "n")),
    ("REAL LOGIN PAGES FLAGGED", ("legit", "chainfish_flagged"), ("legit", "n")),
    ("KITS DETECTED WITHOUT A URL", ("kits", "chainfish_harvest_detected"), ("kits", "n")),
)


def claim_labels(texts: list) -> list:
    """Each claim in docs/svg-claims.json must name the label the figure is actually drawn with.

    The shared check resolves a claimed number inside the label's group, and a number that
    appears twice in one picture can satisfy the wrong claim: this header draws "29 of 29"
    under CASE PACKS VERIFY and also "10 of 29" under KITS DETECTED, so claiming 29 of 29
    for the kit label passed. This reads the text node immediately above the claimed label
    and requires it to be that figure's value.
    """
    problems = []
    path = os.path.join(ROOT, "docs", "svg-claims.json")
    try:
        with open(path, encoding="utf-8") as fh:
            claims = json.load(fh)
    except (OSError, ValueError):
        return ["docs/svg-claims.json is missing or unreadable, so a claim cannot be checked "
                "against the label it is drawn with"]
    try:
        with open(os.path.join(ROOT, "results", "figures.json"), encoding="utf-8") as fh:
            values = {figure["name"]: figure["value"]
                      for figure in json.load(fh).get("figures") or []}
    except (OSError, ValueError) as exc:
        return ["results/figures.json is missing or unreadable (%s)" % exc]
    for svg, entries in claims.items():
        if svg.startswith("_") or not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            name, label = entry.get("figure"), entry.get("label")
            if name not in values:
                problems.append("docs/svg-claims.json claims %r, which results/figures.json does "
                                "not carry" % name)
                continue
            if label not in texts:
                problems.append("docs/svg-claims.json claims the label %r and the picture does not "
                                "draw it" % label)
                continue
            at = texts.index(label)
            drawn = texts[at - 1] if at else ""
            # A figure's value may carry its rate beside the count ("9 of 41 (22.0%)");
            # the picture draws the count. Compare the count.
            headline = re.match(r"\d+ of \d+", str(values[name]))
            want = headline.group(0) if headline else str(values[name])
            if drawn != want:
                problems.append("%s: docs/svg-claims.json says %r is drawn under %r and the "
                                "picture draws %r there" % (svg, name, label, drawn))
    return problems


def main() -> int:
    with open(RESULTS, encoding="utf-8") as fh:
        results = json.load(fh)
    with open(SVG, encoding="utf-8") as fh:
        svg = fh.read()
    with open(README, encoding="utf-8") as fh:
        readme = fh.read()

    texts = [text.strip() for text in re.findall(r">([^<>]{1,120})<", svg) if text.strip()]
    problems = []
    expected = []
    for label, count_key, total_key in LABELS:
        count = results[count_key[0]][count_key[1]]
        total = results[total_key[0]][total_key[1]]
        figure = "%d of %d" % (count, total)
        expected.append(figure)
        if label not in texts:
            problems.append("the header no longer draws the label %r, so its figure cannot be "
                            "checked" % label)
            continue
        # The figure is the text node immediately before its label.
        at = texts.index(label)
        drawn = texts[at - 1] if at else ""
        if drawn != figure:
            problems.append("the header draws %r above %r and %s gives %s"
                            % (drawn, label, os.path.relpath(RESULTS, ROOT), figure))
        if figure not in readme:
            problems.append("README alt text does not state %r, the figure the header draws for %r"
                            % (figure, label))
    # A fourth figure drawn into the header with no label in this table would go
    # unchecked, so any "N of M" in the header has to be one of the three.
    for text in texts:
        found = re.fullmatch(r"\s*(\d+) of (\d+)\s*", text)
        if found and text.strip() not in expected:
            problems.append("the header draws %r, which is not one of the figures this check "
                            "derives: %s" % (text.strip(), ", ".join(expected)))

    problems += claim_labels(texts)

    if problems:
        for problem in problems:
            print("header: " + problem, file=sys.stderr)
        return 1
    print("header: %d drawn figures match the eval, and the README alt text states all three"
          % len(LABELS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
