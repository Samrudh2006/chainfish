#!/usr/bin/env python3
"""Fail when eval/overflow.json records a page that scrolls sideways or hides a column.

eval/overflow.py measures the served pages at four widths and writes what it found. This
holds that record to zero: no document wider than its viewport, no table box hiding a
column, no element past the edge. A <pre> is allowed to scroll - code that wraps is not the
code that was written - and is recorded separately rather than counted as a fault.

    python3 scripts/check_overflow.py
    python3 scripts/check_overflow.py --self-test
"""
from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECORD = os.path.join(ROOT, "eval", "overflow.json")


def problems(record: dict) -> list:
    rows = record.get("rows") or []
    if not rows:
        return ["eval/overflow.json records no pages"]
    out = []
    for r in rows:
        if r.get("docOverflow"):
            out.append("%s at %spx: the document is %spx wider than the viewport"
                       % (r.get("page"), r.get("width"), r["docOverflow"]))
        if r.get("tableHidden"):
            out.append("%s at %spx: a table box hides %spx of its own content"
                       % (r.get("page"), r.get("width"), r["tableHidden"]))
        if r.get("pastEdge"):
            out.append("%s at %spx: %d element(s) sit past the right edge"
                       % (r.get("page"), r.get("width"), r["pastEdge"]))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    record = json.load(open(RECORD, encoding="utf-8"))
    if args.self_test:
        good = {"rows": [{"page": "x.html", "width": 390, "docOverflow": 0, "tableHidden": 0, "preHidden": 0, "pastEdge": 0}]}
        if problems(good):
            print("self-test: a clean row was rejected")
            return 1
        for field, value in (("docOverflow", 10), ("tableHidden", 25), ("pastEdge", 2)):
            bad = {"rows": [dict(good["rows"][0], **{field: value})]}
            if not problems(bad):
                print("self-test: %s was accepted" % field)
                return 1
        print("self-test: clean rows pass, and each of the three faults fails on its own")
        return 0
    found = problems(record)
    if found:
        print("\n".join(found))
        print("re-measure: python3 eval/overflow.py")
        return 1
    print("overflow: %d page/width pairs, none scrolling sideways and no table hiding a column"
          % len(record["rows"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
