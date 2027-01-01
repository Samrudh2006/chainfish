"""The served-files check against a site it can be wrong about, and the shapes it must report.

Every case here serves a doctored copy of docs/ from a local HTTP server, so the check is exercised
end to end - real fetches, real bytes, real status codes - without leaving the machine.

The case that matters most is the truncated digest. loghawk's record stores 16 hex characters
rather than a full sha256, and the first version of this check compared the full digest against it
and printed "served 2ab5b0ceb496 and the record says 2ab5b0ceb496" - a mismatch line showing the
same value on both sides. A check that reports a difference has to show the difference, so the
comparison happens at the record's own length now and the case below pins it.
"""

from __future__ import annotations

import functools
import hashlib
import http.server
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "check_served_files.py")


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args, **kwargs) -> None:
        pass


def serve(directory: str):
    handler = functools.partial(Quiet, directory=directory)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, "http://127.0.0.1:%d/" % port


class ServedFiles(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.site = os.path.join(self.tmp.name, "site")
        shutil.copytree(os.path.join(ROOT, "docs"), self.site)
        with open(os.path.join(self.site, "build.json"), encoding="utf-8") as fh:
            self.record = json.load(fh)
        # The fixture builds its own record from the bytes it serves, rather than trusting the
        # tree's record to be stamped: a landing in progress edits a page before it rewrites the
        # record, and a test that copied the stale record would fail for a reason that has nothing
        # to do with the check.
        self.record["files"] = {
            # The record's paths use forward slashes; os.path.relpath gives backslashes on Windows,
            # which made this fixture fail on windows-latest only.
            "docs/" + os.path.relpath(os.path.join(dirpath, name), self.site).replace(os.sep, "/"): hashlib.sha256(
                open(os.path.join(dirpath, name), "rb").read()).hexdigest()
            for dirpath, _dirnames, names in os.walk(self.site) for name in names
            if name != "build.json"
        }
        self.write_record()
        self.server, self.base = serve(self.site)

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def write_record(self, **changes) -> None:
        record = dict(self.record, **changes)
        with open(os.path.join(self.site, "build.json"), "w", encoding="utf-8") as fh:
            json.dump(record, fh)

    def run_check(self, *extra: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, SCRIPT, "--base", self.base, "--strip", "docs/",
                               "--record", "build.json"] + list(extra),
                              capture_output=True, text=True)

    def test_a_truncated_digest_is_compared_at_its_own_length(self) -> None:
        short = {path: digest[:16] for path, digest in self.record["files"].items()}
        self.write_record(files=short)
        done = self.run_check("--verbose")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("matched the record's first 16 characters", done.stdout)
        self.assertNotIn("record says", done.stderr)

    def test_a_changed_byte_is_named_with_both_values_and_the_length_compared(self) -> None:
        short = {path: digest[:16] for path, digest in self.record["files"].items()}
        self.write_record(files=short)
        with open(os.path.join(self.site, "facts.html"), "a", encoding="utf-8") as fh:
            fh.write("\n")
        done = self.run_check()
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("facts.html served", done.stderr)
        self.assertIn("and the record says", done.stderr)

    def test_a_missing_file_and_an_unreadable_digest_are_both_reported(self) -> None:
        os.remove(os.path.join(self.site, "robots.txt"))
        files = dict(self.record["files"])
        files["docs/robots.txt"] = "not-a-digest"
        self.write_record(files=files)
        done = self.run_check()
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("robots.txt", done.stderr)

    def test_a_map_under_another_key_is_read_and_a_missing_one_exits_three(self) -> None:
        self.write_record(pages=self.record["files"])
        done = self.run_check("--map-key", "pages")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.write_record(pages=None)
        done = self.run_check("--map-key", "nowhere")
        self.assertEqual(done.returncode, 3, done.stdout + done.stderr)
        self.assertIn("the maps it does carry: files", done.stderr)


if __name__ == "__main__":
    unittest.main()
