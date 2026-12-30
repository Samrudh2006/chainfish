#!/usr/bin/env python3
"""The ci profile must run every guard it does not exclude, and name what it excludes.

A profile with a silent exclusion list is worse than no profile: it prints a pass over a set
nobody can see. So every exclusion names the guard, why it cannot run in the build, and the
route it runs by instead, and an exclusion naming a guard this repository does not have fails -
an exclusion that names nothing excludes nothing.

    python3 scripts/check_ci_profile.py
    python3 scripts/check_ci_profile.py --self-test
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import check_all  # noqa: E402


def problems(exclusions: dict, known: set) -> list:
    out = []
    for name, entry in sorted(exclusions.items()):
        if name not in known:
            out.append("the ci profile excludes %r, which is not a guard this repository has" % name)
        if not str(entry.get("why", "")).strip():
            out.append("the exclusion for %r says nothing about why it cannot run in the build" % name)
        if not str(entry.get("route", "")).strip():
            out.append("the exclusion for %r names no route, so nothing runs it" % name)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    known = {os.path.relpath(path, check_all.ROOT) for path, _ in check_all.guards()}
    exclusions = check_all.ci_exclusions()

    if args.self_test:
        found = problems(exclusions, known)
        if found:
            print("self-test: the committed profile does not derive: %s" % "; ".join(found))
            return 1
        fake = dict(exclusions, **{"scripts/check_nothing.py": {"why": "x", "route": "y"}})
        if not problems(fake, known):
            print("self-test: an exclusion naming a guard that does not exist was accepted")
            return 1
        hollow = dict(exclusions, **{"scripts/check_page.py": {"why": "", "route": ""}})
        if len(problems(hollow, known)) < 2:
            print("self-test: an exclusion with no reason and no route was accepted")
            return 1
        print("self-test: the profile derives, and a nonexistent guard or a hollow exclusion fails")
        return 0

    found = problems(exclusions, known)
    if found:
        print("\n".join(found))
        return 1
    excluded = {n for n in exclusions if n in known}
    print("ci-profile: %d guards, %d excluded with a reason and a route, %d run in ci"
          % (len(known), len(excluded), len(known) - len(excluded)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
