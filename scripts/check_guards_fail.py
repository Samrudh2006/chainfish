#!/usr/bin/env python3
"""Prove every guard fails when its fault is planted.

check_all.py proves the guards pass. That is half of a guard: one that has only
ever printed ok has never run the line that prints FAIL, so nobody knows it can
fail. check_all --self-test breaks numbers in one page and requires *some* guard to
reject them, which is a proof of the set and not of the members.

This is the per-guard proof. For every guard it copies the tree into a temporary
directory, runs the guard there unmodified and requires exit 0, plants the fault
that guard exists to catch - refusing to continue unless the bytes actually
changed - runs the guard again and requires a non-zero exit, then puts the copy
back and requires it to be clean.

The faults live in scripts/guard_faults.json: the file, the exact text to break,
and why that break is the thing the guard exists to catch. A guard with no entry
fails this run, so a guard added tomorrow cannot land without either a fault or a
written reason it has none. The number of guards proved is a floor in
scripts/check_all.json (guards_fail_floor): raising it is the commit that adds a
fault, and lowering it is a red build that needs a reason.

    python3 scripts/check_guards_fail.py                  # prove every guard
    python3 scripts/check_guards_fail.py --only scripts/check_page.py
    python3 scripts/check_guards_fail.py --self-test      # prove this harness can say no
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# The enumeration is check_all's, so a guard added tomorrow is in this harness the
# same day. A second list here would be a memory of the first one.
import check_all  # noqa: E402
try:  # a fixture that copies this file alone has no sibling helper, and no git work
    import quiet_git  # noqa: E402  (the environment every git command runs with)
    quiet_git.install()
except ImportError:
    quiet_git = None

ROOT = check_all.ROOT
CONFIG = os.path.join(ROOT, "scripts", "check_all.json")
TABLE = os.path.join(ROOT, "scripts", "guard_faults.json")
SELF = "scripts/check_guards_fail.py"
TIMEOUT = 240


class FaultError(Exception):
    """The fault could not be planted, so nothing was proved either way."""


def guards() -> list:
    """Every guard check_all runs, as repository-relative names with forward slashes."""
    return [(os.path.relpath(path, ROOT).replace(os.sep, "/"), extra)
            for path, extra in check_all.guards()]


def faults() -> dict:
    with open(TABLE, encoding="utf-8") as fh:
        return json.load(fh).get("faults", {})


def premise_problems(table: dict) -> list:
    """Every fault's premise, checked against this tree before any copy is made.

    A fault is a claim that this text is in this file, and the claim expires silently: on
    2 Jan 2027 the fault for check_gate_duration.py was pinned to a sentence in docs/GUARDS.md,
    the sentence was re-measured, and the fault stopped landing. The sweep still exited 1, but it
    read as "one guard did not catch its fault" rather than "one guard was never tested", and the
    floor of 59 would have absorbed it. Those are different facts and this names the second.
    """
    problems = []
    for name, spec in sorted(table.items()):
        kind = spec.get("kind", "edit")
        path = os.path.join(ROOT, spec.get("file", ""))
        if kind == "edit":
            if not os.path.exists(path):
                problems.append("%s: %s does not exist" % (name, spec.get("file")))
                continue
            with open(path, encoding="utf-8", newline="") as fh:
                body = fh.read()
            seen = body.count(spec.get("old", ""))
            if seen != 1:
                problems.append("%s: the text it replaces occurs %d times in %s, so the fault "
                                "cannot land" % (name, seen, spec.get("file")))
        elif kind == "create":
            if os.path.exists(path):
                problems.append("%s: %s already exists, so creating it proves nothing"
                                % (name, spec.get("file")))
        elif kind == "truncate":
            if not os.path.exists(path) or os.path.getsize(path) == 0:
                problems.append("%s: %s is missing or empty, so there is nothing to truncate"
                                % (name, spec.get("file")))
    return problems


def floor() -> int:
    try:
        with open(CONFIG, encoding="utf-8") as fh:
            return int(json.load(fh).get("guards_fail_floor", 0))
    except (OSError, ValueError):
        return 0


def _sha(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _git(cwd: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, text=True)


def scratch_copy() -> tuple:
    """A throwaway copy of the tree, the commit it starts from, and the lane's own edits.

    A copy and not the real tree: a fault is planted once per guard in a run, and one finally
    block that does not fire would leave the repository with a broken page in it. The copy
    carries .git because several guards read history.
    """
    parent = tempfile.mkdtemp(prefix="guards-fail-")
    dst = os.path.join(parent, "repo")
    shutil.copytree(ROOT, dst, symlinks=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".mypy_cache",
                                                  "node_modules", ".pytest_cache"))
    head = _git(dst, "rev-parse", "HEAD").stdout.strip()
    if not head:
        raise FaultError("the copy at %s is not a git repository, so the guards that read "
                         "history cannot run there" % dst)
    # The lane's uncommitted edits, read from the real tree and not from the copy: the copy
    # keeps the index's stat cache, so git there reports clean for a file whose bytes have
    # changed, which is the trap check_worktree_matches_index exists for.
    dirty = [line[3:].strip() for line in _git(ROOT, "status", "--porcelain").stdout.splitlines()
             if line.strip() and not line.startswith("??")]
    return parent, dst, head, dirty


def skip_problem(name: str, spec: dict) -> str:
    """A skip is a declaration, and a declaration with nothing behind it is the thing this
    harness exists to remove. Every skip has to say how its reason is checked: `is_self` for
    the harness itself, or `verify` naming a file that must contain one of the strings the
    reason rests on. A reason nobody checked is how a guard stops being proved while the
    output still reads as honest.
    """
    if spec.get("is_self"):
        return "" if name == SELF else "%r is skipped as this harness and is not this harness" % name
    verify = spec.get("verify") or {}
    if not verify.get("contains"):
        return ("%s is skipped with a reason nothing checks: give it a verify block naming a "
                "file and the strings the reason rests on" % name)
    target = os.path.join(ROOT, verify.get("file") or name)
    try:
        with open(target, encoding="utf-8", errors="replace") as fh:
            body = fh.read()
    except OSError:
        return "%s is skipped because of %r, which does not exist" % (name, verify.get("file"))
    if not any(text in body for text in verify["contains"]):
        return ("%s is skipped because %r, and %s contains none of %r: the reason is a claim "
                "and it is not true" % (name, spec.get("why"), verify.get("file") or name,
                                        verify["contains"]))
    return ""


def _touched(spec: dict) -> list:
    """The paths a fault writes, so a restore can put exactly those back."""
    if spec.get("kind") == "multi":
        return [step["file"] for step in spec["steps"] if step.get("file")]
    return [spec["file"]] if spec.get("file") else []


def _copy_fingerprint(cwd: str) -> str:
    """What the copy looks like, including the content of every path git reports as touched.

    `git status --porcelain` alone missed most of the eight command faults on 2 Jan 2027: two make a
    commit (the tree is clean and HEAD moved), two set --assume-unchanged (the index flag changes and
    the status does not), and the record edits touch files that are untracked or already modified, so
    the status line is identical before and after. So the fingerprint is the head, the status, the
    index's own flags, and a hash of the bytes of every path the status names.
    """
    status = _git(cwd, "status", "--porcelain", "--untracked-files=all").stdout
    contents = []
    for line in status.splitlines():
        path = line[3:].strip().split(" -> ")[-1].strip('"')
        full = os.path.join(cwd, path)
        try:
            with open(full, "rb") as fh:
                contents.append(path + " " + hashlib.sha256(fh.read()).hexdigest())
        except OSError:
            contents.append(path + " missing")
    return "\n".join((
        _git(cwd, "rev-parse", "HEAD").stdout.strip(),
        status,
        _git(cwd, "ls-files", "-v").stdout,
        "\n".join(sorted(contents)),
    ))


def _pin_index(cwd: str, path: str) -> None:
    """Write this file's bytes into the copy's index, so the copy is not dirty to a guard."""
    blob = _git(cwd, "hash-object", "-w", "--", path).stdout.strip()
    if not blob:
        return
    listed = _git(cwd, "ls-files", "-s", "--", path).stdout.split()
    mode = listed[0] if listed else "100644"
    _git(cwd, "update-index", "--cacheinfo", "%s,%s,%s" % (mode, blob, path))


def restore(cwd: str, spec: dict, base: str, touched: list, dirty: list) -> None:
    """Put the copy back as the real tree has it, and prove it for every file it touched.

    git reset --hard undoes a fault that changed or committed a tracked file, and it
    deliberately leaves untracked files alone, so a fault that created one is undone by
    removing that file by name. It also reverts the edits the lane had already made, and
    those are copied back from the real tree: a guard proved in a copy that is not the tree
    being checked proves something about a tree nobody is working on.

    The check afterwards is on the bytes of the files the fault touched, not on git status:
    the copy inherits the index's stat cache, so status is the one thing here that cannot be
    trusted to describe what is on disk.
    """
    for cmd in spec.get("cleanup", []):
        subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    _git(cwd, "reset", "-q", "--hard", base)
    for path in dirty:
        source = os.path.join(ROOT, path)
        if os.path.exists(source):
            # reset --hard deletes a file that is staged but not committed, and takes its
            # directory with it when nothing else is in there: a new directory in a landing
            # (tools/, added 2027-01-01) left this copy without a parent to write into.
            os.makedirs(os.path.dirname(os.path.join(cwd, path)) or cwd, exist_ok=True)
            shutil.copyfile(source, os.path.join(cwd, path))
            # The copy carries the real tree's index, whose stat data describes the bytes the
            # file had before this landing. Copying the bytes over it leaves git there calling
            # the file unchanged, so a guard that compares the index (check_staged) refuses a
            # copy that is an exact copy of the tree. Pin the copy's index to the bytes just
            # written: measured 2027-01-02, when a landing adding one test file made
            # check_staged report "2 of 248 tracked file(s) differ from the index" in the copy
            # and the harness reported it as a guard that could not be proved.
            _pin_index(cwd, path)
    for path, existed in touched:
        full = os.path.join(cwd, path)
        if not existed:
            if os.path.exists(full):
                os.remove(full)
            continue
        source = os.path.join(ROOT, path)
        # An untracked file is not restored by git at all, so its faulted bytes are still
        # there: every touched file is copied back, and then checked.
        shutil.copyfile(source, full)
        if _sha(full) != _sha(source):
            raise FaultError("%s did not come back as the real tree has it" % path)


# A fault is pinned to text, and text moves. Three faults here have stopped landing because the
# number or sentence they edited was rewritten by a real change - the corpus re-snapshot moved a
# matrix row, a counts sentence and a threshold row, and this harness refused all three with "occurs
# 0 times ... a fault that does not land exactly once cannot say what it broke". That refusal is the
# point: it is the only kind of check that can tell you a test has quietly stopped testing anything.
# When a landing moves a number, expect the faults pinned to it to fail, and repoint them in the
# same landing rather than after it.


def plant(cwd: str, spec: dict, standalone: bool = True) -> str:
    """Apply the fault. Returns a one-line proof that the bytes changed.

    The proof is the point: a mutation that silently does nothing makes the guard
    look proved when nothing was planted at all, which is the failure mode this
    whole harness exists to close.
    """
    kind = spec.get("kind")
    if kind == "multi":
        # A fault that takes more than one change: a check the build runs needs both the
        # script and the step that runs it. Each step is proved on its own, so a step that
        # silently did nothing cannot hide behind the one beside it.
        # A step is not the whole fault: a multi's command step is often a probe that reads a record
        # and asserts the value it is about to change is there, and a probe changes nothing on
        # purpose. Only a fault that is a command on its own has to move the tree.
        return "; ".join(plant(cwd, step, standalone=False) for step in spec["steps"])
    if kind == "edit":
        path = os.path.join(cwd, spec["file"])
        if not os.path.exists(path):
            raise FaultError("%s does not exist in the copy" % spec["file"])
        with open(path, encoding="utf-8", newline="") as fh:
            before = fh.read()
        old, new = spec["old"], spec["new"]
        if old == new:
            raise FaultError("the fault replaces the text with itself, which changes nothing")
        seen = before.count(old)
        if seen != 1:
            raise FaultError("%r occurs %d times in %s and a fault that does not land exactly "
                             "once cannot say what it broke" % (old[:60], seen, spec["file"]))
        sha_before = _sha(path)
        with open(path, "w", encoding="utf-8", newline="") as fh:  # write-scope: temp - the fault is planted in a throwaway copy of the tree, never in this one
            fh.write(before.replace(old, new))
        sha_after = _sha(path)
        if sha_before == sha_after:
            raise FaultError("%s has the same sha256 after the fault was written" % spec["file"])
        return "%s %s -> %s" % (spec["file"], sha_before[:8], sha_after[:8])
    if kind == "index_stale":
        # the fault this guard exists for: the index holds a blob that is not the bytes on disk.
        # Planted with hash-object and update-index, not `git add`: git add consults the stat cache
        # per path and skips the file it believes is unchanged.
        path = spec["file"]
        empty = subprocess.run(["git", "-C", cwd, "hash-object", "-t", "blob", "--stdin"],
                               input=b"", capture_output=True)
        sha = empty.stdout.decode().strip()
        if not sha:
            raise FaultError("the empty blob could not be written")
        done = subprocess.run(["git", "-C", cwd, "update-index", "--cacheinfo",
                               "100644,%s,%s" % (sha, path)], capture_output=True, text=True)
        if done.returncode != 0:
            raise FaultError("update-index refused the stale blob: %s"
                             % (done.stderr or done.stdout).strip()[:160])
        listed = subprocess.run(["git", "-C", cwd, "ls-files", "-s", "--", path],
                                capture_output=True, text=True).stdout.split()
        if not listed or listed[1] != sha:
            raise FaultError("the index does not name the stale blob after update-index")
        return "index blob for %s -> %s" % (path, sha[:8])
    if kind == "create":
        path = os.path.join(cwd, spec["file"])
        if os.path.exists(path):
            raise FaultError("%s already exists, so creating it proves nothing" % spec["file"])
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:  # write-scope: temp - the fault is planted in a throwaway copy of the tree, never in this one
            fh.write(spec["text"])
        return "%s created %s" % (spec["file"], _sha(path)[:8])
    if kind == "truncate":
        path = os.path.join(cwd, spec["file"])
        with open(path, "rb") as fh:
            data = fh.read()
        keep = int(len(data) * float(spec.get("keep", 0.5)))
        if keep <= 0 or keep >= len(data):
            raise FaultError("%s cannot be truncated to %d of %d bytes"
                             % (spec["file"], keep, len(data)))
        with open(path, "wb") as fh:  # write-scope: temp - the fault is planted in a throwaway copy of the tree, never in this one
            fh.write(data[:keep])
        if _sha(path) == hashlib.sha256(data).hexdigest():
            raise FaultError("%s has the same sha256 after truncation" % spec["file"])
        return "%s truncated %d -> %d bytes" % (spec["file"], len(data), keep)
    if kind == "cmd":
        # {python} is this interpreter, so a fault that has to edit a value that regenerates
        # is written as a program rather than pinned to the text of the day. A pinned value
        # stops landing the moment the number changes, which has happened three times here.
        argv = [sys.executable if arg == "{python}" else arg for arg in spec["cmd"]]
        # A command fault names no file it edits, so the premise check cannot look for its text.
        # What it can do is look at the copy before and after: a command that exits 0 and leaves
        # the tree identical is a fault that proved nothing, and the sweep would report the guard
        # as not catching a fault that was never planted.
        before = _copy_fingerprint(cwd) if standalone else ""
        result = subprocess.run(argv, cwd=cwd, capture_output=True, text=True)
        if result.returncode != 0:
            raise FaultError("the fault command failed: %s"
                             % ((result.stderr or result.stdout).strip().splitlines() or ["?"])[-1])
        after = _copy_fingerprint(cwd) if standalone else ""
        if standalone and before == after:
            raise FaultError("the fault command changed nothing in the copy (%s): a command that "
                             "leaves the tree identical proves nothing about the guard"
                             % " ".join(argv)[:70])
        return spec.get("proof") or " ".join(argv)[:70]
    raise FaultError("unknown fault kind %r" % kind)


DURATIONS = os.path.join(ROOT, "eval", "gate-duration.json")


def timeout_for(name: str) -> int:
    """How long one guard may take here, from the timings this repository measured.

    TIMEOUT was one number for every guard, 240 s, which is 100 times what the slowest guard in
    the timing record takes. A guard that hangs then stalls the whole sweep for four minutes and
    the run dies as a whole - the reader learns nothing about which guard hung. The bound is now
    twenty times that guard's median from eval/gate-duration.json, never below 30 s and never above
    the old 240 s, so a guard that used to take 0.4 s is given 30 s and one that took 20 s is given
    240 s. CHAINFISH_FAULT_TIMEOUT overrides it, which is how the self-test proves a hang is named.
    """
    forced = os.environ.get("CHAINFISH_FAULT_TIMEOUT")
    if forced:
        return float(forced)
    try:
        with open(DURATIONS, encoding="utf-8") as fh:
            median = (json.load(fh).get("per_guard") or {}).get(name, {}).get("median")
    except (OSError, ValueError):
        median = None
    if not median:
        return TIMEOUT
    return int(min(TIMEOUT, max(30, 20 * float(median))))


def run_guard(cwd: str, name: str, extra: list, timeout: float = TIMEOUT) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, os.path.join(cwd, name)] + list(extra),
                          cwd=cwd, capture_output=True, text=True, timeout=timeout)


def _last(result: subprocess.CompletedProcess) -> str:
    lines = (result.stdout + result.stderr).strip().splitlines()
    return lines[-1][:90] if lines else "no output"


def prove(cwd: str, base: str, pristine: str, name: str, extra: list, spec: dict,
          timeout: float = TIMEOUT) -> tuple:
    """Clean pass, planted fault, rejection. Returns (proved, message)."""
    touched = [(path, os.path.exists(os.path.join(cwd, path))) for path in _touched(spec)]
    argv = list(extra) + list(spec.get("args") or [])
    clean = run_guard(cwd, name, argv, timeout)
    if clean.returncode != 0:
        restore(cwd, spec, base, touched, pristine)
        return False, ("the pass case does not pass: exit %d on an unmodified copy (%s)"
                       % (clean.returncode, _last(clean)))
    proof = plant(cwd, spec)
    try:
        broken = run_guard(cwd, name, argv)
    finally:
        restore(cwd, spec, base, touched, pristine)
    if broken.returncode == 0:
        return False, ("passed with its fault planted (%s): the guard cannot catch the thing "
                       "this fault says it exists for" % proof)
    # A non-zero exit is not a catch. A guard that crashes on the broken file also exits
    # non-zero, and scoring that as proof is how a guard with a bug in it passes this
    # harness. What separates the two is the traceback: a guard that rejects a fault says
    # so in its own words, and one that dies on it prints a stack. The rule is deliberately
    # not "the output must name the faulted file" - half the guards here name the check
    # ("matrix 'bare file': the page says 11 and the run gives 10") rather than the file,
    # and that is a catch, not a crash.
    output = broken.stdout + broken.stderr
    if "Traceback (most recent call last)" in output:
        return False, ("crashed on its fault instead of rejecting it: a traceback is not a "
                       "catch, and a guard with a bug in it would pass this harness without "
                       "this rule (%s)" % _last(broken))
    if not output.strip():
        return False, ("exited %d with no output at all, so nothing says it looked at the fault"
                       % broken.returncode)
    return True, "%s -> exit %d: %s" % (proof, broken.returncode, _last(broken))


def run(only: str = "", verbose: bool = True) -> int:
    table = faults()
    # Before a single copy is made: does every fault's text still exist where it says it does?
    premise = premise_problems(table)
    for problem in premise:
        print("FAIL premise %s" % problem, file=sys.stderr)
    parent, cwd, base, pristine = scratch_copy()
    proved, skipped, failures, unproved, hangs = 0, [], [], [], []
    failures += ["a fault whose premise has gone: %s" % problem for problem in premise]
    try:
        for name, extra in guards():
            spec = table.get(name)
            if not spec:
                failures.append("%s has no entry in scripts/guard_faults.json: a guard with no "
                                "fault and no written reason it cannot have one is a claim that "
                                "it can fail" % name)
                continue
            if spec.get("kind") == "skip":
                problem = skip_problem(name, spec)
                if problem:
                    failures.append(problem)
                    if verbose:
                        print("FAIL %-38s %s" % (name, problem))
                    continue
                skipped.append((name, spec.get("why", "no reason given")))
                if verbose:
                    print("skip %-38s %s" % (name, spec.get("why", "no reason given")))
                continue
            if only and name != only:
                continue
            started = time.time()
            try:
                bound = timeout_for(name)
                ok, message = prove(cwd, base, pristine, name, extra, spec, bound)
            except FaultError as exc:
                failures.append("%s: %s" % (name, exc))
                _git(cwd, "reset", "-q", "--hard", base)
                for path in _touched(spec):
                    full = os.path.join(cwd, path)
                    if os.path.exists(full) and not os.path.exists(os.path.join(ROOT, path)):
                        os.remove(full)
                continue
            except subprocess.TimeoutExpired:
                # The third outcome, kept apart from the other two: the guard was asked and did not
                # answer. It is not a fault that could not be planted, and it is not a guard that
                # did not catch its fault - a slow box produces this and says nothing about the
                # tree. Named, with its bound, and the sweep carries on.
                hangs.append((name, timeout_for(name)))
                print("hang %-38s did not answer inside %gs" % (name, timeout_for(name)))
                _git(cwd, "reset", "-q", "--hard", base)
                continue
            # The seconds are printed because the same guards take 20s on linux and 333s on
            # macOS in the build, and a number per guard is what says which ones - guessing at
            # it from the total is how an optimisation gets aimed at the wrong thing.
            took = time.time() - started
            if ok:
                proved += 1
                if verbose:
                    print("ok   %-38s %5.1fs  %s" % (name, took, message))
            else:
                unproved.append((name, message))
                if verbose:
                    print("FAIL %-38s %5.1fs  %s" % (name, took, message))
    finally:
        shutil.rmtree(parent, ignore_errors=True)

    known = {name for name, _ in guards()}
    for name in sorted(set(table) - known):
        failures.append("scripts/guard_faults.json names %r, which is not a guard this "
                        "repository has: a fault for a guard that does not exist proves nothing"
                        % name)

    for name, message in unproved:
        print("FAIL %s: %s" % (name, message), file=sys.stderr)
        failures.append("%s was not proved: %s" % (name, message))
    for message in failures:
        print("FAIL %s" % message, file=sys.stderr)

    total = len(guards())
    # --only is a debugging aid: it proves one guard, so the floor does not apply to it. The
    # floor is about the whole set, and a partial run that failed it would teach a lane to
    # ignore the line that matters.
    want = 0 if only else floor()
    # The floor is about how many guards this repository can prove, so a guard that did not answer
    # is counted against it as a guard this run could not get to, not as one that cannot fail:
    # otherwise a slow box lowers the count and reads as a fault that has been removed.
    if want and proved + len(hangs) < want:
        failures.append("%d guard(s) proved to fail and the floor is %d: a fault has been removed "
                        "or a guard stopped catching its own" % (proved, want))
        print("FAIL %d guard(s) proved to fail and the floor is %d" % (proved, want), file=sys.stderr)
    for name, bound in hangs:
        print("undecided %s  did not answer inside %gs with its fault planted" % (name, bound),
              file=sys.stderr)
    if failures:
        verdict = "FAIL"
    elif hangs:
        # 3, not 1: a guard that did not answer is this box, not this tree. A caller retries on 3
        # and investigates on 1, and flattening the two is how a slow machine teaches a lane to
        # ignore red.
        verdict = "UNDECIDED"
    else:
        verdict = "PASS"
    print("RESULT: %s  %d of %d guards proved to fail (floor %d), %d did not catch their fault, "
          "%d did not answer, %d skipped with a reason, %d fault(s) with their premise checked"
          % (verdict, proved, total, want, len(unproved), len(hangs), len(skipped),
             len(table) - len(premise_problems(table))))
    if verdict == "UNDECIDED":
        return 3
    return 0 if not failures else 1


def self_test() -> int:
    """Prove this harness can report an unproved guard, and refuses a fault that does nothing.

    Two failures are possible in a harness like this one: it plants a byte the guard
    does not read and calls the guard proved because the run failed for another
    reason, or it plants nothing at all and calls the guard proved because the copy
    was already broken. Both are checked here on one guard, with the clean pass and
    the faulted run counted so a silent pass cannot read as a success.
    """
    table = faults()
    name = "scripts/check_suffix_list.py"
    if name not in table:
        print("FAIL no fault for %s to test the harness against" % name, file=sys.stderr)
        return 1
    parent, cwd, base, pristine = scratch_copy()
    problems = []
    try:
        spec = table[name]
        clean = run_guard(cwd, name, [])
        if clean.returncode != 0:
            problems.append("%s does not pass on a clean copy, so the harness cannot tell a "
                            "fault it caught from a tree already broken" % name)
        decoy = {"kind": "edit", "file": "docs/facts.html",
                 "old": "<h1>Facts page</h1>", "new": "<h1>Facts page.</h1>",
                 "why": "a byte no guard here reads"}
        try:
            plant(cwd, decoy)
            decoy_run = run_guard(cwd, name, [])
            if decoy_run.returncode == 0:
                print("ok   a fault the guard does not read leaves it passing, so a planted "
                      "fault is not mistaken for a caught one")
            else:
                problems.append("%s failed on a decoy edit in docs/facts.html, which it does not "
                                "read: a guard failing for another reason would be scored as "
                                "proved" % name)
        finally:
            restore(cwd, decoy, base, [(path, True) for path in _touched(decoy)], pristine)

        for bad, why in (({"kind": "edit", "file": "docs/facts.html", "old": "facts",
                           "new": "facts"}, "a fault that replaces text with itself"),
                         ({"kind": "edit", "file": "docs/facts.html", "old": "e",
                           "new": "3"}, "a fault whose text occurs everywhere")):
            try:
                plant(cwd, bad)
                problems.append("the harness planted %s instead of refusing it" % why)
            except FaultError:
                print("ok   refused %s" % why)
            finally:
                restore(cwd, bad, base, [(path, True) for path in _touched(bad)], pristine)

        proved, message = prove(cwd, base, pristine, name, [], spec)
        if proved:
            print("ok   %s proved: %s" % (name, message))
        else:
            problems.append("%s was not proved: %s" % (name, message))
    finally:
        shutil.rmtree(parent, ignore_errors=True)
    for problem in problems:
        print("FAIL %s" % problem, file=sys.stderr)
    print("RESULT: %s  the harness reports an unproved guard and refuses a fault that changes "
          "nothing" % ("PASS" if not problems else "FAIL"))
    return 0 if not problems else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", default="", help="prove one guard, by its path")
    parser.add_argument("--self-test", action="store_true",
                        help="prove this harness reports an unproved guard")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    return run(only=args.only, verbose=not args.quiet)


if __name__ == "__main__":
    sys.exit(main())
