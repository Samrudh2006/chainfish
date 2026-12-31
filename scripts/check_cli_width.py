#!/usr/bin/env python3
"""The command line's summary must fit the terminal it is printed in.

The summary laid its columns out at fixed widths and printed free text unbounded, so on the
repository's own sample page a finding's sentence and the collector line ran to 116
characters in an 80-column terminal. The terminal then wraps them wherever it likes, which
breaks the alignment the columns exist for, and a stranger's first run reads as a broken
tool.

This runs the three printing commands with COLUMNS set to 80, 60 and 40 and fails on any
line wider than the width it was given. COLUMNS is the first thing
shutil.get_terminal_size reads, so a captured run and a real terminal agree on the width.

Two things the fixture has to get right, both learned from a red build on macOS and Windows
that had nothing to do with the layout:

  * the fixture lives under a short base (/tmp on POSIX, the platform temp directory on
    Windows). macOS hands a project a 69-character /var/folders/... path before the project
    names anything, so a fixture built there measures the platform's temp directory instead
    of the layout. The guard fails outright if its own fixture path is long.
  * a long path is produced on purpose, on every platform, and the guard requires the
    summary to elide it from the left - "…/case/verify.txt" - so the proof does not depend
    on where the platform happens to put its temp files. A path cut from the right, or
    broken mid-component, would hide the part that names the file.

    python3 scripts/check_cli_width.py
    python3 scripts/check_cli_width.py --self-test
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join("docs", "engine", "samples", "office365-demo.html")
WIDTHS = (80, 60, 40)
FIXTURE_MAX = 60  # a fixture longer than this measures the platform, not the layout


def _base() -> str:
    """A short base for the fixture: /tmp where it exists, the platform temp directory else."""
    if os.name != "nt" and os.path.isdir("/tmp"):
        return "/tmp"
    return tempfile.gettempdir()


def overlong(text: str, width: int) -> list:
    return [(n, len(line), line) for n, line in enumerate(text.splitlines(), 1) if len(line) > width]


def run(args: list, width: int) -> str:
    env = dict(os.environ, COLUMNS=str(width))
    out = subprocess.run([sys.executable, "-m", "chainfish"] + args, cwd=ROOT, env=env,
                         capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit("`chainfish %s` exited %d at COLUMNS=%d:\n%s"
                         % (" ".join(args), out.returncode, width,
                            (out.stderr or out.stdout).strip()[-600:]))
    return out.stdout


def problems() -> tuple:
    found = []
    examined = 0
    widest = 0
    elided = 0
    for width in WIDTHS:
        with tempfile.TemporaryDirectory(dir=_base(), prefix="cfw") as tmp:
            case = os.path.join(tmp, "case")
            if len(case) > FIXTURE_MAX:
                found.append("the fixture path is %d characters (%s), so this run measures the "
                             "platform's temp directory rather than the layout" % (len(case), case))
            outputs = {
                "analyze": run(["analyze", SAMPLE, "--out", case], width),
                "verify": run(["verify", case], width),
                "fingerprints": run(["fingerprints"], width),
            }
        for name, text in outputs.items():
            lines = text.splitlines()
            examined += len(lines)
            widest = max([widest] + [len(line) for line in lines])
            for n, length, line in overlong(text, width):
                found.append("`chainfish %s` at COLUMNS=%d printed a %d-character line %d: %s"
                             % (name, width, length, n, line))

    # A path long enough to overflow on any platform, so the elision is proved here rather
    # than only where the platform's own temp path happens to be long.
    with tempfile.TemporaryDirectory(dir=_base(), prefix="cfw") as tmp:
        long_case = os.path.join(tmp, "x" * 70, "case")
        run(["analyze", SAMPLE, "--out", long_case], 80)
        text = run(["verify", long_case], 80)
        examined += len(text.splitlines())
        for n, length, line in overlong(text, 80):
            found.append("`chainfish verify` at COLUMNS=80 printed a %d-character line %d for a "
                         "%d-character case path: %s" % (length, n, len(long_case), line))
        tail = os.path.join("case", "verify.txt")
        kept = [line for line in text.splitlines() if line.startswith("PASS") and line.endswith(tail)]
        elided = sum(1 for line in kept if "…" in line)
        if not kept:
            found.append("the verdict line for a long case path does not end with %r, so the "
                         "end of the path - the part that names the file - was lost" % tail)
        elif not elided:
            found.append("the verdict line for a %d-character case path was not elided, so a "
                         "path too long for the terminal is still printed whole" % len(long_case))
    if examined == 0:
        found.append("no output was examined, so this check proves nothing")
    return found, examined, widest, elided


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true",
                        help="require this to reject output wider than its terminal")
    args = parser.parse_args(argv)

    if args.self_test:
        cases = {
            "a line one character past the edge": ("x" * 81, 80),
            "a line far past the edge": ("x" * 120, 80),
        }
        rejected = 0
        for why, (text, width) in cases.items():
            if overlong(text, width):
                rejected += 1
            else:
                print("FAIL  the width check accepted %s" % why, file=sys.stderr)
        if overlong("x" * 80, 80):
            print("FAIL  the width check refused a line exactly at the edge", file=sys.stderr)
            return 1
        if rejected != len(cases):
            return 1
        print("ok   %d of %d over-wide outputs rejected, a line exactly at the edge accepted"
              % (rejected, len(cases)))
        return 0

    found, examined, widest, elided = problems()
    for problem in found:
        print("FAIL  %s" % problem, file=sys.stderr)
    if found:
        return 1
    print("cli width: %d lines at %s columns, none wider than its terminal (widest %d), and a "
          "path too long for the line elided from the left in %d verdict line(s)"
          % (examined, ", ".join(str(w) for w in WIDTHS), widest, elided))
    return 0


if __name__ == "__main__":
    sys.exit(main())
