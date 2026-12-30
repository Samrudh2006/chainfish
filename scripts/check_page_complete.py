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
WRITERS = ["scripts/embed_published_run.py", "scripts/render_charts.py", "scripts/render_figures.py",
           "scripts/check_test_count.py", "scripts/probe_server.py"]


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
        if re.search(r'open\([^)]*,\s*"w"', text):
            out.append("%s still opens its output with a plain write; route it through "
                       "scripts/atomic_io.py" % name)
        if "atomic_text" not in text and "atomic_bytes" not in text:
            out.append("%s does not use scripts/atomic_io.py" % name)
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
    writers = {name: open(os.path.join(ROOT, name), encoding="utf-8").read() for name in WRITERS}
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
        plain = dict(writers, **{"scripts/render_figures.py": 'with open(OUT, "w") as fh:\n    pass\n'})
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
          "%d measurement files parse, %d writers go through atomic_io"
          % (len(pages), smallest, FLOOR_BYTES, len(json_text), len(writers)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
