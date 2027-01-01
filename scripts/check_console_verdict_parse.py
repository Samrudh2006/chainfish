#!/usr/bin/env python3
"""The console reads the command line's summary, so the two must still agree.

docs/console.html promotes a visitor's own verdict by matching the tool's printed summary with
a regular expression. That makes the printed format an interface, and nothing was checking it:
when the summary began laying its labels out with a two-space indent, the console's pattern -
anchored to a "verdict" at column zero - stopped matching, and the reader's verdict was never
promoted. The panel kept the demo's numbers in the DOM and was hidden, so the only place a
visitor's own score appeared was inside the terminal transcript, under a larger published
verdict for a different page. Measured 2026-01-01 on the live console: #verdict read
"verdict on" with "published verdict MALICIOUS 100/100" before a run, and plain "verdict"
(hidden) with the same stale text after one.

This runs the command line, takes the pattern the page actually carries, and requires it to
match. A format change on either side is caught here rather than by a reader who cannot find
their own score.

    python3 scripts/check_console_verdict_parse.py
    python3 scripts/check_console_verdict_parse.py --self-test
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "console.html")
SAMPLE = os.path.join("docs", "engine", "samples", "office365-demo.html")
PATTERN = re.compile(r"\.match\(/(\^.*?verdict.*?)/m\)")


def page_patterns() -> list:
    with open(PAGE, encoding="utf-8") as fh:
        page = fh.read()
    return PATTERN.findall(page)


def summary() -> str:
    with tempfile.TemporaryDirectory(dir="/tmp" if os.path.isdir("/tmp") else None) as tmp:
        out = subprocess.run([sys.executable, "-m", "chainfish", "analyze", SAMPLE,
                              "--out", os.path.join(tmp, "case")],
                             cwd=ROOT, capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit("the tool could not analyse the sample: %s" % (out.stderr or out.stdout).strip()[-300:])
    return out.stdout


def problems(patterns: list, text: str) -> list:
    out = []
    if not patterns:
        return ["docs/console.html carries no verdict pattern, so this check examined nothing"]
    for pattern in patterns:
        try:
            compiled = re.compile(pattern.replace("\\/", "/"), re.M)
        except re.error as exc:
            out.append("the page's verdict pattern %r does not compile: %s" % (pattern, exc))
            continue
        if not compiled.search(text):
            out.append("the page's verdict pattern %r does not match the tool's own summary, so a "
                       "visitor's verdict would never be promoted" % pattern)
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true",
                        help="require this to reject a pattern that no longer matches")
    args = parser.parse_args(argv)

    text = summary()
    patterns = page_patterns()

    if args.self_test:
        anchored = [p.replace("^\\s*", "^") for p in patterns]
        if not problems(anchored, text):
            print("FAIL  a column-zero pattern was accepted against an indented summary", file=sys.stderr)
            return 1
        if problems(patterns, text):
            print("FAIL  the page's own pattern was refused: %s" % problems(patterns, text), file=sys.stderr)
            return 1
        print("ok   the indented summary is refused by a column-zero pattern and accepted by the page's")
        return 0

    found = problems(patterns, text)
    for problem in found:
        print("FAIL  %s" % problem, file=sys.stderr)
    if found:
        return 1
    print("console verdict parse: %d pattern(s) in the page match the tool's summary (%s)"
          % (len(patterns), SAMPLE))
    return 0


if __name__ == "__main__":
    sys.exit(main())
