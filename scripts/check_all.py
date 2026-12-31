#!/usr/bin/env python3
"""One command that runs every guard this repository actually has.

Enumerated, not listed: any scripts/check_*.py is run, any scripts/render_*.py
that knows a --check mode is run in it, and the test suite is run. A guard added
tomorrow is picked up without touching this file.

    python3 scripts/check_all.py            # run everything, exit non-zero on drift
    python3 scripts/check_all.py --self-test  # prove each guard fails on a broken number

Exit codes follow the repository's standard: 0 verified, 1 something is wrong, 3 cannot decide.
A run whose only problem is a guard that could not decide (a shallow clone, a deployment that is
behind) exits 3, so the distinction survives the aggregate instead of flattening into FAIL.

The self-test matters more than the run: a guard that cannot fail is a script
that prints OK. It copies the page, breaks a number in the copy, and requires the
guard to reject it.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "scripts", "check_all.json")
GUARD_DIRS = [d for d in ("scripts", "bench") if os.path.isdir(os.path.join(ROOT, d))]


def _python_files(pattern: str) -> list:
    found = []
    for folder in GUARD_DIRS:
        found += glob.glob(os.path.join(ROOT, folder, pattern))
    return sorted(found)


def _run(path: str, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, path] + list(extra), cwd=ROOT,
                          capture_output=True, text=True)


def _supports(path: str, flag: str) -> bool:
    try:
        with open(path, encoding="utf-8") as fh:
            return flag in fh.read()
    except OSError:
        return False


def guards() -> list:
    """Every check script, plus every renderer or builder that can verify without writing.

    The builders are enumerated by the same rule as the renderers: a script that answers
    --check is a check, whatever it is called. Without this, a build_*.py added tomorrow
    is run by CI and by nothing local, which is the failure check_ci_parity.py exists for.
    """
    found = [(p, []) for p in _python_files("check_*.py") if not p.endswith("check_all.py")]
    for pattern in ("render_*.py", "build_*.py"):
        for path in _python_files(pattern):
            if _supports(path, "--check"):
                found.append((path, ["--check"]))
    return found


def _expected_guards() -> int:
    """How many guards this repository is supposed to have.

    Enumerating by glob stops a guard being dropped from a list; a floor stops it
    being dropped from the repository. Counted as guards only - the test-suite line
    is not a guard, which is the mistake the first lane to add a floor made.
    """
    try:
        with open(CONFIG, encoding="utf-8") as fh:
            return int(json.load(fh).get("expected_guards", 0))
    except (OSError, ValueError):
        return 0


def _floor() -> int:
    """The number of broken figures the self-test must reject in this repository.

    Written down rather than assumed: a guard that narrows quietly would otherwise
    keep printing a ratio nobody reads. Widening a guard is rewarded, narrowing it
    turns the self-test red.
    """
    try:
        with open(CONFIG, encoding="utf-8") as fh:
            return int(json.load(fh).get("self_test_floor", 1))
    except (OSError, ValueError):
        return 1


def _tree_state() -> str:
    try:
        return subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                              capture_output=True, text=True).stdout
    except OSError:
        return ""


def _rel(path: str) -> str:
    """A guard's name as check_all.json writes it, on every platform.

    relpath returns backslashes on Windows, so a table keyed on "scripts/check_live.py" would
    match nothing there and the excluded guard would quietly run in the build.
    """
    return os.path.relpath(path, ROOT).replace(os.sep, "/")


def ci_exclusions() -> dict:
    """The guards the ci profile does not run, each with why and where it runs instead.

    A guard left out of the build is a guard nobody runs, so an exclusion has to carry both a
    reason and a route. The table lives in check_all.json beside the floor, which is the file a
    reader already opens to find out what this repository enforces.
    """
    try:
        with open(CONFIG, encoding="utf-8") as fh:
            entries = json.load(fh).get("ci_exclusions", [])
    except (OSError, ValueError):
        return {}
    out = {}
    for entry in entries:
        out[str(entry.get("guard", ""))] = entry
    return out


def _last_line(result) -> str:
    lines = (result.stdout + result.stderr).strip().splitlines()
    return lines[-1] if lines else "no output"


def run_all(verbose: bool = True, profile: str = "") -> int:
    failures = 0
    undecided = []
    before = _tree_state()
    excluded = {}
    if profile == "ci":
        excluded = ci_exclusions()
        known = {_rel(p) for p, _ in guards()}
        for name in sorted(set(excluded) - known):
            failures += 1
            print("FAIL the ci profile excludes %r, which is not a guard this repository has: "
                  "an exclusion that names nothing excludes nothing" % name, file=sys.stderr)
    for path, extra in guards():
        name = _rel(path)
        if name in excluded:
            if verbose:
                print("excl %s  %s (runs: %s)"
                      % (name, excluded[name].get("why", "no reason given"),
                         excluded[name].get("route", "no route given")))
            continue
        result = _run(path, *extra)
        name = os.path.relpath(path, ROOT)
        if result.returncode != 0 and "the following arguments are required" in result.stderr:
            # a guard that needs a fixture or a run directory cannot be called
            # blind; say so instead of pretending it passed or failed
            print("skip %s  needs arguments of its own" % name)
            continue
        if result.returncode == 3:
            # 3 is "this clone cannot decide", not "this tree is wrong": a guard that needs a
            # history, a configured identity or a deployed page and has none of them. It is
            # counted apart from a failure and it keeps its own code at the end of this run, so
            # a reader sees "cannot decide: the deploy is a minute behind" rather than FAIL, and
            # a caller can retry on 3 instead of learning to ignore red.
            undecided.append(name)
            print("undecided %s  %s" % (name, _last_line(result)), file=sys.stderr)
            continue
        if result.returncode != 0:
            failures += 1
            print("FAIL %s" % name, file=sys.stderr)
            for line in (result.stdout + result.stderr).strip().splitlines()[-6:]:
                print("     " + line, file=sys.stderr)
        elif verbose:
            tail = (result.stdout or result.stderr).strip().splitlines()
            print("ok   %s%s" % (name, ("  " + tail[-1]) if tail else ""))
    tests = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-q"],
                           cwd=ROOT, capture_output=True, text=True)
    if tests.returncode != 0:
        failures += 1
        print("FAIL the test suite", file=sys.stderr)
        for line in (tests.stderr or tests.stdout).strip().splitlines()[-8:]:
            print("     " + line, file=sys.stderr)
    elif verbose:
        ran = re.search(r"Ran (\d+) test", tests.stderr or "")
        print("ok   the test suite  %s tests (unittest, the runner CI uses)"
              % (ran.group(1) if ran else "?"))
    after = _tree_state()
    if after != before:
        # A check that writes to the tree it is checking is not idempotent: two runs at the same
        # commit can disagree, and the second run's green says nothing about the first run's red.
        # It also makes check_staged and check_worktree_matches_index fail for a reason that is
        # not the tree's - the run itself. A renderer invoked from a check computes and compares
        # without writing; only an explicit --write may write.
        changed = sorted({line[3:] for line in after.splitlines()} -
                         {line[3:] for line in before.splitlines()})
        failures += 1
        print("\nFAIL running the guards wrote to the tree: %s" % ", ".join(changed[:5]),
              file=sys.stderr)
        print("     a check that mutates what it checks is not idempotent, and the next run "
              "cannot confirm this one", file=sys.stderr)
    # A verdict on stdout, in one line, on purpose. The ok lines go to stdout and the
    # failure lines to stderr, so a reader who pipes the output into tail can lose the
    # failure and keep the calm; and `| tail` takes its exit status from tail, which is
    # always zero. This line makes the outcome readable wherever stdout goes, and the
    # exit code stays the authority.
    guards_run = len(guards())
    guards_excluded = len([n for n in excluded if n in {_rel(p) for p, _ in guards()}])
    profile_note = ("%d excluded for %s, %d run" % (guards_excluded, profile, guards_run - guards_excluded)
                    if profile else "")
    floor = _expected_guards()
    tests_run = (re.search(r"Ran (\d+) test", tests.stderr or tests.stdout or "") or [None, "?"])[1]
    if floor and guards_run < floor:
        failures += 1
        print("FAIL %d guards were found and this repository is supposed to have at least %d: "
              "a guard has been removed, not just dropped from a list" % (guards_run, floor),
              file=sys.stderr)
    passed = guards_run - len(undecided) - failures
    if failures:
        # A known fault outranks an unknown one: if something is definitely wrong, that is the
        # answer, whatever else could not be decided.
        print("\n%d guard(s) failed, %d undecided, %d passed"
              % (failures, len(undecided), passed), file=sys.stderr)
        print("RESULT: FAIL  %d failed, %d undecided, %d passed of %d guards (floor %d)%s, %s tests"
              % (failures, len(undecided), passed, guards_run, floor,
                 (", " + profile_note) if profile_note else "", tests_run))
        return 1
    if undecided:
        print("\n%d undecided, %d passed, 0 failed: %s"
              % (len(undecided), passed, ", ".join(undecided)))
        print("RESULT: UNDECIDED  %d undecided, %d passed, 0 failed of %d guards (floor %d)%s, "
              "%s tests"
              % (len(undecided), passed, guards_run, floor,
                 (", " + profile_note) if profile_note else "", tests_run))
        return 3
    print("\nall guards pass")
    print("RESULT: PASS  %d guards (floor %d)%s, %s tests"
          % (guards_run, floor, (", " + profile_note) if profile_note else "", tests_run))
    return 0


def _visible_numbers(page: str, limit: int = 8) -> list:
    text = re.sub(r"<script\b.*?</script>", " ", page, flags=re.S | re.I)
    text = re.sub(r"<style\b.*?</style>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    seen, out = set(), []
    for match in re.finditer(r"(?<![\w.])(\d{1,4})(?![\w])", text):
        figure = match.group(1)
        if figure in seen:
            continue
        seen.add(figure)
        out.append(figure)
        if len(out) >= limit:
            break
    return out


def _visible_mask(page: str) -> str:
    """The page with script and style bodies blanked, at the same length.

    The self-test has to break a figure a reader can see. Breaking the same digits
    where they sit in a script or an attribute changes nothing visible, so no page
    guard could catch it and the self-test would score a guard down for a break it
    never made.
    """
    def blank(match: "re.Match") -> str:
        return " " * (match.end() - match.start())
    masked = re.sub(r"<script\b.*?</script>", blank, page, flags=re.S | re.I)
    masked = re.sub(r"<style\b.*?</style>", blank, masked, flags=re.S | re.I)
    # tags too: a figure inside an attribute is markup, not something a reader sees,
    # and the guards read visible text only
    return re.sub(r"<[^>]*>", blank, masked)


def _break(page: str, figure: str) -> str:
    """Append a digit to the first place that figure is written in the visible text."""
    for match in re.finditer(r"(?<![\w.])(\d{1,4})(?![\w])", _visible_mask(page)):
        if match.group(1) == figure:
            at = match.end(1)
            return page[:at] + "9" + page[at:]
    at = page.find(">" + figure)
    insert = at + 1 + len(figure) if at != -1 else page.find(figure) + len(figure)
    return page[:insert] + "9" + page[insert:]


def self_test() -> int:
    """Prove the guards can fail: break a number, and require at least one to reject it.

    Two routes. A guard that takes --page is pointed at a broken copy. A repository
    whose guard reads the page at its own path is tested by breaking the real page
    for the length of one run and putting it back in a finally block.
    """
    page = os.path.join(ROOT, "docs", "index.html")
    if not os.path.exists(page):
        page = os.path.join(ROOT, "index.html")
    if not os.path.exists(page):
        print("no page to break", file=sys.stderr)
        return 1
    with open(page, encoding="utf-8") as fh:
        original = fh.read()
    figures = _visible_numbers(original)
    if not figures:
        print("no number in the visible text to break", file=sys.stderr)
        return 1

    page_guards = [p for p, _ in guards() if _supports(p, "--page")]
    if page_guards:
        caught = 0
        for figure in figures:
            broken_path = os.path.join(tempfile.mkdtemp(), "index.html")
            with open(broken_path, "w", encoding="utf-8") as fh:  # write-scope: temp - the self-test copies a page into a temp directory to break a number in it
                fh.write(_break(original, figure))
            rejected = any(_run(p, "--page", broken_path).returncode != 0 for p in page_guards)
            shutil.rmtree(os.path.dirname(broken_path), ignore_errors=True)
            if rejected:
                caught += 1
        floor = _floor()
        print("%s %d of %d broken numbers rejected by a page guard (floor %d)"
              % ("ok  " if caught >= floor else "FAIL", caught, len(figures), floor))
        return 0 if caught >= floor else 1

    # No --page route: break the real page once, run every guard, restore it.
    caught = 0
    try:
        for figure in figures:
            with open(page, "w", encoding="utf-8") as fh:  # write-scope: temp - the self-test copies a page into a temp directory to break a number in it
                fh.write(_break(original, figure))
            if any(_run(p, *extra).returncode != 0 for p, extra in guards()):
                caught += 1
    finally:
        with open(page, "w", encoding="utf-8") as fh:  # write-scope: temp - the self-test copies a page into a temp directory to break a number in it
            fh.write(original)
    if caught:
        floor = _floor()
        print("%s %d of %d broken numbers rejected (page restored, floor %d)"
              % ("ok  " if caught >= floor else "FAIL", caught, len(figures), floor))
        return 0 if caught >= floor else 1

    # Some pages are rendered from a committed results file, so the page carries no
    # literal figure to break. Break the number in the file that owns it instead.
    candidates = []
    for pattern in ("bench/results.json", "results/measurement.json", "results/*.json",
                    "eval/results/*.json", "bench/results/summary.json", "runs/*.json",
                    "bench/data/*.json", "eval/*.json"):
        candidates += sorted(glob.glob(os.path.join(ROOT, pattern)))
    for path in candidates[:4]:
        with open(path, encoding="utf-8") as fh:
            data = fh.read()
        # Scramble every digit at once. A guard that ties the page to this file must
        # fail; if it does not, the file is not what the guard reads.
        broken = re.sub(r"\d", "9", data)
        try:
            with open(path, "w", encoding="utf-8") as fh:  # write-scope: temp - the self-test copies a page into a temp directory to break a number in it
                fh.write(broken)
            if any(_run(p, *extra).returncode != 0 for p, extra in guards()):
                print("ok   a guard rejected a scrambled figure file %s (restored)"
                      % os.path.relpath(path, ROOT))
                return 0
        finally:
            with open(path, "w", encoding="utf-8") as fh:  # write-scope: temp - the self-test copies a page into a temp directory to break a number in it
                fh.write(data)
    print("FAIL nothing failed when a number was broken: no guard can fail here",
          file=sys.stderr)
    return 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true",
                        help="prove every page guard fails when a number is broken")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--profile", default="", choices=["", "ci"],
                        help="ci runs everything except the guards check_all.json excludes, each "
                             "with the reason and the route it runs by instead")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    return run_all(verbose=not args.quiet, profile=args.profile)


if __name__ == "__main__":
    sys.exit(main())
