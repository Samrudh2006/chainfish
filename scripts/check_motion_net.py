#!/usr/bin/env python3
"""The motion net's contract, held by a check rather than by a comment.

The fault this exists for, found in a sibling repository and present here: the safety timer's
delay was written twice (450 ms at parse time and again on load) while the file's own header said
1.2 s, and a third net in the page added the "everything is finished" class at 1400 ms. The net
revealed the whole page, so a stagger below the fold finished before a reader could scroll to it -
a stagger the code claimed and no reader ever saw.

The contract, in one place:

  * the delay is one constant, and its number appears once in the file;
  * the header states what the timer does and carries no delay number of its own;
  * the net is scheduled once, from the constant, and nothing schedules the old finishAll;
  * the net reveals only what is on screen, and leaves the rest to the observers;
  * no page carries a second net of its own.

    python3 scripts/check_motion_net.py
"""

from __future__ import annotations

import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SYSTEM = os.path.join(ROOT, "docs", "system.js")


def main() -> int:
    try:
        with open(SYSTEM, encoding="utf-8") as fh:
            source = fh.read()
    except OSError as exc:
        print("FAIL  docs/system.js is missing or unreadable (%s)" % exc, file=sys.stderr)
        return 1

    problems = []
    constant = re.search(r"var NET_MS = (\d+);", source)
    if not constant:
        problems.append("no `var NET_MS = <number>;` declaration: the delay is not one constant")
    else:
        number = constant.group(1)
        seen = len(re.findall(r"(?<![\w.])%s(?![\w.])" % number, source))
        if seen != 1:
            problems.append("the delay %s appears %d time(s) in docs/system.js: the number is "
                            "meant to be written once, where it is declared" % (number, seen))

    header = source[:source.find("*/") + 2] if "*/" in source else ""
    stated = re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(ms|s)(?![\w])", header)
    if stated:
        problems.append("the header states a delay of its own (%s): it should say what the timer "
                        "does and leave the number to the constant"
                        % ", ".join("%s %s" % pair for pair in stated))

    schedules = len(re.findall(r"setTimeout\(netReveal, NET_MS\)", source))
    if schedules != 1:
        problems.append("the net is scheduled %d time(s): it should be scheduled once, from the "
                        "constant" % schedules)
    if re.search(r"setTimeout\(finishAll", source):
        problems.append("something still schedules finishAll, which reveals the whole page and "
                        "ends the stagger below the fold before a reader reaches it")

    body = source[source.find("function netReveal()"):]
    body = body[:body.find("\n  }")] if "function netReveal()" in source else ""
    if not body:
        problems.append("there is no netReveal() to inspect")
    else:
        unguarded = [line.strip() for line in body.splitlines()
                     if "reveal(" in line and "onScreen(" not in line
                     and not line.strip().startswith("*")]
        if unguarded:
            problems.append("netReveal() reveals without asking whether the element is on screen "
                            "(%s): a net that reveals everything is a stagger no reader below the "
                            "fold ever sees" % unguarded[0][:70])

    pages = [p for p in glob.glob(os.path.join(ROOT, "docs", "*.html"))]
    for path in pages:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        if "mo-done" in text:
            problems.append("%s carries its own net: mo-done is the whole-page reveal this file "
                            "is supposed to be the only place for"
                            % os.path.relpath(path, ROOT).replace(os.sep, "/"))

    for problem in problems:
        print("FAIL  %s" % problem, file=sys.stderr)
    if problems:
        return 1
    print("motion net: one constant used once (%s ms), the header states no delay, one schedule, "
          "the net reveals only what is on screen, and no page carries a net of its own"
          % (constant.group(1) if constant else "?"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
