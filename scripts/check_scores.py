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
    runs = record.get("runs") or [record]
    current = runs[0]["categories"]
    metrics = runs[0]["metrics"]
    newest = rows[0]
    said = [int(v) for v in newest[1:5]]
    want = [current.get(k) for k in ("performance", "accessibility", "best-practices", "seo")]
    if said != want:
        out.append("the newest row says %s and eval/lighthouse.json says %s" % (said, want))
    if runs[0]["lighthouse_version"] not in newest[0]:
        out.append("the newest row does not name Lighthouse %s, the version that produced it"
                   % runs[0]["lighthouse_version"])
    if abs(float(newest[5]) - float(metrics["cumulative-layout-shift"]["display"])) > 0.01:
        out.append("the newest row says CLS %s and the record says %s"
                   % (newest[5], metrics["cumulative-layout-shift"]["display"]))
    # the metrics appear in page order: three per page, in the order the runs are recorded
    stated = METRIC.findall(text)
    order = ("Largest Contentful Paint", "Total Blocking Time", "Cumulative Layout Shift")
    for index, run in enumerate(runs):
        chunk = stated[index * 3:(index + 1) * 3]
        if len(chunk) < 3:
            out.append("docs/SCORES.md states %d metric sentence(s) for run %d" % (len(chunk), index))
            continue
        for (label, value, unit), key in zip(chunk, ("largest-contentful-paint", "total-blocking-time",
                                                     "cumulative-layout-shift")):
            if label not in order:
                out.append("docs/SCORES.md states an unexpected metric %r" % label)
                continue
            display = run["metrics"][key]["display"].replace("\u00a0", " ").strip()
            said = (value.rstrip(".") + (unit or "")).lower().replace(" ", "")
            if said != display.lower().replace(" ", ""):
                out.append("docs/SCORES.md says %s %s and the record for %s says %s"
                           % (label, value, run["url"], display))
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
    runs = record.get("runs") or [record]
    print("scores: docs/SCORES.md matches eval/lighthouse.json (%d page(s), Lighthouse %s)"
          % (len(runs), runs[0]["lighthouse_version"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
