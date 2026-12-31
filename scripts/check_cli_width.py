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
    for width in WIDTHS:
        with tempfile.TemporaryDirectory() as tmp:
            case = os.path.join(tmp, "case")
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
    if examined == 0:
        found.append("no output was examined, so this check proves nothing")
    return found, examined, widest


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

    found, examined, widest = problems()
    for problem in found:
        print("FAIL  %s" % problem, file=sys.stderr)
    if found:
        return 1
    print("cli width: %d lines at %s columns, none wider than its terminal (widest %d)"
          % (examined, ", ".join(str(w) for w in WIDTHS), widest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
