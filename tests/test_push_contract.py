"""chainfish's landing script has a contract, and a swap must fail here rather than in a lane.

scripts/land.py calls `scripts/push.sh` with the branch and nothing else. On 2027-01-02 that script was
replaced with soc-suite's canonical push.sh because the filename matched, and the canonical's contract
is (repository, message, paths) - so every landing here would have turned the message into a refspec.
Nothing failed, because nothing tested the shape the caller uses.

These cases are about the shape, not about pushing: they run the script in the one mode that proves
which script it is and stop before anything leaves the machine. `--check` is chainfish's own flag - the
canonical has no such flag, and would read it as a repository path - so a green here means the script in
the tree is the one land.py was written against.
"""
from __future__ import annotations

import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUSH = os.path.join(ROOT, "scripts", "push.sh")


def run(*args, **env_extra):
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_ASKPASS", "GITHUB_TOKEN_FILE")}
    env.update(env_extra)
    # `sh` explicitly, the way land.json's push command names it: the script is a shell script, and
    # running it directly on Windows is an error about the file rather than about its arguments.
    # Measured 2027-01-02, when these two cases errored on windows-latest and passed everywhere else.
    return subprocess.run(["sh", PUSH] + list(args), cwd=ROOT, capture_output=True, text=True,
                          env=env, timeout=60)


class TheLandingScriptIsChainfishs(unittest.TestCase):
    def test_check_mode_is_this_scripts_own_flag(self):
        """`--check` proves the credential and changes nothing: the canonical has no such flag."""
        done = run("--check")
        self.assertEqual(done.returncode, 2,
                         "push.sh --check exited %d, not 2: the script in this tree is not the one "
                         "scripts/land.py calls. Output: %s"
                         % (done.returncode, (done.stdout + done.stderr).strip()[:300]))
        said = done.stdout + done.stderr
        self.assertIn("GIT_ASKPASS", said,
                      "the credential refusal chainfish's push.sh makes did not happen: %s"
                      % said.strip()[:300])
        self.assertNotIn("No such file or directory", said,
                         "the first argument was read as a path, which is the canonical's contract, "
                         "not this script's")

    def test_the_first_argument_is_a_branch_and_the_token_is_checked_first(self):
        """A message-shaped argument is still a branch, and the refusal names the token, not a refspec."""
        done = run("a message with spaces")
        self.assertEqual(done.returncode, 2,
                         "exited %d: the argument was used before the credential was checked, or the "
                         "script is not chainfish's. Output: %s"
                         % (done.returncode, (done.stdout + done.stderr).strip()[:300]))
        said = (done.stdout + done.stderr).lower()
        self.assertIn("git_askpass", said)
        self.assertNotIn("invalid refspec", said,
                         "the message was turned into a refspec, which is the failure this contract "
                         "test exists to catch")

    def test_the_caller_and_the_script_agree_on_the_arguments(self):
        """What land.py passes is what the script takes: the push command carries no message, no paths."""
        with open(os.path.join(ROOT, "scripts", "land.json"), encoding="utf-8") as handle:
            conf = handle.read()
        self.assertIn("push", conf, "land.json does not declare a push command at all")
        self.assertNotIn("{message}", conf,
                         "the push command interpolates a message, which this script reads as a branch")
        self.assertNotIn("{paths}", conf,
                         "the push command interpolates paths, which this script reads as a branch")


if __name__ == "__main__":
    unittest.main()
