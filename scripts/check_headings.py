#!/usr/bin/env python3
"""One h1 per page, and no heading level skipped.

Found by auditing the served pages for accessible names rather than by reading them: the
landing page went h1 straight to h3, because the hero's report panel used h3 for a block that
is a sibling of the section headings. A screen reader that navigates by level reads that as a
missing level, and a reader who jumps between headings lands in the middle of a structure that
was never declared.

    python3 scripts/check_headings.py
    python3 scripts/check_headings.py --self-test
"""

from __future__ import annotations

import argparse
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEADING = re.compile(r"<h([1-6])\b", re.I)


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
        page = open(path, encoding="utf-8").read()
        # headings inside a template or a script are not headings on the page
        page = re.sub(r"<script\b.*?</script>", " ", page, flags=re.S | re.I)
        page = re.sub(r"<template\b.*?</template>", " ", page, flags=re.S | re.I)
        levels = [int(m.group(1)) for m in HEADING.finditer(page)]
        name = _name(path)
        if not levels:
            continue
        ones = levels.count(1)
        if ones != 1:
            out.append("%s has %d h1 elements; a page states its subject once" % (name, ones))
        for previous, current in zip(levels, levels[1:]):
            if current - previous > 1:
                out.append("%s goes from h%d to h%d with no level between" % (name, previous, current))
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    paths = sorted(glob.glob(os.path.join(ROOT, "docs", "*.html")))
    if args.self_test:
        import tempfile
        broken = os.path.join(tempfile.mkdtemp(), "page.html")
        with open(broken, "w", encoding="utf-8") as fh:  # write-scope: temp - the self-test writes a broken copy into a temp directory
            fh.write("<h1>one</h1><h3>skipped</h3>")
        found = problems([broken])
        if not found:
            print("FAIL: an h1-to-h3 jump passed", file=sys.stderr)
            return 1
        print("ok   an h1-to-h3 jump was rejected")
        return 0
    found = problems(paths)
    for line in found:
        print("FAIL: " + line, file=sys.stderr)
    if found:
        return 1
    print("headings: %d pages, one h1 each, no level skipped" % len(paths))
    return 0


if __name__ == "__main__":
    sys.exit(main())
