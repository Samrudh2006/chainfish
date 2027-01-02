#!/usr/bin/env python3
"""One command that runs every guard this repository actually has.

Enumerated, not listed: any scripts/check_*.py is run, any scripts/render_*.py
that knows a --check mode is run in it, and the test suite is run. A guard added
tomorrow is picked up without touching this file.

    python3 scripts/check_all.py            # run everything, exit non-zero on drift
    python3 scripts/check_all.py --self-test  # prove each guard fails on a broken number

Every guard that takes --self-test is also called with it, and a red self-test fails the run:
a guard whose break no longer lands still passes on the page it was written against, so the
proof of the guard has to run where the guard runs.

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
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:  # a fixture that copies this file alone has no sibling helper, and no git work
    import quiet_git  # noqa: E402  (the environment every git command runs with)
    quiet_git.install()
except ImportError:
    quiet_git = None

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


def _run_bounded(path: str, flag: str, seconds: int):
    """Run one guard with a flag, and give up rather than hang the gate on it."""
    try:
        return subprocess.run([sys.executable, path, flag], cwd=ROOT, capture_output=True,
                              text=True, timeout=seconds)
    except subprocess.TimeoutExpired:
        return None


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


def _expected_self_tests(profile: str = "") -> int:
    """How many guards this repository is supposed to prove with their own self-test.

    A self-test is the only thing that says a guard can still fail on the figure it reads. It
    goes quiet in two ways: the break stops landing (a literal that the page moved away from),
    or nobody runs it. The floor makes the second visible; running it here makes the first
    visible at every landing instead of the day someone remembers.
    """
    path = os.path.join(ROOT, "scripts", "check_all.json")
    try:
        with open(path, encoding="utf-8") as fh:
            want = json.load(fh).get("expected_self_tests", 0)
    except (OSError, ValueError):
        return 0
    if isinstance(want, dict):
        # per profile, because a profile runs a different set: the floor follows the self-tests to
        # where they run rather than being lowered to match the smaller set
        return int(want.get(profile or "full", 0))
    return int(want)


def self_test_skips() -> dict:
    """Guards whose self-test this run does not call, each with why and where it runs instead."""
    path = os.path.join(ROOT, "scripts", "check_all.json")
    try:
        with open(path, encoding="utf-8") as fh:
            entries = json.load(fh).get("self_test_skips", [])
    except (OSError, ValueError):
        return {}
    return {str(entry.get("guard", "")): entry for entry in entries}


def _timing_line(path: str, guard: str, stage: str, seconds: float) -> None:
    """Append one guard's duration as it finishes, so a killed run still leaves its timings."""
    if not path:
        return
    with open(path, "a", encoding="utf-8") as fh:  # write-scope: temp - a landing gate's timing file
        fh.write(json.dumps({"guard": guard, "stage": stage, "seconds": seconds}) + "\n")


def _nightly_ceiling() -> int:
    """The most the full profile may cost, in seconds, from scripts/check_all.json."""
    path = os.path.join(ROOT, "scripts", "check_all.json")
    try:
        with open(path, encoding="utf-8") as fh:
            return int(json.load(fh).get("nightly_ceiling_seconds", 0))
    except (OSError, ValueError):
        return 0


def _calibration() -> float:
    """A fixed reference workload, three times, median: what this box is doing right now.

    A ceiling compared against raw wall clock fires on a loaded machine, and a nightly that goes red
    because something else was running is a red nobody can act on. The calibration is tiny (13 ms on
    a quiet box on 2 Jan 2027) and it turns the ceiling into a comparison between this run and the
    box the ceiling was measured on.
    """
    def work() -> None:
        total = 0
        for i in range(300000):
            total += i * i
    runs = []
    for _ in range(3):
        started = time.perf_counter()
        work()
        runs.append(time.perf_counter() - started)
    runs.sort()
    return round(runs[1], 4)


def _reference_calibration() -> float:
    path = os.path.join(ROOT, "scripts", "check_all.json")
    try:
        with open(path, encoding="utf-8") as fh:
            return float(json.load(fh).get("nightly_calibration_seconds", 0))
    except (OSError, ValueError):
        return 0.0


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


def run_all(verbose: bool = True, profile: str = "", failed_file: str = "",
            undecided_file: str = "", timings_file: str = "") -> int:
    began = time.perf_counter()
    if timings_file:
        open(timings_file, "w", encoding="utf-8").close()  # write-scope: temp - a landing gate's timing file
    failures = 0
    undecided = []
    failed_names = []
    self_tests = []
    self_test_failed = []
    self_test_undecided = []
    timings = {}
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
        started = time.perf_counter()
        result = _run(path, *extra)
        timings.setdefault(name, {})["guard_seconds"] = round(time.perf_counter() - started, 3)
        _timing_line(timings_file, name, "guard", timings[name]["guard_seconds"])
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
            failed_names.append(name)
            print("FAIL %s" % name, file=sys.stderr)
            for line in (result.stdout + result.stderr).strip().splitlines()[-6:]:
                print("     " + line, file=sys.stderr)
        elif verbose:
            tail = (result.stdout or result.stderr).strip().splitlines()
            print("ok   %s%s" % (name, ("  " + tail[-1]) if tail else ""))
        if result.returncode != 0:
            continue
        if extra:
            # A builder or renderer is a guard because it answers --check, and that comparison
            # is its proof. Its other flags write: render_figures.py --self-test rewrote
            # results/figures.json on 2 Jan 2027, which the write check below caught as a tree
            # the run had mutated. The self-test stage is for guards that only read.
            if verbose:
                print("     self-test %s  not called: a builder's proof is its --check comparison, "
                      "and its other flags write" % name)
            continue
        skip = self_test_skips().get(name)
        if skip:
            if verbose:
                print("     self-test %s  not called: %s (runs: %s)"
                      % (name, skip.get("why", "no reason given"), skip.get("route", "no route given")))
            continue
        started = time.perf_counter()
        proof = _run_bounded(path, "--self-test", 120)
        timings.setdefault(name, {})["self_test_seconds"] = round(time.perf_counter() - started, 3)
        _timing_line(timings_file, name, "self_test", timings[name]["self_test_seconds"])
        if proof is None:
            self_test_failed.append(name)
            print("FAIL %s (self-test): did not finish in 120 s, so it proves nothing here" % name,
                  file=sys.stderr)
            continue
        refused = (proof.stderr + proof.stdout).lower()
        if proof.returncode != 0 and ("unrecognized arguments" in refused
                                      or "unknown argument" in refused):
            # the flag is named in the guard's prose, or the guard parses its own arguments and
            # does not take it: either way there is no self-test here to run
            if verbose:
                print("     self-test %s  not called: the guard does not take --self-test" % name)
            continue
        if proof.returncode == 0:
            self_tests.append(name)
            if verbose:
                tail = (proof.stdout or proof.stderr).strip().splitlines()
                print("     self-test %s%s" % (name, ("  " + tail[-1]) if tail else ""))
        elif proof.returncode == 3:
            self_test_undecided.append(name)
            print("undecided %s (self-test)  %s" % (name, _last_line(proof)), file=sys.stderr)
        else:
            self_test_failed.append(name)
            print("FAIL %s (self-test): the guard's own proof of its figures is red" % name,
                  file=sys.stderr)
            for line in (proof.stdout + proof.stderr).strip().splitlines()[-6:]:
                print("     " + line, file=sys.stderr)
    started = time.perf_counter()
    tests = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-q"],
                           cwd=ROOT, capture_output=True, text=True)
    _timing_line(timings_file, "the test suite", "tests", round(time.perf_counter() - started, 3))
    if tests.returncode != 0:
        failures += 1
        failed_names.append("the test suite")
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
    # The profile is printed by name, so a green in a log says whether it was the full gate or the
    # fast one rather than leaving a reader to infer it from a duration.
    profile_note = ("profile %s: %d excluded, %d run" % (profile, guards_excluded, guards_run - guards_excluded)
                    if profile else "profile full: every guard run")
    floor = _expected_guards()
    tests_run = (re.search(r"Ran (\d+) test", tests.stderr or tests.stdout or "") or [None, "?"])[1]
    if floor and guards_run < floor:
        failures += 1
        print("FAIL %d guards were found and this repository is supposed to have at least %d: "
              "a guard has been removed, not just dropped from a list" % (guards_run, floor),
              file=sys.stderr)
    # The names, written where a caller can read them. A landing gate that recovers a guard's
    # name by splitting a verdict sentence takes "the" from "FAIL the test suite" one day, and a
    # name recovered from prose is a name that will eventually be the wrong word.
    for path, names in ((failed_file, failed_names), (undecided_file, undecided)):
        if not path:
            continue
        with open(path, "w", encoding="utf-8") as fh:  # write-scope: temp - a landing gate's name file
            for one in names:
                fh.write(one + "\n")
    passed = guards_run - len(undecided) - failures
    self_test_floor = _expected_self_tests(profile)
    took = round(time.perf_counter() - began, 1)
    ceiling = _nightly_ceiling() if not profile else 0
    ceiling_note = ""
    if ceiling:
        # The full profile is the nightly. It may cost more than the fast gate, but not without a
        # stated ceiling: a nightly that grows past it is a red here rather than a discovery by
        # whoever notices the job got slow. The comparison is against a normalised figure, so a
        # loaded box cannot fire it and a run that does fire it says what the box was doing.
        reference = _reference_calibration()
        measured = _calibration()
        if reference <= 0 or measured <= 0:
            # A calibration of zero divides into a factor of infinity, and a factor of infinity
            # passes every ceiling: the check would be gone without a word. It is cannot-decide.
            undecided.append("the calibration for the nightly ceiling")
            ceiling_note = (", nightly %s s of a %d s ceiling (calibration %s s against %s s quiet: "
                            "cannot normalise, so the ceiling was not applied)"
                            % (took, ceiling, measured, reference))
        else:
            normalised = round(took * (reference / measured), 1)
            ceiling_note = (", nightly %s s of a %d s ceiling (%s s normalised, calibration %s s "
                            "against %s s quiet)" % (took, ceiling, normalised, measured, reference))
        if reference > 0 and measured > 0 and normalised > ceiling:
            failures += 1
            print("FAIL the full profile took %s s (%s s normalised for this box's calibration of "
                  "%s s against %s s quiet) and its ceiling is %d s: raise the ceiling in the "
                  "commit that adds the work, with the measurement that justifies it"
                  % (took, normalised, measured, reference, ceiling), file=sys.stderr)
    self_test_note = ", %d self-tests (floor %d)" % (len(self_tests), self_test_floor)
    if self_test_floor and len(self_tests) < self_test_floor:
        self_test_failed.append("the self-test set")
        print("\nFAIL %d guard self-test(s) ran and this repository is supposed to prove at least "
              "%d: a self-test has been dropped or a guard stopped accepting --self-test"
              % (len(self_tests), self_test_floor), file=sys.stderr)
    if failures or self_test_failed:
        # A known fault outranks an unknown one: if something is definitely wrong, that is the
        # answer, whatever else could not be decided.
        print("\n%d guard(s) failed, %d guard self-test(s) failed, %d undecided, %d passed"
              % (failures, len(self_test_failed), len(undecided), passed), file=sys.stderr)
        print("RESULT: FAIL  %d failed, %d self-test(s) failed, %d undecided, %d passed of %d "
              "guards (floor %d)%s, %s tests%s"
              % (failures, len(self_test_failed), len(undecided), passed, guards_run, floor,
                 (", " + profile_note) if profile_note else "", tests_run, self_test_note + ceiling_note))
        return 1
    if undecided or self_test_undecided:
        print("\n%d undecided, %d passed, 0 failed: %s"
              % (len(undecided), passed, ", ".join(undecided)))
        print("RESULT: UNDECIDED  %d undecided, %d passed, 0 failed of %d guards (floor %d)%s, "
              "%s tests%s"
              % (len(undecided), passed, guards_run, floor,
                 (", " + profile_note) if profile_note else "", tests_run, self_test_note))
        return 3
    print("\nall guards pass")
    print("RESULT: PASS  %d guards (floor %d)%s, %s tests%s"
          % (guards_run, floor, (", " + profile_note) if profile_note else "", tests_run,
             self_test_note + ceiling_note))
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

    # No --page route. This used to break the real page, run every guard and restore it in a
    # finally block. A finally covers a normal exit and an exception; it does not cover a kill,
    # and a harness that can leave a corrupted artefact behind is a harness whose next run reads
    # a tree the previous one wrote. Measured elsewhere in the fleet: killed at a timeout, the
    # page carried a number HEAD does not have. So this refuses instead of mutating the tree, and
    # says what would make it able to prove the guards without touching anything.
    print("undecided: no guard takes --page, so this self-test has no way to break a number "
          "without writing to the real page. Give a page guard a --page mode (a copy of the page "
          "is what it should read) rather than mutating the tree to prove the set.", file=sys.stderr)
    return 3

    print("FAIL nothing failed when a number was broken: no guard can fail here",
          file=sys.stderr)
    return 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true",
                        help="prove every page guard fails when a number is broken")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--failed-file", default="",
                        help="write the names of the guards that failed, one per line")
    parser.add_argument("--undecided-file", default="",
                        help="write the names of the guards that could not decide, one per line")
    parser.add_argument("--timings-file", default="",
                        help="write how long each guard took, in seconds, as JSON")
    parser.add_argument("--profile", default="", choices=["", "ci"],
                        help="ci runs everything except the guards check_all.json excludes, each "
                             "with the reason and the route it runs by instead")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    return run_all(verbose=not args.quiet, profile=args.profile,
                   failed_file=args.failed_file, undecided_file=args.undecided_file,
                   timings_file=args.timings_file)


if __name__ == "__main__":
    sys.exit(main())
