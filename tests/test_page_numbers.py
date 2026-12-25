import os
import subprocess
import sys
import tempfile
import unittest


class PageNumberTests(unittest.TestCase):
    def setUp(self):
        self.root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.page_path = os.path.join(self.root, "docs", "index.html")
        self.page = open(self.page_path, encoding="utf-8").read()

    def guard(self, page=None):
        cmd = [sys.executable, os.path.join(self.root, "scripts", "check_page.py")]
        if page:
            cmd += ["--page", page]
        return subprocess.run(cmd, cwd=self.root, capture_output=True, text=True)

    def broken_page(self, broken):
        """Run the guard against a copy of the page, so a real page is never edited."""
        self.assertNotEqual(broken, self.page, "the break changed nothing: the check is untested")
        handle = tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8")
        with handle:
            handle.write(broken)
        try:
            return self.guard(handle.name)
        finally:
            os.unlink(handle.name)

    def assert_fails(self, broken, expected):
        result = self.broken_page(broken)
        self.assertNotEqual(result.returncode, 0, "a broken page passed: " + expected)
        self.assertIn(expected, result.stdout + result.stderr)

    def test_the_page_numbers_match_the_committed_eval(self):
        result = self.guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_the_guard_fails_when_the_gain_is_typed_rather_than_derived(self):
        """The page carried +45 while 9 of 29 and 20 of 29 give +38."""
        self.assertIn("<b>+38</b>", self.page)
        self.assert_fails(self.page.replace("<b>+38</b>", "<b>+45</b>", 1), "kit recall")

    def test_the_guard_fails_when_a_stated_pair_is_wrong(self):
        """20 of 21 is not a pair any committed file produces, though 20 of 20 is."""
        self.assert_fails(self.page.replace("20 of 20", "20 of 21", 1), "no committed result produces")

    def test_the_guard_fails_when_a_stat_cell_count_moves(self):
        self.assertIn("<b>0/300</b>", self.page)
        self.assert_fails(self.page.replace("<b>0/300</b>", "<b>0/301</b>", 1), "ham messages flagged")

    def test_the_guard_fails_on_a_number_no_committed_file_produces(self):
        self.assert_fails(self.page.replace("ledger sealed", "ledger sealed 412", 1), "412")


if __name__ == "__main__":
    unittest.main()
