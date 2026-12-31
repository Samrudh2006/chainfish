"""A working tree is compared to a commit as content, not as bytes.

On Windows the tree holds CRLF for a blob that holds LF, so a byte comparison calls every text
file an edit nobody made - the shape of the bug that is green on Linux and macOS and red only on
the leg nobody runs locally. The other half is the one that hides: normalising a binary folds
away byte pairs inside a font or an image, so a real edit there reads as unchanged.

Three cases, on a temp repository, so both halves are held.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, "scripts", "check_worktree_matches_index.py")
IDENTITY = ["-c", "user.name=Venkata Satya Samrudh Dwivedula",
            "-c", "user.email=samrudhdwivedula12@gmail.com"]


class WorktreeMatchesIndex(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        self.git("init", "-q", "-b", "main")
        self.git("config", "core.autocrlf", "false")
        self.write("notes.txt", b"one\ntwo\nthree\n")
        self.write("image.bin", b"\x89PNG\r\n\x1a\n\x00\x00\r\npayload\r\n")
        self.git("add", "-A")
        self.git(*IDENTITY, "commit", "-q", "-m", "first")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def git(self, *args: str) -> str:
        done = subprocess.run(["git", "-C", self.repo] + list(args),
                              capture_output=True, text=True)
        if done.returncode != 0:
            raise AssertionError("git %s failed: %s" % (" ".join(args), done.stderr))
        return done.stdout

    def write(self, name: str, data: bytes) -> None:
        with open(os.path.join(self.repo, name), "wb") as fh:
            fh.write(data)

    def guard(self) -> subprocess.CompletedProcess:
        # The guard reads ROOT from its own location, so it is run against a copy of itself in
        # the temp repository rather than told where to look.
        os.makedirs(os.path.join(self.repo, "scripts"), exist_ok=True)
        copy = os.path.join(self.repo, "scripts", "check_worktree_matches_index.py")
        with open(GUARD, encoding="utf-8") as fh:
            source = fh.read()
        with open(copy, "w", encoding="utf-8") as fh:
            fh.write(source)
        return subprocess.run([sys.executable, copy], capture_output=True, text=True)

    def hide(self, name: str) -> None:
        """The hazard the guard exists for: the file changes and git still calls it clean."""
        self.git("update-index", "--assume-unchanged", name)

    def test_a_crlf_checkout_is_the_same_content(self) -> None:
        self.hide("notes.txt")
        self.write("notes.txt", b"one\r\ntwo\r\nthree\r\n")
        done = self.guard()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_real_edit_is_still_a_difference(self) -> None:
        self.hide("notes.txt")
        self.write("notes.txt", b"one\ntwo\nTHREE\n")
        done = self.guard()
        self.assertNotEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("notes.txt", done.stdout + done.stderr)

    def test_a_binary_is_compared_as_raw_bytes(self) -> None:
        """A byte pair inside a binary is not a line ending, and folding it hides an edit."""
        self.hide("image.bin")
        # Exactly one byte removed, and it is the CR of a CRLF pair: a normalising comparison
        # folds this away and calls the binary unchanged, which is the fault this case holds.
        self.write("image.bin", b"\x89PNG\r\n\x1a\n\x00\x00\npayload\r\n")
        done = self.guard()
        self.assertNotEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("image.bin", done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
