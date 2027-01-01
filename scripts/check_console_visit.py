#!/usr/bin/env python3
"""Was the console's stranger path actually walked for this version of the page?

`eval/console_visit.py` drives the page in Chrome at 390x844 and writes what the verdict card
said. This reads that record and refuses when it no longer describes the page in the tree: an
edit to docs/console.html has to be visited again, by a run and not by an assumption.

That is the whole point of the record. A static guard over the page's text and a `grep` both
passed a page that answered a visitor with the published result and `TypeError: s.replace is not
a function`, because the card had been handed a boolean where the address belongs. Nothing that
reads the source can see a value of the wrong type at run time; only a run can.

    python3 scripts/check_console_visit.py
    python3 scripts/check_console_visit.py --self-test

Exit 0 verified, 1 wrong and named, 3 cannot decide (no record, or no page).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "console.html")
RECORD = os.path.join(ROOT, "eval", "console-visit.json")


def sha256(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def problems(data: dict, page_sha: str) -> list:
    found = []
    if not data.get("measured_by", {}).get("script"):
        found.append("the visit record carries no measured_by, so it does not say what produced it")
    recorded = data.get("console_sha256")
    if not recorded:
        found.append("the visit record names no console fingerprint")
    elif recorded != page_sha:
        found.append("the console was visited at %s and the page is now %s: run "
                     "eval/console_visit.py again" % (recorded[:12], page_sha[:12]))
    card = data.get("card") or {}
    address = (data.get("input") or {}).get("address", "")
    if "your verdict" not in card:
        found.append("the recorded card is not the visitor's own result (%r)" % (card,))
    if not str(card.get("score", "")).endswith("/100"):
        found.append("the recorded card carries no score (%r)" % card.get("score"))
    if card.get("address", "").strip() != address:
        found.append("the recorded card printed %r where the address it used belongs (%r)"
                     % (card.get("address"), address))
    layout = data.get("layout") or {}
    if layout.get("scrollWidth", 0) > layout.get("clientWidth", 0):
        found.append("the visit saw the page scroll sideways at %s (%s > %s)"
                     % (data.get("viewport", {}).get("width"), layout.get("scrollWidth"),
                        layout.get("clientWidth")))
    if data.get("problems"):
        found.append("the visit itself recorded problems: %s" % "; ".join(data["problems"]))
    return found


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="the console was walked for this version of it")
    parser.add_argument("--self-test", action="store_true",
                        help="break the record and the page in memory and require the failures")
    args = parser.parse_args(argv)
    if not os.path.exists(PAGE):
        print("cannot decide: docs/console.html is not in this tree", file=sys.stderr)
        return 3
    if not os.path.exists(RECORD):
        print("cannot decide: eval/console-visit.json is not in this tree, so there is no record "
              "of the stranger's path being walked; run eval/console_visit.py", file=sys.stderr)
        return 3
    with open(RECORD, encoding="utf-8") as fh:
        data = json.load(fh)
    page_sha = sha256(PAGE)
    if args.self_test:
        broken = dict(data, console_sha256="0" * 64)
        if not any("visited at" in line for line in problems(broken, page_sha)):
            print("self-test: a record of a different page passed", file=sys.stderr)
            return 1
        phrase = json.loads(json.dumps(data))
        phrase.setdefault("card", {})["address"] = "with the page address"
        if not any("where the address it used belongs" in line for line in problems(phrase, page_sha)):
            print("self-test: a card printing a phrase instead of the address passed",
                  file=sys.stderr)
            return 1
        print("self-test: a stale record and a phrase in the address slot are both refused")
        return 0
    found = problems(data, page_sha)
    if found:
        for line in found:
            print("FAIL  " + line)
        return 1
    print("console visit: the record describes this page (%s), at 390x844 the pasted page came "
          "back as %s %s with the address it used printed, and the page did not scroll sideways"
          % (page_sha[:12], (data.get("card") or {}).get("your verdict"),
             (data.get("card") or {}).get("score")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
