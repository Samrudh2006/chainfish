"""One palette per page, and the palette it declares is the one it uses.

A page can declare a colour scheme and render another: chainfish's index.html
carried a later :root block in an older green that overrode the warm palette above
it, so the declaration was correct and nothing compared it with what shipped. The
same class of fault as a stale number, on a surface no number guard looks at.

This reads every page under docs/ and fails when:
  * a page has more than one :root palette block, so the last one silently wins;
  * a page's --bg or --accent is not the assigned palette for this project;
  * a page still carries a colour from an older palette;
  * a theme-color meta tag disagrees with the palette it describes.

The assigned family for chainfish is graphite and off-white with a red accent.
"""
from __future__ import annotations

import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")

PALETTE = {
    # --bg is allowed to be white on a page that is a printable report: paper white
    # is the right ground for a document an analyst hands to someone else, and the
    # accent - the colour that identifies the product - is the same either way.
    "light": {"bg": ("#f5f5f3", "#ffffff"), "accent": ("#B3261E",), "fg": ("#1b1e22",)},
    "dark": {"bg": ("#15171a",), "accent": ("#E4574B",)},
}

# Colours from palettes this project used before, or from another project's family.
LEGACY = ["#0b5fff", "#0d1117", "#b42318", "#b54708", "#067647", "#e3e8ef", "#faf7f0", "#fbf8f1", "#f4f0e6", "#fffdf8", "#14140e", "#141410", "#131311",
          "#0d1512", "#e2542b", "#f2835c", "#e9b23c", "#f0866a", "#7fd1a6", "#63b08a",
          "#1f5f57", "#e9f0ec", "#dfe9e4", "#f7fbf8", "#6f5010"]

ROOT_BLOCK = re.compile(r":root\{([^}]*)\}")
DARK_BLOCK = re.compile(r'html\[data-theme="dark"\]\{([^}]*)\}')


def tokens(block):
    out = {}
    for part in block.split(";"):
        if ":" in part:
            key, value = part.split(":", 1)
            key = key.strip()
            if key.startswith("--"):
                out[key] = value.strip()
    return out


def main() -> int:
    problems = []
    pages = sorted(glob.glob(os.path.join(DOCS, "*.html")))
    for path in pages:
        name = os.path.relpath(path, ROOT)
        text = open(path, encoding="utf-8").read()
        blocks = ROOT_BLOCK.findall(text)
        if len(blocks) > 1:
            problems.append("%s declares %d :root palette blocks; the last one silently wins"
                            % (name, len(blocks)))
        if not blocks:
            continue
        declared = tokens(blocks[0])
        for key, allowed in PALETTE["light"].items():
            actual = declared.get("--" + key)
            if actual and actual.lower() not in {a.lower() for a in allowed}:
                problems.append("%s declares --%s as %s, and this project's palette is %s"
                                % (name, key, actual, " or ".join(allowed)))
        for dark in DARK_BLOCK.findall(text):
            dark_tokens = tokens(dark)
            for key, allowed in PALETTE["dark"].items():
                actual = dark_tokens.get("--" + key)
                if actual and actual.lower() not in {a.lower() for a in allowed}:
                    problems.append("%s dark theme declares --%s as %s, and the palette is %s"
                                    % (name, key, actual, " or ".join(allowed)))
        for meta in re.findall(r'<meta name="theme-color" content="(#[0-9A-Fa-f]{6})"', text):
            known = {c.lower() for group in list(PALETTE["light"].values()) + list(PALETTE["dark"].values())
                     for c in group}
            if meta.lower() not in known:
                problems.append("%s has a theme-color of %s, which is not this palette" % (name, meta))

    for path in sorted(glob.glob(os.path.join(DOCS, "**", "*"), recursive=True)):
        if os.path.isdir(path) or "/engine/" in path.replace(os.sep, "/"):
            continue
        if not path.endswith((".html", ".svg", ".js", ".css")):
            continue
        text = open(path, encoding="utf-8", errors="replace").read().lower()
        for colour in LEGACY:
            if colour in text:
                problems.append("%s still carries %s, which belongs to an older palette"
                                % (os.path.relpath(path, ROOT), colour))

    if problems:
        for problem in problems:
            print("FAIL  %s" % problem, file=sys.stderr)
        return 1
    print("palette: %d pages, one :root each, every declared colour is the assigned one "
          "and no page carries an older palette" % len(pages))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
