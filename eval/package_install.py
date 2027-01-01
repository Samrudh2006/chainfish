#!/usr/bin/env python3
"""Does this install as a package and run from a terminal, on a tree nobody edited?

The bar for this repository includes "runs as a package from a terminal": a stranger clones it,
installs it, and gets a verdict from their own file without reading a Makefile. That claim was
made on the page and had never been measured - the numbers on the page come from running the
checkout in place, which is a different thing from installing it.

So this takes the committed tree (git archive HEAD, not the working copy), builds a fresh virtual
environment outside it, installs the package into it, and runs the entry point from a directory
that is neither the checkout nor the package - the position a stranger is in. It records the
version, the entry point, the install time, the verdict and score, whether they match what
eval/engine-parity.json records for the same page on the command line, and anything the run wrote
outside the virtual environment.

    python3 eval/package_install.py             # measure and write eval/package-install.json
    python3 eval/package_install.py --check     # measure, then fail if any claim does not hold

It needs the network for pip. `scripts/check_package_install.py` reads the record this writes and
refuses when the package version, the entry point or the parity row has moved since.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import fingerprint  # noqa: E402

RECORD = os.path.join(HERE, "package-install.json")
PAGE = "samples/office365-demo.html"
SAMPLE = "office365-demo.html"


def project_version() -> str:
    with open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8") as fh:
        text = fh.read()
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M)
    return match.group(1) if match else ""


def entry_point() -> str:
    with open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8") as fh:
        text = fh.read()
    match = re.search(r"^\[project\.scripts\]\s*\n(\w+)\s*=", text, re.M)
    return match.group(1) if match else ""


def export_head(target: str) -> str:
    """The committed tree, not the working copy: an install of uncommitted edits proves nothing."""
    head = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    archive = subprocess.run(["git", "-C", ROOT, "archive", "HEAD"],
                             capture_output=True)
    if archive.returncode != 0:
        raise SystemExit("git archive failed: %s" % archive.stderr.decode("utf-8", "replace"))
    tar_path = os.path.join(target, "head.tar")
    with open(tar_path, "wb") as fh:  # write-scope: temp - the exported tree this run installs
        fh.write(archive.stdout)
    with tarfile.open(tar_path) as tar:
        tar.extractall(target)
    os.unlink(tar_path)
    return head


def run(cmd, cwd, timeout=300):
    started = time.time()
    done = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    return done, round(time.time() - started, 2)


def measure() -> dict:
    work = tempfile.mkdtemp(prefix="package-install-")
    try:
        tree = os.path.join(work, "tree")
        os.makedirs(tree)
        head = export_head(tree)
        venv = os.path.join(work, "venv")
        built, build_seconds = run([sys.executable, "-m", "venv", venv], work)
        if built.returncode != 0:
            raise SystemExit("could not build a virtual environment: %s" % built.stderr[-400:])
        pip = os.path.join(venv, "bin", "pip")
        installed, install_seconds = run([pip, "install", "--quiet", "."], tree, timeout=600)
        install_ok = installed.returncode == 0
        entry = os.path.join(venv, "bin", entry_point())
        entry_exists = os.path.isfile(entry) and os.access(entry, os.X_OK)

        # Run it from a directory that is neither the checkout nor the package: the stranger's
        # position, where a repo-relative path or a missing data file shows up as a crash.
        elsewhere = os.path.join(work, "elsewhere")
        os.makedirs(elsewhere)
        class Missing:
            returncode = 1
            stdout = ""

        version_out, version_seconds = Missing(), 0.0
        analyze, analyze_seconds = Missing(), 0.0
        if entry_exists:
            version_out, version_seconds = run([entry, "version"], elsewhere)
            sample = os.path.join(tree, PAGE)
            analyze, analyze_seconds = run([entry, "analyze", sample], elsewhere, timeout=600)

        text = analyze.stdout or ""
        verdict = re.search(r"verdict\s+([A-Z-]+)\s+\((\d+)/100\)", text)
        wrote = sorted(set(re.findall(r"^\s*case\s+(\S+)", text, re.M)))
        outside = [path for path in wrote if not path.startswith(venv)]

        with open(os.path.join(HERE, "engine-parity.json"), encoding="utf-8") as fh:
            parity = json.load(fh)
        row = next((r for r in parity.get("rows", [])
                    if r.get("page") == SAMPLE and r.get("kind") == "sample"), {})

        return {
            "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "head": head,
            "version": project_version(),
            "entry_point": entry_point(),
            "python": sys.version.split()[0],
            "install": {
                "ok": install_ok,
                "seconds": install_seconds,
                "venv_build_seconds": build_seconds,
                "stderr_tail": (installed.stderr or "").strip().splitlines()[-3:],
            },
            "entry_point_exists": entry_exists,
            "version_command": {
                "exit": version_out.returncode,
                "stdout": (version_out.stdout or "").strip()[:120],
                "seconds": version_seconds,
            },
            "analyze": {
                "exit": analyze.returncode,
                "verdict": verdict.group(1).lower() if verdict else None,
                "score": int(verdict.group(2)) if verdict else None,
                "seconds": analyze_seconds,
                "written_outside_the_venv": outside,
            },
            "parity_row": {"verdict": row.get("cli_verdict"), "score": row.get("cli_score")},
            "agrees_with_parity": bool(verdict)
            and verdict.group(1).lower() == row.get("cli_verdict")
            and int(verdict.group(2)) == row.get("cli_score"),
            "method": ("git archive HEAD into a temporary directory, python -m venv, pip install . "
                       "into it, then run the entry point from a third directory and read the "
                       "verdict it printed"),
        }
    finally:
        shutil.rmtree(work, ignore_errors=True)


def problems(record: dict) -> list:
    found = []
    if not record.get("install", {}).get("ok"):
        found.append("pip install . failed: %s" % (record.get("install", {}).get("stderr_tail"),))
    if not record.get("entry_point_exists"):
        found.append("the console script %r is not on the venv's bin path"
                     % record.get("entry_point"))
    if record.get("version_command", {}).get("exit") != 0:
        found.append("`chainfish version` exited %s" % record.get("version_command", {}).get("exit"))
    if record.get("analyze", {}).get("exit") != 0:
        found.append("`chainfish analyze` exited %s" % record.get("analyze", {}).get("exit"))
    if not record.get("agrees_with_parity"):
        found.append("the installed package answered %s %s where eval/engine-parity.json records "
                     "%s %s" % (record.get("analyze", {}).get("verdict"),
                                record.get("analyze", {}).get("score"),
                                record.get("parity_row", {}).get("verdict"),
                                record.get("parity_row", {}).get("score")))
    return found


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="install the committed tree and run it")
    parser.add_argument("--check", action="store_true",
                        help="measure, then fail if any claim does not hold")
    args = parser.parse_args(argv)
    record = measure()
    found = problems(record)
    record["problems"] = found
    json.dump(fingerprint.stamp(record, "eval/package_install.py"),
              open(RECORD, "w", encoding="utf-8"), indent=2)
    if found:
        for line in found:
            print("FAIL  " + line)
        return 1 if args.check else 0
    print("package install: %s %s installed from the committed tree in %ss, `%s version` says %s, "
          "and `%s analyze %s` from an unrelated directory answered %s %s in %ss, the same as the "
          "command line in eval/engine-parity.json"
          % (record["entry_point"], record["version"], record["install"]["seconds"],
             record["entry_point"], record["version_command"]["stdout"],
             record["entry_point"], PAGE, record["analyze"]["verdict"].upper(),
             record["analyze"]["score"], record["analyze"]["seconds"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
