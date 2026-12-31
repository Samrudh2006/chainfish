"""Keep the test count in the README true.

The README states how many tests this repository has. This collects them with the
loader CI runs them with - `unittest discover -s tests`, the command the README itself
prints - and fails when the two disagree. It collects rather than runs: a count needs
the set, not the suite. It deliberately does not use pytest: a guard that collects
with a different runner than CI uses fails on a difference that is not drift.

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
# The number only: the lookarounds pin where it sits, so a match is the digits
# and --write replaces exactly those digits and nothing around them.
PATTERN = re.compile(r'''(?<=# )\d+(?= tests)''')


# The count, without running the suite. This loads the tests through the same loader CI
# uses and asks how many it built; a test body never runs. Measured 2026-12-31 on this
# machine: 0.08s against 5.8s for the run, and both say 130, so the number a reader gets
# is the number the suite runs, so the figure a reader gets is the figure CI runs. This was
# 5.8s of a 37s gate, twice over, for a figure that
# only needs collecting. The run still happens once, in check_all, and its "Ran N tests"
# line is printed in the same output, so a count that stopped matching the run would show
# up as two different numbers rather than as a quiet pass.
LOADER = """
import sys, unittest
loader = unittest.TestLoader()
suite = loader.discover('tests')
for error in loader.errors:
    sys.stderr.write(error + chr(10))
if loader.errors:
    raise SystemExit(1)
print(suite.countTestCases())
"""


def collected() -> int:
    run = subprocess.run([sys.executable, "-c", LOADER],
                         cwd=ROOT, capture_output=True, text=True)
    if run.returncode != 0 or not run.stdout.strip().isdigit():
        # An import that fails is a test that would have errored, not a test that vanished;
        # refuse rather than read a smaller number as the truth.
        sys.stderr.write(run.stdout[-2000:] + run.stderr[-2000:])
        raise SystemExit("could not count the tests unittest collects")
    return int(run.stdout.strip())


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
        print("README says %d tests, unittest collects %d" % (stated[0], count))
        return 0
    if args.write:
        with atomic_text(README) as fh:
            fh.write(PATTERN.sub(str(count), text))
        print("README updated: %s -> %d tests" % (wrong, count))
        return 0
    print("README says %s tests, unittest collects %d; run scripts/check_test_count.py --write"
          % (wrong, count))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
