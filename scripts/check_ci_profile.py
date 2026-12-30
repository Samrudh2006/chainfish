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


def workflows() -> dict:
    """Every workflow file, by name, so a route can be checked against something that exists."""
    folder = os.path.join(check_all.ROOT, ".github", "workflows")
    out = {}
    try:
        for name in sorted(os.listdir(folder)):
            if name.endswith((".yml", ".yaml")):
                with open(os.path.join(folder, name), encoding="utf-8") as fh:
                    out[name] = fh.read()
    except OSError:
        pass
    return out


def scheduled_full_gate(files: dict) -> list:
    """Workflows that run the whole gate on a schedule, with no profile."""
    found = []
    for name, text in files.items():
        if "schedule:" in text and "check_all.py" in text and "--profile" not in text:
            found.append(name)
    return found


def problems(exclusions: dict, known: set, files: dict = None) -> list:
    out = []
    for name, entry in sorted(exclusions.items()):
        if name not in known:
            out.append("the ci profile excludes %r, which is not a guard this repository has" % name)
        if not str(entry.get("why", "")).strip():
            out.append("the exclusion for %r says nothing about why it cannot run in the build" % name)
        if not str(entry.get("route", "")).strip():
            out.append("the exclusion for %r names no route, so nothing runs it" % name)
        why = str(entry.get("why", "")).lower()
        if name in known and any(word in why for word in ("network", "fetches", "heads", "third-party")):
            # The reason has to still be true: a guard excluded for needing the network, which
            # no longer reaches one, is a standing permission covering nothing.
            source = open(os.path.join(check_all.ROOT, name), encoding="utf-8").read()
            if not any(marker in source for marker in ("urllib.request", "http.client", "socket", "requests.")):
                out.append("the exclusion for %r says it needs the network and the guard no longer "
                           "reaches one; the reason has gone stale" % name)
        if "nightly" in str(entry.get("route", "")).lower() and files is not None:
            if not scheduled_full_gate(files):
                out.append("the exclusion for %r says it runs nightly, and no workflow schedules "
                           "the full gate, so the route is a promise nothing keeps" % name)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    known = {check_all._rel(path) for path, _ in check_all.guards()}
    exclusions = check_all.ci_exclusions()
    files = workflows()

    if args.self_test:
        found = problems(exclusions, known, files)
        if found:
            print("self-test: the committed profile does not derive: %s" % "; ".join(found))
            return 1
        fake = dict(exclusions, **{"scripts/check_nothing.py": {"why": "x", "route": "y"}})
        if not problems(fake, known, files):
            print("self-test: an exclusion naming a guard that does not exist was accepted")
            return 1
        hollow = dict(exclusions, **{"scripts/check_page.py": {"why": "", "route": ""}})
        if len(problems(hollow, known, files)) < 2:
            print("self-test: an exclusion with no reason and no route was accepted")
            return 1
        stale = dict(exclusions, **{"scripts/check_page.py": {
            "why": "needs the network to a third party", "route": "nightly"}})
        if not any("gone stale" in p for p in problems(stale, known, files)):
            print("self-test: an exclusion whose guard no longer uses the network was accepted")
            return 1
        without_nightly = {k: v for k, v in files.items() if "schedule:" not in v}
        if not problems(exclusions, known, without_nightly):
            print("self-test: a nightly route with no scheduled workflow was accepted")
            return 1
        print("self-test: the profile derives; a nonexistent guard, a hollow exclusion, a stale "
              "network reason, and a nightly route with no scheduled workflow all fail")
        return 0

    found = problems(exclusions, known, files)
    if found:
        print("\n".join(found))
        return 1
    excluded = {n for n in exclusions if n in known}
    print("ci-profile: %d guards, %d excluded with a reason and a route, %d run in ci; "
          "nightly runs the full gate in %s"
          % (len(known), len(excluded), len(known) - len(excluded),
             ", ".join(scheduled_full_gate(files)) or "NO WORKFLOW"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
