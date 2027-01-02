"""How long the console takes, from the click to the rendered report, in a real browser.

eval/timing.py measures the CLI path. A visitor does not use the CLI: they paste a page
into the console and wait for the report. That wait includes the engine in the tab and the
DOM work to render the report, and it is the number that decides whether the page feels
instant or slow.

    python3 eval/timing_browser.py                       # against the served page
    python3 eval/timing_browser.py --url file:///...     # against a local build
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fingerprint  # noqa: E402

OUT = os.path.join(HERE, "timing-browser.json")
SERVED = "https://samrudh2006.github.io/chainfish/console.html"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default=SERVED)
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args(argv)
    from playwright.sync_api import sync_playwright

    small = open(os.path.join(ROOT, "samples", "office365-demo.html"), "rb").read()
    pad = b"<!--" + b"x" * (1024 * 1024 - len(small) - 8) + b"-->"
    cases = {"sample (855 B)": small.decode("utf-8", "replace"),
             "1 MB page": (small + pad).decode("utf-8", "replace")}
    rows = {}
    with sync_playwright() as play:
        browser = play.chromium.launch(executable_path="/usr/bin/google-chrome")
        for name, text in cases.items():
            # one page per case: the console loads Pyodide into the tab on first use, so the
            # first paste pays for the engine boot and later pastes do not. Both are recorded.
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            page.goto(args.url, wait_until="load")
            page.wait_for_timeout(1200)

            def analyse():
                page.fill("#ownpaste", text)
                page.evaluate("() => { const o = document.getElementById('out'); if (o) o.innerText = ''; }")
                started = time.perf_counter()
                page.click("text=Analyse this page", timeout=15000)
                page.wait_for_function(
                    "() => document.getElementById('out').innerText.includes('verdict')",
                    timeout=120000)
                return (time.perf_counter() - started) * 1000

            cold = analyse()
            warm = [analyse() for _ in range(args.runs)]
            rows[name] = {"bytes": len(text.encode()), "cold_ms": round(cold),
                          "warm_min_ms": round(min(warm)),
                          "warm_median_ms": round(sorted(warm)[len(warm) // 2]),
                          "warm_runs": args.runs}
            page.close()
    summary = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "url": args.url,
        "method": ("the console's own path: paste the page, click Analyse this page, and time from the "
                   "click until the report text is in the DOM; headless Chromium on one machine. Cold is "
                   "the first paste in a fresh tab, which pays for the engine (Pyodide) boot; warm is the "
                   "same paste repeated in that tab"),
        "rows": rows,
    }
    json.dump(fingerprint.stamp(summary, "eval/timing_browser.py"),
              open(OUT, "w", encoding="utf-8"), indent=2)
    for name, row in rows.items():
        print("%-16s %8d B  cold %6d ms  warm min %5d ms  warm median %5d ms"
              % (name, row["bytes"], row["cold_ms"], row["warm_min_ms"], row["warm_median_ms"]))


if __name__ == "__main__":
    main()
