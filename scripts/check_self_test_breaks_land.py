#!/usr/bin/env python3
"""A self-test that plants a fault by replacing a string has to prove it replaced something.

The two directions of the same fault, both measured on 2 Jan 2027:

    check_comparison_table.py  the literal it replaced had moved, so the replace matched nothing,
                               and the case said "the chainfish row is gone, so the break changed
                               nothing" and exited 1. Honest red, investigated, fixed.
    check_scores.py            the literal it replaced had moved, the replace matched nothing, and
                               the case said "ok a wrong score was rejected" and exited 0: the
                               mismatch it counted was the table's own, already there before the
                               break. Green for a reason that was not the break, which nobody
                               investigates.

So: every `.replace(` in a self-test that builds a broken document must be followed, within a few
lines, by a check that the document actually differs from the one it started from. This reads the
guard sources for that check rather than trusting the habit.

    python3 scripts/check_self_test_breaks_land.py
    python3 scripts/check_self_test_breaks_land.py --self-test

Exit 0 every self-test proves its break landed, 1 a self-test that cannot tell, 3 no guards to read.
"""
from __future__ import annotations

import argparse
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# A replace that is not a planted document fault: a regex pattern rewritten before it is compiled,
# and the case that follows asserts on the parse outcome instead.
ALLOWED = {
    "scripts/check_console_verdict_parse.py":
        "the replace is on a regex pattern before compiling it, not on a document, and the case "
        "after it asserts on what the pattern parses",
}

ASSIGN = re.compile(r"^(\s*)(\w+)\s*=\s*(?:\w+(?:\[[^\]]+\])?)\.replace\(")
WINDOW = 14


def self_test_region(lines: list) -> int:
    for index, line in enumerate(lines):
        if "args.self_test" in line:
            return index
    return -1


def sites(source: str) -> list:
    """Every planted replace in the self-test region: (line number, variable, original, proven)."""
    lines = source.splitlines()
    start = self_test_region(lines)
    if start < 0:
        return []
    found = []
    for index in range(start, len(lines)):
        match = ASSIGN.match(lines[index])
        if not match:
            continue
        name = match.group(2)
        # the original is whatever `.replace(` was called on, read from the same line
        original = re.search(r"=\s*(\w+)(?:\[[^\]]+\])?\.replace\(", lines[index]).group(1)
        window = "\n".join(lines[index:index + WINDOW])
        # The check has to name the variable this replace produced. "changed nothing" somewhere
        # three lines below is not a proof: the next case's check sits there, and a proximity rule
        # is satisfied by accident. Main asked for this on 2 Jan 2027, and the accidental case is
        # in this guard's own --self-test so the census cannot pass on a coincidence either.
        proven = (re.search(r"\b%s\s*==\s*\w+" % name, window) is not None
                  or re.search(r"\b%s\s*!=\s*\w+" % name, window) is not None)
        found.append((index + 1, name, original, bool(proven)))
    return found


def scan() -> tuple:
    unproven, proven, guards = [], 0, 0
    for path in sorted(glob.glob(os.path.join(ROOT, "scripts", "check_*.py"))):
        name = os.path.relpath(path, ROOT).replace(os.sep, "/")
        if name == "scripts/check_all.py":
            continue
        source = open(path, encoding="utf-8").read()
        if "--self-test" not in source:
            continue
        found = sites(source)
        if not found:
            continue
        guards += 1
        if name in ALLOWED:
            continue
        for line, variable, original, ok in found:
            if ok:
                proven += 1
            else:
                unproven.append("%s:%d  %s = %s.replace(...) with no check that it changed anything"
                                % (name, line, variable, original))
    return unproven, proven, guards


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        landing = ("def main():\n"
                   "    if args.self_test:\n"
                   "        bad = page.replace('a', 'b')\n"
                   "        if bad == page:\n"
                   "            return 1\n")
        dead = ("def main():\n"
                "    if args.self_test:\n"
                "        bad = page.replace('a', 'b')\n"
                "        if not problems(bad):\n"
                "            return 1\n")
        # A break with no check at all, and a break whose only nearby check belongs to another
        # case: both must be refused, or the census is a proximity rule that a coincidence passes.
        accident = ("def main():\n"
                    "    if args.self_test:\n"
                    "        bad = page.replace('a', 'b')\n"
                    "        other = 1\n"
                    "        if other == page:\n"
                    "            return 1\n")
        cases = [("a break that proves it landed", landing, True),
                 ("a break with no check at all", dead, False),
                 ("a break whose nearby check belongs to another case", accident, False)]
        for label, source, want_proven in cases:
            found = sites(source)
            got = bool(found) and found[0][3]
            if got != want_proven:
                print("self-test: %s was %s" % (label, "accepted" if got else "refused"),
                      file=sys.stderr)
                return 1
        print("self-test: a proven break passes, a break with no check is caught, and so is one "
              "whose nearby check names another variable")
        return 0
    unproven, proven, guards = scan()
    if not guards:
        print("cannot decide: no guard in this tree has a self-test to read", file=sys.stderr)
        return 3
    for line in unproven:
        print("FAIL  " + line, file=sys.stderr)
    if unproven:
        return 1
    print("self-test breaks: %d planted replace(s) in %d guard self-test(s), each followed by a "
          "check that the document changed" % (proven, guards))
    return 0


if __name__ == "__main__":
    sys.exit(main())
