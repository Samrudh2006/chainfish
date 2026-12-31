"""Every tracked file on disk is the content git says it is.

git decides whether a path is modified from a stat cache - size, mtime, ctime,
inode - and never reads the file. A file edited while those still match is
reported clean, `git add -A` adds nothing, and the commit goes out claiming a
change it does not contain. The working tree looks right and every guard passes;
only a fresh clone of the pushed commit shows the edit missing.

This reads every tracked file's bytes and compares them with the blob the index
holds, so the stat cache is not consulted. Two deliberate choices:

  * Uncommitted work that git can see is not a failure. The hazard is a file git
    calls clean whose content differs; ordinary work in progress is not.
  * Line endings are normalised (CRLF to LF) on both sides before comparing. A
    Windows checkout stores CRLF for a blob that holds LF, and that difference is
    git's, not an edit. The cost is that a change to line endings alone is not
    caught here; a change to content is.

    python3 scripts/check_worktree_matches_index.py
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _git(args, stdin: bytes = b""):
    out = subprocess.run(["git", "-C", ROOT] + args, input=stdin, capture_output=True)
    if out.returncode != 0:
        raise SystemExit("worktree: git %s failed: %s"
                         % (" ".join(args), out.stderr.decode("utf-8", "replace").strip()))
    return out.stdout


def index_blobs():
    """path -> blob sha, for every tracked path with no merge conflict."""
    entries = {}
    for record in _git(["ls-files", "-s", "-z"]).decode("utf-8", "replace").split("\0"):
        if not record:
            continue
        meta, path = record.split("\t", 1)
        _mode, sha, stage = meta.split()
        if stage == "0":
            entries[path] = sha
    return entries


def git_calls_modified():
    """Paths git itself reports as changed, which it works out from the stat cache."""
    paths = set()
    for record in _git(["status", "--porcelain", "-z"]).decode("utf-8", "replace").split("\0"):
        if len(record) > 3:
            paths.add(record[3:])
    return paths


def is_text(data: bytes) -> bool:
    """Text means: decodes as UTF-8 and carries no NUL in its first 8 KB.

    A file that is not text is compared as raw bytes. Normalising a binary is the same fault as
    not normalising a text file, one file type over: a byte pair inside a font or an image would
    be folded away and a real edit would read as unchanged.
    """
    if b"\0" in data[:8192]:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def digest(data: bytes) -> str:
    """Content, not bytes: a CRLF checkout is the same file as an LF blob.

    The comparison is about what the file says. On Windows the tree holds CRLF for a blob that
    holds LF, and a byte comparison calls every text file an edit that nobody made.
    """
    if is_text(data):
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    entries = index_blobs()
    git_sees = git_calls_modified()

    differ, missing = [], []
    for path, sha in entries.items():
        full = os.path.join(ROOT, path)
        if not os.path.isfile(full):
            missing.append(path)
            continue
        if path in git_sees:
            continue  # git already knows this one changed; not the hazard
        with open(full, "rb") as fh:
            on_disk = digest(fh.read())
        if on_disk != digest(_git(["cat-file", "blob", sha])):
            differ.append(path)

    if differ or missing:
        for path in sorted(differ):
            print("FAIL  %s differs from the blob in the index while git reports it clean: "
                  "the stat cache matched, git never read the file, and a commit would not "
                  "carry this edit" % path, file=sys.stderr)
        for path in sorted(missing):
            print("FAIL  %s is tracked and missing from the working tree" % path, file=sys.stderr)
        return 1
    print("worktree honest: %d tracked files re-read from disk and compared with the index, "
          "%d of them changed and seen by git, none lying about being clean"
          % (len(entries), len(git_sees)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
