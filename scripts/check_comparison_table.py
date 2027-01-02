#!/usr/bin/env python3
"""The side-by-side table must quote the numbers its own records carry.

`docs/COMPARISON.md` has a table whose whole argument is that detection and false positives are one
fact, read across a row. On 2 Jan 2027 two of its cells were stale: chainfish said 10 of 36 real
login pages where `eval/results.json` records 13, and phishkit-analyzer said 14 where
`eval/baselines.json` records 13. Nothing checked it, so the table argued from numbers no run
produced - and the surrounding prose repeated them.

Every cell now has an owner:

    row            kits column                       login column
    chainfish      results.json kits.chainfish_harvest_detected   results.json legit.chainfish_flagged
    phishkit       baselines.json phishkit_analyzer.kits_flagged  baselines.json phishkit_analyzer.legit_flagged
    Kit Hunter     kit-hunter-live.json kits_flagged              kit-hunter-live.json legit_flagged
    Icewater       icewater-live.json kits_flagged                icewater-live.json legit_flagged
    password grep  baselines.json password_grep.kits_flagged      baselines.json password_grep.legit_flagged

    python3 scripts/check_comparison_table.py
    python3 scripts/check_comparison_table.py --self-test

Exit 0 verified, 1 wrong and named, 3 cannot decide (the table or a record is missing).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "COMPARISON.md")
EVAL = os.path.join(ROOT, "eval")


def load(name: str) -> dict:
    with open(os.path.join(EVAL, name), encoding="utf-8") as fh:
        return json.load(fh)


def expected() -> dict:
    results, baselines = load("results.json"), load("baselines.json")
    kit_hunter, icewater = load("kit-hunter-live.json"), load("icewater-live.json")
    return {
        "chainfish": ((results["kits"]["chainfish_harvest_detected"], results["kits"]["n"]),
                      (results["legit"]["chainfish_flagged"], results["legit"]["n"])),
        "phishkit-analyzer": ((baselines["phishkit_analyzer"]["kits_flagged"],
                               baselines["phishkit_analyzer"]["kits_n"]),
                              (baselines["phishkit_analyzer"]["legit_flagged"],
                               baselines["phishkit_analyzer"]["legit_n"])),
        "Kit Hunter": ((kit_hunter["kits_flagged"], kit_hunter["kits_n"]),
                       (kit_hunter["legit_flagged"], kit_hunter["legit_n"])),
        "Icewater YARA rules": ((icewater["kits_flagged"], icewater["kits_n"]),
                                (icewater["legit_flagged"], icewater["legit_n"])),
        "password-input grep": ((baselines["password_grep"]["kits_flagged"],
                                 baselines["password_grep"]["kits_n"]),
                                (baselines["password_grep"]["legit_flagged"],
                                 baselines["password_grep"]["legit_n"])),
    }


def table_rows(text: str) -> dict:
    """The rows of the side-by-side table, by tool name, as (kits pair, login pair)."""
    rows = {}
    for line in text.splitlines():
        if not line.startswith("| "):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 3 or cells[0] in ("Tool", "---") or set(cells[0]) <= {"-", " "}:
            continue
        kits = re.match(r"^(\d+) of (\d+)", cells[1])
        login = re.match(r"^(\d+) of (\d+)", cells[2])
        if kits and login:
            rows[cells[0]] = ((int(kits.group(1)), int(kits.group(2))),
                              (int(login.group(1)), int(login.group(2))))
    return rows


def problems(text: str, want: dict) -> list:
    rows = table_rows(text)
    if not rows:
        return ["docs/COMPARISON.md has no side-by-side table, and this check has nothing to read"]
    found = []
    for tool, pairs in want.items():
        if tool not in rows:
            found.append("the table no longer has a row for %r" % tool)
            continue
        for column, got, expected_pair in (("kits", rows[tool][0], pairs[0]),
                                           ("login pages", rows[tool][1], pairs[1])):
            if got != expected_pair:
                found.append("%s, %s column: the table says %d of %d and the record says %d of %d"
                             % (tool, column, got[0], got[1], expected_pair[0], expected_pair[1]))
    for tool in rows:
        if tool not in want:
            found.append("the table has a row for %r and no record owns it" % tool)
    return found


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="the side-by-side table quotes its records")
    parser.add_argument("--self-test", action="store_true",
                        help="break a cell and require the failure")
    args = parser.parse_args(argv)
    if not os.path.exists(PAGE):
        print("cannot decide: docs/COMPARISON.md is not in this tree", file=sys.stderr)
        return 3
    with open(PAGE, encoding="utf-8") as fh:
        text = fh.read()
    want = expected()
    if args.self_test:
        broken = text.replace("| chainfish | 10 of 29", "| chainfish | 11 of 29", 1)
        if broken == text:
            print("self-test: the chainfish row is gone, so the break changed nothing",
                  file=sys.stderr)
            return 1
        found = problems(broken, want)
        if not found:
            print("self-test: a cell no record produces passed", file=sys.stderr)
            return 1
        print("self-test: a cell no record produces is refused (%s)" % found[0])
        return 0
    found = problems(text, want)
    if found:
        for line in found:
            print("FAIL  " + line)
        return 1
    rows = table_rows(text)
    print("comparison table: %d row(s), each cell equal to the record that owns it "
          "(results.json, baselines.json, kit-hunter-live.json, icewater-live.json)" % len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
