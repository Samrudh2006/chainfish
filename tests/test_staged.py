"""A new file has to be visible to the check that guards a commit.

`git diff HEAD --name-only` answers "what differs from HEAD", and a path HEAD has never
held is not a difference from HEAD. So two brand-new files read as "the tree matches HEAD",
the strong sentence printed over a gap, and a commit ships without them. Found in another
repository tonight; these cases are here so this one cannot grow it back.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, "scripts", "check_staged.py")
IDENTITY = ["-c", "user.name=Venkata Satya Samrudh Dwivedula",
            "-c", "user.email=samrudhdwivedula12@gmail.com"]


class UntrackedFiles(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        self.git("init", "-q", "-b", "main")
        self.write("committed.txt", "one\n")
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

    def write(self, name: str, text: str) -> None:
        with open(os.path.join(self.repo, name), "w", encoding="utf-8") as fh:
            fh.write(text)

    def guard(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, GUARD, "--root", self.repo] + list(args),
                              capture_output=True, text=True)

    def test_a_new_file_is_named_and_refused(self) -> None:
        """The case that shipped two files in a changelog and not in a commit."""
        self.write("brand_new.txt", "two\n")
        done = self.guard("--intends-all")
        self.assertNotEqual(done.returncode, 0, "--intends-all passed with a new file unstaged")
        self.assertIn("brand_new.txt", done.stderr)
        self.assertNotIn("the tree matches HEAD", done.stderr,
                         "the refusal still claims the tree matches HEAD while a new file sits in it")

    def test_a_clean_tree_says_nothing_to_check_and_passes(self) -> None:
        """A clean tree is not a fault: red on a clean tree is red people learn to ignore."""
        done = self.guard("--intends-all")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("nothing staged, nothing to check", done.stdout)

    def test_a_staged_new_file_passes(self) -> None:
        self.write("brand_new.txt", "two\n")
        self.git("add", "-A")
        done = self.guard("--intends-all")
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_the_sweep_names_an_untracked_file_without_failing(self) -> None:
        """The repo-wide sweep has no commit to judge, so it reports rather than refuses."""
        self.write("scratch.txt", "note\n")
        done = self.guard()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("scratch.txt", done.stdout)

    def test_an_ignored_file_is_not_untracked(self) -> None:
        self.write(".gitignore", "build/\n")
        os.mkdir(os.path.join(self.repo, "build"))
        self.write(os.path.join("build", "output.bin"), "junk\n")
        self.git("add", "-A")
        done = self.guard("--intends-all")
        self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == "__main__":
    unittest.main()
