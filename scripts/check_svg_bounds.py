#!/usr/bin/env python3
"""Every drawn element in a chart must sit inside the chart's own viewBox.

A chart is generated, so its height can be written by hand while its rows are counted by
code: custody-artefacts.svg carried a 250-high viewBox and drew its fifth row at y=238 with
a 28px bar and a label at y=257, so the served page clipped its own last row and no page
check could see it - the image loaded, had a size, and rendered.

This reads each SVG, takes the viewBox, and fails on any text, rect, circle or line whose
drawn extent falls outside it.

    python3 scripts/check_svg_bounds.py
    python3 scripts/check_svg_bounds.py --self-test
"""

from __future__ import annotations

import argparse
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMG = os.path.join(ROOT, "docs", "img")

VIEWBOX = re.compile(r'viewBox="\s*(-?[\d.]+)[ ,]+(-?[\d.]+)[ ,]+([\d.]+)[ ,]+([\d.]+)\s*"')
TAG = re.compile(r"<(rect|text|circle|line|image|path)\b([^>]*)>", re.S)
ATTR = re.compile(r'(\w[\w-]*)="([^"]*)"')


def numbers(attrs: dict, name: str, default=None):
    value = attrs.get(name)
    if value is None:
        return default
    try:
        return float(value)
    except ValueError:
        return default


def extents(tag: str, attrs: dict):
    """(x0, y0, x1, y1) of what this element draws, as far as the attributes say."""
    if tag == "rect":
        x, y = numbers(attrs, "x", 0.0), numbers(attrs, "y", 0.0)
        w, h = numbers(attrs, "width", 0.0), numbers(attrs, "height", 0.0)
        return x, y, x + w, y + h
    if tag == "text":
        x, y = numbers(attrs, "x", 0.0), numbers(attrs, "y", 0.0)
        size = numbers(attrs, "font-size", 12.0)
        # a text element draws above its baseline; the width is unknown without a layout, so
        # only the vertical extent is checked and only downwards for x
        return x, y - size, None, y + size * 0.25
    if tag == "circle":
        cx, cy = numbers(attrs, "cx", 0.0), numbers(attrs, "cy", 0.0)
        r = numbers(attrs, "r", 0.0)
        return cx - r, cy - r, cx + r, cy + r
    if tag == "line":
        return (min(numbers(attrs, "x1", 0.0), numbers(attrs, "x2", 0.0)),
                min(numbers(attrs, "y1", 0.0), numbers(attrs, "y2", 0.0)),
                max(numbers(attrs, "x1", 0.0), numbers(attrs, "x2", 0.0)),
                max(numbers(attrs, "y1", 0.0), numbers(attrs, "y2", 0.0)))
    if tag == "image":
        x, y = numbers(attrs, "x", 0.0), numbers(attrs, "y", 0.0)
        w, h = numbers(attrs, "width", 0.0), numbers(attrs, "height", 0.0)
        return x, y, x + w, y + h
    return None


def _name(path: str) -> str:
    """A page's name for a message: relative to the repo when it lives under it.

    os.path.relpath raises when the two paths are on different mounts, which is what a temp
    directory on C: is to a checkout on D:. The self-test hands this function a file it wrote
    into a temp directory, so a guard that named files with a bare relpath could not run its own
    self-test on Windows. Found in CI on 2 Jan 2027: "ValueError: path is on mount 'C:', start on
    mount 'D:'" from three guards at once, the first time anything ran their self-tests there.
    """
    try:
        return os.path.relpath(path, ROOT).replace(os.sep, "/")
    except ValueError:
        return os.path.basename(path)


def problems(paths) -> list:
    out = []
    for path in paths:
        svg = open(path, encoding="utf-8").read()
        box = VIEWBOX.search(svg)
        name = _name(path)
        if not box:
            out.append("%s has no viewBox" % name)
            continue
        _vx, _vy, vw, vh = (float(v) for v in box.groups())
        for tag, body in TAG.findall(svg):
            if tag == "path":
                continue
            attrs = dict(ATTR.findall(body))
            span = extents(tag, attrs)
            if span is None:
                continue
            x0, y0, x1, y1 = span
            label = (attrs.get("fill") or "")[:0]
            if y0 < -1 or y1 > vh + 1:
                out.append("%s: <%s> draws from y=%.0f to y=%.0f, outside the %dx%d viewBox"
                           % (name, tag, y0, y1, vw, vh))
            if x1 is not None and x1 > vw + 1:
                out.append("%s: <%s> draws to x=%.0f, outside the %dx%d viewBox"
                           % (name, tag, x1, vw, vh))
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    paths = sorted(glob.glob(os.path.join(IMG, "*.svg")))
    if not paths:
        print("no SVGs under docs/img", file=sys.stderr)
        return 1
    if args.self_test:
        import tempfile
        broken = os.path.join(tempfile.mkdtemp(), "broken.svg")
        with open(broken, "w", encoding="utf-8") as fh:  # write-scope: temp - the self-test writes a broken copy into a temp directory
            fh.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
                     '<rect x="10" y="90" width="20" height="40" fill="#000"/></svg>')
        found = problems([broken])
        if not found:
            print("FAIL: a rect drawn outside the viewBox passed", file=sys.stderr)
            return 1
        print("ok   a rect drawn past the viewBox was rejected")
        return 0
    found = problems(paths)
    for line in found:
        print("FAIL: " + line, file=sys.stderr)
    if found:
        return 1
    print("svg bounds: %d charts, every drawn element inside its viewBox" % len(paths))
    return 0


if __name__ == "__main__":
    sys.exit(main())
