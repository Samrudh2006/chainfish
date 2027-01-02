#!/usr/bin/env python3
"""Every limit the README states must name the test or guard that makes it true.

The README's honest-limits section used to be eight sentences and nothing behind them. Each
now names its evidence, and this fails if a named test stops existing - which is how a limit
quietly becomes an assertion again.

    python3 scripts/check_limits_backed.py
    python3 scripts/check_limits_backed.py --self-test
"""
from __future__ import annotations

import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
README = os.path.join(ROOT, "README.md")
TESTS = os.path.join(ROOT, "tests", "test_chainfish.py")


def problems(readme: str, suite: str) -> list:
    out = []
    start = readme.find("## Honest limits")
    end = readme.find("## Commands", start)
    section = readme[start:end] if start >= 0 else ""
    if not section:
        return ["the README has no honest-limits section"]
    table = re.search(r"\*\*How each of these is checked\.\*\*(.*?)(?=\n## |\Z)", section, re.S)
    if not table:
        return ["the honest-limits section does not map each limit to its evidence"]
    rows = re.findall(r"^\| ([^|]+) \| ([^|]+) \|$", table.group(1), re.M)
    rows = [r for r in rows if r[0].strip().lower() != "limit"]
    limits = [l for l in re.findall(r"^- (.+)$", section, re.M)]
    if len(rows) < len(limits):
        out.append("%d limits but %d rows in the evidence table" % (len(limits), len(rows)))
    for limit, evidence in rows:
        for name in re.findall(r"`([^`]+)`", evidence):
            if name.startswith("test_"):
                if ("def %s(" % name) not in suite:
                    out.append("the table names %s, which is not in the test suite" % name)
            elif name.endswith(".py"):
                if not os.path.exists(os.path.join(ROOT, name)):
                    out.append("the table names %s, which does not exist" % name)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    readme = open(README, encoding="utf-8").read()
    suite = open(TESTS, encoding="utf-8").read()
    if args.self_test:
        if problems(readme, suite):
            print("self-test: the committed README does not derive: %s" % problems(readme, suite))
            return 1
        bad = readme.replace("`test_the_auth_verdicts_are_the_header_quoted_not_a_lookup`",
                             "`test_a_test_that_does_not_exist`")
        if bad == readme:
            print("self-test: the test name was not changed, so the break changed nothing",
                  file=sys.stderr)
            return 1
        if not problems(bad, suite):
            print("self-test: a named test that does not exist was accepted")
            return 1
        bad2 = readme.replace("`scripts/check_suffix_list.py`", "`scripts/check_nothing.py`")
        if bad2 == readme:
            print("self-test: the script name was not changed, so the break changed nothing",
                  file=sys.stderr)
            return 1
        if not problems(bad2, suite):
            print("self-test: a named script that does not exist was accepted")
            return 1
        print("self-test: the mapping passes, and a missing test or script fails")
        return 0
    found = problems(readme, suite)
    if found:
        print("\n".join(found))
        return 1
    n = len(re.findall(r"^\| [^|]+ \| [^|]+ \|$", readme[readme.find("**How each of these is checked.**"):], re.M)) - 1
    print("limits: %d claims, each naming the test or guard that holds it" % n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
