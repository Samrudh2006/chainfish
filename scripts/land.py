#!/usr/bin/env python3
"""Land a change only through the guards, in an environment that can show the faults CI shows.

The landing path used to be `check_all > log; read the log; push.sh`. That reads the guards as
prose, and it caught a red after the push rather than refusing it: on 2027-01-01 this lane landed
475e0a4 with a stamp that was one commit behind by the wrong amount, and CI found it on eight legs.

What this gate does instead:

* the guard names come from the sweep, not from its sentences. `check_all --failed-file` and
  `--undecided-file` write them one per line, and the gate reads those files. A name recovered by
  splitting a verdict sentence takes "the" from "FAIL the test suite" one day, and a name recovered
  from prose is a name that will eventually be the wrong word;
* the deferrals live in scripts/land_skip.json, by exact guard name, each with the reason it
  cannot pass before a commit or a deploy exists. An entry naming something that is not a guard in
  this tree refuses the landing: a waiver that outlives its guard hides whatever replaced it;
* **cannot decide is a refusal at a landing gate.** A guard that exits 3 has not passed, and a
  lane that wants to land anyway declares it by name in the skip file;
* every generator's check is in the gate. `grep -ln -- '--write' scripts/*.py` names the scripts
  that write a file; each one must be declared in land.json with a check command or a reason, and
  the check command is run. Four reds across three lanes on 2027-01-01 were one class: a generated
  file committed stale because the generator was a hand-run step;
* git's background repack is turned off in the clone this lands from and read back, because a pack
  read during a repack can leave a repository that looks fine until it does not.

    python3 scripts/land.py "the message" path [path ...]
    python3 scripts/land.py --dry-run "the message" path [path ...]
    python3 scripts/land.py --shallow "the message" path [path ...]

Exit 0 landed, 1 refused, 2 bad arguments, 3 the gate could not be run. It never holds a
credential: the push is a command named in land.json, and the environment it needs is exported by
whoever runs this.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:  # a fixture that copies this file alone has no sibling helper, and no git work
    import quiet_git  # noqa: E402  (the environment every git command runs with)
    quiet_git.install()
except ImportError:
    quiet_git = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTINGS = os.path.join(ROOT, "scripts", "land.json")


def settings() -> dict:
    with open(SETTINGS, encoding="utf-8") as handle:
        return json.load(handle)


def norm(name: str) -> str:
    """One spelling per guard: scripts/check_x.py and check_x.py are the same guard."""
    base = os.path.basename(name.strip())
    return base[:-3].lower() if base.endswith(".py") else base.lower()


def skip_list(path: str) -> dict:
    full = path if os.path.isabs(path) else os.path.join(ROOT, path)
    if not os.path.exists(full):
        return {}
    with open(full, encoding="utf-8") as handle:
        data = json.load(handle)
    return {norm(name): str(why) for name, why in data.items() if not name.startswith("_")}


def known_guards() -> set:
    return {norm(name) for name in os.listdir(os.path.join(ROOT, "scripts")) if name.endswith(".py")}


def stale_waivers(defer: dict) -> list:
    known = known_guards()
    return sorted(name for name in defer if name not in known)


def generators() -> list:
    """Every script that offers --write, by name: the files a hand-run step can leave stale."""
    folder = os.path.join(ROOT, "scripts")
    found = []
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".py"):
            continue
        with open(os.path.join(folder, name), encoding="utf-8") as handle:
            if "--write" in handle.read():
                found.append(name)
    return found


def generator_problems(conf: dict) -> list:
    declared = {norm(name): entry for name, entry in (conf.get("generators") or {}).items()}
    out = []
    for name in generators():
        entry = declared.get(norm(name))
        if not entry:
            out.append("%s offers --write and is not declared in scripts/land.json, so nothing "
                       "in this gate runs its check" % name)
            continue
        if not entry.get("check") and not entry.get("why"):
            out.append("%s is declared with neither a check nor a reason" % name)
    present = {norm(name) for name in generators()}
    for name in declared:
        if name not in present:
            out.append("scripts/land.json declares a generator %r that offers no --write" % name)
    return out


def run_generators(conf: dict) -> list:
    """Run each declared generator's check. A check that writes is not a check."""
    out = []
    for name, entry in sorted((conf.get("generators") or {}).items()):
        command = entry.get("check")
        if not command:
            print("declared generator %s: %s" % (name, entry.get("why", "")))
            continue
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        if done.returncode != 0:
            out.append("%s: its check exited %d: %s"
                       % (name, done.returncode, ((done.stderr or done.stdout).strip().splitlines() or [""])[-1][:160]))
        else:
            print("generator %s: check passed" % name)
    return out


def quiet_maintenance(root: str) -> list:
    """Turn off git's background repack here and read it back."""
    set_ = []
    pairs = quiet_git.QUIET if quiet_git else (("gc.auto", "0"), ("maintenance.auto", "false"))
    for key, value in pairs:
        subprocess.run(["git", "-C", root, "config", key, value], capture_output=True, text=True)
        back = subprocess.run(["git", "-C", root, "config", "--get", key],
                              capture_output=True, text=True).stdout.strip()
        if back != value:
            print("REFUSED: %s could not be set to %r in %s, so a background repack could still "
                  "run behind this landing" % (key, value, root), file=sys.stderr)
            return []
        set_.append("%s=%s" % (key, back))
    return set_


def shallow_clone(work: str) -> str:
    """A depth-1 clone of this tree with the landing applied: what CI checks out, plus the change."""
    target = os.path.join(work, "tree")
    done = subprocess.run(["git", "clone", "-q", "--depth", "1", "file://" + ROOT, target],
                          capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit("land: could not clone the tree: %s"
                         % ((done.stderr or done.stdout).strip()[-200:]))
    changed = subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "--untracked-files=all"],
                             capture_output=True, text=True).stdout
    for line in changed.splitlines():
        path = line[3:].strip()
        if not path or path.startswith(".."):
            continue
        source, destination = os.path.join(ROOT, path), os.path.join(target, path)
        os.makedirs(os.path.dirname(destination) or destination, exist_ok=True)
        if os.path.isdir(source):
            shutil.copytree(source, destination, dirs_exist_ok=True)
        elif os.path.exists(source):
            shutil.copy2(source, destination)
    return target


def verdict(output: str, defer: dict) -> tuple:
    """(blocking, deferred, unreadable) read from verdict lines, for a sweep with no name files."""
    blocking, deferred, unreadable = [], [], []
    for raw in output.splitlines():
        if raw.startswith((" ", "\t")):
            continue
        for verb in ("FAIL ", "undecided "):
            if raw.startswith(verb):
                name = raw[len(verb):].split("  ")[0].strip()
                if not name:
                    unreadable.append(raw)
                elif norm(name) in defer:
                    deferred.append(name)
                else:
                    blocking.append(name)
                break
    return blocking, deferred, unreadable


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("message")
    parser.add_argument("paths", nargs="+")
    parser.add_argument("--shallow", action="store_true",
                        help="run the guards in a depth-1 clone with this landing applied")
    parser.add_argument("--dry-run", action="store_true",
                        help="run the gate and say what would be pushed, writing nothing")
    args = parser.parse_args(argv)

    conf = settings()
    quiet = quiet_maintenance(ROOT)
    if not quiet:
        return 3
    print("background repack off in this clone: %s" % ", ".join(quiet))

    missing = [path for path in args.paths if not os.path.exists(os.path.join(ROOT, path))]
    if missing:
        print("REFUSED: these paths are not in the tree, so nothing was checked: %s"
              % ", ".join(missing), file=sys.stderr)
        return 2

    defer = skip_list(conf.get("skip", "scripts/land_skip.json"))
    stale = stale_waivers(defer)
    if stale:
        print("REFUSED: the skip file defers %s, which is not a guard in this tree"
              % ", ".join(stale), file=sys.stderr)
        return 1

    bad = generator_problems(conf)
    if bad:
        for problem in bad:
            print("REFUSED: %s" % problem, file=sys.stderr)
        return 1
    broken = run_generators(conf)
    if broken:
        for problem in broken:
            print("REFUSED: %s" % problem, file=sys.stderr)
        print("REFUSED: run the generator; rewriting the assertion is the one response that "
              "guarantees the same failure returns", file=sys.stderr)
        return 1

    work = tempfile.mkdtemp(prefix="land-")
    try:
        if args.shallow:
            tree = shallow_clone(work)
            count = subprocess.run(["git", "rev-list", "--count", "HEAD"], cwd=tree,
                                   capture_output=True, text=True).stdout.strip()
            print("gate run in a depth-1 clone with this landing applied: %s commit(s) of history"
                  % count)
        else:
            tree = ROOT
            print("gate run in the working tree; --shallow runs it in a depth-1 clone, the way CI "
                  "checks the tree out")
        failed_file = os.path.join(work, "failed.txt")
        undecided_file = os.path.join(work, "undecided.txt")
        command = [part.replace("{tree}", tree).replace("{failed}", failed_file)
                   .replace("{undecided}", undecided_file) for part in conf["gate"]]
        done = subprocess.run(command, cwd=tree, capture_output=True, text=True, env=dict(os.environ))
        output = (done.stdout or "") + (done.stderr or "")

        def read(path: str) -> list:
            if not os.path.exists(path):
                return []
            with open(path, encoding="utf-8") as handle:
                return [line.strip() for line in handle if line.strip()]

        names = read(failed_file) + read(undecided_file)
        if names:
            print("gate names read from the sweep's own list (%d named)" % len(names))
            blocking = [name for name in names if norm(name) not in defer]
            deferred = [name for name in names if norm(name) in defer]
            unreadable = []
        else:
            blocking, deferred, unreadable = verdict(output, defer)

        for name in sorted(set(deferred)):
            print("deferred %s: %s" % (name, defer[norm(name)]))
        if unreadable:
            print("REFUSED: a line of the gate's output named no guard, and a name this gate "
                  "cannot read is never deferred: %s" % unreadable[0][:120], file=sys.stderr)
            return 1
        if blocking:
            print("REFUSED: %d guard(s) failed: %s"
                  % (len(set(blocking)), ", ".join(sorted(set(blocking)))), file=sys.stderr)
            return 1
        if done.returncode != 0 and not deferred:
            print("REFUSED: the gate exited %d and named no guard, so this gate will not claim it "
                  "passed" % done.returncode, file=sys.stderr)
            return 1
        if done.returncode != 0:
            print("the gate exited %d, and every guard it named is deferred above" % done.returncode)

        if args.dry_run:
            print("land: the gate passed; would push %s with message %r"
                  % (", ".join(args.paths), args.message))
            return 0

        # The push command is the lane's own, and it is handed nothing: scripts/push.sh takes an
        # optional branch and reads nothing else, so appending the message and paths to it turned
        # the message into a refspec ("invalid refspec 'HEAD:The baselines are measured...'") and
        # refused every landing that reached the push. The commit is made before this gate runs,
        # and the push sends HEAD; the message belongs to the commit, not to the push.
        push = [part.replace("{root}", ROOT) for part in conf["push"]]
        return subprocess.run(push,
                              env=dict(os.environ, **(conf.get("push_env") or {}))).returncode
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
