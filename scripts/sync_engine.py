"""Copy the package next to the page, so the page and the code ship together.

The console used to load its engine from raw.githubusercontent at run time, which
meant the page and the code it executes were two deploys with a CDN cache between
them: a visitor could run last night's engine under tonight's headline, and no
local run and no guard would notice.

This copies the package into docs/engine/, the page fetches ./engine/, and
scripts/check_engine_sync.py fails the build if the copy and the package ever
disagree by a byte.

    python3 scripts/sync_engine.py            # copy
    python3 scripts/sync_engine.py --check    # fail if they differ (the guard uses this)
"""

from __future__ import annotations

import argparse
import filecmp
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGE = os.path.join(ROOT, "chainfish")
TARGET = os.path.join(ROOT, "docs", "engine", "chainfish")
SAMPLES = os.path.join(ROOT, "samples")
SAMPLES_TARGET = os.path.join(ROOT, "docs", "engine", "samples")
CONSOLE = os.path.join(ROOT, "docs", "console.html")

# Only what the browser needs: the modules, the rules and the domain list. Caches
# and bytecode are not shipped, and a file that appears here without being listed
# is still shipped - the listing exists to keep the intent readable, not to gate.
SKIP_DIRS = {"__pycache__"}
SKIP_SUFFIXES = {".pyc", ".pyo"}


def wanted():
    out = []
    for base, dirs, files in os.walk(PACKAGE):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in sorted(files):
            if os.path.splitext(name)[1] in SKIP_SUFFIXES:
                continue
            source = os.path.join(base, name)
            out.append(os.path.relpath(source, PACKAGE))
    return sorted(out)


def sample_files():
    if not os.path.isdir(SAMPLES):
        return []
    return sorted(name for name in os.listdir(SAMPLES)
                  if os.path.isfile(os.path.join(SAMPLES, name)))


def console_references():
    """Every path the console asks ./engine/ for, read from the page itself.

    The copy can be perfectly in step with the package and still be useless if the
    page names a file that is not in it - the page would 404 at run time and every
    local test would pass, because a local run imports the package.
    """
    if not os.path.exists(CONSOLE):
        return [], []
    with open(CONSOLE, encoding="utf-8") as fh:
        page = fh.read()
    engine = re.search(r"var ENGINE = \[(.*?)\];", page, re.S)
    modules = re.findall(r'"([^"]+)"', engine.group(1)) if engine else []
    samples = re.findall(r'file:\s*"([^"]+)"', page)
    return modules, samples


def check() -> int:
    problems = []
    for rel in wanted():
        shipped = os.path.join(TARGET, rel)
        if not os.path.exists(shipped):
            problems.append("missing from docs/engine: %s" % rel)
        elif not filecmp.cmp(os.path.join(PACKAGE, rel), shipped, shallow=False):
            problems.append("differs from the package: %s" % rel)
    for name in sample_files():
        shipped = os.path.join(SAMPLES_TARGET, name)
        if not os.path.exists(shipped):
            problems.append("missing from docs/engine/samples: %s" % name)
        elif not filecmp.cmp(os.path.join(SAMPLES, name), shipped, shallow=False):
            problems.append("differs from samples/: %s" % name)
    modules, samples = console_references()
    if not modules:
        problems.append("could not read the ENGINE list from docs/console.html")
    for rel in modules:
        shipped = os.path.join(ROOT, "docs", "engine", rel)
        if not os.path.exists(shipped):
            problems.append("the console asks for engine/%s, which is not shipped" % rel)
        elif not filecmp.cmp(os.path.join(PACKAGE, rel.replace("chainfish/", "", 1)), shipped, shallow=False):
            problems.append("engine/%s differs from the package" % rel)
    for rel in samples:
        shipped = os.path.join(ROOT, "docs", "engine", rel)
        if not os.path.exists(shipped):
            problems.append("the console asks for engine/%s, which is not shipped" % rel)
    for base, dirs, files in os.walk(TARGET):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            rel = os.path.relpath(os.path.join(base, name), TARGET)
            if rel not in wanted():
                problems.append("shipped but not in the package: %s" % rel)
    if problems:
        for problem in problems:
            print("engine sync: " + problem, file=sys.stderr)
        print("run scripts/sync_engine.py to copy the package into docs/engine", file=sys.stderr)
        return 1
    print("docs/engine matches the package, %d files and %d samples"
          % (len(wanted()), len(sample_files())))
    return 0


def copy() -> int:
    if os.path.isdir(TARGET):
        shutil.rmtree(TARGET)
    for rel in wanted():
        destination = os.path.join(TARGET, rel)
        os.makedirs(os.path.dirname(destination), exist_ok=True)
        shutil.copyfile(os.path.join(PACKAGE, rel), destination)
    # The sample pages are part of what the page runs, so they ship with it rather
    # than being fetched from the repository at run time.
    os.makedirs(SAMPLES_TARGET, exist_ok=True)
    for name in sample_files():
        shutil.copyfile(os.path.join(SAMPLES, name), os.path.join(SAMPLES_TARGET, name))
    print("copied %d files into docs/engine/chainfish and %d samples"
          % (len(wanted()), len(sample_files())))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if the copy and the package differ")
    args = parser.parse_args(argv)
    return check() if args.check else copy()


if __name__ == "__main__":
    raise SystemExit(main())
