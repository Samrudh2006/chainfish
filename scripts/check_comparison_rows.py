#!/usr/bin/env python3
"""The comparison table's size and the two sentences that state it, checked together.

docs/COMPARISON.md carries a table of tools and two prose sentences that count the
rows: one in that file and one in README.md. Adding a row is exactly the moment both
sentences go stale, and nothing read them - the table grew from four rows to five and
both sentences still said four, in the same commit that added the row. So the count is
derived from the table itself rather than written down anywhere.

    python3 scripts/check_comparison_rows.py              # derive, compare, exit non-zero on drift
    python3 scripts/check_comparison_rows.py --self-test  # prove it rejects a wrong count
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMPARISON = os.path.join(ROOT, "docs", "COMPARISON.md")
README = os.path.join(ROOT, "README.md")

WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six",
         7: "seven", 8: "eight", 9: "nine", 10: "ten", 11: "eleven", 12: "twelve"}


def table_rows(text: str) -> tuple:
    """The comparison table's data rows, and its column count.

    Read from the heading, not from the first pipe in the file: the file carries more
    than one table over its life and the one being counted is the one under that
    heading.
    """
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines)
                     if line.strip().lower() == "## the comparison")
    except StopIteration:
        return [], 0
    block = []
    for line in lines[start + 1:]:
        if line.startswith("|"):
            block.append(line)
        elif block:
            break
    if not block:
        return [], 0
    header = block[0]
    columns = len([c for c in header.strip().strip("|").split("|")])
    rows = []
    for line in block[1:]:
        cells = line.strip().strip("|").split("|")
        if all(set(c.strip()) <= set("-: ") and c.strip() for c in cells):
            continue          # the |---|---| separator
        rows.append(line)
    return rows, columns


PAIR = re.compile(r"(\d+)\s+of\s+(\d+)")


def _numbers(obj, out):
    if isinstance(obj, dict):
        for value in obj.values():
            _numbers(value, out)
    elif isinstance(obj, list):
        for value in obj:
            _numbers(value, out)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out.append(obj)


def known_counts() -> set:
    """Every (count, total) pair the committed measurement files state as such.

    Derived from the shape, not from a cross-product of every integer: a count is a key
    ending in _flagged or _detected (or "restored"), a total is one of n / kits_n /
    legit_n, and a two-integer list is a (count, total) pair. Anything else is a number
    that happens to sit in the file, and a pair built from those would accept anything.
    """
    import glob
    TOTALS = ("n", "kits_n", "legit_n", "total", "hosts", "fetched")
    pairs = set()

    def walk(obj):
        if isinstance(obj, dict):
            totals = [obj[k] for k in TOTALS if isinstance(obj.get(k), int)]
            counts = [v for k, v in obj.items()
                      if isinstance(v, int) and (k.endswith("_flagged") or k.endswith("_detected")
                                                 or k in ("restored", "phish_detected"))]
            for count in counts:
                for total in totals:
                    if 0 <= count <= total <= 1000:
                        pairs.add((count, total))
            # a corpus that states its sample size in a nested block and its counts at the
            # top level: PhreshPhish records phish/benign in "sample" and the detections above
            sample = obj.get("sample")
            if isinstance(sample, dict):
                for count_key, total_key in (("phish_detected", "phish"), ("benign_flagged", "benign")):
                    count, total = obj.get(count_key), sample.get(total_key)
                    if isinstance(count, int) and isinstance(total, int) and 0 <= count <= total:
                        pairs.add((count, total))
            for value in obj.values():
                walk(value)
        elif isinstance(obj, list):
            if len(obj) == 2 and all(isinstance(v, int) for v in obj):
                pairs.add((obj[0], obj[1]))
            for value in obj:
                walk(value)

    for path in sorted(glob.glob(os.path.join(ROOT, "eval", "*.json"))):
        try:
            walk(json.load(open(path, encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return pairs


def numbers_produced(comparison: str) -> list:
    pairs = known_counts()
    out = []
    for match in PAIR.finditer(comparison):
        pair = (int(match.group(1)), int(match.group(2)))
        if pair not in pairs:
            out.append("docs/COMPARISON.md states %d of %d, which no committed measurement "
                       "produces" % pair)
    return out


def problems(comparison: str, readme: str) -> list:
    rows, columns = table_rows(comparison)
    out = []
    if not rows:
        return ["docs/COMPARISON.md has no comparison table under '## The comparison'"]
    word = WORDS.get(len(rows))
    if word is None:
        return ["the table has %d rows, which this guard has no word for" % len(rows)]
    for number, line in enumerate(rows, start=1):
        cells = len(line.strip().strip("|").split("|"))
        if cells != columns:
            out.append("table row %d has %d cells, the header has %d" % (number, cells, columns))
    here = "of the %s tools compared here" % word
    if here not in comparison:
        found = re.search(r"of the (\w+) tools compared here", comparison)
        out.append("docs/COMPARISON.md has %d rows but says '%s'"
                   % (len(rows), found.group(0) if found else "nothing about how many"))
    there = "of the %s free tools compared in `docs/COMPARISON.md`" % word
    if there not in readme:
        found = re.search(r"of the (\w+) free tools compared", readme)
        out.append("README.md has %d rows to describe but says '%s'"
                   % (len(rows), found.group(0) if found else "nothing about how many"))
    return out


def _break_a_pair(comparison: str) -> str:
    """The same file with one stated count changed by one, for the self-test."""
    match = PAIR.search(comparison)
    if not match:
        return comparison
    count = int(match.group(1)) + 1
    return comparison[:match.start()] + "%d of %s" % (count, match.group(2)) + comparison[match.end():]


def _drop_last_cell(row: str) -> str:
    """The same row with its final column removed, for the self-test."""
    cells = row.strip().strip("|").split("|")
    return "| " + " | ".join(c.strip() for c in cells[:-1]) + " |"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true",
                        help="prove the guard rejects a count that does not match the table")
    args = parser.parse_args(argv)
    with open(COMPARISON, encoding="utf-8") as fh:
        comparison = fh.read()
    with open(README, encoding="utf-8") as fh:
        readme = fh.read()
    if args.self_test:
        rows, _ = table_rows(comparison)
        word = WORDS.get(len(rows))
        wrong = "seven" if word != "seven" else "eight"
        cases = [
            ("README count broken", comparison, readme.replace(
                "of the %s free tools compared" % word, "of the %s free tools compared" % wrong)),
            ("table count broken", comparison.replace(
                "of the %s tools compared here" % word, "of the %s tools compared here" % wrong),
             readme),
            ("a row dropped a cell", comparison.replace(rows[0], _drop_last_cell(rows[0]), 1),
             readme),
            ("a count no file produces", _break_a_pair(comparison), readme),
        ]
        for name, comp, rd in cases:
            if not problems(comp, rd) + numbers_produced(comp):
                print("FAIL %s and no guard objected" % name, file=sys.stderr)
                return 1
            print("ok   %s was rejected" % name)
        return 0
    found = problems(comparison, readme) + numbers_produced(comparison)
    for line in found:
        print("FAIL: " + line, file=sys.stderr)
    if found:
        return 1
    rows, _ = table_rows(comparison)
    print("comparison: %d rows, and both sentences say '%s' (the table, and the README)"
          % (len(rows), WORDS[len(rows)]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
