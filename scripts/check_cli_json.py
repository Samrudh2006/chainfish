#!/usr/bin/env python3
"""Every command that offers --json must emit JSON a script can read, and agree with itself.

analyze and fingerprints took --json and verify did not, so a script that read the tool's
verdict as JSON had to scrape the human transcript for the one command that answers "is this
pack still intact". The gap was found on 2026-12-31 by running the three commands the way a
script would.

The check that matters is not "the flag exists": it is that the object and the exit code say
the same thing. A tampered pack must exit 1 and carry "ok": false; a clean one must exit 0 and
carry "ok": true. A version that printed the object but always exited 0 would read as a pass
to every caller that checks the status, which is most of them.

    python3 scripts/check_cli_json.py
    python3 scripts/check_cli_json.py --self-test
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join("docs", "engine", "samples", "office365-demo.html")


def run(args: list) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "chainfish"] + args, cwd=ROOT,
                          capture_output=True, text=True)


def problems(tmp: str) -> list:
    found = []
    case = os.path.join(tmp, "case")

    got = run(["analyze", SAMPLE, "--out", case, "--json"])
    if got.returncode != 0:
        found.append("`analyze --json` exited %d: %s" % (got.returncode, (got.stderr or "").strip()[:200]))
    try:
        payload = json.loads(got.stdout)
        if "analysis" not in payload or "verdict" not in payload.get("analysis", {}):
            found.append("`analyze --json` printed an object with no analysis.verdict")
    except ValueError:
        found.append("`analyze --json` printed something that is not JSON: %r" % got.stdout[:120])

    got = run(["fingerprints", "--json"])
    if got.returncode != 0:
        found.append("`fingerprints --json` exited %d" % got.returncode)
    try:
        rules = json.loads(got.stdout)
        if not isinstance(rules, list) or not rules:
            found.append("`fingerprints --json` printed %r, not a list of rules" % type(rules).__name__)
    except ValueError:
        found.append("`fingerprints --json` printed something that is not JSON")

    clean = run(["verify", case, "--json"])
    try:
        clean_payload = json.loads(clean.stdout)
    except ValueError:
        clean_payload = None
        found.append("`verify --json` printed something that is not JSON: %r" % clean.stdout[:120])
    if clean_payload is not None:
        if clean_payload.get("ok") is not True or clean.returncode != 0:
            found.append("`verify --json` on an intact pack exited %d and said ok=%r; both must say "
                         "the pack is intact" % (clean.returncode, clean_payload.get("ok")))
        if not isinstance(clean_payload.get("lines"), list) or not clean_payload["lines"]:
            found.append("`verify --json` carried no lines, so a caller cannot see what was checked")

    # A pack with one byte changed must fail, in the object and in the status.
    tampered = os.path.join(tmp, "tampered")
    shutil.copytree(case, tampered)
    with open(os.path.join(tampered, "report.md"), "a", encoding="utf-8") as fh:
        fh.write("\none byte too many\n")
    bad = run(["verify", tampered, "--json"])
    try:
        bad_payload = json.loads(bad.stdout)
    except ValueError:
        bad_payload = None
        found.append("`verify --json` on a tampered pack printed something that is not JSON")
    if bad_payload is not None:
        if bad_payload.get("ok") is not False:
            found.append("`verify --json` on a tampered pack said ok=%r" % bad_payload.get("ok"))
        if bad.returncode != 1:
            found.append("`verify --json` on a tampered pack exited %d, not 1: a caller that reads "
                         "the status sees a pass" % bad.returncode)
        if not any(str(line).startswith("FAIL") and "report.md" in str(line)
                   for line in bad_payload.get("lines") or []):
            found.append("`verify --json` on a tampered pack did not name report.md in a FAIL line")

    for name, result in (("analyze", got), ("verify", clean), ("fingerprints", got)):
        if result.stderr.strip():
            found.append("`%s --json` wrote to stderr as well as stdout: %r"
                         % (name, result.stderr.strip()[:120]))
    return found


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true",
                        help="require this to reject a transcript that is not JSON")
    args = parser.parse_args(argv)

    if args.self_test:
        for text in ("chainfish 1.0.0\nverdict PASS", "{\"ok\": tru"):
            try:
                json.loads(text)
            except ValueError:
                continue
            print("FAIL  the JSON reader accepted a non-object: %r" % text, file=sys.stderr)
            return 1
        print("ok   2 of 2 non-JSON transcripts rejected")
        return 0

    with tempfile.TemporaryDirectory(dir="/tmp" if os.path.isdir("/tmp") else None) as tmp:
        found = problems(tmp)
    for problem in found:
        print("FAIL  %s" % problem, file=sys.stderr)
    if found:
        return 1
    print("cli json: analyze, verify and fingerprints emit JSON, and verify's object and exit "
          "status agree on both an intact and a tampered pack")
    return 0


if __name__ == "__main__":
    sys.exit(main())
