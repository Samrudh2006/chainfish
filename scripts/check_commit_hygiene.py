#!/usr/bin/env python3
"""No commit credits anyone but him, and no tag is made by anyone but him.

check_commit_identity.py reads the author and committer on every commit. Two things
it cannot see, both found on his other repositories in an audit on 2026-12-31:

  * a Co-Authored-By trailer. Twenty-two commits on sakshi carried
    "Co-Authored-By: Claude <noreply@anthropic.com>". A trailer adds no contributor
    to the forge's list, so nothing on GitHub surfaces it - anyone running
    `git log` does. The rule is none of any kind.
  * an annotated tag's own tagger. A tag object carries an identity separate from
    the commit it points at: sakshi's v0.1.0 tag was created by "Instinct Agent
    <agent@instinct.com>" while the commit under it was clean. A commit check says
    nothing about it.

This repository has neither today: 290 commits, no trailer, no tag. A check that
passes on an empty set has to say so rather than look like a pass, so this prints
what it examined, and --self-test builds a throwaway repository, makes each fault,
and requires this to refuse it.

    python3 scripts/check_commit_hygiene.py
    python3 scripts/check_commit_hygiene.py --self-test
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from check_commit_identity import EMAIL, NAME, identity_problems  # noqa: E402  one definition of his identity

TRAILER = re.compile(r"^[ \t]*co-authored-by[ \t]*:", re.I | re.M)


def _git(root: str, *args: str) -> str:
    out = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit("git %s failed in %s: %s"
                         % (" ".join(args), root, (out.stderr or out.stdout).strip()))
    return out.stdout


def bodies(root: str) -> list:
    """(sha, full message) per commit, newest first."""
    raw = _git(root, "log", "--format=%h%x00%B%x00%x00")
    rows = []
    for part in [p for p in raw.split("\x00\x00") if p.strip()]:
        sha, _, body = part.partition("\x00")
        rows.append((sha.strip(), body))
    return rows


def taggers(root: str) -> list:
    """(tag, tagger name, tagger email, object type). A lightweight tag has no tagger."""
    raw = _git(root, "for-each-ref",
               "--format=%(refname:short)%00%(taggername)%00%(taggeremail)%00%(objecttype)",
               "refs/tags")
    rows = []
    for line in raw.splitlines():
        parts = line.split("\x00")
        if len(parts) == 4:
            # for-each-ref prints a tagger email with angle brackets; git log does not.
            rows.append((parts[0], parts[1].strip(), parts[2].strip().strip("<>"), parts[3]))
    return rows


def problems(root: str = ROOT) -> list:
    out = []
    commits = bodies(root)
    if not commits:
        return ["no commit could be read in %s, so this check examined nothing" % root]
    for sha, body in commits:
        match = TRAILER.search(body)
        if match:
            line = body[match.start():].splitlines()[0].strip()
            out.append("%s carries a co-author trailer (%r); no commit on this repository "
                       "credits anyone but %s" % (sha, line, NAME))
    tags = taggers(root)
    for tag, name, email, _kind in tags:
        if not name and not email:
            continue  # a lightweight tag is a pointer and carries no identity of its own
        out += ["the tag %s: %s" % (tag, p)
                for p in identity_problems(name, email, "tagger")]
    return out


def examined(root: str = ROOT) -> str:
    tags = taggers(root)
    annotated = sum(1 for _tag, name, email, _kind in tags if name or email)
    return ("%d commits and %d tag(s) examined, %d of them annotated"
            % (len(bodies(root)), len(tags), annotated))


def _repo(tmp: str) -> str:
    """A throwaway repository with his identity set, for the self-test."""
    _git(tmp, "init", "-q", "-b", "main")
    _git(tmp, "config", "user.name", NAME)
    _git(tmp, "config", "user.email", EMAIL)
    return tmp


def _commit(root: str, message: str) -> None:
    _git(root, "commit", "-q", "--allow-empty", "-m", message)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true",
                        help="make each fault in a throwaway repository and require this to refuse it")
    args = parser.parse_args(argv)

    if args.self_test:
        with tempfile.TemporaryDirectory() as tmp:
            _repo(tmp)
            _commit(tmp, "a clean commit")
            _git(tmp, "tag", "-a", "clean", "-m", "a clean tag")
            clean = problems(tmp)
            if clean:
                print("FAIL  the self-test's own clean repository is reported broken: %s"
                      % clean, file=sys.stderr)
                return 1

            _commit(tmp, "a commit that credits an agent\n\n"
                         "Co-Authored-By: Claude <noreply@anthropic.com>")
            trailer = problems(tmp)
            if not any("co-author trailer" in p for p in trailer):
                print("FAIL  a commit with a Co-Authored-By trailer was accepted: %s" % trailer,
                      file=sys.stderr)
                return 1

            _git(tmp, "-c", "user.name=Instinct Agent", "-c", "user.email=agent@instinct.com",
                 "tag", "-a", "planted", "-m", "a tag made by an agent")
            tagged = problems(tmp)
            if not any(p.startswith("the tag planted") for p in tagged):
                print("FAIL  an annotated tag with an agent tagger was accepted: %s" % tagged,
                      file=sys.stderr)
                return 1

            _git(tmp, "tag", "-d", "planted")
            after = problems(tmp)
            if any("the tag " in p for p in after):
                print("FAIL  deleting the planted tag did not clear its problem: %s" % after,
                      file=sys.stderr)
                return 1
        print("ok   2 of 2 faults rejected, the clean case accepted, and the tag problem "
              "cleared when the tag was deleted")
        return 0

    found = problems()
    for problem in found:
        print("FAIL  %s" % problem, file=sys.stderr)
    if found:
        return 1
    print("commit hygiene: %s, no co-author trailer, no tag made by anyone else" % examined())
    return 0


if __name__ == "__main__":
    sys.exit(main())
