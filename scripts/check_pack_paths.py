#!/usr/bin/env python3
"""A case pack must not name a directory on the machine that built it.

The pack is the thing a visitor downloads and keeps: report.html, report.md,
verify.txt. Every one of them used to carry the absolute path the case was written
to, which for the console is /work/case-own - a directory that exists inside a
browser tab and nowhere the reader can reach. A visitor who downloaded a pack read
"chainfish verify /work/case-own" and had no /work to run it in.

This builds a real case into a temporary directory whose name nothing else could
produce, and fails if that path appears in any file the pack carries. The directory
name is the instrument: a string that cannot appear by accident.

    python3 scripts/check_pack_paths.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join(ROOT, "samples", "office365-demo.html")
PACK_FILES = ("report.html", "report.md", "report.json", "manifest.json", "verify.txt")


def build(folder: str) -> int:
    return subprocess.run([sys.executable, "-m", "chainfish", "analyze", SAMPLE,
                           "--out", folder, "--quiet"],
                          cwd=ROOT, capture_output=True, text=True).returncode


def leaks(folder: str) -> list:
    found = []
    for name in PACK_FILES:
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            found.append("%s is missing from the pack" % name)
            continue
        with open(path, encoding="utf-8", errors="replace") as fh:
            if folder in fh.read():
                found.append("%s names the directory the case was written to" % name)
    return found


def main() -> int:
    holder = tempfile.mkdtemp(prefix="pack-paths-")
    folder = os.path.join(holder, "case-marker-7f3a91c2")
    try:
        if build(folder) != 0:
            print("FAIL the tool could not build a case from %s, so nothing was checked"
                  % os.path.relpath(SAMPLE, ROOT), file=sys.stderr)
            return 1
        found = leaks(folder)
        for problem in found:
            print("FAIL  %s" % problem, file=sys.stderr)
        if found:
            return 1
        print("pack paths: %d files read from a case built at an absolute path, none of them "
              "names it" % len(PACK_FILES))
        return 0
    finally:
        shutil.rmtree(holder, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
