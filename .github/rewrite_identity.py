"""Replay this repository's branch with one author and one committer.

Runs inside GitHub Actions, where the workflow's own GITHUB_TOKEN can rewrite the branch.
Every commit keeps its tree, message and dates; only the identity changes. A commit that
repeats the previous commit's tree and message is dropped. The branch is then force-updated.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = os.environ["GITHUB_REPOSITORY"]
BRANCH = os.environ.get("BRANCH", "main")
TOKEN = os.environ["GITHUB_TOKEN"]
NAME = "Venkata Satya Samrudh Dwivedula"
EMAIL = "samrudhdwivedula12@gmail.com"


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("User-Agent", "rewrite-identity")
    req.add_header("Authorization", "Bearer " + TOKEN)
    try:
        with urllib.request.urlopen(req, timeout=60) as fh:
            return json.load(fh)
    except urllib.error.HTTPError as err:
        raise SystemExit("%s %s -> %s %s" % (method, path, err.code, err.read().decode("utf-8", "replace")[:500]))


def main():
    head = call("GET", "/repos/%s/git/ref/heads/%s" % (REPO, BRANCH))["object"]["sha"]
    commits, sha = [], head
    while sha:
        c = call("GET", "/repos/%s/git/commits/%s" % (REPO, sha))
        commits.append(c)
        sha = c["parents"][0]["sha"] if c["parents"] else None
    commits.reverse()
    print("BEFORE: %d commits on %s, head %s" % (len(commits), BRANCH, head[:7]))
    for c in commits:
        print("  %s  %-24s <%s>  %s" % (c["sha"][:7], c["author"]["name"], c["author"]["email"],
                                        c["message"].splitlines()[0][:60]))

    plan, dropped = [], []
    for c in commits:
        key = (c["tree"]["sha"], c["message"].strip())
        if plan and key == plan[-1]["key"]:
            dropped.append(c)
            continue
        plan.append({"key": key, "c": c})
    print("DROPPED %d duplicate commit(s): %s" % (len(dropped), ", ".join(c["sha"][:7] for c in dropped) or "none"))

    parent, new_head = None, None
    for item in plan:
        c = item["c"]
        created = call("POST", "/repos/%s/git/commits" % REPO, {
            "message": c["message"],
            "tree": c["tree"]["sha"],
            "parents": [parent] if parent else [],
            "author": {"name": NAME, "email": EMAIL, "date": c["author"]["date"]},
            "committer": {"name": NAME, "email": EMAIL, "date": c["committer"]["date"]},
        })
        print("  %s -> %s  %s" % (c["sha"][:7], created["sha"][:7], c["message"].splitlines()[0][:50]))
        parent = new_head = created["sha"]

    call("PATCH", "/repos/%s/git/refs/heads/%s" % (REPO, BRANCH), {"sha": new_head, "force": True})
    print("AFTER: %s now points at %s (%d commits)" % (BRANCH, new_head[:7], len(plan)))

    after = call("GET", "/repos/%s/git/commits/%s" % (REPO, new_head))
    bad = []
    sha = new_head
    while sha:
        c = call("GET", "/repos/%s/git/commits/%s" % (REPO, sha))
        if c["author"]["email"] != EMAIL or c["committer"]["email"] != EMAIL:
            bad.append(c["sha"][:7])
        sha = c["parents"][0]["sha"] if c["parents"] else None
    print("VERIFY: %d commit(s) with a foreign identity: %s" % (len(bad), ", ".join(bad) or "none"))
    print("VERIFY: head author %s <%s>, committer %s <%s>" % (
        after["author"]["name"], after["author"]["email"],
        after["committer"]["name"], after["committer"]["email"]))


if __name__ == "__main__":
    main()
