"""Fetch a fresh real-login-page set from the same hosts, and measure false positives.

The 41 login pages in the committed corpus were fetched once, on 2026-12-24, and their
bytes cannot be restored: a login page changes. That left every row's false-positive half
dated and unrepeatable, and left Kit Hunter's 24-of-29 detection number with no other half
at all.

This fetches the same 41 hosts again, keeps the pages that carry a password field, and
measures what each tool does with them. The set is dated and its bytes are recorded, so a
later run can say what changed rather than assume the corpus is fixed. It is a different
set of bytes from the 2026-12-24 one and is labelled that way everywhere it is cited.

    python3 eval/legit_refetch.py --out /tmp/legit-live --manifest eval/corpus-manifest.json
    python3 eval/legit_refetch.py --out /tmp/legit-live --measure --kit-hunter /tmp/kit_hunter
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

PASSWORD = re.compile(rb"type\s*=\s*[\"']?password", re.I)
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")
PATHS = ("/login", "/signin", "/account/login", "/")


def fetch(hosts, out):
    from playwright.sync_api import sync_playwright
    os.makedirs(out, exist_ok=True)
    pages, skipped = [], []
    with sync_playwright() as play:
        browser = play.chromium.launch(executable_path="/usr/bin/google-chrome")
        ctx = browser.new_context(user_agent=UA)
        for host in hosts:
            kept = False
            for path in PATHS:
                page = ctx.new_page()
                try:
                    page.goto("https://" + host + path, timeout=20000, wait_until="domcontentloaded")
                    page.wait_for_timeout(400)
                    data = page.content().encode("utf-8", "replace")
                    if not PASSWORD.search(data):
                        continue
                    name = host + "__login.html"
                    with open(os.path.join(out, name), "wb") as fh:
                        fh.write(data)
                    pages.append({"host": host, "url": page.url,
                                  "path": os.path.join(out, name),
                                  "sha256": hashlib.sha256(data).hexdigest(),
                                  "bytes": len(data)})
                    kept = True
                    break
                except Exception as exc:
                    last = str(exc)[:80]
                finally:
                    page.close()
            if not kept:
                skipped.append({"host": host, "reason": "no page with a password field"})
        browser.close()
    return pages, skipped


def measure(pages, kit_hunter):
    import run as harness
    rows = []
    for page in pages:
        row = {"host": page["host"],
               "chainfish": harness.run_chainfish(page["path"], page_url=page["url"]),
               "chainfish_bare": harness.run_chainfish(page["path"]),
               "password_grep": harness.run_password_grep(page["path"]),
               "phishkit": harness.run_phishkit(page["path"])}
        rows.append(row)
    kit = {"flagged": [], "seconds": None}
    if kit_hunter:
        started = time.time()
        run = subprocess.run([sys.executable, "kit_hunter_2.py", "-d", os.path.dirname(pages[0]["path"])],
                             cwd=kit_hunter, capture_output=True, text=True, timeout=1800)
        kit["seconds"] = round(time.time() - started, 1)
        log = None
        for match in re.finditer(r"(/\S+Kit_Hunter_Report_\S+\.log)", run.stdout + run.stderr):
            log = match.group(1)
        if log:
            text = open(log, encoding="utf-8", errors="replace").read()
            kit["flagged"] = [os.path.basename(f) for f in re.findall(r"^\|\s*File:\s*'([^']+)'", text, re.M)]
        kit["exit_code"] = run.returncode
    return rows, kit


def main(argv=None):
    parser = argparse.ArgumentParser(description="refetch the login pages and measure")
    parser.add_argument("--out", required=True)
    parser.add_argument("--manifest", default=os.path.join(HERE, "corpus-manifest.json"))
    parser.add_argument("--measure", action="store_true")
    parser.add_argument("--measure-dir", default=None,
                        help="measure a directory already fetched, using the urls recorded in eval/legit-live.json")
    parser.add_argument("--kit-hunter", default=None)
    args = parser.parse_args(argv)
    hosts = [entry["host"] for entry in json.load(open(args.manifest, encoding="utf-8"))["legit"]]
    if args.measure_dir:
        previous = json.load(open(os.path.join(HERE, "legit-live.json"), encoding="utf-8"))
        pages = [{"host": p["host"], "url": p["url"], "sha256": p["sha256"], "bytes": p["bytes"],
                  "path": os.path.join(args.measure_dir, p["host"] + "__login.html")} for p in previous["pages"]]
        skipped = previous["skipped_hosts"]
    else:
        pages, skipped = fetch(hosts, args.out)
    summary = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": ("the 41 hosts in eval/corpus-manifest.json, refetched live; the bytes are not the "
                   "2026-12-24 corpus bytes, which cannot be restored"),
        "method": ("GET https://<host>{/login,/signin,/account/login,/} in that order, keep the first page "
                   "whose bytes contain a password input"),
        "hosts": len(hosts), "fetched": len(pages), "skipped": len(skipped),
        "pages": [{k: v for k, v in p.items() if k != "path"} for p in pages],
        "skipped_hosts": skipped,
    }
    if args.measure and pages:
        rows, kit = measure(pages, args.kit_hunter)
        phishkit_rows = [r for r in rows if "error" not in r["phishkit"]]
        summary["measured"] = {
            "chainfish_flagged": sum(1 for r in rows if r["chainfish"]["verdict"] in ("malicious", "suspicious")),
            "chainfish_bare_flagged": sum(1 for r in rows
                                          if r["chainfish_bare"]["verdict"] in ("malicious", "suspicious")),
            "password_grep_flagged": sum(1 for r in rows if r["password_grep"]["flagged"]),
            "phishkit_flagged": sum(1 for r in phishkit_rows if r["phishkit"]["flagged"]),
            "phishkit_errors": len(rows) - len(phishkit_rows),
            "kit_hunter_flagged": len(kit["flagged"]),
            "kit_hunter_seconds": kit["seconds"],
            "n": len(rows),
            "rows": rows,
            "kit_hunter_files": kit["flagged"],
        }
    out_path = os.path.join(HERE, "legit-live.json")
    json.dump(summary, open(out_path, "w", encoding="utf-8"), indent=2)
    print(json.dumps({k: v for k, v in summary.items() if k not in ("pages",)}, indent=2)[:1500])


if __name__ == "__main__":
    main()
