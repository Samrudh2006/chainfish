#!/usr/bin/env python3
"""What the console shows a visitor when the tool refuses their file.

The tool names the path it was given. In the browser that path is /work/<name>,
which is not a place the visitor has ever seen: a refusal that says
"/work/empty.html is empty" reads like the page lost their file. This drives a
real Chrome against the console, uploads an empty file called refusal-demo.html,
presses run, and records the line the page actually displays.

    python3 eval/console_refusal.py            # measure and write eval/console-refusal.json
    python3 eval/console_refusal.py --check    # measure and fail if an internal path is shown

It needs a Chrome binary and the CDN the page loads its Python runtime from, so it
is a measurement rather than a guard: scripts/check_console_refusal.py reads the
record this writes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "console.html")
RECORD = os.path.join(ROOT, "eval", "console-refusal.json")
PORT = 8761
FILENAME = "refusal-demo.html"


def sha256(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def drive(seconds: int = 180) -> dict:
    """Load the console in Chrome, hand it an empty file, and read the page back."""
    node = shutil_which("node")
    if not node:
        raise SystemExit("node is not installed, and the browser driver needs it")
    work = tempfile.mkdtemp(prefix="console-refusal-")
    empty = os.path.join(work, FILENAME)
    with open(empty, "wb") as fh:  # write-scope: temp - the empty file the browser uploads
        fh.write(b"")
    driver = os.path.join(work, "drive.js")
    with open(driver, "w", encoding="utf-8") as fh:  # write-scope: temp - the driver the measurement runs
        fh.write(DRIVER)
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                              cwd=os.path.join(ROOT, "docs"),
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(1.5)
        result = subprocess.run([node, driver, str(PORT), empty, str(seconds)],
                                capture_output=True, text=True, timeout=seconds + 60)
        if result.returncode != 0:
            raise SystemExit("the browser run failed: %s"
                             % (result.stderr.strip().splitlines() or ["no output"])[-1])
        return json.loads(result.stdout.strip().splitlines()[-1])
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()


def shutil_which(name: str) -> str:
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        path = os.path.join(folder, name)
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return ""


DRIVER = r"""
const puppeteer = require("/tmp/node_modules/puppeteer-core");
(async () => {
  const port = process.argv[2], file = process.argv[3], seconds = Number(process.argv[4]);
  const browser = await puppeteer.launch({
    executablePath: "/usr/bin/google-chrome",
    args: ["--no-sandbox", "--disable-dev-shm-usage"],
  });
  const page = await browser.newPage();
  await page.goto("http://127.0.0.1:" + port + "/console.html", {waitUntil: "domcontentloaded"});
  const input = await page.$("#ownfile");
  await input.uploadFile(file);
  await page.click("#runown");
  const deadline = Date.now() + seconds * 1000;
  let status = "", out = "";
  while (Date.now() < deadline) {
    const seen = await page.evaluate(() => ({
      status: document.getElementById("status").textContent,
      out: document.getElementById("out").textContent,
    }));
    status = seen.status;
    out = seen.out;
    if (status.indexOf("nothing was analysed") >= 0 || status.indexOf("analysis finished") >= 0) break;
    await new Promise((r) => setTimeout(r, 500));
  }
  console.log(JSON.stringify({status: status, out: out}));
  await browser.close();
})().catch((err) => { console.error(String(err && err.stack || err)); process.exit(1); });
"""


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="fail if the displayed message names an internal path")
    args = parser.parse_args(argv)
    seen = drive()
    text = (seen.get("out") or "") + "\n" + (seen.get("status") or "")
    record = {
        "page": "docs/console.html",
        "page_sha256": sha256(PAGE),
        "input": FILENAME,
        "bytes": 0,
        "status_line": (seen.get("status") or "").strip(),
        "message": (seen.get("out") or "").strip(),
        "internal_path_shown": "/work/" in text,
        "names_the_visitor_file": FILENAME in text,
        "measured_by": "eval/console_refusal.py, driving Chrome against a local http server",
    }
    with open(RECORD, "w", encoding="utf-8") as fh:  # write-scope: temp - the record this run measures
        json.dump(record, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print("status: %s" % record["status_line"])
    print("message: %s" % record["message"].splitlines()[0] if record["message"] else "message: (none)")
    print("internal path shown: %s, names the visitor's file: %s"
          % (record["internal_path_shown"], record["names_the_visitor_file"]))
    if args.check and (record["internal_path_shown"] or not record["names_the_visitor_file"]):
        print("FAIL the console shows the visitor an internal path instead of their own filename",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
