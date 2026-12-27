"""Every tracked file on disk is the content git says it is.

git decides whether a path is modified from a stat cache: size, mtime, ctime and
inode. If those match what the index recorded, git does not read the file. That is
fast and it is wrong in one case that has now bitten twice in this workspace: a file
edited on disk while its size and timestamps still match the index entry is reported
as unmodified, so `git add -A` adds nothing, and the commit goes out claiming a change
it does not contain. The working tree looks right, the guards pass, and only a fresh
clone of the pushed commit shows the edit missing.

This reads every tracked file's bytes and compares the git blob hash with the hash the
index holds. Nothing here consults the stat cache.

    python3 scripts/check_worktree_matches_index.py
"""
from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def index_entries():
    out = subprocess.run(["git", "-C", ROOT, "ls-files", "-s", "-z"], capture_output=True)
    if out.returncode != 0:
        raise SystemExit("worktree: git ls-files failed: %s" % out.stderr.decode("utf-8", "replace").strip())
    entries = {}
    for record in out.stdout.decode("utf-8", "replace").split("\0"):
        if not record:
            continue
        meta, path = record.split("\t", 1)
        mode, sha, stage = meta.split()
        if stage != "0":  # a conflicted path has no single index blob to compare with
            continue
        entries[path] = sha
    return entries


def disk_hashes(paths):
    """Blob hashes computed from the bytes on disk, one git process for the batch."""
    if not paths:
        return {}
    # Bytes on stdin, not text: a text-mode pipe translates "\n" to "\r\n" on Windows,
    # and git then looks for "README.md\r" and fails. The same translation would corrupt
    # the status parsing below, so both sides are handled as bytes.
    payload = ("\n".join(paths) + "\n").encode("utf-8")
    out = subprocess.run(["git", "-C", ROOT, "hash-object", "--stdin-paths"],
                         input=payload, capture_output=True)
    if out.returncode != 0:
        raise SystemExit("worktree: git hash-object failed: %s" % out.stderr.decode("utf-8", "replace").strip())
    hashes = out.stdout.decode("utf-8", "replace").split()
    if len(hashes) != len(paths):
        # On Windows a text-mode pipe turned "README.md\n" into "README.md\r\n" and git
        # answered with no hashes at all, which made every tracked file look changed. A
        # short answer is a broken question, not a verdict.
        raise SystemExit("worktree: git hash-object answered %d hashes for %d paths"
                         % (len(hashes), len(paths)))
    return dict(zip(paths, hashes))


def git_calls_modified():
    """Paths git itself reports as changed, computed from its stat cache."""
    out = subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "-z"], capture_output=True)
    if out.returncode != 0:
        raise SystemExit("worktree: git status failed: %s" % out.stderr.decode("utf-8", "replace").strip())
    paths = set()
    for record in out.stdout.decode("utf-8", "replace").split("\0"):
        if len(record) > 3:
            paths.add(record[3:])
    return paths


def main() -> int:
    entries = index_entries()
    on_disk = [p for p in entries if os.path.isfile(os.path.join(ROOT, p))]
    missing = sorted(set(entries) - set(on_disk))
    hashes = disk_hashes(on_disk)

    # Uncommitted work is normal and git sees it; the hazard is a file whose bytes
    # differ from its blob while git reports it clean, because the stat cache matched
    # and git never read it. Only that case is a failure here.
    git_sees = git_calls_modified()
    differ = []
    for path in on_disk:
        if hashes.get(path) != entries[path] and path not in git_sees:
            differ.append(path)

    if differ or missing:
        for path in sorted(differ):
            print("FAIL  %s differs from the blob in the index while git reports it clean: "
                  "the stat cache matched, git never read the file, and a commit would not "
                  "carry this edit" % path, file=sys.stderr)
        for path in missing:
            print("FAIL  %s is tracked and missing from the working tree" % path, file=sys.stderr)
        return 1
    print("worktree honest: %d tracked files re-hashed from disk, %d of them staged or modified "
          "and seen by git, none lying about being clean" % (len(entries), len(git_sees)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
