#!/usr/bin/env python3
"""The Lighthouse table in docs/SCORES.md must be the runs eval/lighthouse.json recorded.

The file used to carry four 100s and three timings with no version, no date and nothing to
check them against, which is the same shape as a claim. Every page is measured and recorded
now, and this holds each row of the table to its own run: the four categories, the CLS cell,
and the page's name.

    python3 scripts/check_scores.py
    python3 scripts/check_scores.py --self-test
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCORES = os.path.join(ROOT, "docs", "SCORES.md")
RECORD = os.path.join(ROOT, "eval", "lighthouse.json")
ROW = re.compile(r"^\|\s*([\w.-]+\.html)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*([\d.]+)\s*\|", re.M)
METRIC = re.compile(r"(Largest Contentful Paint|Total Blocking Time|Cumulative Layout Shift)\s+([\d.]+)\s*(s|ms)?")


def page_name(url: str) -> str:
    tail = url.rstrip("/").rsplit("/", 1)[-1]
    return tail if tail.endswith(".html") else "index.html"


def problems(text: str, record: dict) -> list:
    out = []
    runs = record.get("runs") or []
    if not runs:
        return ["eval/lighthouse.json records no runs"]
    version = runs[0]["lighthouse_version"]
    if version not in text:
        out.append("docs/SCORES.md does not name Lighthouse %s, the version that produced these runs"
                   % version)
    rows = {name: values for name, *values in ROW.findall(text)}
    if not rows:
        return ["docs/SCORES.md states no score table"]
    for run in runs:
        name = page_name(run["url"])
        if name not in rows:
            out.append("docs/SCORES.md has no row for %s, which eval/lighthouse.json measured" % name)
            continue
        said = [int(v) for v in rows[name][:4]]
        want = [run["categories"].get(k) for k in ("performance", "accessibility", "best-practices", "seo")]
        if said != want:
            out.append("%s: the table says %s and the record says %s" % (name, said, want))
        cls_said = float(rows[name][4])
        cls_want = float(run["metrics"]["cumulative-layout-shift"]["display"].replace("\u00a0", " ").strip() or 0)
        if abs(cls_said - cls_want) > 0.01:
            out.append("%s: the table says CLS %s and the record says %s" % (name, cls_said, cls_want))
    # the landing page's three metrics are also stated as a sentence
    stated = dict((label, (value, unit)) for label, value, unit in METRIC.findall(text))
    landing = next((r for r in runs if page_name(r["url"]) == "index.html"), None)
    if landing:
        for label, key in (("Largest Contentful Paint", "largest-contentful-paint"),
                           ("Total Blocking Time", "total-blocking-time"),
                           ("Cumulative Layout Shift", "cumulative-layout-shift")):
            if label not in stated:
                out.append("docs/SCORES.md no longer states %s" % label)
                continue
            value, unit = stated[label]
            said = (value.rstrip(".") + (unit or "")).lower().replace(" ", "")
            display = landing["metrics"][key]["display"].replace("\u00a0", " ").strip().lower().replace(" ", "")
            if said != display:
                out.append("docs/SCORES.md says %s %s and the record says %s" % (label, value, display))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)
    text = open(SCORES, encoding="utf-8").read()
    record = json.load(open(RECORD, encoding="utf-8"))
    if args.self_test:
        # The break is read off the row as it stands, not off a literal pinned to four 100s: the
        # table is a measurement, and a measurement that moves would have taken this case with it
        # without anything being wrong. Measured 2 Jan 2027 with the row's SEO cell moved to 97:
        # the pinned version broke nothing and reported a wrong score as passed, this one broke
        # the cell it read and caught it.
        row = next((m for m in ROW.finditer(text) if m.group(1) == "facts.html"), None)
        if row is None:
            print("self-test: docs/SCORES.md has no facts.html row, so there is nothing to break",
                  file=sys.stderr)
            return 1
        score = int(row.group(5))
        start, end = row.span(5)
        broken = text[:start] + str(score - 1) + text[end:]
        if broken == text:
            print("self-test: the facts.html row was not changed, so the break changed nothing",
                  file=sys.stderr)
            return 1
        if not problems(broken, record):
            print("FAIL: a wrong SEO score on facts.html passed", file=sys.stderr)
            return 1
        print("ok   a wrong score was rejected (%s stated where the record says %d)"
              % (score - 1, score))
        return 0
    found = problems(text, record)
    for line in found:
        print("FAIL: " + line, file=sys.stderr)
    if found:
        return 1
    print("scores: docs/SCORES.md matches eval/lighthouse.json (%d pages, Lighthouse %s)"
          % (len(record["runs"]), record["runs"][0]["lighthouse_version"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
