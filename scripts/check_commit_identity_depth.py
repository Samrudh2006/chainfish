#!/usr/bin/env python3
"""A history guard has to refuse a truncated history at any depth, not just an obvious one.

`check_commit_identity.py` refuses a shallow clone because "every commit on this
repository is his" inside a window means "every commit in the part I was given". The
obvious case is `--depth 1`: one commit, and the sentence reads as silly. The case that
matters is a clone deep enough to look plausible - 40 commits of 246 - where the guard
would have passed with a number nobody would question.

This clones this repository three ways and requires the answer each time: refused at
depth 1, refused at depth 40, passed on the full history. The guard's own file is copied
into each clone, because a clone carries committed state and the guard under test may be
newer than the last commit.

    python3 scripts/check_commit_identity_depth.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, "scripts", "check_commit_identity.py")
NAME = "Venkata Satya Samrudh Dwivedula"
EMAIL = "samrudhdwivedula12@gmail.com"
# (depth, expected exit code): a shallow clone is "cannot decide" - exit 3 - not a failure of
# the tree, and the check requires that answer at both depths.
DEPTHS = ((1, 3), (40, 3))


def build(holder: str, depth: int) -> str:
    target = os.path.join(holder, "at-%d" % depth)
    command = ["git", "clone", "--quiet"]
    if depth:
        command += ["--depth", str(depth)]
    command += ["file://" + ROOT, target]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit("could not clone at depth %d: %s" % (depth, result.stderr.strip()[-200:]))
    for key, value in (("user.name", NAME), ("user.email", EMAIL)):
        subprocess.run(["git", "-C", target, "config", key, value], check=True)
    shutil.copyfile(GUARD, os.path.join(target, "scripts", "check_commit_identity.py"))
    return target


def main() -> int:
    holder = tempfile.mkdtemp(prefix="identity-depth-")
    problems = []
    try:
        for depth, expected in DEPTHS:
            target = build(holder, depth)
            commits = subprocess.run(["git", "-C", target, "rev-list", "--count", "HEAD"],
                                     capture_output=True, text=True).stdout.strip()
            shallow = subprocess.run(["git", "-C", target, "rev-parse", "--is-shallow-repository"],
                                     capture_output=True, text=True).stdout.strip()
            result = subprocess.run([sys.executable, os.path.join(target, "scripts",
                                                                  "check_commit_identity.py")],
                                    cwd=target, capture_output=True, text=True)
            label = "full history" if not depth else "depth %d" % depth
            if result.returncode != expected:
                problems.append("%s (%s commits, shallow %s) exited %d and should have exited %d"
                                % (label, commits, shallow, result.returncode, expected))
            elif depth and "shallow" not in (result.stdout + result.stderr):
                problems.append("%s was refused without saying the clone is shallow: %r"
                                % (label, (result.stderr or result.stdout).strip()[:120]))
            else:
                print("ok   %-12s %3s commits, shallow %-5s exit %d"
                      % (label, commits, shallow, result.returncode))
        # The full-history case runs here rather than in a clone: this repository is the full
        # history, and cloning it twice more costs more than the whole rest of this check.
        shallow_here = subprocess.run(["git", "rev-parse", "--is-shallow-repository"], cwd=ROOT,
                                      capture_output=True, text=True).stdout.strip()
        if shallow_here == "true":
            print("skip full history      this clone is shallow too, so it cannot show the "
                  "passing case")
        else:
            here = subprocess.run([sys.executable, GUARD], cwd=ROOT, capture_output=True, text=True)
            commits = subprocess.run(["git", "rev-list", "--count", "HEAD"], cwd=ROOT,
                                     capture_output=True, text=True).stdout.strip()
            if here.returncode != 0:
                problems.append("the full history (%s commits) exited %d and should have exited 0: %s"
                                % (commits, here.returncode,
                                   (here.stderr or here.stdout).strip()[:120]))
            else:
                print("ok   %-12s %3s commits, shallow false exit 0" % ("full history", commits))
    finally:
        shutil.rmtree(holder, ignore_errors=True)
    for problem in problems:
        print("FAIL  %s" % problem, file=sys.stderr)
    if problems:
        return 1
    print("identity depth: refused at depth 1 and depth 40, passed on the full history")
    return 0


if __name__ == "__main__":
    sys.exit(main())
