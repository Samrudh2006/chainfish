#!/usr/bin/env python3
"""The page says which build it is, and a reader can check any served file against it.

One published record, docs/build.json, in the shared shape: `commit`, `generated`, `files`. A
reader gets the sha from the line the page renders, fetches any path from the files map, and
`curl -s https://samrudh2006.github.io/chainfish/index.html | sha256sum` has to equal what the
record says. No clone, no tool, no trust in this repository's own reporting.

The rules this file exists to keep:

* `commit` names the commit whose files the record describes, and the record lands ALONE, in its
  own commit, on top of the change it names. That is the shape the hub can check: the diff between
  the named commit and the deployed head is the record file and nothing else. Landing the change
  and the record in one commit cannot satisfy it - the diff then carries the page - and neither can
  naming "the last commit that changed a page", because on a landing that changes a page that names
  a commit two changes back. Both were tried here on 2027-01-01 and both failed the diff test.
* A landing is therefore two commits: the change, then the record naming it. Judged at the tip the
  pair is consistent; the change commit on its own is not, by construction, which is why the record
  commit is pushed in the same push.
* The hash is of the bytes exactly as served. A normalised hash - CRLF folded, whitespace
  stripped - is worse than no hash: a reader who checks it gets a false negative and learns to
  distrust the record rather than the normalisation.

The field is `commit`, not `generated_from_commit`. Every lane's record is read by the same hub
job, and one lane spelling the same fact differently is not wrong today and becomes wrong the
moment anything reads them all: the standard is soc-suite docs/land-gate-handoff.md at 54ba4f7,
which measured six key names in use for one fact. `generated` is UTC ISO-8601, the moment the
record was written, and `files` maps every served path to the sha256 of the bytes served.

The page carries no `<meta name="build">` tag any more. It carried one until 2027-01-01, and that
tag is why the record could not land alone: every rewrite of the record also rewrote the tag, so
the record commit's diff always contained the page. The rendered line in the footer, read from this
record by docs/build.js, says the same thing to a reader and does not have to move with the record.

    python3 scripts/build_stamp.py --write    # rewrite docs/build.json from HEAD
    python3 scripts/build_stamp.py --check    # fail when the record disagrees with the tree
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from atomic_io import atomic_text  # noqa: E402  (a published file is written atomically or not at all)
import quiet_git  # noqa: E402  (the environment every git command runs with)

quiet_git.install()

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "index.html")
STAMP = os.path.join(ROOT, "docs", "build.json")
RECORD_PATH = "docs/build.json"


def use_root(root: str) -> None:
    """Point this checker at another checkout, the way a test points it at a temp repository."""
    global ROOT, PAGE, STAMP
    ROOT = root
    PAGE = os.path.join(root, "docs", "index.html")
    STAMP = os.path.join(root, "docs", "build.json")


def git(*args: str) -> str:
    return subprocess.run(["git"] + list(args), cwd=ROOT, capture_output=True, text=True).stdout


def head() -> str:
    return git("rev-parse", "HEAD").strip()


def is_shallow() -> bool:
    return git("rev-parse", "--is-shallow-repository").strip() == "true"


def exists(sha: str) -> bool:
    return subprocess.run(["git", "cat-file", "-e", sha + "^{commit}"], cwd=ROOT,
                          capture_output=True).returncode == 0


def is_ancestor(sha: str) -> bool:
    return subprocess.run(["git", "merge-base", "--is-ancestor", sha, "HEAD"], cwd=ROOT,
                          capture_output=True).returncode == 0


def changed_since(sha: str) -> list:
    """Every path that differs between a commit and the working tree.

    The working tree, not HEAD: before the record commit exists the record is uncommitted, and
    this is the same comparison the hub makes once it is.
    """
    return sorted(line for line in git("diff", "--name-only", sha).splitlines() if line.strip())


def uncommitted() -> list:
    out = []
    for line in git("status", "--porcelain").splitlines():
        if line.strip():
            out.append(line[3:].strip().strip('"'))
    return out


def blobs_at(sha: str) -> dict:
    """The served files as they exist in one commit, to the sha256 of their bytes.

    A record carries a label and digests, and every comparison between the digests and a working
    tree can agree while the label is false: a record written before the change it names was
    committed hashes one tree and names another. This reads the tree the label points at, which is
    the only comparison that asks whether the label is true.
    """
    data = subprocess.run(["git", "archive", "--format=tar", sha, "docs"], cwd=ROOT,
                          capture_output=True, env=quiet_git.env())
    if data.returncode != 0:
        return {}
    out = {}
    with tarfile.open(fileobj=io.BytesIO(data.stdout)) as archive:
        for member in archive.getmembers():
            if not member.isfile() or member.name == RECORD_PATH:
                continue
            handle = archive.extractfile(member)
            if handle is not None:
                out[member.name] = hashlib.sha256(handle.read()).hexdigest()
    return out


def served_files() -> dict:
    """Every served path under docs/, to the sha256 of its bytes, except this record itself.

    The record cannot hash itself. Everything else is in, including the fonts, the images and
    the engine the console loads, because a reader checking "which build is this" wants the
    files that actually served, not a chosen few.
    """
    out = {}
    for dirpath, _dirnames, names in os.walk(os.path.join(ROOT, "docs")):
        for name in sorted(names):
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, ROOT).replace(os.sep, "/")
            if rel == RECORD_PATH:
                continue
            with open(full, "rb") as fh:
                out[rel] = hashlib.sha256(fh.read()).hexdigest()
    return out


MEANS = ("the commit whose files this record describes: the record lands in its own commit on top "
         "of it, so the diff between this commit and the build is the record file alone, which is "
         "what a reader can check without trusting this repository")


def stamp() -> dict:
    """The record for the landing that is about to be made, naming HEAD."""
    commit = head()
    return {"commit": commit, "short": commit[:9],
            "generated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "files": served_files(), "page": "docs/index.html", "means": MEANS}


def write() -> int:
    record = stamp()
    with atomic_text(STAMP) as fh:
        json.dump(record, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print("recorded %s, %d files hashed, page sha256 %s - commit this file alone"
          % (record["short"], len(record["files"]), record["files"]["docs/index.html"][:12]))
    return 0


def check() -> int:
    problems = []
    try:
        with open(STAMP, encoding="utf-8") as fh:
            record = json.load(fh)
    except (OSError, ValueError) as exc:
        print("FAIL  docs/build.json is missing or unreadable (%s): run "
              "python3 scripts/build_stamp.py --write" % exc, file=sys.stderr)
        return 1
    # The field is `commit` now. This refusal is the reverse of the one that stood here until
    # 2027-01-01: the shared standard settled on one spelling for every lane.
    if "generated_from_commit" in record:
        print("FAIL  docs/build.json still carries the old field name \"generated_from_commit\": "
              "the field is \"commit\" now, the shared spelling every lane's record uses. Run "
              "python3 scripts/build_stamp.py --write", file=sys.stderr)
        return 1

    named = str(record.get("commit", ""))
    # While a change is uncommitted the record is stale by construction: the page has moved and the
    # record has not, because it is rewritten after the change lands. That is the only state where
    # a stale record is not a fault, and it is what lets the gate run on the change commit itself.
    # The tip is judged strictly: once the change is committed and the record is the only thing
    # left, the diff rule below is the whole answer.
    pending = sorted(set(uncommitted()) - {RECORD_PATH})
    pending = sorted(set(uncommitted()) - {RECORD_PATH})
    pre_change = bool(pending)
    if not re.fullmatch(r"[0-9a-f]{40}", named):
        problems.append("the commit field is %r: it must be the full 40-hex sha of the commit "
                        "these files were generated from" % named)
    generated = str(record.get("generated", ""))
    try:
        when = datetime.datetime.fromisoformat(generated.replace("Z", "+00:00"))
        if when.utcoffset() != datetime.timedelta(0):
            problems.append("generated %r is not UTC" % generated)
    except ValueError:
        problems.append("generated %r is not an ISO-8601 timestamp" % generated)
    files = record.get("files")
    if pre_change:
        # The allowance is "the record is rewritten after this lands", and it covers exactly the files
        # that are about to land - not everything the tree differs from the named commit by. Measured
        # 2027-01-02: any pending file at all used to switch the whole comparison off, so one untracked
        # test in the tree reported a page that had been edited and committed as "stale by design" and
        # the guard exited 0. A file no uncommitted change explains is a fault even mid-landing.
        unexplained = sorted(set(changed_since(named)) - set(pending) - {RECORD_PATH})
        if unexplained:
            problems.append("the tree differs from %s by %d file(s) no uncommitted change explains "
                            "(%s): the record must land alone, in its own commit, on top of the "
                            "change it names"
                            % (named[:9], len(unexplained), ", ".join(unexplained[:5])))
    elif not isinstance(files, dict) or not files:
        problems.append("the record carries no files map: a reader cannot check any file against "
                        "the build it claims to be")
    else:
        served = served_files()
        missing = sorted(set(served) - set(files))
        extra = sorted(set(files) - set(served))
        wrong = sorted(path for path in set(served) & set(files) if files[path] != served[path])
        if missing:
            problems.append("the files map does not list %d served file(s), %s first: a record "
                            "that names a subset is a claim about the files it chose"
                            % (len(missing), missing[0]))
        if extra:
            problems.append("the files map lists %d file(s) that are not served, %s first"
                            % (len(extra), extra[0]))
        if wrong:
            problems.append("%s hashes to %s and the record says %s: the record is stale, run "
                            "python3 scripts/build_stamp.py --write"
                            % (wrong[0], served[wrong[0]][:12], str(files[wrong[0]])[:12]))
    if isinstance(files, dict) and files and re.fullmatch(r"[0-9a-f]{40}", named) and exists(named):
        at_commit = blobs_at(named)
        if at_commit:
            label_wrong = sorted(path for path in files
                                 if path in at_commit and files[path] != at_commit[path])
            absent = sorted(path for path in files if path not in at_commit)
            if label_wrong:
                problems.append(
                    "%s hashes to %s at %s and the record says %s: the record names one commit and "
                    "hashes another's bytes" % (label_wrong[0], at_commit[label_wrong[0]][:12],
                                                named[:9], str(files[label_wrong[0]])[:12]))
            if absent:
                problems.append("%s is in the record and not in %s, so the label names a commit "
                                "that does not carry it" % (absent[0], named[:9]))
    if record.get("page") != "docs/index.html":
        problems.append("the record names page %r and the page this checks is docs/index.html"
                        % record.get("page"))
    if not str(record.get("means", "")).strip():
        problems.append("the record carries no \"means\" sentence saying what the commit field is")
    if record.get("short") != named[:9]:
        problems.append("short %r is not the first nine characters of %r"
                        % (record.get("short"), named))

    position = ""
    if pre_change:
        position = ("stale by design: %d uncommitted file(s) are about to land, and the record is "
                    "rewritten afterwards, alone" % len(pending))
    elif re.fullmatch(r"[0-9a-f]{40}", named):
        if not exists(named):
            # Three answers, never two: present, absent because this clone is shallow, absent in a
            # full clone. A checker that cannot tell the middle one from the last reports a good
            # record as broken every time it runs in CI.
            if is_shallow():
                print("note  commit %s is not in this shallow clone, so the position cannot be "
                      "checked here (fetch-depth: 0 answers it)" % named[:9])
                for problem in problems:
                    print("FAIL  %s" % problem, file=sys.stderr)
                return 1 if problems else 0
            problems.append("the record names %s and this clone, which is not shallow, does not "
                            "have that commit" % named[:9])
        elif not is_ancestor(named):
            problems.append("the record names %s, which is not an ancestor of HEAD %s"
                            % (named[:9], head()[:9]))
        else:
            diff = changed_since(named)
            if diff == [RECORD_PATH]:
                position = "landing alone on top of %s, which is the shape a hub can check" % named[:9]
            else:
                problems.append(
                    "the record names %s and the tree differs from it by %d file(s) (%s): the "
                    "record must land alone, in its own commit, on top of the change it names"
                    % (named[:9], len(diff), ", ".join(diff[:3])))

    for problem in problems:
        print("FAIL  %s" % problem, file=sys.stderr)
    if problems:
        return 1
    print("build record: %s, %d files hashed, %s" % (record["short"], len(files or {}), position))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="rewrite docs/build.json from HEAD")
    parser.add_argument("--check", action="store_true", help="fail when the record disagrees")
    parser.add_argument("--root", default=ROOT, help="the repository to check (a test uses a temp one)")
    args = parser.parse_args(argv)
    use_root(args.root)
    if args.write:
        return write()
    return check()


if __name__ == "__main__":
    sys.exit(main())
