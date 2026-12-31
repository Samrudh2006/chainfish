"""The build stamp's two directions, and the two ways it can be wrong.

`generated_from_commit` means the commit whose tree the pages were generated from: the commit
the record lands on top of, one behind the commit that carries it. The refusal branch is the
one that matters - a stamp naming something older than that is the stale stamp a reader would
trust - and until this file it had only been proved by hand, in one session, on one repository.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "build_stamp.py")
IDENTITY = ["-c", "user.name=Venkata Satya Samrudh Dwivedula",
            "-c", "user.email=samrudhdwivedula12@gmail.com"]
# The tag sits on its own line, as it does in the real page: a commit that changes only that
# line is the stamp writing itself, and the fixture has to be able to tell that apart from a
# change to the page a reader sees.
PAGE = ('<!doctype html>\n<html>\n<head>\n<meta name="build" content="%s">\n</head>\n'
        '<body>\n%s\n</body>\n</html>\n')


class BuildStamp(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        os.mkdir(os.path.join(self.repo, "docs"))
        self.git("init", "-q", "-b", "main")
        self.write_page("0000000", "page one")
        self.write_record("0" * 40)
        self.git("add", "-A")
        self.git(*IDENTITY, "commit", "-q", "-m", "seed")
        self.first = self.head()
        # The page changes in its own commit; the record for it names the seed commit, which
        # is the commit that commit lands on top of.
        self.write_page(self.first[:9], "page two")
        self.write_record(self.first, page_bytes=self.page_bytes())
        self.git("add", "-A")
        self.git(*IDENTITY, "commit", "-q", "-m", "page change and its stamp")
        self.landing = self.head()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def git(self, *args: str) -> str:
        done = subprocess.run(["git", "-C", self.repo] + list(args),
                              capture_output=True, text=True)
        if done.returncode != 0:
            raise AssertionError("git %s failed: %s" % (" ".join(args), done.stderr))
        return done.stdout

    def head(self) -> str:
        return self.git("rev-parse", "HEAD").strip()

    def page_bytes(self) -> str:
        with open(os.path.join(self.repo, "docs", "index.html"), "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()

    def write_page(self, tag: str, body: str = "page two") -> None:
        with open(os.path.join(self.repo, "docs", "index.html"), "w", encoding="utf-8") as fh:
            fh.write(PAGE % (tag, body))

    def write_record(self, commit: str, page_bytes: str = "", field: str = "generated_from_commit") -> None:
        record = {field: commit, "short": commit[:9], "page": "docs/index.html",
                  "means": "the commit whose tree these pages were generated from",
                  "html_sha256": page_bytes or hashlib.sha256((PAGE % ("0", "page two")).encode()).hexdigest()}
        with open(os.path.join(self.repo, "docs", "build.json"), "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=1, sort_keys=True)
            fh.write("\n")

    def check(self) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, SCRIPT, "--check", "--root", self.repo],
                              capture_output=True, text=True)

    def test_the_name_one_behind_the_landing_passes(self) -> None:
        done = self.check()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("one behind the newest published change", done.stdout)

    def test_an_older_name_is_refused(self) -> None:
        """Naming the commit that carries the record is the circular attempt, and it is refused.

        A file cannot contain the commit that contains it, so the record names the commit it
        lands on top of. Naming the landing itself is one position too new and reads as the
        same class of wrong as naming something older: anything but the one accepted position.
        """
        self.write_record(self.landing, page_bytes=self.page_bytes())
        done = self.check()
        self.assertNotEqual(done.returncode, 0, "a stamp naming an older commit passed")
        self.assertIn("one behind the newest published change", done.stderr)
        self.assertIn("nothing older is accepted", done.stderr)

    def test_a_page_that_no_longer_hashes_to_the_record_is_refused(self) -> None:
        self.write_page("deadbee")
        done = self.check()
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("the page hashes to", done.stderr)

    def test_the_old_field_name_is_refused_with_what_it_means_now(self) -> None:
        self.write_record(self.first, page_bytes=self.page_bytes(), field="commit")
        done = self.check()
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("generated_from_commit", done.stderr)
        self.assertIn("one behind the commit that carries this record", done.stderr)

    def test_a_record_without_its_sentence_or_naming_another_page_is_refused(self) -> None:
        """A field nothing reads is a comment: both of these are read now."""
        with open(os.path.join(self.repo, "docs", "build.json"), encoding="utf-8") as fh:
            record = json.load(fh)
        record.pop("means", None)
        with open(os.path.join(self.repo, "docs", "build.json"), "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=1, sort_keys=True)
        done = self.check()
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("means", done.stderr)

        record["means"] = "the commit whose tree these pages were generated from"
        record["page"] = "docs/facts.html"
        with open(os.path.join(self.repo, "docs", "build.json"), "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=1, sort_keys=True)
        done = self.check()
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("names page", done.stderr)

    def test_write_names_head_and_the_tag_follows(self) -> None:
        done = subprocess.run([sys.executable, SCRIPT, "--write", "--root", self.repo],
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        with open(os.path.join(self.repo, "docs", "build.json"), encoding="utf-8") as fh:
            record = json.load(fh)
        self.assertEqual(record["generated_from_commit"], self.head())
        with open(os.path.join(self.repo, "docs", "index.html"), encoding="utf-8") as fh:
            self.assertIn('content="%s"' % self.head()[:9], fh.read())
        self.assertEqual(record["html_sha256"], self.page_bytes())
        # A stamp written at a commit that already carries a page change names that commit,
        # which is one position too new: the check refuses it, so a stamp-only commit cannot
        # pass. The record is meant to be written before the landing, not after it.
        done = self.check()
        self.assertNotEqual(done.returncode, 0, "a stamp-only commit passed the check")


if __name__ == "__main__":
    unittest.main()
