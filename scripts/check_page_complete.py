#!/usr/bin/env python3
"""No published page or measurement file may be a prefix of itself.

A run killed between the truncate and the last write leaves a page that still draws its header
and has lost its footer and its script: plausible rather than obviously broken, so it ships.
Measured on 30 Dec 2026 - a plain writer left a prefix in 5 of 5 interrupted rounds, a temp file
moved on with os.replace was intact 5 of 5 - which is why the writers now go through
scripts/atomic_io.py.

This is the second half: the shape of the finished thing. Every published page ends with
</html> and a newline and is above a size floor (the smallest real page here is 5,522 bytes, so
2,000 catches a page that lost its tail without catching a genuinely small one); every JSON the
pages read parses; and no writer of a published file opens its target with a plain write.

    python3 scripts/check_page_complete.py
    python3 scripts/check_page_complete.py --self-test
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
EVAL = os.path.join(ROOT, "eval")
FLOOR_BYTES = 2000
# Every script under scripts/, not a list somebody typed. A writer added tomorrow is scanned
# without this file changing, which is the difference between an enumeration and a memory.
WRITE_OPEN = re.compile(r"""open\([^)]*,\s*["'](?:w|wb|a)["']""")
MARKER = "# write-scope: temp"


def page_problems(name: str, text: str) -> list:
    out = []
    if not text.rstrip().endswith("</html>"):
        out.append("%s does not end with </html>: it is a prefix of a page" % name)
    if not text.endswith("\n"):
        out.append("%s does not end with a newline" % name)
    if len(text.encode("utf-8")) < FLOOR_BYTES:
        out.append("%s is %d bytes, below the %d-byte floor for a published page"
                   % (name, len(text.encode("utf-8")), FLOOR_BYTES))
    return out


def problems(pages: dict, json_text: dict, writers: dict) -> list:
    out = []
    for name, text in sorted(pages.items()):
        out += page_problems(name, text)
    for name, text in sorted(json_text.items()):
        try:
            json.loads(text)
        except ValueError as exc:
            out.append("eval/%s does not parse (%s): a truncated measurement renders as a page "
                       "with no data" % (name, exc))
    for name, text in sorted(writers.items()):
        lines = text.split("\n")
        for number, line in enumerate(lines, 1):
            if not WRITE_OPEN.search(line):
                continue
            # A plain write is allowed only where it is declared as writing into a temporary of
            # its own making - a self-test copying the tree, not a published file. The marker is
            # at the site so the reason travels with the line.
            if MARKER in line or (number >= 2 and MARKER in lines[number - 2]):
                continue
            out.append("%s:%d opens a path for writing without scripts/atomic_io.py and without "
                       "the %r marker: %s" % (name, number, MARKER, line.strip()[:80]))
    return out


def load() -> tuple:
    pages = {}
    for name in sorted(os.listdir(DOCS)):
        if name.endswith(".html"):
            pages[name] = open(os.path.join(DOCS, name), encoding="utf-8").read()
    json_text = {}
    for name in sorted(os.listdir(EVAL)):
        if name.endswith(".json"):
            json_text[name] = open(os.path.join(EVAL, name), encoding="utf-8").read()
    writers = {}
    for name in sorted(os.listdir(os.path.join(ROOT, "scripts"))):
        if name.endswith(".py") and name not in ("atomic_io.py", "check_page_complete.py"):
            writers["scripts/" + name] = open(os.path.join(ROOT, "scripts", name), encoding="utf-8").read()
    return pages, json_text, writers


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    pages, json_text, writers = load()

    if args.self_test:
        found = problems(pages, json_text, writers)
        if found:
            print("self-test: the committed files do not derive: %s" % "; ".join(found))
            return 1
        name = "index.html"
        truncated = dict(pages, **{name: pages[name][: len(pages[name]) * 6 // 10]})
        if not page_problems(name, truncated[name]):
            print("self-test: a page cut to 60%% of its length was accepted")
            return 1
        cut_json = dict(json_text, **{"results.json": json_text["results.json"][:200]})
        if not problems({}, cut_json, {}):
            print("self-test: a truncated measurement file was accepted")
            return 1
        plain = dict(writers, **{"scripts/_plant.py": 'with open("docs/index.html", "w") as fh:\n    pass\n'})
        if not problems({}, {}, plain):
            print("self-test: a plain in-place writer was accepted")
            return 1
        print("self-test: pages, measurements and writers derive; a page cut to 60%%, a truncated "
              "JSON and a plain writer all fail")
        return 0

    found = problems(pages, json_text, writers)
    if found:
        print("\n".join(found))
        return 1
    smallest = min(len(t.encode("utf-8")) for t in pages.values())
    print("page-complete: %d pages end with </html> and a newline (smallest %d bytes, floor %d), "
          "%d measurement files parse, %d scripts scanned for plain writes"
          % (len(pages), smallest, FLOOR_BYTES, len(json_text), len(writers)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
