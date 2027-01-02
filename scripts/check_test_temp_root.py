#!/usr/bin/env python3
"""A test module may not make its own temporary directory.

One root per run (`tests/temp_root.py`) is what keeps a long test night from filling /tmp until
nothing can mkdir. That holds only while every case uses it: a new case calling
`tempfile.mkdtemp()` directly brings the leak back, one directory per case, and nothing notices
until the box stops answering.

Measured 2027-01-02: a lane was dead for five wakes on `mkdir: cannot create directory
'/tmp/.tools': Too many links` - it could not read a tree, let alone land - because /tmp held
thousands of directories that test runs had made and never removed. Converting the call sites was
the fix; this is what stops the next one arriving.

    python3 scripts/check_test_temp_root.py
"""

from __future__ import annotations

import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, "tests")

# The one file allowed to call it: it makes the single run root every case lives under.
ALLOWED = {"temp_root.py"}
CALL = re.compile(r"\btempfile\.mkdtemp\(|(?<![.\w])mkdtemp\(")
# The module that declares the run root itself: `_RUN_ROOT = tempfile.mkdtemp(...)` is the one call
# that is supposed to be there, whether it lives in temp_root.py or in the test module that owns it.
DECLARES_RUN_ROOT = re.compile(r"^\s*_RUN_ROOT\s*=\s*tempfile\.mkdtemp\(")


def offenders(directory: str = TESTS) -> list:
    found = []
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".py") or name in ALLOWED:
            continue
        path = os.path.join(directory, name)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="replace") as handle:
            for number, line in enumerate(handle, 1):
                stripped = line.lstrip()
                if stripped.startswith("#"):
                    continue
                if DECLARES_RUN_ROOT.match(line):
                    continue
                if CALL.search(line):
                    found.append("%s:%d" % (name, number))
    return found


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.parse_args(argv)
    found = offenders()
    if found:
        print("PROBLEM %d test module(s) make their own temporary directory instead of one case "
              "under the run root: %s" % (len(found), ", ".join(found)))
        print("        use tests/temp_root.py's mkcase(): one root per run, one directory per case")
        return 1
    print("ok    no test module makes its own temporary directory; every case lives under the "
          "run root")
    return 0


if __name__ == "__main__":
    sys.exit(main())
