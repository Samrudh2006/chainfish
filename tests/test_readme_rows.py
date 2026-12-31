"""The README row guard has to read the cell that states the claim.

Two holes found in the fleet in the same hour, both in this one guard, and both of the shape
"the guard is green because it never looked": a length filter dropped every single-digit figure
before the comparison, and the first cell - where a row states the figure the row is about - was
excluded from the comparison entirely. A fixture that repeats its number in a second cell hides
the second hole, so the rows below state their figure once, in the first cell, and once in a
detail cell, and the cases mutate each separately.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, "scripts", "check_readme_row_numbers.py")
IDENTITY = ["-c", "user.name=Venkata Satya Samrudh Dwivedula",
            "-c", "user.email=samrudhdwivedula12@gmail.com"]

# The source the row points at. Its numbers are {9, 41, 22} and nothing else, so a mutation to 7
# or 8 is absent from it by construction and the case cannot become valid when the data changes.
SOURCE = {"counts": {"kits": 9, "login": 41, "percent": 22}}
ROW = "| 9 kits, 22 percent | 9/41 (22.0%) | `data.json` -> `counts` |\n"


class ReadmeRows(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        self.git("init", "-q", "-b", "main")
        self.write("data.json", json.dumps(SOURCE))
        self.write("README.md",
                   "| Claim | Detail | Read from |\n| --- | --- | --- |\n" + ROW)
        self.commit("first")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def git(self, *args: str) -> str:
        done = subprocess.run(["git", "-C", self.repo] + list(args), capture_output=True, text=True)
        if done.returncode != 0:
            raise AssertionError("git %s failed: %s" % (" ".join(args), done.stderr))
        return done.stdout

    def commit(self, message: str) -> None:
        self.git("add", "-A")
        self.git(*IDENTITY, "commit", "-q", "-m", message)

    def write(self, name: str, text: str) -> None:
        with open(os.path.join(self.repo, name), "w", encoding="utf-8") as fh:
            fh.write(text)

    def guard(self) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, GUARD, "--repo", self.repo],
                              capture_output=True, text=True)

    def test_the_row_as_written_passes(self) -> None:
        done = self.guard()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("0 problem(s)", done.stdout)

    def test_a_drift_in_the_first_cell_is_caught(self) -> None:
        """The cell that states the claim. It was excluded from the comparison entirely."""
        self.write("README.md",
                   "| Claim | Detail | Read from |\n| --- | --- | --- |\n"
                   + ROW.replace("| 9 kits", "| 7 kits", 1))
        self.commit("first cell drift")
        done = self.guard()
        self.assertNotEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("7", done.stdout + done.stderr)
        self.assertNotIn("7", str(SOURCE["counts"]),
                         "the mutated value is in the source, so this case proves nothing")

    def test_a_one_digit_drift_in_a_detail_cell_is_caught(self) -> None:
        """A single digit used to be dropped before the comparison by a length filter."""
        self.write("README.md",
                   "| Claim | Detail | Read from |\n| --- | --- | --- |\n"
                   + ROW.replace("| 9/41", "| 8/41", 1))
        self.commit("detail drift")
        done = self.guard()
        self.assertNotEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("8", done.stdout + done.stderr)

    def test_a_row_whose_source_does_not_resolve_is_reported(self) -> None:
        """The third way a guard says nothing: the source did not resolve."""
        self.write("README.md",
                   "| Claim | Detail | Read from |\n| --- | --- | --- |\n"
                   + ROW.replace("data.json", "missing.json"))
        self.commit("unresolved source")
        done = self.guard()
        self.assertNotEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("UNOWNED", done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
