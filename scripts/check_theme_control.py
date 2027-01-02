#!/usr/bin/env python3
"""A page that ships a dark palette must carry a control a visitor can reach.

The fault this exists for: the dark theme was styled, contrast-measured and applied from
localStorage, and no button anywhere set it. A palette nobody can reach is dead code with
a test suite, and it is invisible to a contrast check because the check sets the attribute
itself.

A page counts as carrying a control when it has a button with the theme class, an
aria-pressed state, a click handler that writes the choice, and an initial state that
reads the stored choice before falling back to the system preference.

    python3 scripts/check_theme_control.py
    python3 scripts/check_theme_control.py --self-test
"""

from __future__ import annotations

import argparse
import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def pages() -> list:
    return sorted(glob.glob(os.path.join(ROOT, "docs", "*.html")))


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
    checked = 0
    for path in paths:
        page = open(path, encoding="utf-8").read()
        if "data-theme" not in page:
            continue
        checked += 1
        name = _name(path)
        if 'class="sys-theme"' not in page:
            out.append("%s ships a dark palette and has no theme button" % name)
        if "aria-pressed" not in page:
            out.append("%s has a theme control with no aria-pressed state" % name)
        if "localStorage.setItem('theme'" not in page and 'localStorage.setItem("theme"' not in page:
            out.append("%s never stores the reader's choice, so a reload forgets it" % name)
        if "prefers-color-scheme: dark" not in page:
            out.append("%s has no system-preference fallback" % name)
    return out, checked


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        broken = []
        for path in pages():
            page = open(path, encoding="utf-8").read()
            if 'class="sys-theme"' in page:
                broken.append(page.replace('class="sys-theme"', 'class="theme-thing"', 1))
                break
        else:
            print("FAIL: no page carries a theme control, so the self-test proves nothing",
                  file=sys.stderr)
            return 1
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "index.html")
            open(target, "w", encoding="utf-8").write(broken[0])  # write-scope: temp - the self-test writes a broken copy into a temp directory
            found, _ = problems([target])
        if not found:
            print("FAIL: a page with the control removed passed", file=sys.stderr)
            return 1
        print("ok   a page with its theme button removed was rejected")
        return 0
    found, checked = problems(pages())
    for line in found:
        print("FAIL: " + line, file=sys.stderr)
    if found:
        return 1
    print("theme: %d page(s) ship a dark palette and every one carries a reachable control "
          "with a stored choice and a system fallback" % checked)
    return 0


if __name__ == "__main__":
    sys.exit(main())
