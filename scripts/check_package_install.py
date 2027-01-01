#!/usr/bin/env python3
"""Was this installed as a package and run from a terminal, for this version of it?

`eval/package_install.py` exports the committed tree, builds a virtual environment, installs the
package into it, and runs the entry point from an unrelated directory. This reads that record and
refuses when the package has moved since: a version bump, a renamed console script, or a change to
the command line's answer for the sample all invalidate it.

The claim it holds is the bar's fifth item - a stranger clones, installs, runs - which the page
made in prose for a year without anything measuring it. A record of the install is worth having
only if it goes stale when the package changes, so that is what this checks.

    python3 scripts/check_package_install.py
    python3 scripts/check_package_install.py --self-test

Exit 0 verified, 1 wrong and named, 3 cannot decide (no record).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECORD = os.path.join(ROOT, "eval", "package-install.json")
PYPROJECT = os.path.join(ROOT, "pyproject.toml")
PARITY = os.path.join(ROOT, "eval", "engine-parity.json")


def pyproject_version() -> str:
    with open(PYPROJECT, encoding="utf-8") as fh:
        match = re.search(r'^version\s*=\s*"([^"]+)"', fh.read(), re.M)
    return match.group(1) if match else ""


def pyproject_entry() -> str:
    with open(PYPROJECT, encoding="utf-8") as fh:
        match = re.search(r"^\[project\.scripts\]\s*\n(\w+)\s*=", fh.read(), re.M)
    return match.group(1) if match else ""


def problems(data: dict, version: str, entry: str, parity_row: dict) -> list:
    found = []
    if not data.get("measured_by", {}).get("script"):
        found.append("the install record carries no measured_by, so it does not say what ran it")
    if data.get("version") != version:
        found.append("the record installed version %r and pyproject.toml now says %r: run "
                     "eval/package_install.py again" % (data.get("version"), version))
    if data.get("entry_point") != entry:
        found.append("the record installed the entry point %r and pyproject.toml now names %r"
                     % (data.get("entry_point"), entry))
    if not data.get("install", {}).get("ok"):
        found.append("the recorded install did not succeed")
    if not data.get("entry_point_exists"):
        found.append("the recorded run found no console script on the venv's bin path")
    if data.get("problems"):
        found.append("the run recorded problems: %s" % "; ".join(data["problems"]))
    recorded = data.get("parity_row") or {}
    if (recorded.get("verdict"), recorded.get("score")) != (parity_row.get("verdict"),
                                                            parity_row.get("score")):
        found.append("the record was measured against the command line's %s %s and "
                     "eval/engine-parity.json now records %s %s"
                     % (recorded.get("verdict"), recorded.get("score"),
                        parity_row.get("verdict"), parity_row.get("score")))
    if not data.get("agrees_with_parity"):
        found.append("the installed package did not agree with the command line")
    return found


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="the package was installed and run for this version")
    parser.add_argument("--self-test", action="store_true",
                        help="break the record and require the failures")
    args = parser.parse_args(argv)
    if not os.path.exists(RECORD):
        print("cannot decide: eval/package-install.json is not in this tree, so nothing shows the "
              "package was installed and run; run eval/package_install.py", file=sys.stderr)
        return 3
    with open(RECORD, encoding="utf-8") as fh:
        data = json.load(fh)
    with open(PARITY, encoding="utf-8") as fh:
        parity = json.load(fh)
    row = next((r for r in parity.get("rows", [])
                if r.get("page") == "office365-demo.html" and r.get("kind") == "sample"), {})
    # the parity record names the command line's answer cli_verdict / cli_score; the install
    # record stores the pair it compared against, so both sides speak the same names here
    row = {"verdict": row.get("cli_verdict"), "score": row.get("cli_score")}
    version, entry = pyproject_version(), pyproject_entry()
    if args.self_test:
        stale = dict(data, version="0.0.0")
        if not any("installed version" in line for line in problems(stale, version, entry, row)):
            print("self-test: a record of a different version passed", file=sys.stderr)
            return 1
        wrong = dict(data, agrees_with_parity=False)
        if not any("did not agree" in line for line in problems(wrong, version, entry, row)):
            print("self-test: a record whose package disagreed with the command line passed",
                  file=sys.stderr)
            return 1
        print("self-test: a stale version and a disagreement are both refused")
        return 0
    found = problems(data, version, entry, row)
    if found:
        for line in found:
            print("FAIL  " + line)
        return 1
    analyze = data.get("analyze") or {}
    print("package install: %s %s installed from the committed tree in %ss, and from a directory "
          "that is neither the checkout nor the package it answered %s %s in %ss, the same as the "
          "command line"
          % (data.get("entry_point"), data.get("version"), data.get("install", {}).get("seconds"),
             str(analyze.get("verdict")).upper(), analyze.get("score"), analyze.get("seconds")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
