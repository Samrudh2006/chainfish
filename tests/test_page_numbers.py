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
        """Whatever the eval says the gain is, a page that types another number fails."""
        import json
        results = json.load(open(os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), "eval", "results.json"), encoding="utf-8"))
        bare = results["kits"]["chainfish_harvest_detected"] / results["kits"]["n"] * 100
        with_url = results["kits_with_url"]["chainfish_harvest_detected"] / results["kits_with_url"]["n"] * 100
        gain = round(with_url - bare)
        self.assertIn("<b>+%d</b>" % gain, self.page)
        self.assert_fails(self.page.replace("<b>+%d</b>" % gain, "<b>+%d</b>" % (gain + 7), 1), "kit recall")

    def test_the_guard_fails_when_a_stated_pair_is_wrong(self):
        """20 of 21 is not a pair any committed file produces, though 20 of 20 is."""
        self.assert_fails(self.page.replace("20 of 20", "20 of 21", 1), "no committed result produces")

    def test_the_guard_fails_when_a_stat_cell_count_moves(self):
        self.assertIn("<b>0/300</b>", self.page)
        self.assert_fails(self.page.replace("<b>0/300</b>", "<b>0/301</b>", 1), "ham messages flagged")

    def test_the_guard_fails_on_a_number_no_committed_file_produces(self):
        self.assert_fails(self.page.replace("93 excerpts", "93 excerpts 412", 1), "412")

    # --- the browser console, the run card and the sample behind them ----------------

    def test_the_guard_fails_when_use_now_is_gone(self):
        """A page whose only call to action was deleted must not pass."""
        broken = self.page.replace('href="./console.html?run=1">Use now', 'href="./console.html?run=1">Open', 1)
        self.assert_fails(broken, "no Use now button")

    def test_the_guard_fails_when_use_now_stops_pointing_at_the_console(self):
        broken = self.page.replace('href="./console.html?run=1"', 'href="./facts.html"', 1)
        self.assert_fails(broken, "not the console")

    def test_the_guard_fails_when_the_run_card_score_drifts(self):
        """The card shows whatever eval/demo-run.json records; a typed score must fail."""
        import json
        results = json.load(open(os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), "eval", "demo-run.json"), encoding="utf-8"))
        score = next(case["score"] for case in results["cases"] if case.get("verdict") == "malicious")
        shown = "MALICIOUS  (%d/100)" % score
        self.assertIn(shown, self.page)
        drifted = "MALICIOUS  (%d/100)" % (score + 10)
        broken = self.page.replace(shown, drifted, 1)
        self.assert_fails(broken, "eval/demo-run.json records")

    def test_the_guard_fails_when_a_finding_offset_is_dropped_from_the_card(self):
        broken = self.page.replace("art-001 @397", "art-001", 1)
        self.assert_fails(broken, "@397")

    def test_the_guard_fails_on_a_second_yellow_limits_block(self):
        broken = self.page.replace('<div class="weak">', '<div class="limits">', 1)
        self.assert_fails(broken, "yellow limits blocks")

    def test_the_guard_fails_when_the_page_says_there_is_no_browser_analyser(self):
        broken = self.page.replace("What this page does not do",
                                   "There is no browser analyser. What this page does not do", 1)
        self.assert_fails(broken, "no browser analyser")

    def test_the_guard_fails_when_the_readme_points_at_a_sample_that_is_not_there(self):
        # Bytes, not text. This case has to edit the repository's own README because the guard
        # reads it from there, and on Windows a text-mode write turns every LF into a CRLF: the
        # tree was left carrying CRLF after the suite ran, the checkout-bytes guard rejected it on
        # the next run, and check_staged reported a file nobody had changed. newline="" reads and
        # writes the bytes as they are, so the restore is exact.
        readme = os.path.join(self.root, "README.md")
        with open(readme, "rb") as fh:
            before = fh.read()
        original = before.decode("utf-8")
        try:
            with open(readme, "w", encoding="utf-8", newline="") as fh:
                fh.write(original.replace("samples/office365-demo.html", "samples/office365-kit.html", 1))
            result = self.guard()
        finally:
            with open(readme, "w", encoding="utf-8", newline="") as fh:
                fh.write(original)
        self.assertNotEqual(result.returncode, 0, "a README pointing at a missing file passed")
        self.assertIn("the repo does not carry", result.stdout + result.stderr)
        # The restore is byte-exact, so the case cannot leave the tree different from the commit
        # it started on - which is what it did on Windows, in text mode, until the checkout-bytes
        # guard found the CRLF it had written.
        with open(readme, "rb") as fh:
            self.assertEqual(before, fh.read(), "the case changed the README it was meant to restore")


    # -- the facts page -------------------------------------------------------
    # docs/facts.html states a number for every claim on the landing page. It had
    # no guard at all until now, so the one page whose job is "show the method
    # beside the figure" was the page where a figure could drift unnoticed.
    def facts_guard(self, facts_text):
        handle = tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8")
        with handle:
            handle.write(facts_text)
        try:
            return subprocess.run(
                [sys.executable, os.path.join(self.root, "scripts", "check_page.py"),
                 "--facts", handle.name],
                cwd=self.root, capture_output=True, text=True)
        finally:
            os.unlink(handle.name)

    def facts_text(self):
        with open(os.path.join(self.root, "docs", "facts.html"), encoding="utf-8") as fh:
            return fh.read()

    def assert_facts_fails(self, broken, expected):
        original = self.facts_text()
        self.assertNotEqual(broken, original, "the break changed nothing: the check is untested")
        result = self.facts_guard(broken)
        self.assertNotEqual(result.returncode, 0, "a broken facts page passed: " + expected)
        self.assertIn(expected, result.stdout + result.stderr)

    def test_the_facts_page_numbers_match_the_committed_eval(self):
        result = self.facts_guard(self.facts_text())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_the_facts_guard_fails_on_a_pair_no_result_produces(self):
        self.assert_facts_fails(self.facts_text().replace("20 of 20", "20 of 21", 1),
                                "20 of 21")

    def test_the_facts_guard_fails_on_a_count_no_result_produces(self):
        # 35/36 is a real pair in eval/results.json (distinct bytes against captures), so the
        # break has to be a pair no record produces; 36/37 is one.
        self.assert_facts_fails(self.facts_text().replace("36/36", "36/37", 1), "36/37")

    def test_the_facts_guard_fails_on_a_rate_no_result_produces(self):
        self.assert_facts_fails(self.facts_text().replace("69.0%", "69.1%", 1), "69.1%")


if __name__ == "__main__":
    unittest.main()
