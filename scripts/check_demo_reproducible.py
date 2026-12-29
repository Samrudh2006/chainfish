#!/usr/bin/env python3
"""Fail when the committed demo run is not what the current engine produces.

Every guard around the demo run compares one committed file to another: the console's
embedded copy to eval/demo-run.json, the README's rendered block to the same. None of
them re-runs the engine, so an engine change that moves a score leaves every check green
while the page publishes a number the code no longer produces.

That is not hypothetical. The ccTLD brand fix changed URL-mode results, and the
PhreshPhish record sat stale behind it until someone re-ran it by hand.

This runs the same two sample pages through the same entry point eval/demo_run.py uses
and requires exact agreement on verdict, score and the finding list.

    python3 scripts/check_demo_reproducible.py
    python3 scripts/check_demo_reproducible.py --self-test
"""
from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "eval"))

RECORD = os.path.join(ROOT, "eval", "demo-run.json")


def fresh() -> list:
    import demo_run

    return [demo_run.run_case(c) for c in demo_run.CASES]


def problems(record: dict, measured: list) -> list:
    out = []
    rows = {r.get("key"): r for r in record.get("cases") or []}
    if not rows:
        return ["eval/demo-run.json records no cases"]
    for got in measured:
        key = got["key"]
        want = rows.get(key)
        if want is None:
            out.append("%s: the record has no row for it" % key)
            continue
        for field in ("verdict", "score", "verify"):
            if got[field] != want.get(field):
                out.append("%s (%s): %s is %r in the record and %r from a fresh run"
                           % (key, got["input"], field, want.get(field), got[field]))
        want_titles = [(f.get("severity"), f.get("title")) for f in want.get("findings") or []]
        got_titles = [(f["severity"], f["title"]) for f in got["findings"]]
        if want_titles != got_titles:
            out.append("%s (%s): the finding list differs: record %s, fresh run %s"
                       % (key, got["input"], want_titles, got_titles))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    record = json.load(open(RECORD, encoding="utf-8"))
    if args.self_test:
        measured = fresh()
        if problems(record, measured):
            print("self-test: the committed record does not reproduce: %s" % problems(record, measured))
            return 1
        broken = json.loads(json.dumps(record))
        broken["cases"][0]["score"] = int(broken["cases"][0]["score"]) + 1
        found = problems(broken, measured)
        if not found:
            print("self-test: a wrong score was accepted")
            return 1
        broken2 = json.loads(json.dumps(record))
        broken2["cases"][0]["findings"] = broken2["cases"][0]["findings"][:-1]
        if not problems(broken2, measured):
            print("self-test: a missing finding was accepted")
            return 1
        print("self-test: a wrong score and a missing finding both fail; the record passes")
        return 0
    measured = fresh()
    found = problems(record, measured)
    if found:
        print("\n".join(found))
        print("re-run: python3 eval/demo_run.py, then scripts/embed_published_run.py")
        return 1
    print("demo run reproduces: %d cases, verdict score and findings all as committed" % len(measured))
    return 0


if __name__ == "__main__":
    sys.exit(main())
