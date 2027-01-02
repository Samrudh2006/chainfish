#!/usr/bin/env python3
"""The gate's duration is a range, and the number in the docs has to be the record's range.

Three runs of the same tree on the same box took 46.3 s, 89.5 s and 45.4 s (eval/gate-duration.json,
2 Jan 2027). A document that says "64 s" is quoting one moment; a budget sized against one moment
is sized against nothing. So the record carries every run, and this holds the stated figure to the
record's minimum and maximum.

    python3 scripts/check_gate_duration.py
    python3 scripts/check_gate_duration.py --self-test

Exit 0 verified, 1 wrong and named, 3 cannot decide (the record or the document is missing).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOC = os.path.join(ROOT, "docs", "GUARDS.md")
RECORD = os.path.join(ROOT, "eval", "gate-duration.json")


def stated(text: str):
    match = re.search(r"ci profile takes ([\d.]+) s to ([\d.]+) s", text, re.I)
    return (float(match.group(1)), float(match.group(2))) if match else None


def problems(text: str, record: dict) -> list:
    found = []
    runs = [run.get("seconds") for run in record.get("runs") or []]
    if len(runs) < 3:
        found.append("eval/gate-duration.json carries %d run(s), and a range needs at least three"
                     % len(runs))
        return found
    low, high = min(runs), max(runs)
    if record.get("min_seconds") != low or record.get("max_seconds") != high:
        found.append("eval/gate-duration.json says %s to %s s and its own runs are %s to %s s"
                     % (record.get("min_seconds"), record.get("max_seconds"), low, high))
    said = stated(text)
    if said is None:
        found.append("docs/GUARDS.md no longer states the gate's range, and that sentence is the "
                     "claim this checks")
        return found
    if said != (low, high):
        found.append("docs/GUARDS.md says %s to %s s and the record's three runs say %s to %s s"
                     % (said[0], said[1], low, high))
    return found


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)
    if not (os.path.exists(DOC) and os.path.exists(RECORD)):
        print("cannot decide: docs/GUARDS.md or eval/gate-duration.json is not in this tree",
              file=sys.stderr)
        return 3
    text = open(DOC, encoding="utf-8").read()
    record = json.load(open(RECORD, encoding="utf-8"))
    if args.self_test:
        low, high = record["min_seconds"], record["max_seconds"]
        wrong = text.replace("%s s to %s s" % (low, high), "%s s to %s s" % (low, high + 20), 1)
        if wrong == text:
            print("self-test: the range was not changed, so the break changed nothing",
                  file=sys.stderr)
            return 1
        if not problems(wrong, record):
            print("FAIL: a range the record does not produce was accepted", file=sys.stderr)
            return 1
        fewer = dict(record, runs=record["runs"][:2])
        if not problems(text, fewer):
            print("FAIL: a record with two runs was accepted as a range", file=sys.stderr)
            return 1
        print("self-test: a wrong range is refused, and so is a record with fewer than three runs")
        return 0
    found = problems(text, record)
    for line in found:
        print("FAIL: " + line, file=sys.stderr)
    if found:
        return 1
    print("gate duration: %s to %s s across %d run(s), median %s s, on %s"
          % (record["min_seconds"], record["max_seconds"], len(record["runs"]),
             record["median_seconds"], record["host"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
