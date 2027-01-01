#!/usr/bin/env python3
"""Does every record a page quotes say what produced it, and is that still true?

Ten of the fourteen measurement records the pages quote carried no fingerprint at all: a number on
a page with nothing saying which script, which chainfish, which engine made it. That is a claim
about a tool that may no longer exist, and no other guard here can see it - check_page proves the
number matches a record, and the record itself may describe an engine from three weeks ago.

Each quoted record must carry `measured_by` (script, chainfish version, engine sha256) matching the
tree as it stands. A record that predates the fingerprint is listed in UNRECORDED with the reason it
has not been regenerated; that list is a debt, not a permission, so a listed record that gains a
valid fingerprint fails until it is removed from the list.

    python3 scripts/check_record_fingerprints.py

Exit 0 every quoted record is fingerprinted and current, 1 a record is stale or unfingerprinted,
3 there is no record to read at all.
"""

from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "eval"))
import fingerprint  # noqa: E402

# The records a served page quotes, and the script that writes each one.
QUOTED = {
    "eval/results.json": "eval/run.py",
    "eval/corpus-manifest.json": "eval/run.py",
    "eval/custody.json": "eval/custody.py",
    "eval/baselines.json": "eval/baselines_remeasure.py",
    "eval/demo-run.json": "eval/demo_run.py",
    "eval/phreshphish.json": "eval/phreshphish.py",
    "eval/thresholds.json": "eval/thresholds.py",
    "eval/thresholds-refetch.json": "eval/thresholds_refetch.py",
    "eval/timing.json": "eval/timing.py",
    "eval/timing-browser.json": "eval/timing_browser.py",
}

# Records measured before the fingerprint existed, with the reason each has not been regenerated.
# Every entry is a debt: the guard fails if one of these gains a fingerprint and stays listed.
UNRECORDED = {
    "eval/custody.json": "regenerating it writes a new measurement; not re-run since the fingerprint landed",
    "eval/baselines.json": "phishkit-analyzer is not installed in this environment, so a re-run would record errors rather than the baseline",
    "eval/demo-run.json": "regenerating it writes a new measurement; not re-run since the fingerprint landed",
    "eval/phreshphish.json": "needs the PhreshPhish corpus, which is not in this environment",
    "eval/thresholds-refetch.json": "needs the refetched login corpus, which is not in this environment",
    "eval/timing.json": "a wall-clock measurement; re-running it on this machine would change the numbers the page quotes",
    "eval/timing-browser.json": "a browser wall-clock measurement; same reason as timing.json",
}


def main() -> int:
    want = {"chainfish": fingerprint.version(), "engine_sha256": fingerprint.engine_sha256()}
    problems = []
    read = 0
    for path, script in sorted(QUOTED.items()):
        full = os.path.join(ROOT, path)
        try:
            with open(full, encoding="utf-8") as fh:
                record = json.load(fh)
        except (OSError, ValueError) as exc:
            problems.append("%s is missing or unreadable (%s)" % (path, exc))
            continue
        read += 1
        measured = record.get("measured_by")
        if not measured:
            if path in UNRECORDED:
                continue
            problems.append("%s carries no measured_by, so nothing says what produced it" % path)
            continue
        if path in UNRECORDED:
            problems.append("%s carries a fingerprint now, so remove it from UNRECORDED" % path)
            continue
        if measured.get("script") != script:
            problems.append("%s says it was produced by %r and %s is the script that writes it"
                            % (path, measured.get("script"), script))
        for key, value in want.items():
            if measured.get(key) != value:
                problems.append("%s says %s %s and the tree is %s: the record describes a tool that "
                                "is not this one, so regenerate it"
                                % (path, key, str(measured.get(key))[:12], value[:12]))
    if not read:
        print("NOTHING TO CHECK: none of the quoted records exist", file=sys.stderr)
        return 3
    for problem in problems:
        print("FAIL  %s" % problem, file=sys.stderr)
    if problems:
        return 1
    stamped = len(QUOTED) - len(UNRECORDED)
    print("record fingerprints: %d of %d quoted records carry the engine they measured; %d are "
          "listed as debt with a reason" % (stamped, len(QUOTED), len(UNRECORDED)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
