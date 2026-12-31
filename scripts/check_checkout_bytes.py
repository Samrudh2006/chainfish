#!/usr/bin/env python3
"""Checkouts are byte-exact on every platform, and this keeps them that way.

`.gitattributes` says `* -text`, so git does not convert line endings on checkout and every
comparison in this repository - served bytes against the tree, a file against its index blob, the
build stamp's hash of the page - compares content without a normalising helper anywhere.

The other way to get there is to normalise CRLF in every guard that compares bytes. Two lanes
found the cost of that in the same hour: normalising a binary is a false pass, worse than the
false red it removes. This guard holds the smaller decision instead.

    python3 scripts/check_checkout_bytes.py

Two refusals: a `.gitattributes` that no longer carries `* -text`, and a text file that carries a
CRLF anyway. A binary is not a text file here - it is not valid UTF-8 or it has a NUL in its first
8 KB - because a CRLF inside a font or an image is its content, not a line ending.

It walks the tree rather than asking git, so it answers the same in the mutation harness's copy
of the repository, which has no `.git` at all: a guard that shells out to git examines nothing
there and reports a pass over nothing.
"""

from __future__ import annotations

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = {".git", "__pycache__", "node_modules", ".mypy_cache", ".pytest_cache"}
PIN = re.compile(r"^\*\s+-text\s*(?:#.*)?$")


def is_text(data: bytes) -> bool:
    if b"\0" in data[:8192]:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def files():
    for dirpath, dirnames, names in os.walk(ROOT):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP)
        for name in sorted(names):
            yield os.path.join(dirpath, name)


def main() -> int:
    attributes = os.path.join(ROOT, ".gitattributes")
    try:
        with open(attributes, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError as exc:
        print("FAIL  .gitattributes is missing or unreadable (%s), so nothing pins the checkout "
              "bytes" % exc, file=sys.stderr)
        return 1
    if not any(PIN.match(line.strip()) for line in lines):
        print("FAIL  .gitattributes carries no `* -text` line, so git converts line endings on "
              "checkout and every byte comparison here depends on which platform made the tree",
              file=sys.stderr)
        print("      the guards that would then compare the wrong bytes: "
              "check_worktree_matches_index (file against index blob), check_staged (git hash-object), "
              "build_stamp (the hash of the served page)", file=sys.stderr)
        return 1

    examined, crlf = 0, []
    for path in files():
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except OSError:
            continue
        if not is_text(data):
            continue
        examined += 1
        if b"\r\n" in data:
            crlf.append(os.path.relpath(path, ROOT).replace(os.sep, "/"))
    if not examined:
        # Zero examined is a failure, not a pass: it reads exactly like a clean sweep.
        print("FAIL  no text file was examined at all, so this is not a pass", file=sys.stderr)
        return 1
    if crlf:
        # The count first and the names last, because a harness or a reader that keeps only the
        # last line should get the file to open rather than the size of the problem.
        print("FAIL  %d of %d text file(s) carry a CRLF" % (len(crlf), examined), file=sys.stderr)
        for path in crlf[:20]:
            print("FAIL  %s carries a CRLF, and `* -text` means it should carry the bytes it was "
                  "committed with" % path, file=sys.stderr)
        return 1
    print("checkout bytes: %d text file(s) examined, none carries a CRLF, and .gitattributes "
          "pins `* -text`" % examined)
    return 0


if __name__ == "__main__":
    sys.exit(main())
