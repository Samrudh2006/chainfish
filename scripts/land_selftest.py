#!/usr/bin/env python3
"""Prove this lane's landing gate can refuse, with faults it plants and removes itself.

A gate nobody has seen refuse is a gate nobody knows works. Three faults, each in a finally so a
crashed run does not leave the tree broken:

1. a red suite. The fault is a value changed inside an existing test, not a new test file: a new
   file moves the test count, the count guards fail first, and the gate then refuses naming them
   rather than the suite. Measured here on 2027-01-01: the first version of this script planted a
   test file and got "REFUSED: 2 guard(s) failed: check_test_count_delta, check_test_parity" - a
   correct refusal that proved the wrong half.
2. a guard that prints "cannot decide" and exits 3. Cannot-decide is a refusal at a landing gate
   unless the guard is named in scripts/land_skip.json, so the gate must refuse and name it.
3. with --full, a browser guard that passes with no browser on PATH. This lane declares none, so
   there is nothing to plant; the run says that rather than counting a fault it did not plant.

Nothing is pushed: every run passes --dry-run.

    python3 scripts/land_selftest.py
    python3 scripts/land_selftest.py --full

Exit 0 every plantable fault was caught, 1 one was not, 3 the gate could not be run at all.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST = os.path.join(ROOT, "tests", "test_chainfish.py")
BREAK_FROM = "self.assertEqual(len(res.harvest_targets), 1)"
BREAK_TO = 'self.assertEqual(len(res.harvest_targets), 999, "planted by land_selftest")'
GUARD = os.path.join(ROOT, "scripts", "check_land_selftest_undecided.py")


def run(*extra: str) -> tuple:
    done = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "land.py")]
                          + list(extra) + ["--dry-run", "selftest", "README.md"],
                          cwd=ROOT, capture_output=True, text=True)
    return done.returncode, (done.stdout or "") + (done.stderr or "")


def suite_half() -> list:
    problems = []
    with open(TEST, encoding="utf-8", newline="") as handle:
        original = handle.read()
    if BREAK_FROM not in original:
        return ["the suite fault has nothing to plant: %r is not in tests/test_chainfish.py"
                % BREAK_FROM]
    try:
        # write-scope: temp
        with open(TEST, "w", encoding="utf-8", newline="") as handle:
            handle.write(original.replace(BREAK_FROM, BREAK_TO, 1))
        code, output = run()
    finally:
        # write-scope: temp
        with open(TEST, "w", encoding="utf-8", newline="") as handle:
            handle.write(original)
    if code != 1:
        problems.append("a red suite did not stop the landing: land.py exited %d" % code)
    match = re.search(r"REFUSED: \d+ guard\(s\) failed: (.+)", output)
    if not match:
        problems.append("the refusal named no guard: %r" % output.strip().splitlines()[-3:])
    else:
        named = [part.strip() for part in match.group(1).split(",")]
        if "the test suite" not in named:
            problems.append("the refusal named %r, and the suite is 'the test suite'" % named)
    if "gate run in" not in output:
        problems.append("the gate did not say which environment it ran in: %r"
                        % output.strip().splitlines()[:3])
    if not problems:
        print("ok   a red suite stops the landing, and the refusal names 'the test suite'")
    return problems


def undecided_half() -> list:
    problems = []
    # write-scope: temp
    with open(GUARD, "w", encoding="utf-8") as handle:
        handle.write('#!/usr/bin/env python3\n"""Planted by scripts/land_selftest.py; removed in its finally."""\n'
                     "import sys\n"
                     'print("cannot decide - this probe has nothing to measure", file=sys.stderr)\n'
                     "sys.exit(3)\n")
    os.chmod(GUARD, 0o755)
    try:
        code, output = run()
    finally:
        os.unlink(GUARD)
    if code != 1:
        problems.append("a guard that could not decide did not stop the landing: land.py exited %d"
                        % code)
    if "check_land_selftest_undecided" not in output:
        problems.append("the refusal did not name the undecided guard: %r"
                        % output.strip().splitlines()[-3:])
    if not problems:
        print("ok   a guard that cannot decide refuses the landing, and the refusal names it")
    return problems


def browser_half() -> list:
    import json
    with open(os.path.join(ROOT, "scripts", "land.json"), encoding="utf-8") as handle:
        declared = json.load(handle).get("browser_guards") or []
    if declared:
        return ["this lane now declares %d browser guard(s); plant the fault for each instead of "
                "reporting that there are none" % len(declared)]
    print("ok   0 browser guards are declared in scripts/land.json, so there is no browser fault "
          "to plant here; the count above is 2 of 2 faults this lane can plant, not 3 of 3")
    return []


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--full", action="store_true", help="also check the browser half")
    args = parser.parse_args(argv)

    if not os.path.exists(os.path.join(ROOT, "scripts", "land.py")):
        print("the gate is not in this tree, so nothing was proved", file=sys.stderr)
        return 3

    problems = suite_half() + undecided_half()
    if args.full:
        problems += browser_half()
    for problem in problems:
        print("FAIL  %s" % problem, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
