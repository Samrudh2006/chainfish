#!/usr/bin/env python3
"""The case pack has to be readable on the machine it is opened on.

A pack is downloaded and opened wherever the reader happens to be, usually a phone.
Measured before this existed: report.html carried 1273px of content into a 390px
viewport, so the whole page scrolled sideways, and at 1440 the evidence table ran
33px past the edge. Nobody had ever opened the pack the way a reader does, because
the pack is generated and every check read it as data.

Two pages, because a pack has two shapes: one built from a saved page, and one built from a
fetch, which carries the "server, at capture time" card that nothing else renders. The
second shape went unmeasured until 2026-12-31, when a fetched case was 156px wider than a
390px viewport because a grid cell held an unbreakable certificate digest. The card is
rendered from eval/fetch-capture.json, a server block recorded from a real fetch; it is a
layout fixture and is not evidence for any case.

    python3 eval/pack_layout.py            # measure and write eval/pack-layout.json
    python3 eval/pack_layout.py --check    # measure and fail if any width scrolls
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECORD = os.path.join(ROOT, "eval", "pack-layout.json")
SAMPLE = os.path.join(ROOT, "samples", "office365-demo.html")
WIDTHS = (390, 1440)
PORT = 8791


def _which(name: str) -> str:
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        path = os.path.join(folder, name)
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return ""


DRIVER = r"""
const puppeteer = require("/tmp/node_modules/puppeteer-core");
(async () => {
  const url = process.argv[2], width = Number(process.argv[3]);
  const browser = await puppeteer.launch({executablePath: "/usr/bin/google-chrome", args: ["--no-sandbox", "--disable-dev-shm-usage"]});
  const page = await browser.newPage();
  await page.setViewport({width: width, height: 900, deviceScaleFactor: 1});
  await page.goto(url, {waitUntil: "load"});
  const seen = await page.evaluate(() => ({
    innerWidth: window.innerWidth,
    clientWidth: document.documentElement.clientWidth,
    scrollWidth: document.documentElement.scrollWidth,
    past: Array.from(document.querySelectorAll("*"))
      .filter((e) => e.getBoundingClientRect().right > document.documentElement.clientWidth + 1
                     && !e.closest(".tw"))
      .map((e) => e.tagName).slice(0, 5),
  }));
  console.log(JSON.stringify(seen));
  await browser.close();
})().catch((e) => { console.error(String(e && e.stack || e)); process.exit(1); });
"""


CAPTURE = os.path.join(ROOT, "eval", "fetch-capture.json")


def _build(holder: str, name: str) -> str:
    pack = os.path.join(holder, name)
    build = subprocess.run([sys.executable, "-m", "chainfish", "analyze", SAMPLE,
                            "--out", pack, "--quiet"], cwd=ROOT, capture_output=True, text=True)
    if build.returncode != 0:
        raise SystemExit("the tool could not build a case: %s" % build.stderr.strip()[-300:])
    return pack


def _with_server_block(pack: str) -> str:
    """Re-render this pack's report with the recorded server block, the way a fetched case does."""
    sys.path.insert(0, ROOT)
    from chainfish import report as render  # the same renderer the tool uses
    with open(os.path.join(pack, "report.json"), encoding="utf-8") as fh:
        payload = json.load(fh)
    with open(CAPTURE, encoding="utf-8") as fh:
        capture = json.load(fh)
    payload["server"] = capture["server"]
    render.write_html(pack, payload)
    return pack


def _measure_pack(node: str, driver: str, pack: str, label: str) -> dict:
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                              cwd=pack, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(1.5)
        rows = []
        for width in WIDTHS:
            result = subprocess.run([node, driver, "http://127.0.0.1:%d/report.html" % PORT, str(width)],
                                    capture_output=True, text=True, timeout=120)
            if result.returncode != 0:
                raise SystemExit("the browser run failed at %dpx: %s"
                                 % (width, (result.stderr or "").strip().splitlines()[-1:]))
            seen = json.loads(result.stdout.strip().splitlines()[-1])
            rows.append({"width": width, "innerWidth": seen["innerWidth"],
                         "clientWidth": seen["clientWidth"], "scrollWidth": seen["scrollWidth"],
                         "overflow_px": max(0, seen["scrollWidth"] - seen["clientWidth"]),
                         "elements_past_the_edge": seen["past"]})
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
    return {"page": label, "widths": rows,
            "widths_that_scroll_sideways": sum(1 for row in rows if row["overflow_px"] > 0)}


def measure() -> dict:
    node = _which("node")
    if not node:
        raise SystemExit("node is not installed, and the browser driver needs it")
    holder = tempfile.mkdtemp(prefix="pack-layout-")
    pack = _build(holder, "case")
    driver = os.path.join(holder, "drive.js")
    with open(driver, "w", encoding="utf-8") as fh:  # write-scope: temp - the browser driver this measurement runs
        fh.write(DRIVER)
    pages = [_measure_pack(node, driver, pack,
                           "report.html, from a case built out of samples/office365-demo.html"),
             _measure_pack(node, driver, _with_server_block(_build(holder, "fetched")),
                           "report.html, from a case carrying the server block a fetch records "
                           "(eval/fetch-capture.json)")]
    return {
        "pages": pages,
        "pages_that_scroll_sideways": sum(1 for page in pages if page["widths_that_scroll_sideways"]),
        "measured_by": "eval/pack_layout.py, driving Chrome against a local http server",
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="fail if any measured width scrolls sideways")
    args = parser.parse_args(argv)
    record = measure()
    with open(RECORD, "w", encoding="utf-8") as fh:  # write-scope: temp - the record this run measures
        json.dump(record, fh, indent=2, sort_keys=True)
        fh.write("\n")
    for page in record["pages"]:
        for row in page["widths"]:
            print("%5dpx  innerWidth %d  clientWidth %d  scrollWidth %d  overflow %dpx  %s"
                  % (row["width"], row["innerWidth"], row["clientWidth"], row["scrollWidth"],
                     row["overflow_px"], page["page"][:60]))
        print("  %s: %d of %d widths scroll sideways"
              % (page["page"][:60], page["widths_that_scroll_sideways"], len(page["widths"])))
    if args.check and any(page["widths_that_scroll_sideways"] for page in record["pages"]):
        print("FAIL the pack scrolls sideways", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
