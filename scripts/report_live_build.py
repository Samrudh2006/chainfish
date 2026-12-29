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
import hashlib
import os
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = "docs/index.html"
DEFAULT_URL = "https://samrudh2006.github.io/chainfish/"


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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--url", default=DEFAULT_URL)
    ap.add_argument("--depth", type=int, default=25)
    args = ap.parse_args()

    live = served_hash(args.url)
    for sha, digest in commit_hashes(args.depth):
        if digest == live:
            head = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"],
                                  capture_output=True, text=True).stdout.strip()
            behind = subprocess.run(["git", "-C", ROOT, "rev-list", "--count",
                                     "%s..HEAD" % sha], capture_output=True, text=True).stdout.strip()
            print("served page is commit %s (%d commit(s) behind local HEAD %s)"
                  % (sha[:9], int(behind or 0), head))
            print("served sha256 %s" % live)
            return 0
    print("served page matches no commit in the last %d; it is either mid-deploy or older "
          "than this window" % args.depth)
    print("served sha256 %s" % live)
    return 1


if __name__ == "__main__":
    sys.exit(main())
