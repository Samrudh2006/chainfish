#!/usr/bin/env python3
"""The suite count may move, but not without a reason written down.

A count compared against a remembered number is not a check: the lane that lost thirteen tests
compared 534 against 537 that it had worked out in its head, and reasoned about a gap of three
while the real numbers were 534 against 530. The number to compare against is the one at the
previous commit, and every movement needs a name.

So: count the test functions at HEAD and at HEAD~1 by the same rule, and refuse a difference that
`scripts/test_count_changes.json` does not explain. Adding cases is a one-line entry in that file;
losing them is a red build with a number attached to it.

The count is static - test functions in tests/*.py, read with ast - so both sides are counted the
same way and neither needs the suite to run. The HEAD side is the working tree, so a lane adding
cases sees the movement before it commits; in CI the working tree is the commit. The count the suite actually runs is checked against
the README by check_test_count, which loads the tests; this is the guard on movement, not on size.

    python3 scripts/check_test_count_delta.py
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLE = os.path.join(ROOT, "scripts", "test_count_changes.json")


def git(*args: str) -> str:
    result = subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else ""


def test_files(rev: str) -> list:
    out = git("ls-tree", "-r", "--name-only", rev, "tests")
    return [p for p in out.splitlines() if p.endswith(".py")]


def count_on_disk() -> int:
    """The count in the working tree, so a lane that adds cases sees the movement before the
    commit rather than after it. In CI the working tree is the commit, so this is the same
    number the tree holds."""
    total = 0
    folder = os.path.join(ROOT, "tests")
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".py"):
            continue
        with open(os.path.join(folder, name), encoding="utf-8") as fh:
            try:
                tree = ast.parse(fh.read())
            except SyntaxError:
                continue
        total += sum(1 for node in ast.walk(tree)
                     if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"))
    return total


def count(rev: str) -> int:
    total = 0
    for path in test_files(rev):
        source = git("show", "%s:%s" % (rev, path))
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue
        total += sum(1 for node in ast.walk(tree)
                     if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"))
    return total


def changes() -> list:
    try:
        with open(TABLE, encoding="utf-8") as fh:
            return json.load(fh).get("changes", [])
    except (OSError, ValueError):
        return []


def main() -> int:
    if not git("rev-parse", "--verify", "--quiet", "HEAD~1"):
        # No parent to compare against: a root commit, or a shallow clone. Cannot decide.
        print("undecided: this clone has no HEAD~1, so the previous count cannot be read "
              "(fetch the history and run again)")
        return 3
    head, previous = count_on_disk(), count("HEAD~1")
    if head == previous:
        print("test count: %d at HEAD and %d at HEAD~1, no movement" % (head, previous))
        return 0
    for entry in changes():
        if entry.get("from") == previous and entry.get("to") == head and str(entry.get("why", "")).strip():
            print("test count: %d -> %d, and scripts/test_count_changes.json says why: %s"
                  % (previous, head, entry["why"]))
            return 0
    print("FAIL  the test count moved from %d at HEAD~1 to %d at HEAD, and "
          "scripts/test_count_changes.json carries no entry explaining it" % (previous, head),
          file=sys.stderr)
    print("      add {\"from\": %d, \"to\": %d, \"why\": \"...\"} there: a count that can only be "
          "compared against a remembered number is not a check" % (previous, head), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
