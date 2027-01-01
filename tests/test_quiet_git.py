"""The environment git runs with, and the reason it is the environment rather than a flag.

A landing that passes -c gc.auto=0 to the three commands it was thinking about has passed it to
three commands. git starts a detached repack from any command that touches the object store, so the
override has to hold for the commands nobody remembered - including the children those commands
start. That is what these two cases pin: the pairs survive an environment that already carries
some, and install() puts them where children inherit them.
"""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import quiet_git  # noqa: E402


class QuietGit(unittest.TestCase):
    def test_env_carries_the_pairs_and_keeps_the_ones_already_there(self) -> None:
        before = {key: os.environ.get(key) for key in
                  ("GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0", "GIT_CONFIG_VALUE_0",
                   "GIT_CONFIG_KEY_1", "GIT_CONFIG_VALUE_1")}
        try:
            os.environ["GIT_CONFIG_COUNT"] = "1"
            os.environ["GIT_CONFIG_KEY_0"] = "core.hooksPath"
            os.environ["GIT_CONFIG_VALUE_0"] = ".githooks"
            out = quiet_git.env()
            self.assertEqual(out["GIT_CONFIG_COUNT"], "3")
            self.assertEqual(out["GIT_CONFIG_KEY_0"], "core.hooksPath")
            self.assertEqual(out["GIT_CONFIG_KEY_1"], "gc.auto")
            self.assertEqual(out["GIT_CONFIG_VALUE_1"], "0")
            self.assertEqual(out["GIT_CONFIG_KEY_2"], "maintenance.auto")
            self.assertEqual(out["GIT_CONFIG_VALUE_2"], "false")
        finally:
            for key, value in before.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def test_install_puts_them_in_the_environment_a_child_inherits(self) -> None:
        before = {key: os.environ.get(key) for key in
                  ("GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0", "GIT_CONFIG_VALUE_0",
                   "GIT_CONFIG_KEY_1", "GIT_CONFIG_VALUE_1")}
        try:
            for key in before:
                os.environ.pop(key, None)
            quiet_git.install()
            self.assertEqual(os.environ["GIT_CONFIG_KEY_0"], "gc.auto")
            self.assertEqual(os.environ["GIT_CONFIG_VALUE_1"], "false")
            self.assertEqual(os.environ["GIT_CONFIG_COUNT"], "2")
        finally:
            for key, value in before.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


if __name__ == "__main__":
    unittest.main()
