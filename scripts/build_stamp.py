#!/usr/bin/env python3
"""The page says which commit it is, and a reader can check it with two curls and a hash.

Publishes two things from one source: a `<meta name="build" content="<sha>">` in
docs/index.html, and docs/build.json with the commit, its short form, and the sha256 of
the served HTML bytes. A reader gets the sha out of the tag, the hash out of build.json,
and `curl -s https://samrudh2006.github.io/chainfish/ | sha256sum` has to equal it. No
clone, no tool, no trust in this repository's own reporting.

Three rules this file exists to keep:

* The commit it names is the newest commit that changed a file the site publishes - not
  HEAD, and not the deploy run. If it named HEAD it would name a README edit.
* The stamp's own writes are not published changes. A commit whose only change to docs/
  is the build tag is skipped when looking for the newest real change, or the stamp
  always names the commit that wrote the stamp and can name nothing else.
* The hash is of the bytes exactly as served. A normalised hash - CRLF folded, whitespace
  stripped - is worse than no hash: a reader who checks it gets a false negative and
  learns to distrust the stamp rather than the normalisation.

    python3 scripts/build_stamp.py --write    # rewrite the tag and docs/build.json
    python3 scripts/build_stamp.py --check    # fail when either is stale or disagrees
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from atomic_io import atomic_text  # noqa: E402  (a published page is written atomically or not at all)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "index.html")
STAMP = os.path.join(ROOT, "docs", "build.json")
TAG = re.compile(r'<meta name="build" content="([0-9a-f]{7,40})">')


def git(*args: str) -> str:
    return subprocess.run(["git"] + list(args), cwd=ROOT, capture_output=True, text=True).stdout


def is_shallow() -> bool:
    return git("rev-parse", "--is-shallow-repository").strip() == "true"


def changed_pages(sha: str) -> list:
    """The published files this commit changed, ignoring the stamp's own writes."""
    files = [line for line in git("show", "--name-only", "--format=", sha).splitlines()
             if line.startswith("docs/") and line != "docs/build.json"]
    real = []
    for path in files:
        diff = git("show", "--format=", "--unified=0", sha, "--", path)
        added = [line for line in diff.splitlines()
                 if line[:1] in "+-" and not line.startswith(("+++", "---"))]
        # A commit that only moved the build tag is the stamp writing itself, not a change
        # to the page a reader sees.
        if any('name="build"' not in line for line in added):
            real.append(path)
    return real


def published_commit() -> str:
    """The newest commit that changed a published file, skipping stamp-only commits."""
    for sha in git("log", "--format=%H", "--", "docs/").split():
        if changed_pages(sha):
            return sha
    return ""


def html_sha() -> str:
    with open(PAGE, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def stamp() -> dict:
    commit = published_commit()
    return {"commit": commit, "short": commit[:9], "html_sha256": html_sha(),
            "page": "docs/index.html"}


def uncommitted_published() -> list:
    """Published files changed in the working tree, other than by the stamp's own tag."""
    out = []
    for line in git("status", "--porcelain", "--", "docs/").splitlines():
        path = line[3:].strip()
        if path == "docs/build.json":
            continue
        if line.startswith("??"):
            out.append(path)
            continue
        diff = git("diff", "-U0", "HEAD", "--", path)
        added = [l for l in diff.splitlines() if l[:1] in "+-" and not l.startswith(("+++", "---"))]
        if any('name="build"' not in l for l in added):
            out.append(path)
    return out


def write() -> int:
    # The stamp names a commit, and a commit does not exist until it lands. Writing the stamp
    # in the same commit as a page change produces a stamp that is correct in the working
    # session and wrong at the new HEAD, where the newest published change is the commit that
    # carried both. That passes locally and fails on every reader, so it is refused here
    # rather than documented as a thing to remember.
    pending = uncommitted_published()
    if pending:
        print("refusing: these published files have uncommitted changes: %s" % ", ".join(pending),
              file=sys.stderr)
        print("          commit them first, then run scripts/build_stamp.py --write: the stamp "
              "names a commit, and a commit does not exist until it lands", file=sys.stderr)
        return 1
    record = stamp()
    with atomic_text(STAMP) as fh:
        json.dump(record, fh, indent=1, sort_keys=True)
        fh.write("\n")
    with open(PAGE, encoding="utf-8") as fh:
        page = fh.read()
    if TAG.search(page):
        page = TAG.sub('<meta name="build" content="%s">' % record["short"], page, count=1)
    else:
        page = page.replace("</head>", '<meta name="build" content="%s">\n</head>' % record["short"], 1)
    with atomic_text(PAGE) as fh:
        fh.write(page)
    # The tag is inside the page the hash covers, so the hash is taken again after the write.
    record["html_sha256"] = html_sha()
    with atomic_text(STAMP) as fh:
        json.dump(record, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print("stamped %s, page sha256 %s" % (record["short"], record["html_sha256"][:12]))
    return 0


def check() -> int:
    problems = []
    try:
        with open(STAMP, encoding="utf-8") as fh:
            record = json.load(fh)
    except (OSError, ValueError) as exc:
        print("FAIL  docs/build.json is missing or unreadable (%s): run "
              "python3 scripts/build_stamp.py --write" % exc, file=sys.stderr)
        return 1
    with open(PAGE, encoding="utf-8") as fh:
        page = fh.read()
    tag = TAG.search(page)
    if not tag:
        problems.append("docs/index.html carries no build tag")
    elif not record.get("commit", "").startswith(tag.group(1)):
        problems.append("the tag says %s and docs/build.json says %s"
                        % (tag.group(1), record.get("commit", "")[:9]))
    if record.get("html_sha256") != html_sha():
        problems.append("docs/build.json says the page hashes to %s and it hashes to %s: the "
                        "stamp is stale, run python3 scripts/build_stamp.py --write"
                        % (str(record.get("html_sha256"))[:12], html_sha()[:12]))
    if record.get("short") != record.get("commit", "")[:9]:
        problems.append("short %r is not the first nine characters of %r"
                        % (record.get("short"), record.get("commit")))
    named = record.get("commit", "")
    if named:
        # Three answers, never two: present, absent because this clone is shallow, absent
        # in a full clone. A checker that cannot tell the middle one from the last reports a
        # stamped page as broken every time it runs in CI.
        present = subprocess.run(["git", "cat-file", "-e", named + "^{commit}"], cwd=ROOT,
                                 capture_output=True).returncode == 0
        if not present:
            if is_shallow():
                print("note  commit %s is not in this shallow clone, so the stamp cannot be "
                      "checked here (fetch-depth: 0 answers it)" % named[:9])
            else:
                problems.append("the stamp names %s and this clone, which is not shallow, does "
                                "not have that commit" % named[:9])
        newest = published_commit()
        if newest and newest != named:
            problems.append("the stamp names %s and the newest published change is %s"
                            % (named[:9], newest[:9]))
    for problem in problems:
        print("FAIL  %s" % problem, file=sys.stderr)
    if problems:
        return 1
    print("build stamp: %s, page sha256 %s, and it names the newest published change"
          % (record["short"], record["html_sha256"][:12]))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="rewrite the tag and docs/build.json")
    parser.add_argument("--check", action="store_true", help="fail when the stamp is stale")
    args = parser.parse_args(argv)
    if args.write:
        return write()
    return check()


if __name__ == "__main__":
    sys.exit(main())
