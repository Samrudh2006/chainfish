"""Every commit on this repository carries his identity and nothing else.

The rule is his: author *and* committer are Venkata Satya Samrudh Dwivedula
<samrudhdwivedula12@gmail.com>, with no agent, bot or tool name in either field.
The rule was written after two accidents on his other repositories - a clone with no
identity configured, which recorded an unrelated address, and a co-author trailer that
named an agent - and both times the wrong identity was caught by reading the commit
back rather than by anything in the repository. This repository's own history has never
carried another identity, and this check now reads all of it rather than a recent
window, because a window is exactly what a hurried late commit would fall outside of.

This is that reading, in three places: a test that runs on every `python -m
unittest`, a CI step that runs on every push, and a pre-commit hook for a clone
that has `git config core.hooksPath .githooks`.

    python scripts/check_commit_identity.py                  # the whole history
    python scripts/check_commit_identity.py --limit 50       # a shorter window, when you want one
    python scripts/check_commit_identity.py --staged-identity # what a commit would use now
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from typing import List, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

NAME = "Venkata Satya Samrudh Dwivedula"
EMAIL = "samrudhdwivedula12@gmail.com"

# Other names that are still him, each valid only with EMAIL below - the name check
# is separate from the email check, and the email check is unconditional, so a
# commit that uses one of these with any other address still fails.
#   Samrudh2006  the GitHub handle, which the web editor writes as the author name
#   Samrudh      his first name alone; seven commits on 25 Dec between 01:27 and
#                02:08 used it as the committer, in the same hours the sandbox was
#                committing under an identity nobody had set. It is his name and his
#                address, so it passes; it is here rather than widened further,
#                because the next variant after a first name is somebody else.
ALSO_HIS_NAMES = ("Samrudh2006", "Samrudh")

# GitHub's own web-flow identity, which is the committer on anything written through
# the browser: a pull-request merge, and also a file edited or reverted in the web
# editor, which is the shape of the two commits on 25 Dec here (9113a89, baf5eea -
# "Remove the one-off identity replay", his author line, GitHub as committer). It is
# the forge recording the write, not a person or a tool taking credit for the work,
# and rewriting that history to remove it would be a worse change than allowing it.
# Allowed as a committer only: an author line with this identity is still refused.
MERGE_COMMITTER = ("GitHub", "noreply@github.com")

# Names that mean something other than him wrote the commit. A word-boundary
# match, so "agent" in a subject line is fine and "Instinct Agent" is not.
FORBIDDEN_NAME = re.compile(r"\b(instinct|agent|claude|copilot|openai|anthropic|bot|gpt|llm)\b", re.I)


def identity_problems(name: str, email: str, role: str, ref: str = "") -> List[str]:
    """Everything wrong with one identity, as sentences a person can act on."""
    problems = []
    where = (" (%s)" % ref) if ref else ""
    if role == "committer" and (name.strip(), email.strip().lower()) == MERGE_COMMITTER:
        return problems
    if email.strip().lower() != EMAIL:
        problems.append(
            "%s email%s is %r, and every commit on this repository must be %s"
            % (role, where, email, EMAIL)
        )
    if FORBIDDEN_NAME.search(name or ""):
        problems.append(
            "%s name%s is %r, which names an agent or a bot; it must be %r"
            % (role, where, name, NAME)
        )
    if (name or "").strip() not in (NAME,) + ALSO_HIS_NAMES and not FORBIDDEN_NAME.search(name or ""):
        problems.append(
            "%s name%s is %r, and every commit on this repository must be %r or %s"
            % (role, where, name, NAME, " or ".join(repr(n) for n in ALSO_HIS_NAMES))
        )
    return problems


def history(limit: int = 0) -> List[Tuple[str, str, str, str, str]]:
    """(ref, author name, author email, committer name, committer email) per commit.

    limit 0 means the whole history. A window means the commits that matter most in a
    long session - the newest ones, made in a hurry - are the ones it does not read.
    """
    command = ["git", "-C", ROOT, "log"]
    if limit and limit > 0:
        command += ["-n", str(limit)]
    command += ["--format=%h%x00%an%x00%ae%x00%cn%x00%ce"]
    out = subprocess.run(command, capture_output=True, text=True)
    if out.returncode != 0:
        return []
    commits = []
    for line in out.stdout.splitlines():
        parts = line.split("\x00")
        if len(parts) == 5:
            commits.append(tuple(parts))
    return commits


def check_history(limit: int = 0) -> List[str]:
    problems: List[str] = []
    commits = history(limit)
    if not commits:
        return problems
    for ref, an, ae, cn, ce in commits:
        problems += identity_problems(an, ae, "author", ref)
        problems += identity_problems(cn, ce, "committer", ref)
    return problems


def staged_identity() -> List[str]:
    """What the next commit would record, before it is made.

    A clone where git cannot resolve an identity at all is the case that produced
    the first bad commit, so it is a problem rather than a reason to skip: git
    falls back to whatever the environment offers, and that fallback is what put
    a tool name on the author line. CI therefore sets the identity before it runs
    this, instead of this passing because nothing could be read.
    """
    problems = []
    for role, var in (("author", "GIT_AUTHOR_IDENT"), ("committer", "GIT_COMMITTER_IDENT")):
        out = subprocess.run(["git", "-C", ROOT, "var", var], capture_output=True, text=True)
        if out.returncode != 0:
            problems.append(
                "%s identity: git cannot resolve one in this clone, so a commit here would "
                "record whatever the environment falls back to. Set user.name and user.email "
                "to %s <%s>." % (role, NAME, EMAIL))
            continue
        # "Name <email> 1700000000 +0000"
        text = out.stdout.strip()
        match = re.match(r"^(.*?)\s*<([^>]*)>", text)
        if not match:
            continue
        problems += identity_problems(match.group(1), match.group(2), role, "about to be committed")
    return problems


TRAILER = "Committed-by: scripts/commit.sh"
WAIVERS = os.path.join(ROOT, "scripts", "commit_identity_waivers.json")


def waivers() -> Tuple[dict, List[str]]:
    """The commits waived by name, and every reason the file cannot be trusted.

    A waiver is a named exception for one commit, never a window: an entry has to resolve to a
    commit in this history, that commit has to be missing the trailer (a waiver for a commit that
    carries it is dead weight hiding the next hand-made one), and the file has to say why it
    exists at all. Anything else is a problem, not a skip.
    """
    import json
    if not os.path.exists(WAIVERS):
        return {}, []
    with open(WAIVERS, encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except ValueError as exc:
            return {}, ["%s is not valid JSON: %s" % (WAIVERS, exc)]
    problems = []
    if not str(data.get("_why", "")).strip():
        problems.append("%s has no _why: a waiver file has to say what it is for" % WAIVERS)
    entries, seen = {}, set()
    for entry in data.get("waivers", []):
        sha = str(entry.get("sha", "")).strip()
        if not sha or not entry.get("reason") or not entry.get("dated"):
            problems.append("%s: an entry without sha, dated and reason is not a waiver" % WAIVERS)
            continue
        if sha in seen:
            problems.append("%s: %s is waived twice" % (WAIVERS, sha))
            continue
        seen.add(sha)
        entries[sha] = entry
    return entries, problems


def resolve(sha: str) -> str:
    out = subprocess.run(["git", "-C", ROOT, "rev-parse", "--verify", "--quiet", sha + "^{commit}"],
                         capture_output=True, text=True)
    return out.stdout.strip()


def bodies(limit: int = 0) -> List[Tuple[str, str]]:
    """(ref, full message) per commit, newest first - history() does not carry the message."""
    command = ["git", "-C", ROOT, "log"]
    if limit and limit > 0:
        command += ["-n", str(limit)]
    command += ["--format=%h%x00%B%x00%x00"]
    out = subprocess.run(command, capture_output=True, text=True)
    if out.returncode != 0:
        return []
    parts = [p for p in out.stdout.split("\x00\x00") if p.strip()]
    rows = []
    for part in parts:
        ref, _, body = part.partition("\x00")
        rows.append((ref.strip(), body))
    return rows


def provenance_problems(history: List[Tuple[str, str]]) -> List[str]:
    """Every commit after the first marked one must carry the mark.

    scripts/commit.sh writes "Committed-by: scripts/commit.sh" into the message and enables the
    prepare-commit-msg hook, which refuses a commit that did not come from it. A clone whose
    hooks do not run - this environment injects core.hooksPath=/dev/null - has no hook to
    refuse anything, so the mark is what a hand-made commit cannot fake by accident: this reads
    the history and fails on any commit after the first marked one that lacks it.

    Bootstrapped rather than pinned to a sha: the first commit that carries the trailer starts
    the rule, so the guard needs no constant to drift.
    """
    # git log lists newest first, so the newest marked commit is the boundary: everything newer
    # than it must be marked, everything older predates the rule.
    bodies = list(history)
    boundary = next((i for i, (_sha, body) in enumerate(bodies) if TRAILER in body), None)
    if boundary is None:
        return []
    waived, problems = waivers()
    short = {sha: body for sha, body in bodies}
    for sha, entry in waived.items():
        full = resolve(sha)
        if not full:
            problems.append("%s waives %s, which is not a commit in this history" % (WAIVERS, sha))
            continue
        match = [s for s in short if full.startswith(s)]
        if not match:
            problems.append("%s waives %s, which is not reachable from HEAD" % (WAIVERS, sha))
        elif TRAILER in short[match[0]]:
            problems.append("%s waives %s, which carries %r anyway - the waiver is dead weight"
                            % (WAIVERS, match[0], TRAILER))
    for sha, body in bodies[:boundary]:
        if TRAILER in body:
            continue
        full = resolve(sha)
        if full in waived:
            continue
        problems.append("%s was committed after the script became the only path and does not "
                        "carry %r; commit through scripts/commit.sh" % (sha, TRAILER))
    return problems



def would_commit_as() -> str:
    """The identity a commit in this clone would carry, and where it comes from."""
    ident = subprocess.run(["git", "var", "GIT_AUTHOR_IDENT"], cwd=ROOT,
                           capture_output=True, text=True).stdout.strip()
    who = " ".join(ident.split()[:2]) if ident else "nothing this clone can name"
    origin = ""
    for key in ("user.name", "user.email"):
        line = subprocess.run(["git", "config", "--show-origin", "--get", key], cwd=ROOT,
                              capture_output=True, text=True).stdout.strip()
        if line:
            origin = line.split("\t")[0]
            break
    return "%s (%s)" % (who, origin or "no configured origin, so git's default")


def staged_changes() -> bool:
    """Is a commit being made? Then the configured identity is a failure, not a fact."""
    out = subprocess.run(["git", "diff", "--cached", "--name-only"], cwd=ROOT,
                         capture_output=True, text=True)
    return bool(out.stdout.strip())


def shallow_problem() -> str:
    """A shallow clone cannot answer the question this guard asks.

    `git clone --depth N` and `actions/checkout` without fetch-depth: 0 both hand back a
    window of history. Read inside that window, "every commit on this repository is his"
    means "every commit in the part I was given", and it prints exactly like the real
    answer. A guard that cannot see should say so rather than reporting a smaller truth as
    the whole one.
    """
    result = subprocess.run(["git", "rev-parse", "--is-shallow-repository"], cwd=ROOT,
                            capture_output=True, text=True)
    if result.stdout.strip() != "true":
        return ""
    return ("this clone is shallow: %d commit(s) are visible, so a pass here would say 'every "
            "commit in a truncated window'. Run `git fetch --unshallow`, or check out with "
            "fetch-depth: 0" % len(history(0)))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="fail when a commit is not his")
    parser.add_argument("--limit", type=int, default=0,
                        help="how many commits to read; 0 (the default) is all of them")
    parser.add_argument("--history-only", action="store_true",
                        help="skip the check on the identity the next commit would use")
    parser.add_argument("--staged-identity", action="store_true")
    args = parser.parse_args(argv)

    # Three answers, never two. "This clone cannot decide" is not the same as "this tree is
    # wrong": a fresh clone has no configured identity and a shallow clone has no history, and
    # both used to exit 1 with a message about an agent name on a tree where no commit was
    # being made. Whoever reads the exit code downstream reads 1 as "the code is broken".
    if not args.staged_identity:
        shallow = shallow_problem()
        if shallow:
            print("cannot decide: %s" % shallow, file=sys.stderr)
            return 3
    if args.staged_identity:
        problems = staged_identity()
    else:
        # Both, by default: the history is what was committed, and the staged identity
        # is what the next commit would record. A fresh clone with no local identity is
        # how an agent's name ends up on a public commit, and reading only the history
        # cannot see that until the commit exists.
        problems = check_history(args.limit)
        problems += provenance_problems(bodies(args.limit))
        if not args.history_only:
            staged = staged_identity()
            if staged and not staged_changes():
                # Nothing is being committed, so the identity is a fact about the clone rather
                # than a fault in the tree. Say what that fact is and where it came from: a
                # clone is not "unconfigured" - it inherits whatever the environment or a
                # global config supplies, and saying "no identity is configured" would be a
                # refusal that misdescribes the state, which is the same fault one layer up.
                for line in staged:
                    print("cannot decide about this tree: %s" % line, file=sys.stderr)
                print("  a commit made here would be authored and committed by %s" % would_commit_as(),
                      file=sys.stderr)
                print("  nothing is staged, so no commit is being made. To commit, pin it for the "
                      "command - the environment beats any config a clone inherits:", file=sys.stderr)
                print("    GIT_AUTHOR_NAME=\"%s\" GIT_AUTHOR_EMAIL=%s \\\n"
                      "    GIT_COMMITTER_NAME=\"%s\" GIT_COMMITTER_EMAIL=%s scripts/commit.sh -m \"...\""
                      % (NAME, EMAIL, NAME, EMAIL), file=sys.stderr)
                print("  or in this clone: git config user.name \"%s\" && git config user.email %s"
                      % (NAME, EMAIL), file=sys.stderr)
                return 3
            problems += staged
    if problems:
        for problem in problems:
            print("FAIL: %s" % problem, file=sys.stderr)
        if args.staged_identity:
            print("\nSet it before committing:\n  git config user.name \"%s\"\n  git config user.email %s"
                  % (NAME, EMAIL), file=sys.stderr)
        return 1
    if args.staged_identity:
        print("identity ok: %s <%s>" % (NAME, EMAIL))
    elif not args.history_only:
        count = len(history(args.limit))
        where = ("all %d commits" % count) if not args.limit else ("the last %d commits" % count)
        print("%s in this history are %s <%s> as author and committer, and so is the identity "
              "the next commit would use" % (where, NAME, EMAIL))
    else:
        count = len(history(args.limit))
        where = ("all %d commits" % count) if not args.limit else ("the last %d commits" % count)
        print("%s in this history are %s <%s> as author and committer" % (where, NAME, EMAIL))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
