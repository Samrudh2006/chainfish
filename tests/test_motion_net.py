"""Each way the motion net's contract can break, planted in a copy and required to be refused.

The net is the safety timer that finishes what is on screen when it fires. Its faults are all
cheap to reintroduce by hand - a second schedule, a number in the header, a net that reveals
everything - so each one is a case here rather than a paragraph in a docstring.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, "scripts", "check_motion_net.py")
SYSTEM = os.path.join(ROOT, "docs", "system.js")
PAGE = os.path.join(ROOT, "docs", "index.html")


class MotionNet(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, "scripts"))
        os.makedirs(os.path.join(self.root, "docs"))
        with open(GUARD, encoding="utf-8") as fh:
            self.guard_source = fh.read()
        self.write_guard()
        with open(SYSTEM, encoding="utf-8") as fh:
            self.system = fh.read()
        with open(PAGE, encoding="utf-8") as fh:
            self.page = fh.read()
        self.write("docs/system.js", self.system)
        self.write("docs/index.html", self.page)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write_guard(self) -> None:
        with open(os.path.join(self.root, "scripts", "check_motion_net.py"), "w",
                  encoding="utf-8", newline="") as fh:
            fh.write(self.guard_source)

    def write(self, name: str, text: str) -> None:
        with open(os.path.join(self.root, name), "w", encoding="utf-8", newline="") as fh:
            fh.write(text)

    def run_guard(self) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, os.path.join(self.root, "scripts",
                                                             "check_motion_net.py")],
                              capture_output=True, text=True)

    def test_the_copy_as_it_stands_passes(self) -> None:
        done = self.run_guard()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_second_schedule_is_refused(self) -> None:
        self.write("docs/system.js", self.system.replace(
            "  setTimeout(netReveal, NET_MS);",
            "  setTimeout(netReveal, NET_MS);\n  setTimeout(netReveal, 1200);", 1))
        done = self.run_guard()
        self.assertNotEqual(done.returncode, 0, "a second schedule passed")
        self.assertIn("appears 2 time(s)", done.stderr)

    def test_a_delay_in_the_header_is_refused(self) -> None:
        self.write("docs/system.js", self.system.replace(
            "   Hiding is opt-in:", "   A 1.2 s safety timer reveals everything. Hiding is opt-in:", 1))
        done = self.run_guard()
        self.assertNotEqual(done.returncode, 0, "a header stating its own delay passed")
        self.assertIn("header states a delay", done.stderr)

    def test_a_net_that_ignores_the_screen_is_refused(self) -> None:
        self.write("docs/system.js", self.system.replace(
            "if (onScreen(armed[i])) reveal(armed[i]);", "reveal(armed[i]);", 1))
        done = self.run_guard()
        self.assertNotEqual(done.returncode, 0, "a net revealing everything passed")
        self.assertIn("on screen", done.stderr)

    def test_a_page_with_its_own_net_is_refused(self) -> None:
        self.write("docs/index.html", self.page + "\n<script>"
                   "setTimeout(function(){document.documentElement.classList.add('mo-done')},1400)"
                   "</script>\n")
        done = self.run_guard()
        self.assertNotEqual(done.returncode, 0, "a page carrying its own net passed")
        self.assertIn("its own net", done.stderr)

    def test_a_finish_all_schedule_is_refused(self) -> None:
        self.write("docs/system.js", self.system.replace(
            "  setTimeout(netReveal, NET_MS);",
            "  setTimeout(netReveal, NET_MS);\n  setTimeout(finishAll, 450);", 1))
        done = self.run_guard()
        self.assertNotEqual(done.returncode, 0, "a finishAll schedule passed")
        self.assertIn("finishAll", done.stderr)


if __name__ == "__main__":
    unittest.main()
