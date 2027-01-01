"""The build record's position: it names its parent, and it lands alone.

The hub's test is a relationship between two commits, not an adjective: the diff between the commit
the record names and the deployed head is the record file and nothing else. Three shapes fail it
and each is proved here - the change and the record in one commit, a record naming an ancestor that
is not its parent (the "last commit that changed a page" reading), and a record naming a commit
this clone does not have.

The one shape that must pass and looks wrong is the record before the change lands: it names HEAD,
its diff carries the page, and it is rewritten afterwards. That is allowed only while the named
commit is exactly HEAD, and it is what lets the landing gate run on the change itself.

The field was `generated_from_commit` until 2027-01-01, when the shared standard settled on one
spelling for every lane's record. The record also carries `generated` and `files`, and both are read
here: a files map that lists a subset of what serves is a claim about the files it chose.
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
PAGE = '<!doctype html>\n<html>\n<head>\n<title>t</title>\n</head>\n<body>\n%s\n</body>\n</html>\n'


class BuildStamp(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        os.mkdir(os.path.join(self.repo, "docs"))
        self.git("init", "-q", "-b", "main")
        self.write_page("page one")
        self.write_record("0" * 40)
        self.commit("seed")
        # The change lands first, on its own, with the record still naming the seed.
        self.write_page("page two")
        self.commit("the change")
        self.change = self.head()
        # Then the record, alone, naming it. That is the landing the hub can check.
        self.write_record(self.change)
        self.commit("the record alone")
        self.landing = self.head()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def git(self, *args: str) -> str:
        done = subprocess.run(["git", "-C", self.repo] + list(args),
                              capture_output=True, text=True)
        if done.returncode != 0:
            raise AssertionError("git %s failed: %s" % (" ".join(args), done.stderr))
        return done.stdout

    def commit(self, message: str) -> None:
        self.git("add", "-A")
        self.git(*IDENTITY, "commit", "-q", "-m", message)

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

    def write_page(self, body: str, name: str = "index.html") -> None:
        with open(os.path.join(self.repo, "docs", name), "w", encoding="utf-8") as fh:
            fh.write(PAGE % body)

    def write_record(self, commit: str, files: dict = None, field: str = "commit") -> None:
        record = {field: commit, "short": commit[:9], "generated": "2027-01-01T00:00:00Z",
                  "files": files if files is not None else self.served(),
                  "page": "docs/index.html",
                  "means": "the commit whose files this record describes"}
        with open(os.path.join(self.repo, "docs", "build.json"), "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=1, sort_keys=True)
            fh.write("\n")

    def check(self) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, SCRIPT, "--check", "--root", self.repo],
                              capture_output=True, text=True)

    def test_the_record_landing_alone_on_top_of_its_parent_passes(self) -> None:
        done = self.check()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("landing alone on top of %s" % self.change[:9], done.stdout)

    def test_a_record_that_lands_with_its_change_is_refused(self) -> None:
        """One commit cannot satisfy the hub: the diff between the named commit and the head
        carries the page as well as the record, so the record describes files never served."""
        self.write_page("page three")
        self.write_record(self.head())
        self.commit("the change and its record together")
        done = self.check()
        self.assertNotEqual(done.returncode, 0, "a one-commit landing passed")
        self.assertIn("must land alone", done.stderr)

    def test_a_record_naming_an_ancestor_that_is_not_its_parent_is_refused(self) -> None:
        """The "last commit that changed a page" reading: on a landing that changes a page it
        names a commit two changes back, and the diff carries the page in between."""
        self.write_page("page three")
        self.commit("another change")
        self.write_record(self.change)  # two back now, not the parent
        self.commit("a record naming the older change")
        done = self.check()
        self.assertNotEqual(done.returncode, 0, "a record naming a non-parent passed")
        self.assertIn("must land alone", done.stderr)

    def test_the_stale_record_before_a_change_is_allowed_and_says_so(self) -> None:
        """The gate has to run on the change itself, before the record exists for it."""
        self.write_page("page four")
        done = self.check()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("stale by design", done.stdout)

    def test_a_files_map_that_misses_a_served_file_is_refused(self) -> None:
        """A subset is a claim about the files the writer chose, not about what serves."""
        self.write_page("facts", name="facts.html")
        served = self.served()
        served.pop("docs/facts.html")
        self.write_record(self.change, files=served)
        self.commit("a record that skips a file")
        done = self.check()
        self.assertNotEqual(done.returncode, 0, "a record that skips a served file passed")
        self.assertIn("does not list", done.stderr)
        self.assertIn("docs/facts.html", done.stderr)

    def test_the_old_field_name_is_refused_with_what_it_means_now(self) -> None:
        self.write_record(self.change, field="generated_from_commit")
        self.commit("the old name")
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

        record["means"] = "the commit whose files this record describes"
        record["page"] = "docs/facts.html"
        with open(os.path.join(self.repo, "docs", "build.json"), "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=1, sort_keys=True)
        done = self.check()
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("names page", done.stderr)

    def test_a_record_naming_one_commit_and_hashing_anothers_bytes_is_refused(self) -> None:
        """The fifth surface: every comparison can agree while the label is false.

        Written the way ioctrace found it - the record is produced while the change is still
        uncommitted, so it names HEAD and hashes the working tree. The working-tree comparison is
        suspended for that state by design, so only the comparison against the named commit's own
        blobs catches it.
        """
        self.write_page("page six")
        done = subprocess.run([sys.executable, SCRIPT, "--write", "--root", self.repo],
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        done = self.check()
        self.assertNotEqual(done.returncode, 0,
                            "a record that names one commit and hashes another passed")
        self.assertIn("names one commit and hashes another's bytes", done.stderr)

    def test_write_names_head_and_the_record_then_lands_alone(self) -> None:
        self.write_page("page five")
        self.commit("the change")
        change = self.head()
        done = subprocess.run([sys.executable, SCRIPT, "--write", "--root", self.repo],
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("commit this file alone", done.stdout)
        with open(os.path.join(self.repo, "docs", "build.json"), encoding="utf-8") as fh:
            record = json.load(fh)
        self.assertEqual(record["commit"], change)
        self.assertEqual(record["generated"][-1], "Z")
        self.assertEqual(record["files"], self.served())
        self.commit("the record alone")
        done = self.check()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("landing alone", done.stdout)


if __name__ == "__main__":
    unittest.main()
