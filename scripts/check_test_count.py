"""Keep the test count in the README true.

The README states how many tests this repository has. This collects them the way
CI runs them - `python3 -m unittest discover -s tests`, which is the command the
README itself prints - and fails when the two disagree. It deliberately does not
use pytest: a guard that collects with a different runner than CI uses fails on
a difference that is not drift.

    python3 scripts/check_test_count.py           # check
    python3 scripts/check_test_count.py --write   # update the README
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from atomic_io import atomic_text

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
README = os.path.join(ROOT, "README.md")
RAN = re.compile(r"Ran (\d+) tests?")
# The number only: the lookarounds pin where it sits, so a match is the digits
# and --write replaces exactly those digits and nothing around them.
PATTERN = re.compile(r'''(?<=# )\d+(?= tests)''')


def collected() -> int:
    run = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
        cwd=ROOT, capture_output=True, text=True)
    match = RAN.search(run.stderr) or RAN.search(run.stdout)
    if not match:
        sys.stderr.write(run.stdout[-2000:] + run.stderr[-2000:])
        raise SystemExit("could not read a test count from unittest discover")
    return int(match.group(1))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()

    count = collected()
    with open(README, encoding="utf-8") as fh:
        text = fh.read()
    stated = [int(m.group(0)) for m in PATTERN.finditer(text)]
    if not stated:
        raise SystemExit("README states no test count for this guard to check")
    wrong = sorted({n for n in stated if n != count})
    if not wrong:
        print("README says %d tests, the suite runs %d" % (stated[0], count))
        return 0
    if args.write:
        with atomic_text(README) as fh:
            fh.write(PATTERN.sub(str(count), text))
        print("README updated: %s -> %d tests" % (wrong, count))
        return 0
    print("README says %s tests, the suite runs %d; run scripts/check_test_count.py --write"
          % (wrong, count))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
