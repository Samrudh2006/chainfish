"""The build stamp's two directions, and the ways it can be wrong.

`commit` means the commit whose tree the pages were generated from: the commit the record lands on
top of, one behind the commit that carries it. The refusal branch is the one that matters - a stamp
naming something older than that is the stale stamp a reader would trust - and until this file it
had only been proved by hand, in one session, on one repository.

The field was called `generated_from_commit` until 2027-01-01, when the shared standard settled on
one spelling for every lane's record. The record also carries `generated` and `files` now, and both
are read here: a files map that lists a subset of what serves is a claim about the files it chose.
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
        self.write_record(self.first, files=self.served())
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

    def served(self) -> dict:
        """What this fixture serves, the way the real record lists it: everything but itself."""
        out = {}
        for dirpath, _dirnames, names in os.walk(os.path.join(self.repo, "docs")):
            for name in sorted(names):
                full = os.path.join(dirpath, name)
                rel = os.path.relpath(full, self.repo).replace(os.sep, "/")
                if rel == "docs/build.json":
                    continue
                with open(full, "rb") as fh:
                    out[rel] = hashlib.sha256(fh.read()).hexdigest()
        return out

    def write_page(self, tag: str, body: str = "page two") -> None:
        with open(os.path.join(self.repo, "docs", "index.html"), "w", encoding="utf-8") as fh:
            fh.write(PAGE % (tag, body))

    def write_record(self, commit: str, files: dict = None, field: str = "commit") -> None:
        record = {field: commit, "short": commit[:9], "generated": "2027-01-01T00:00:00Z",
                  "files": files if files is not None else self.served(),
                  "page": "docs/index.html",
                  "means": "the commit whose tree these pages were generated from"}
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
        self.write_record(self.landing, files=self.served())
        done = self.check()
        self.assertNotEqual(done.returncode, 0, "a stamp naming an older commit passed")
        self.assertIn("one behind the newest published change", done.stderr)
        self.assertIn("nothing older is accepted", done.stderr)

    def test_a_page_that_no_longer_hashes_to_the_record_is_refused(self) -> None:
        self.write_page("deadbee")
        done = self.check()
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("the page hashes to", done.stderr)

    def test_a_files_map_that_misses_a_served_file_is_refused(self) -> None:
        """A subset is a claim about the files the writer chose, not about what serves."""
        with open(os.path.join(self.repo, "docs", "facts.html"), "w", encoding="utf-8") as fh:
            fh.write("<!doctype html>\n<html><body>facts</body></html>\n")
        served = self.served()
        served.pop("docs/facts.html")
        self.write_record(self.first, files=served)
        done = self.check()
        self.assertNotEqual(done.returncode, 0, "a record that skips the page it stamps passed")
        self.assertIn("does not list", done.stderr)
        self.assertIn("docs/facts.html", done.stderr)

    def test_a_record_naming_head_with_a_page_change_uncommitted_passes(self) -> None:
        """Before the landing the record names HEAD, because the landing commit does not exist.

        Without this the gate could not run at all: the stamp is written, the page is dirty, and
        a check that only knows the committed position would refuse every landing that carries one.
        """
        self.write_page(self.head()[:9], "page three")
        self.write_record(self.head(), files=self.served())
        done = self.check()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("with a page change still uncommitted", done.stdout)

    def test_the_old_field_name_is_refused_with_what_it_means_now(self) -> None:
        self.write_record(self.first, files=self.served(), field="generated_from_commit")
        done = self.check()
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("generated_from_commit", done.stderr)
        self.assertIn('the field is "commit" now', done.stderr)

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
        self.assertEqual(record["commit"], self.head())
        self.assertEqual(record["generated"][-1], "Z")
        with open(os.path.join(self.repo, "docs", "index.html"), encoding="utf-8") as fh:
            self.assertIn('content="%s"' % self.head()[:9], fh.read())
        # The tag is inside the page, so the files map has to describe the page after its own
        # stamp went in - not before it.
        self.assertEqual(record["files"], self.served())
        # A stamp written at a commit that already carries a page change names that commit,
        # which is one position too new: the check refuses it, so a stamp-only commit cannot
        # pass. The record is meant to be written before the landing, not after it.
        done = self.check()
        self.assertNotEqual(done.returncode, 0, "a stamp-only commit passed the check")


if __name__ == "__main__":
    unittest.main()
