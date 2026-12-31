#!/usr/bin/env python3
"""Say which commit the deployed page is, by matching the served bytes to a commit.

Pages serves HTML with a ten-minute cache and this repository deploys from a branch, so there
is no workflow step to stamp a build into the page. Every argument about whether a fix was
live came from nobody being able to name the build being measured. This answers it directly:
fetch the page, hash what came back, and find the commit whose docs/index.html has that hash.

    python3 scripts/report_live_build.py
    python3 scripts/report_live_build.py --url https://example.github.io/repo/ --depth 40

It is a report, not a guard: it needs the network, and a check that fails when GitHub is slow
teaches people to ignore it.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import os
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = "docs/index.html"
DEFAULT_URL = "https://samrudh2006.github.io/chainfish/"


def pages() -> list:
    """Every page the site serves, as (repo path, served path).

    index.html is checked on its own and reported as the build, which hid a real state:
    after a commit that touched only console.html, index.html matched the new commit and
    this script said "0 commits behind" while the console was still the old build. A build
    is as new as its oldest page.
    """
    found = []
    for path in sorted(glob.glob(os.path.join(ROOT, "docs", "*.html"))):
        name = os.path.basename(path)
        found.append((os.path.relpath(path, ROOT), "" if name == "index.html" else name))
    return found


def served_hash(url: str) -> str:
    request = urllib.request.Request(url, headers={"Cache-Control": "no-cache",
                                                   "User-Agent": "chainfish-build-report"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return hashlib.sha256(response.read()).hexdigest()


def commit_hashes(depth: int) -> list:
    log = subprocess.run(["git", "-C", ROOT, "log", "--format=%H", "-n", str(depth)],
                         capture_output=True, text=True)
    if log.returncode != 0:
        raise SystemExit("git log failed: %s" % log.stderr.strip())
    out = []
    for sha in log.stdout.split():
        blob = subprocess.run(["git", "-C", ROOT, "show", "%s:%s" % (sha, PAGE)],
                              capture_output=True)
        if blob.returncode == 0:
            out.append((sha, hashlib.sha256(blob.stdout).hexdigest()))
    return out


def commit_hash_for(path: str, sha: str):
    blob = subprocess.run(["git", "-C", ROOT, "show", "%s:%s" % (sha, path)], capture_output=True)
    if blob.returncode != 0:
        return None
    return hashlib.sha256(blob.stdout).hexdigest()


def behind(path: str, sha: str) -> int:
    out = subprocess.run(["git", "-C", ROOT, "rev-list", "--count", "%s..HEAD" % sha, "--", path],
                         capture_output=True, text=True).stdout.strip()
    return int(out or 0)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--url", default=DEFAULT_URL)
    ap.add_argument("--depth", type=int, default=25)
    ap.add_argument("--index-only", action="store_true", help="check index.html alone")
    args = ap.parse_args()

    shas = subprocess.run(["git", "-C", ROOT, "log", "--format=%H", "-n", str(args.depth)],
                          capture_output=True, text=True).stdout.split()
    if not shas:
        raise SystemExit("git log returned nothing")
    head = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    targets = pages() if not args.index_only else [(PAGE, "")]
    results = []
    for path, served_path in targets:
        url = args.url.rstrip("/") + ("/" if not served_path else "/" + served_path)
        try:
            live = served_hash(url)
        except Exception as exc:
            results.append((path, None, "fetch failed: %s" % str(exc)[:60], None))
            continue
        match = None
        for sha in shas:
            if commit_hash_for(path, sha) == live:
                match = sha
                break
        if match:
            results.append((path, match[:9], "%d commit(s) behind on this file" % behind(path, match), live))
        else:
            results.append((path, None, "matches no commit in the last %d" % args.depth, live))

    for path, sha, note, live in results:
        print("%-22s %-10s %s" % (os.path.basename(path), sha or "-", note))
    matched = [r for r in results if r[1]]
    if not matched:
        print("\nserved build: no page matches a commit in the last %d" % args.depth)
        return 1
    # The summary line is about the front page. It used to be about the first page that
    # matched, which is 404.html - so "served page is commit X" and "served sha256 Y" were
    # both about the error page, and the hash stayed the same while index.html changed. Found
    # when the build stamp published a different hash for the same URL.
    newest = next((r for r in matched if os.path.basename(r[0]) == "index.html"), matched[0])
    print("\nserved front page is commit %s (%s, local HEAD %s)"
          % (newest[1], newest[2], head))
    print("served sha256 %s (of %s, the page a visitor lands on)"
          % (newest[3], os.path.basename(newest[0])))
    stale = [r for r in results if not r[1]]
    if stale:
        print("NOT CURRENT: %s" % ", ".join(os.path.basename(r[0]) for r in stale))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
