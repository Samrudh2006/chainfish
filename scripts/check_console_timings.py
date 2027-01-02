#!/usr/bin/env python3
"""The console's speed sentence must quote the numbers its own measurements produced.

The console tells a visitor how long it takes before they paste a page into it. Those
figures come from eval/timing-browser.json (in the tab) and eval/timing.json (the CLI), and
they change whenever either is re-run - so the sentence is checked against the files rather
than remembered.

    python3 scripts/check_console_timings.py
    python3 scripts/check_console_timings.py --self-test
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONSOLE = os.path.join(ROOT, "docs", "console.html")
BROWSER = os.path.join(ROOT, "eval", "timing-browser.json")
CLI = os.path.join(ROOT, "eval", "timing.json")

SENTENCE = re.compile(r"engine loads\s+into the tab on first use \(([\d,]+) ms\), then this ([\d,]+)-byte\s+"
                      r"sample analyses in ([\d,]+) ms and a 1 MB page in\s+([\d,]+) ms\. The CLI does the "
                      r"same 1 MB page in ([\d,]+) ms", re.S)


def expected() -> dict:
    browser = json.load(open(BROWSER, encoding="utf-8"))["rows"]
    cli = json.load(open(CLI, encoding="utf-8"))["rows"]
    sample = next(row for name, row in browser.items() if name.startswith("sample"))
    big = next(row for name, row in browser.items() if name.startswith("1 MB"))
    cli_big = cli.get("1 MB page")
    return {"cold": sample["cold_ms"], "bytes": sample["bytes"], "warm": sample["warm_median_ms"],
            "big_warm": big["warm_median_ms"], "cli_big": cli_big["min_ms"] if cli_big else None}


def problems(page: str) -> list:
    found = SENTENCE.search(page)
    if not found:
        return ["docs/console.html no longer states its timings, and that sentence is the claim this checks"]
    said = [int(value.replace(",", "")) for value in found.groups()]
    want = expected()
    names = ("engine boot", "sample bytes", "sample warm", "1 MB warm", "1 MB through the CLI")
    keys = ("cold", "bytes", "warm", "big_warm", "cli_big")
    out = []
    for name, key, value in zip(names, keys, said):
        target = want[key]
        if target is None:
            out.append("eval/timing.json has no 1 MB row, so the %s figure cannot be checked" % name)
            continue
        # a stated figure may round the measured one, but not by more than a millisecond
        if abs(round(target) - value) > 1:
            out.append("docs/console.html states %d ms for the %s and the measurement says %.1f"
                       % (value, name, target))
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    page = open(CONSOLE, encoding="utf-8").read()
    if args.self_test:
        # The break is taken from the sentence in the page, not from a literal remembered from
        # the day this was written. It used to replace "in 99 ms and a 1 MB page"; the sample was
        # re-measured at 89 ms on 2 Jan 2027, the replace matched nothing, the page came back
        # unchanged, and this case had been red ever since - unread, because the gate ran guards
        # without --self-test. Found by running every guard's self-test in one sweep.
        found = SENTENCE.search(page)
        if not found:
            print("self-test: the console no longer states its timings, so there is nothing to break",
                  file=sys.stderr)
            return 1
        stated = found.group(3)
        wrong = "{:,}".format(int(stated.replace(",", "")) + 100)
        start, end = found.span(3)
        broken = page[:start] + wrong + page[end:]
        if broken == page:
            print("self-test: the timing sentence was not changed, so the break changed nothing",
                  file=sys.stderr)
            return 1
        if not problems(broken):
            print("FAIL: a wrong sample timing passed", file=sys.stderr)
            return 1
        print("ok   a wrong sample timing was rejected (%s ms stated where the page says %s ms)"
              % (wrong, stated))
        return 0
    found = problems(page)
    for line in found:
        print("FAIL: " + line, file=sys.stderr)
    if found:
        return 1
    want = expected()
    print("console timings: boot %d ms, sample %d ms warm, 1 MB %d ms warm in the tab, %d ms through the CLI"
          % (want["cold"], want["warm"], want["big_warm"], want["cli_big"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
