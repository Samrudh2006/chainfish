#!/usr/bin/env python3
"""A pipeline's exit status is the last command's, so `$?` after a pipe is not the program's.

    python3 tools/thing.py --check 2>&1 | tail -3; echo "exit=$?"

`$?` there is tail's status, which is almost always 0, so a failing guard reports as passing -
and the report is wrong in the direction that hides a fault. Three lanes hit this in one hour
today, one of them after being handed the rule.

This sweeps the shell in this repository - scripts/*.sh and the workflow files - for a line that
carries both a pipe and `$?`. A line like that is reading the status of the wrong process. The
fix is `cmd > /tmp/out.txt 2>&1; rc=$?` or `set -o pipefail` before the pipeline.

    python3 scripts/check_pipe_status.py

What it does not catch, and says so: a pipeline on one line whose status is read on the next.
The shape that cost the lanes today was one line, and a guard that fires on innocent code is a
guard people learn to ignore.
"""

from __future__ import annotations

import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def shell_files() -> list:
    found = sorted(glob.glob(os.path.join(ROOT, "scripts", "*.sh")))
    found += sorted(glob.glob(os.path.join(ROOT, "*.sh")))
    found += sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml")))
    found += sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yaml")))
    found += sorted(glob.glob(os.path.join(ROOT, ".githooks", "*")))
    return [p for p in found if os.path.isfile(p)]


def offending(line: str) -> bool:
    """A pipe and `$?` on the same line, where the pipe is not `||`."""
    if "$?" not in line:
        return False
    stripped = line.split("#", 1)[0]
    # a real pipe: a single | that is not part of || or a case pattern
    for match in re.finditer(r"\|", stripped):
        i = match.start()
        if stripped[i:i + 2] == "||" or stripped[max(0, i - 1):i + 1] == "||":
            continue
        return True
    return False


def main() -> int:
    files = shell_files()
    if not files:
        print("FAIL  no shell file was examined at all, so this is not a pass", file=sys.stderr)
        return 1
    lines = 0
    problems = []
    for path in files:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for number, line in enumerate(fh, 1):
                lines += 1
                if offending(line):
                    problems.append((os.path.relpath(path, ROOT).replace(os.sep, "/"),
                                     number, line.strip()[:110]))
    for path, number, text in problems[:20]:
        print("FAIL  %s:%d reads $? after a pipe: %s" % (path, number, text), file=sys.stderr)
        print("      that is the last command's status, not the program's; use "
              "`cmd > out 2>&1; rc=$?` or `set -o pipefail`", file=sys.stderr)
    if problems:
        print("FAIL  %d line(s) read $? after a pipe" % len(problems), file=sys.stderr)
        return 1
    print("pipe status: %d line(s) across %d shell file(s) examined, none reads $? after a pipe"
          % (lines, len(files)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
