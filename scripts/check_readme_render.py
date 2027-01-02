#!/usr/bin/env python3
"""The README has to render: images resolve, pipes stay in tables, live links answer.

Three failures that no other guard in this repository can see, because they are
only visible in the rendered page:

1. An image the README points at that does not exist, or a remote image that
   answers 404. A README that renders with a broken image is a broken README,
   whatever its numbers say.
2. A line of pipes that is not in a table - a paragraph containing pipes, or a
   table header with no separator row under it, or a row cut loose by a blank
   line. GitHub renders those as literal pipes on the front page.
3. A live link that no longer answers. The worst failure a portfolio README can
   have is a dead "live page" button.

Remote checks are skipped, loudly, when there is no network, so the guard is safe
offline and honest about what it did not check.

    python3 scripts/check_readme_render.py
    python3 scripts/check_readme_render.py --offline    # local checks only
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
README = os.path.join(ROOT, "README.md")
TIMEOUT = 10
# A rate limit is not a missing file. 403 and 429 are what raw.githubusercontent and
# camo return when a CI runner asks too often, so they are counted as unverified
# rather than as a broken image - otherwise a busy afternoon turns every repo red.
UNVERIFIABLE = {403, 429}
SEP = re.compile(r"^\s*\|[\s:\-|]+\|\s*$")
MD_IMAGE = re.compile(r"!\[[^\]]*\]\(\s*([^)\s]+)")
HTML_IMAGE = re.compile(r"<img[^>]+src=[\"']([^\"']+)[\"']", re.I)
LIVE = re.compile(r"https://samrudh2006\.github\.io/[^\s)\"'<>*`]+")


class Net:
    """One place that decides whether the network is usable, so every check agrees."""

    def __init__(self, offline: bool, fixture: dict = None) -> None:
        self.offline = offline
        # A fixture answers for the network: {url: status}. 0 means "no answer", which is the
        # unreachable case, so both outcomes can be proved without a third party.
        self.fixture = fixture or {}
        self.cache: dict[str, object] = {}
        self.skipped = 0

    def status(self, url: str):
        if url in self.cache:
            return self.cache[url]
        if self.fixture:
            code = self.fixture.get(url, 0)
            if not code:
                self.skipped += 1
                return None
            self.cache[url] = code
            return code
        if self.offline:
            self.skipped += 1
            return None
        code = None
        try:
            req = urllib.request.Request(url, method="HEAD",
                                         headers={"User-Agent": "readme-render-check"})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                code = r.status
        except urllib.error.HTTPError as e:
            code = e.code
            if code in (403, 405):  # some hosts refuse HEAD; try a GET before believing it
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": "readme-render-check"})
                    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                        code = r.status
                except Exception:
                    pass
        except Exception:
            code = None
        if code is None:
            self.offline = True
            self.skipped += 1
            return None
        self.cache[url] = code
        return code


def is_row(line: str) -> bool:
    s = line.strip()
    return s.startswith("|") and s.endswith("|") and len(s) > 1


def table_problems(lines):
    """Every line where a pipe would render outside a table, with its line number."""
    bad = []
    i, n = 0, len(lines)
    fence = False
    while i < n:
        line = lines[i]
        if line.strip().startswith("```"):
            fence = not fence
            i += 1
            continue
        if fence:
            i += 1
            continue
        if is_row(line):
            if i + 1 >= n or not SEP.match(lines[i + 1]):
                bad.append((i + 1, "table header without a separator row", line.strip()[:70]))
                i += 1
                continue
            j = i + 2
            while j < n and is_row(lines[j]):
                j += 1
            i = j
            continue
        if "|" in line and line.count("|") >= 2:
            bad.append((i + 1, "pipe outside a table", line.strip()[:70]))
        i += 1
    return bad


def self_test() -> int:
    """Prove both outcomes in one run: a link that answers badly, and a link that does not answer.

    The two are different findings - a dead link is something to fix, an unreachable host is a
    comparison nobody made - and this guard used to report the second as a pass. Main asked for both
    in the same case on 2 Jan 2027, the same shape as check_live's.
    """
    import json
    import tempfile
    work = tempfile.mkdtemp(prefix="cf-readme-self-test-")
    try:
        text = open(README, encoding="utf-8").read()
        live = sorted({u.rstrip('.,;:') for u in LIVE.findall(text)})
        remote = [m.group(1) for m in MD_IMAGE.finditer(text)
                  if m.group(1).startswith(("http://", "https://"))]
        targets = live + remote
        if not targets:
            print("self-test: the README cites no live link and no remote image, so there is "
                  "nothing to break", file=sys.stderr)
            return 1
        bad = os.path.join(work, "bad.json")
        with open(bad, "w", encoding="utf-8") as fh:  # write-scope: temp - a fixture for one run
            json.dump({url: 404 for url in targets}, fh)
        dead = subprocess.run([sys.executable, os.path.abspath(__file__), "--fixture", bad],
                              capture_output=True, text=True)
        if dead.returncode != 1:
            print("self-test: a README whose links all answer 404 exited %d and should exit 1 (%s)"
                  % (dead.returncode, (dead.stdout + dead.stderr).strip()[-160:]), file=sys.stderr)
            return 1
        unreachable = os.path.join(work, "unreachable.json")
        with open(unreachable, "w", encoding="utf-8") as fh:  # write-scope: temp - a fixture for one run
            json.dump({url: 0 for url in targets}, fh)
        down = subprocess.run([sys.executable, os.path.abspath(__file__), "--fixture", unreachable],
                              capture_output=True, text=True)
        if down.returncode != 3:
            print("self-test: a README whose links could not be reached exited %d and should exit 3 "
                  "(%s)" % (down.returncode, (down.stdout + down.stderr).strip()[-160:]),
                  file=sys.stderr)
            return 1
        print("self-test: a dead link exits 1 and an unreachable one exits 3, in one run")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="local checks only")
    ap.add_argument("--fixture", help="a JSON file of {url: status} to answer for the network, so "
                                      "both a bad link and an unreachable one can be proved without "
                                      "a third party; 0 means no answer")
    ap.add_argument("--self-test", action="store_true",
                    help="prove a bad link is exit 1 and an unreachable one is exit 3, in one run")
    args = ap.parse_args()

    if args.self_test:
        return self_test()

    if not os.path.exists(README):
        print("no README.md at the repository root")
        return 1
    text = open(README, encoding="utf-8").read()
    lines = text.split("\n")
    fixture = None
    if args.fixture:
        import json
        with open(args.fixture, encoding="utf-8") as fh:
            fixture = {k: int(v) for k, v in json.load(fh).items()}
    net = Net(args.offline, fixture)
    problems = []

    images = [(m.group(1), text[:m.start()].count("\n") + 1) for m in MD_IMAGE.finditer(text)]
    images += [(m.group(1), text[:m.start()].count("\n") + 1) for m in HTML_IMAGE.finditer(text)]
    local = remote = 0
    for src, line_no in images:
        if src.startswith(("http://", "https://")):
            remote += 1
            code = net.status(src)
            if code in UNVERIFIABLE:
                net.skipped += 1
            elif code is not None and code >= 400:
                problems.append((line_no, "image answers %d" % code, src[:70]))
        else:
            local += 1
            path = src.split("#")[0].split("?")[0]
            if not os.path.exists(os.path.join(ROOT, path)):
                problems.append((line_no, "image is not in the repository", path[:70]))

    problems += table_problems(lines)

    live = sorted({u.rstrip('.,;:') for u in LIVE.findall(text)})
    for url in live:
        code = net.status(url)
        if code in UNVERIFIABLE:
            net.skipped += 1
        elif code is not None and code >= 400:
            problems.append((0, "live link answers %d" % code, url[:70]))

    for line_no, what, detail in sorted(problems):
        where = "line %d" % line_no if line_no else "link"
        print("PROBLEM %-7s %-38s %s" % (where, what, detail))

    print("%d images (%d local, %d remote), %d table lines scanned, %d live links%s"
          % (len(images), local, remote, len(lines), len(live),
             "" if not net.skipped else
             " - %d remote checks skipped (no network, or a rate limit)" % net.skipped))
    if not images and not live:
        print("the README references no images and no live link: the check would pass on nothing")
        return 1
    if problems:
        return 1
    if net.skipped:
        # A remote check that was not made is not a pass: it is a comparison this run could not
        # make, and a README whose live link answers 500 on a Tuesday would have read green here.
        print("undecided: %d remote check(s) were not made, so this run verified the local checks "
              "and nothing about the links" % net.skipped)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
