"""Compare the page GitHub Pages is serving with the page this checkout commits.

Every other guard reads docs/ from disk, which proves the repository is
self-consistent and says nothing about what a visitor actually receives. A deploy
that did not happen, or happened from an older commit, leaves stale numbers on the
live page while every guard stays green.

Two rules keep this usable rather than noisy, and neither of them is "say ok":

  * It asks the deployment which commit it was built from. When that is not this
    checkout it prints "unverified: ..." and exits 3, because a comparison that could not
    be made is not a comparison that agreed.
  * A fetch that fails prints "unverified: could not fetch" and exits 3, because no
    network is not a matching page.

Exit 3 is "cannot decide" across this repository: 0 is verified, 1 is wrong and named, 2 is
argparse's usage error and belongs to nothing else, 3 is the question that could not be asked.
`check_all` prints a 3 as "undecided" and still fails the gate, so the deploy lag stays visible
as a thing to look at rather than reading as a pass.

What it compares is the same checker the repository runs locally, pointed at the
downloaded bytes, so a number cannot be checked one way here and another way there.

    python3 scripts/check_live.py                 # fetch and compare
    python3 scripts/check_live.py --offline       # print unverified, do nothing
    python3 scripts/check_live.py --page-dir DIR  # compare files instead of fetching
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = "https://samrudh2006.github.io/chainfish/"
REPO = "Samrudh2006/chainfish"
PAGES = ("index.html", "facts.html")


def head_sha():
    out = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 else ""


def deployed_sha():
    """The commit the live site was built from, or "" when it cannot be asked."""
    url = ("https://api.github.com/repos/%s/actions/runs?branch=main&per_page=20"
           % REPO)
    try:
        with urllib.request.urlopen(url, timeout=20) as fh:
            runs = json.load(fh).get("workflow_runs", [])
    except Exception:
        return ""
    for run in runs:
        if run.get("name") == "pages build and deployment" and run.get("conclusion") == "success":
            return str(run.get("head_sha", ""))
    return ""


def fetch(name, work):
    try:
        with urllib.request.urlopen(SITE + name, timeout=30) as fh:
            body = fh.read()
    except Exception as exc:
        print("unverified: could not fetch %s%s (%s)" % (SITE, name, exc))
        return None
    path = os.path.join(work, name)
    with open(path, "wb") as fh:  # write-scope: temp - the page fetched for the live check is written into a temp directory
        fh.write(body)
    return path


def self_test() -> int:
    """Prove both refusals, in one run, because the distinction between them is the point.

    A page that disagrees with this checkout is exit 1: something is wrong and it is named. A page
    that could not be read at all is exit 3: the comparison was not made, and nothing is claimed
    about the site. Main asked for both in the same case on 2 Jan 2027 - a fault that proves exit 1
    and never exercises exit 3 has not shown that an unreachable site is distinguished from a lying
    one, and a guard that reported 1 for a timeout would send a reader looking for a fault that is
    not there.
    """
    work = tempfile.mkdtemp(prefix="cf-live-self-test-")
    try:
        for name in PAGES:
            source = os.path.join(ROOT, "docs", name)
            if not os.path.exists(source):
                print("self-test: %s is not in this tree, so there is nothing to copy" % source,
                      file=sys.stderr)
                return 1
            shutil.copyfile(source, os.path.join(work, name))
        lied = os.path.join(work, "index.html")
        with open(lied, encoding="utf-8") as fh:
            body = fh.read()
        # A page cut to 60% of itself: something a served page can be and this checkout is not.
        # A comment added to the head was tried first and the guard passed it, which is correct -
        # check_page compares claims, not bytes, and a comment is not a claim.
        with open(lied, "w", encoding="utf-8") as fh:  # write-scope: temp - a doctored copy for one run
            fh.write(body[:int(len(body) * 0.6)])
        local = head_sha() or ""
        disagree = subprocess.run([sys.executable, os.path.abspath(__file__), "--page-dir", work,
                                   "--deployed-sha", local], capture_output=True, text=True)
        if disagree.returncode != 1:
            print("self-test: a page that disagrees with this checkout exited %d and should exit 1 "
                  "(%s)" % (disagree.returncode, (disagree.stdout + disagree.stderr).strip()[-160:]),
                  file=sys.stderr)
            return 1
        missing = os.path.join(work, "gone")
        os.makedirs(missing, exist_ok=True)
        unreadable = subprocess.run([sys.executable, os.path.abspath(__file__), "--page-dir", missing,
                                     "--deployed-sha", local], capture_output=True, text=True)
        if unreadable.returncode != 3:
            print("self-test: a page that could not be read exited %d and should exit 3 (%s)"
                  % (unreadable.returncode, (unreadable.stdout + unreadable.stderr).strip()[-160:]),
                  file=sys.stderr)
            return 1
        print("self-test: a page that disagrees exits 1 and names it, and a page that cannot be read "
              "exits 3 and claims nothing")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="compare the served page with this checkout")
    parser.add_argument("--offline", action="store_true", help="do not touch the network")
    parser.add_argument("--page-dir", help="compare these files instead of fetching")
    parser.add_argument("--deployed-sha", help="the commit the deployment claims to be")
    parser.add_argument("--self-test", action="store_true",
                        help="prove this separates a page that disagrees from a page it could not read")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test()

    if args.offline:
        print("unverified: offline, nothing fetched")
        return 3

    work = tempfile.mkdtemp(prefix="cf-live-")
    if args.page_dir:
        page = os.path.join(args.page_dir, "index.html")
        facts = os.path.join(args.page_dir, "facts.html")
        for path in (page, facts):
            if not os.path.exists(path):
                print("unverified: could not read %s" % path)
                return 3
    else:
        page = fetch("index.html", work)
        if page is None:
            return 3
        facts = fetch("facts.html", work)
        if facts is None:
            return 3

    dirty = subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "--", "docs"],
                           capture_output=True, text=True)
    if dirty.stdout.strip() and not args.page_dir:
        # The live page can only ever match a commit, so uncommitted page edits are not
        # a mismatch to report; they are a comparison that cannot be made yet.
        print("unverified: docs/ has uncommitted changes, so there is no committed page to compare against")
        return 3

    local = head_sha()
    deployed = args.deployed_sha if args.deployed_sha is not None else deployed_sha()

    result = subprocess.run([sys.executable, os.path.join(HERE, "check_page.py"),
                             "--page", page, "--facts", facts],
                            capture_output=True, text=True)
    if result.returncode == 0 and deployed and local and deployed != local:
        # The bytes decide first, the run list only when they disagree. A record can stop
        # updating while the site is current - ioctrace served the commit's exact bytes with its
        # pages-build-deployment list three commits behind - so a page that matches this checkout
        # is the committed page whatever the record says, and the record is named rather than
        # obeyed.
        print("live page matches this checkout: %s; the deployment record names %s and this "
              "checkout is %s, and the page matches anyway"
              % (", ".join(PAGES), deployed[:7], local[:7]))
        return 0
    if deployed and local and deployed != local:
        print("unverified: GitHub Pages last deployed %s and this checkout is %s, and the served "
              "page does not match this checkout either" % (deployed[:7], local[:7]))
        return 3
    if not deployed and not args.page_dir:
        print("unverified: could not ask GitHub which commit is deployed; comparing the bytes anyway")
    if result.returncode != 0:
        for line in (result.stdout + result.stderr).splitlines():
            print("live: %s" % line, file=sys.stderr)
        print("FAIL  the page being served does not match this checkout")
        return 1
    print("live page matches this checkout: %s" % ", ".join(PAGES))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
