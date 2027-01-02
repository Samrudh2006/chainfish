import importlib.util
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from temp_root import mkcase  # noqa: E402


GUARDS = ("check_headings", "check_svg_bounds", "check_theme_control")


def load(name):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, "scripts", name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PageNameTests(unittest.TestCase):
    """A guard that names a file it was handed must not require the file to live under the repo.

    Three guards named pages with a bare os.path.relpath(path, ROOT). Their self-tests hand them
    a file in a temp directory, and on Windows a temp directory is on C: while the checkout is on
    D:, so relpath raised "path is on mount 'C:', start on mount 'D:'" and the self-test could
    not run at all. Nothing noticed until check_all.py started calling every guard's self-test in
    CI (2 Jan 2027). These cases keep the fallback measured here, where the mounts are the same.
    """

    def test_a_path_under_the_repo_is_named_relative_to_it(self):
        for name in GUARDS:
            module = load(name)
            page = os.path.join(module.ROOT, "docs", "index.html")
            self.assertEqual(module._name(page), "docs/index.html", name)

    def test_a_path_on_another_mount_is_named_by_its_basename(self):
        for name in GUARDS:
            module = load(name)
            elsewhere = os.path.join(os.sep, "some", "other", "mount", "page.html")
            with mock.patch.object(module.os.path, "relpath", side_effect=ValueError(
                    "path is on mount 'C:', start on mount 'D:'")):
                self.assertEqual(module._name(elsewhere), "page.html", name)

    def test_the_guards_still_reject_a_broken_page_in_a_temp_directory(self):
        broken = os.path.join(mkcase(prefix="cf-test-"), "page.html")
        with open(broken, "w", encoding="utf-8") as handle:  # write-scope: temp - a broken copy for one run
            handle.write('<html data-theme="dark"><h1>one</h1><h3>skipped</h3>'
                         "<svg viewBox=\"0 0 10 10\"><rect x=\"0\" y=\"0\" width=\"99\" height=\"9\"/></svg></html>")
        headings = load("check_headings")
        self.assertTrue(any("h1 to h3" in line for line in headings.problems([broken])),
                        "the headings guard stopped seeing a jump in a temp file")
        theme = load("check_theme_control")
        found, checked = theme.problems([broken])
        self.assertEqual(checked, 1)
        self.assertTrue(found, "the theme guard stopped seeing a page with no theme button")


if __name__ == "__main__":
    unittest.main()
