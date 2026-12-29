#!/usr/bin/env python3
"""The Lighthouse scores in docs/SCORES.md must be the ones eval/lighthouse.json recorded.

The file carried four 100s and three timings with no version, no date and nothing to check
them against, which is the same shape as a claim. The run is recorded now, and this holds the
page's copy of it to the record.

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
ROW = re.compile(r"^\|\s*([^|]+?)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*([\d.]+)\s*\|", re.M)
METRIC = re.compile(r"(Largest Contentful Paint|Total Blocking Time|Cumulative Layout Shift)\s+([\d.]+)\s*(s|ms)?")


def problems(text: str, record: dict) -> list:
    out = []
    rows = ROW.findall(text)
    if not rows:
        return ["docs/SCORES.md states no score table"]
    current = record["categories"]
    metrics = record["metrics"]
    newest = rows[0]
    said = [int(v) for v in newest[1:5]]
    want = [current.get(k) for k in ("performance", "accessibility", "best-practices", "seo")]
    if said != want:
        out.append("the newest row says %s and eval/lighthouse.json says %s" % (said, want))
    if record["lighthouse_version"] not in newest[0]:
        out.append("the newest row does not name Lighthouse %s, the version that produced it"
                   % record["lighthouse_version"])
    if abs(float(newest[5]) - float(metrics["cumulative-layout-shift"]["display"])) > 0.01:
        out.append("the newest row says CLS %s and the record says %s"
                   % (newest[5], metrics["cumulative-layout-shift"]["display"]))
    stated = {name: (value, unit) for name, value, unit in METRIC.findall(text)}
    checks = {"Largest Contentful Paint": "largest-contentful-paint",
              "Total Blocking Time": "total-blocking-time",
              "Cumulative Layout Shift": "cumulative-layout-shift"}
    for label, key in checks.items():
        if label not in stated:
            out.append("docs/SCORES.md no longer states %s" % label)
            continue
        value, unit = stated[label]
        value = value.rstrip(".")          # the sentence's full stop, not part of the figure
        display = metrics[key]["display"].replace("\u00a0", " ").strip()
        if display.lower().replace(" ", "").rstrip(".") != (value + (unit or "")).lower().replace(" ", ""):
            out.append("docs/SCORES.md says %s %s and the record says %s" % (label, value, display))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)
    text = open(SCORES, encoding="utf-8").read()
    record = json.load(open(RECORD, encoding="utf-8"))
    if args.self_test:
        broken = text.replace("| 100 | 100 | 100 | 100 | 0 |", "| 100 | 100 | 100 | 99 | 0 |", 1)
        if not problems(broken, record):
            print("FAIL: a wrong SEO score passed", file=sys.stderr)
            return 1
        print("ok   a wrong score was rejected")
        return 0
    found = problems(text, record)
    for line in found:
        print("FAIL: " + line, file=sys.stderr)
    if found:
        return 1
    print("scores: docs/SCORES.md matches eval/lighthouse.json (%s, %s)"
          % (record["lighthouse_version"], record["generated"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
