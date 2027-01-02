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


def kit_hunter_row(text: str) -> str:
    for line in text.splitlines():
        if line.startswith("| [Kit Hunter]"):
            return line
    return ""


def endpoint_claim(text: str) -> list:
    """Kit Hunter's collection-endpoint cell against the lines the run actually printed.

    The cell says what the tool printed when it fired: which form actions appeared, and how often.
    That sentence is a claim about eval/kit-hunter-live.json, and it drifts the moment the corpus
    or the tool changes, so it is read against the record rather than remembered.
    """
    row = kit_hunter_row(text)
    if not row:
        return ["docs/COMPARISON.md no longer has a Kit Hunter row, and its endpoint cell is a claim"]
    with open(os.path.join(EVAL, "kit-hunter-live.json"), encoding="utf-8") as fh:
        record = json.load(fh)
    lines = record.get("matched_lines_with_a_form_action") or []
    # The cell names the sites by their first label ("a biglobe search form (twice)", "a
    # paypal.com login form"), so the comparison is by stem and by how often the stem appeared.
    multi = {"ne.jp", "co.jp", "or.jp", "co.uk", "com.au", "co.in", "com.br", "com.tr"}
    stems = {}
    for line in lines:
        for host in re.findall(r'action="https?://([^/"]+)', line):
            parts = host.split(".")
            # the label the site is known by: biglobe for cgi.search.biglobe.ne.jp, paypal for
            # www.paypal.com - the cell names the site, not the host
            stem = parts[-3] if len(parts) >= 3 and ".".join(parts[-2:]) in multi else parts[-2]
            stems[stem] = stems.get(stem, 0) + 1
    found = []
    for stem, count in sorted(stems.items()):
        if stem not in row and (stem + ".com") not in row:
            found.append("the Kit Hunter endpoint cell does not mention %r, and its run printed a "
                         "form action to %d site(s) under that name" % (stem, count))
        elif count > 1 and "twice" not in row:
            found.append("the Kit Hunter endpoint cell does not say that %r appeared %d times"
                         % (stem, count))
    return found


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
        # The break is read off the row as it stands, not off a literal remembered from the day
        # this was written. It said "| chainfish | 10 of 29" until 2 Jan 2027, which is the same
        # expiry the console timings had: the day the kits run moved, the replace would match
        # nothing and this case would go red for a reason that is not a fault in the table.
        # Measured 2 Jan 2027 with the table's chainfish cell moved to 11 of 29: the old literal
        # reported "the chainfish row is gone, so the break changed nothing", this one still
        # broke the cell and still caught it.
        row = next((line for line in text.splitlines()
                    if line.startswith("| ")
                    and line.strip().strip("|").split("|")[0].strip() == "chainfish"), "")
        kits = table_rows(text).get("chainfish", ((0, 0), (0, 0)))[0]
        if not row or not kits[1]:
            print("self-test: the table has no chainfish row, so there is nothing to break",
                  file=sys.stderr)
            return 1
        broken_row = row.replace("%d of %d" % kits, "%d of %d" % (kits[0] + 1, kits[1]), 1)
        if broken_row == row:
            print("self-test: the chainfish kits cell was not changed, so the break changed nothing",
                  file=sys.stderr)
            return 1
        broken = text.replace(row, broken_row, 1)
        if broken == text:
            print("self-test: the chainfish row was not replaced, so the break changed nothing",
                  file=sys.stderr)
            return 1
        found = problems(broken, want) + endpoint_claim(broken)
        if not found:
            print("self-test: a cell no record produces passed", file=sys.stderr)
            return 1
        print("self-test: a cell no record produces is refused (%s)" % found[0])
        return 0
    found = problems(text, want) + endpoint_claim(text)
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
