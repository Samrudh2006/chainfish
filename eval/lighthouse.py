"""Lighthouse on the served page, recorded as a file the docs can cite.

docs/SCORES.md carried four 100s and three timings from a run nobody could repeat: no version,
no date on the numbers, and nothing the page could be checked against after a change. This
runs Lighthouse against the live page and writes the categories and metrics it produced.

Needs node and the lighthouse package; it is a measurement, not a guard:

    npm install --no-audit --no-fund lighthouse
    CHROME_PATH=/usr/bin/google-chrome python3 eval/lighthouse.py --lighthouse /tmp/node_modules/lighthouse
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "lighthouse.json")
SERVED = "https://samrudh2006.github.io/chainfish/"
CATEGORIES = ("performance", "accessibility", "best-practices", "seo")
METRICS = ("largest-contentful-paint", "cumulative-layout-shift", "total-blocking-time",
           "first-contentful-paint", "speed-index")


def run(url: str, lighthouse: str) -> dict:
    report = os.path.join(tempfile.mkdtemp(), "lh.json")
    command = [sys.executable.replace("python3", "node"), os.path.join(lighthouse, "cli", "index.js"),
               url, "--output=json", "--output-path=" + report, "--quiet",
               "--chrome-flags=--headless=new --no-sandbox --disable-gpu",
               "--only-categories=" + ",".join(CATEGORIES)]
    done = subprocess.run(command, capture_output=True, text=True, timeout=600)
    if not os.path.exists(report):
        raise SystemExit("lighthouse produced no report: %s" % (done.stderr or done.stdout)[-400:])
    return json.load(open(report, encoding="utf-8"))


def summarise(report: dict, url: str) -> dict:
    audits = report["audits"]
    return {
        "url": url,
        "lighthouse_version": report["lighthouseVersion"],
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "form_factor": report["configSettings"].get("formFactor"),
        "categories": {name: round(report["categories"][name]["score"] * 100)
                       for name in CATEGORIES if report["categories"].get(name)},
        "metrics": {name: {"display": audits[name].get("displayValue"),
                           "value": audits[name].get("numericValue")}
                    for name in METRICS if name in audits},
        "note": ("one cold run on mobile emulation; a point or two of movement between runs is "
                 "noise, and a different Lighthouse major version is a different instrument"),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--url", action="append", default=None,
                    help="page to measure; repeat for several (default: the landing page)")
    ap.add_argument("--lighthouse", default="/tmp/node_modules/lighthouse")
    ap.add_argument("--from-json", action="append", default=None,
                    help="summarise an existing report instead of running one; pair with --url in order")
    args = ap.parse_args(argv)
    urls = args.url or [SERVED]
    runs = []
    if args.from_json:
        for path, url in zip(args.from_json, urls):
            runs.append(summarise(json.load(open(path, encoding="utf-8")), url))
    else:
        for url in urls:
            runs.append(summarise(run(url, args.lighthouse), url))
    record = {"generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "runs": runs}
    json.dump(record, open(OUT, "w", encoding="utf-8"), indent=2)
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
