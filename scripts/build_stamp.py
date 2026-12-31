#!/usr/bin/env python3
"""The page says which commit it is, and a reader can check it with two curls and a hash.

Publishes two things from one source: a `<meta name="build" content="<sha>">` in
docs/index.html, and docs/build.json with `generated_from_commit`, its short form, and the
sha256 of the served HTML bytes. A reader gets the sha out of the tag, the hash out of build.json,
and `curl -s https://samrudh2006.github.io/chainfish/ | sha256sum` has to equal it. No
clone, no tool, no trust in this repository's own reporting.

Three rules this file exists to keep:

* `generated_from_commit` means the commit whose tree these pages were generated from. The
  page change and this record land in ONE commit, so that commit is the one the record lands
  on top of: one behind the commit that carries it, by construction, because a file cannot
  contain the commit that contains it. Naming it correctly is what lets a landing be a single
  commit instead of a page commit that fails the check and a stamp commit that repairs it.
* The stamp's own writes are not published changes. A commit whose only change to docs/ is
  the build tag is skipped when looking for the newest real change, so a later code-only
  commit does not move what the stamp should name.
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


def use_root(root: str) -> None:
    """Point this checker at another checkout, the way a test points it at a temp repository.

    Three globals move together: the repository git runs in, the page, and the record. A test
    that had to be a clone of this repository could not exercise the refusal branches without
    editing a published page.
    """
    global ROOT, PAGE, STAMP
    ROOT = root
    PAGE = os.path.join(root, "docs", "index.html")
    STAMP = os.path.join(root, "docs", "build.json")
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


MEANS = ("the commit whose tree these pages were generated from: the commit this record lands "
         "on top of, one behind the commit that carries it, because a file cannot contain the "
         "commit that contains it")


def stamp() -> dict:
    """The record for the landing that is about to be made.

    HEAD is the commit the pages are generated on top of. It becomes the parent of the commit
    that carries this record, which is exactly what `generated_from_commit` claims.
    """
    commit = git("rev-parse", "HEAD").strip()
    return {"generated_from_commit": commit, "short": commit[:9], "html_sha256": html_sha(),
            "page": "docs/index.html", "means": MEANS}


def write() -> int:
    # No refusal on uncommitted pages: the page change and this record are meant to land in one
    # commit. What makes that safe is the meaning of the field, not an ordering rule - the record
    # names the commit it lands on top of, so the commit that carries it is one ahead of the name
    # by construction, and the check accepts exactly that and nothing older.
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


def parent_of(sha: str) -> str:
    """The commit before this one, or "" when there is none (a root commit)."""
    result = subprocess.run(["git", "rev-parse", "--verify", "--quiet", sha + "^"], cwd=ROOT,
                            capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else ""


def check() -> int:
    problems = []
    try:
        with open(STAMP, encoding="utf-8") as fh:
            record = json.load(fh)
    except (OSError, ValueError) as exc:
        print("FAIL  docs/build.json is missing or unreadable (%s): run "
              "python3 scripts/build_stamp.py --write" % exc, file=sys.stderr)
        return 1
    if "commit" in record and "generated_from_commit" not in record:
        print("FAIL  docs/build.json still carries the old field name \"commit\": the field is "
              "generated_from_commit now, and it means the commit these pages were generated "
              "from, one behind the commit that carries this record. Run "
              "python3 scripts/build_stamp.py --write", file=sys.stderr)
        return 1
    with open(PAGE, encoding="utf-8") as fh:
        page = fh.read()
    tag = TAG.search(page)
    named = record.get("generated_from_commit", "")
    if not tag:
        problems.append("docs/index.html carries no build tag")
    elif not named.startswith(tag.group(1)):
        problems.append("the tag says %s and docs/build.json says %s"
                        % (tag.group(1), named[:9]))
    if record.get("html_sha256") != html_sha():
        problems.append("docs/build.json says the page hashes to %s and it hashes to %s: the "
                        "stamp is stale, run python3 scripts/build_stamp.py --write"
                        % (str(record.get("html_sha256"))[:12], html_sha()[:12]))
    # Two fields nothing read: the record named its page and carried the sentence explaining the
    # field, and no check looked at either, which makes them documentation wearing the shape of a
    # check. A field that nothing fails on is a comment, so both are read here.
    if record.get("page") != "docs/index.html":
        problems.append("the record names page %r and the page this checks is docs/index.html"
                        % record.get("page"))
    if not str(record.get("means", "")).strip():
        problems.append("the record carries no \"means\" sentence saying what "
                        "generated_from_commit is")
    if record.get("short") != named[:9]:
        problems.append("short %r is not the first nine characters of %r"
                        % (record.get("short"), named))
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
                for problem in problems:
                    print("FAIL  %s" % problem, file=sys.stderr)
                return 1 if problems else 0
            problems.append("the stamp names %s and this clone, which is not shallow, does "
                            "not have that commit" % named[:9])
        else:
            # What the field claims: these pages were generated from the tree of the commit
            # the record lands on top of. So it names the commit before the newest real change
            # to a published file - one behind the commit that carries it, by construction.
            newest = published_commit()
            expected = parent_of(newest) if newest else ""
            if expected and named != expected:
                problems.append(
                    "the stamp names %s and the pages were generated from %s, one behind the "
                    "newest published change %s: a page change and its stamp land in one commit, "
                    "and nothing older is accepted" % (named[:9], expected[:9], newest[:9]))
    for problem in problems:
        print("FAIL  %s" % problem, file=sys.stderr)
    if problems:
        return 1
    print("build stamp: %s, page sha256 %s, one behind the newest published change by design"
          % (record["short"], record["html_sha256"][:12]))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="rewrite the tag and docs/build.json")
    parser.add_argument("--check", action="store_true", help="fail when the stamp is stale")
    parser.add_argument("--root", default=ROOT, help="the repository to check (a test uses a temp one)")
    args = parser.parse_args(argv)
    use_root(args.root)
    if args.write:
        return write()
    return check()


if __name__ == "__main__":
    sys.exit(main())
