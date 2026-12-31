#!/usr/bin/env python3
"""The console must not show a visitor an internal path in place of their own file.

The tool names the path it was handed. In the browser that path is /work/<name>,
which is not a place the visitor has ever seen, so a refusal read
"/work/refusal-demo.html is empty (0 bytes)" - the page telling someone it lost
the file they just picked. The console now swaps that path for the name they
chose before it draws the text.

This reads the record eval/console_refusal.py measured in a real Chrome, and
fails when the record shows an internal path, when it does not name the visitor's
file, or when the page has changed since the record was taken - a record that no
longer describes the page is a claim about a page that no longer exists.

    python3 scripts/check_console_refusal.py
    python3 scripts/check_console_refusal.py --self-test
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "console.html")
RECORD = os.path.join(ROOT, "eval", "console-refusal.json")


def problems(record: dict, page_sha: str) -> list:
    out = []
    if not record:
        return ["eval/console-refusal.json is missing: nothing has measured what the console "
                "shows a visitor"]
    if record.get("page_sha256") != page_sha:
        out.append("the record was measured against docs/console.html %s and the page is now %s: "
                   "re-run eval/console_refusal.py"
                   % (str(record.get("page_sha256"))[:12], page_sha[:12]))
    cases = record.get("cases") or []
    if len(cases) < 2:
        out.append("the record carries %d case(s); it needs the refused empty file and a real "
                   "page, because a refusal and a finished run print different paths" % len(cases))
    for case in cases:
        if case.get("internal_path_shown"):
            out.append("%r showed a path under /work/: %r"
                       % (case.get("case"), (case.get("message") or "")[:100]))
        if not (case.get("message") or "").strip():
            out.append("%r carries no message, so it does not show what the page drew"
                       % case.get("case"))
        if case.get("overflow_px"):
            out.append("%r leaves the page %dpx wider than its viewport at 390"
                       % (case.get("case"), case["overflow_px"]))
        if case.get("names_the_visitor_file") is False:
            out.append("%r does not name the file the visitor chose: %r"
                       % (case.get("case"), (case.get("message") or "")[:100]))
    scrolling = sum(1 for case in cases if case.get("overflow_px"))
    if record.get("widths_that_scroll_sideways") != scrolling:
        out.append("the record says %r width(s) scroll and its own cases say %d"
                   % (record.get("widths_that_scroll_sideways"), scrolling))
    counted = sum(1 for case in cases if case.get("internal_path_shown"))
    if record.get("internal_paths_shown") != counted:
        out.append("the record says %r internal path(s) and its own cases say %d"
                   % (record.get("internal_paths_shown"), counted))
    return out


def _sha(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true",
                        help="break the record and require this guard to reject it")
    args = parser.parse_args(argv)
    with open(RECORD, encoding="utf-8") as fh:
        record = json.load(fh)
    page_sha = _sha(PAGE)

    if args.self_test:
        broken = 0
        first = dict((record.get("cases") or [{}])[0])
        cases = {
            "a case shows an internal path": dict(record, cases=[dict(first, internal_path_shown=True)]
                                                  + list(record.get("cases") or [])[1:]),
            "a case stops naming the visitor's file": dict(
                record, cases=[dict(first, names_the_visitor_file=False)]
                + list(record.get("cases") or [])[1:]),
            "the record was taken against another page": dict(record, page_sha256="0" * 64),
            "the record carries only one case": dict(record, cases=[first]),
            "the count disagrees with the cases": dict(record, internal_paths_shown=3),
            "a case that leaves the page wider than its viewport": dict(
                record, cases=[dict(first, overflow_px=120)] + list(record.get("cases") or [])[1:]),
        }
        folder = tempfile.mkdtemp(prefix="console-refusal-")
        try:
            for why, case in cases.items():
                path = os.path.join(folder, "console-refusal.json")
                with open(path, "w", encoding="utf-8") as fh:  # write-scope: temp - a broken copy of the record, in a temp directory
                    json.dump(case, fh)
                with open(path, encoding="utf-8") as fh:
                    if problems(json.load(fh), page_sha):
                        broken += 1
                    else:
                        print("FAIL the guard accepted a record where %s" % why, file=sys.stderr)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        if broken != len(cases):
            return 1
        print("ok   %d of %d broken records rejected" % (broken, len(cases)))
        return 0

    found = problems(record, page_sha)
    for problem in found:
        print("FAIL  %s" % problem, file=sys.stderr)
    if found:
        return 1
    print("console refusal: %d case(s) read, measured against docs/console.html %s, no line "
          "names a path under /work/, the refusal names the file the visitor chose, and neither "
          "case moves the page sideways at 390"
          % (len(record.get("cases") or []), page_sha[:12]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
