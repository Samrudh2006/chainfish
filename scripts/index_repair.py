#!/usr/bin/env python3
"""Make the index carry the bytes the working tree holds, before anything asks it to.

`git add` is trusted by every lane and it can silently skip a path: a file restored with the stat
the index remembers (this environment sets core.checkStat=false), a path carrying assume-unchanged
or skip-worktree, or an index that went stale between the add and the check. `check_staged.py
--intends-all` then refuses, and the lane is stuck: each retry stages the same way and gets the same
refusal. Measured in a clone of PhishScope on 2 Jan - with assume-unchanged planted on
docs/build.json, `git add -A` left the index on HEAD's blob while the file on disk held the new
bytes, and commit.sh refused with "the index does not carry every file this commit intends to
change".

So the add is no longer asked to notice. Every tracked path's bytes are hashed here and compared
with the index entry; what differs is re-staged, and only if git still will not take it is the index
entry written from that hash.

    python3 scripts/index_repair.py            # repair, then say what it repaired
    python3 scripts/index_repair.py --check    # report only, exit 1 if anything differs

Exit 0 when the index carries the tree, 1 when it still does not, 3 when git cannot be read.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def git(*args: str) -> list[str]:
    result = subprocess.run(["git", "-C", ROOT, "-c", "core.quotePath=false"] + list(args),
                            capture_output=True, text=True)
    if result.returncode != 0:
        return []
    return [line for line in result.stdout.splitlines() if line]


def gaps() -> list[tuple[str, str, str]]:
    """(path, blob in the index, blob of the bytes on disk) for every tracked path that differs."""
    out = []
    for path in git("ls-files"):
        if not os.path.exists(os.path.join(ROOT, path)):
            continue  # a deletion is check_staged's question, not this one
        entry = git("ls-files", "-s", "--", path)
        on_disk = git("hash-object", "--", path)
        if not entry or not on_disk:
            continue
        if entry[0].split()[1] != on_disk[0]:
            out.append((path, entry[0].split()[1], on_disk[0]))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="report only, change nothing")
    args = ap.parse_args()
    if not git("rev-parse", "--verify", "--quiet", "HEAD") and not git("ls-files"):
        print("CANNOT CHECK: this is not a git working tree with tracked files", file=sys.stderr)
        return 3
    found = gaps()
    if not found:
        print("index repair: the index carries every tracked file (%d examined)" % len(git("ls-files")))
        return 0
    if args.check:
        for path, want, have in found[:20]:
            print("INDEX: %s is indexed as %s but the tree holds %s" % (path, want[:12], have[:12]),
                  file=sys.stderr)
        print("INDEX: %d tracked file(s) differ from the index" % len(found), file=sys.stderr)
        return 1
    for path, _, _ in found:
        git("update-index", "--no-assume-unchanged", "--", path)
        git("update-index", "--no-skip-worktree", "--", path)
        os.utime(os.path.join(ROOT, path), None)
        git("add", "--", path)
    still = gaps()
    for path, _, on_disk in still:
        mode = "100755" if os.access(os.path.join(ROOT, path), os.X_OK) else "100644"
        git("update-index", "--add", "--cacheinfo", "%s,%s,%s" % (mode, on_disk, path))
    left = gaps()
    print("index repair: %d path(s) the add had left behind; %d repaired by re-staging, %d by "
          "writing the index entry; %d still differ"
          % (len(found), len(found) - len(still), len(still) - len(left), len(left)))
    for path, want, have in left[:10]:
        print("  %s: index %s, on disk %s" % (path, want[:12], have[:12]), file=sys.stderr)
    return 0 if not left else 1


if __name__ == "__main__":
    raise SystemExit(main())
