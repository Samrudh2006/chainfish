"""Both test runners have to collect the same suite.

unittest and pytest do not collect the same tests. A lane tonight ran unittest and
collected 14 of its 21 tests while CI ran pytest and collected all 21 - seven
invisible, including the one that was red. The suite printed "ok", which is exactly
how a smaller suite looks like a pass.

This counts what each runner collects and fails when the numbers differ. pytest is
required for the check rather than optional: a comparison that silently does not
happen is the failure this exists to catch.

    python3 scripts/check_test_parity.py
"""

from __future__ import annotations

import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def unittest_count() -> int:
    run = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                         cwd=ROOT, capture_output=True, text=True)
    found = re.search(r"Ran (\d+) tests?", run.stderr or "") or re.search(r"Ran (\d+) tests?", run.stdout or "")
    if not found:
        raise SystemExit("could not read a test count from unittest discover")
    return int(found.group(1))


def pytest_count() -> int:
    try:
        import pytest  # noqa: F401
    except ImportError:
        print("test parity: pytest is not installed, so the two runners cannot be compared.\n"
              "  pip install pytest\n"
              "A suite missing tests must not read green, so this is a failure rather than a skip.",
              file=sys.stderr)
        return -1
    run = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q"],
                         cwd=ROOT, capture_output=True, text=True)
    found = re.search(r"(\d+) tests? collected", run.stdout or "")
    if not found:
        print((run.stdout or "")[-1500:] + (run.stderr or "")[-1500:], file=sys.stderr)
        raise SystemExit("could not read a test count from pytest")
    return int(found.group(1))


def main() -> int:
    unit = unittest_count()
    py = pytest_count()
    if py < 0:
        return 1
    print("unittest %d tests | pytest %d tests" % (unit, py))
    if unit != py:
        print("test parity: the runners collect different suites (%d against %d); CI runs unittest, "
              "so the missing tests are invisible where it matters" % (unit, py), file=sys.stderr)
        return 1
    print("both runners collect the same %d tests" % unit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
