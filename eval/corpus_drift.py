#!/usr/bin/env python3
"""How far the corpus on disk has drifted from the snapshot the published numbers came from.

The corpus is not in this repository: the kits come from a published leaky-kits release and the
login pages were fetched once each from the Tranco top 800 on 24 December 2026. That makes the
snapshot a fact to be checked rather than a note in a file - `eval/run.py` refuses to measure over
anything else, because a re-run over drifted pages changes the numbers and fails nothing, and the
difference reaches a page that says its numbers are measured.

This writes the drift itself as a record, so the sentence on the facts page is a measurement and
not a recollection.

    python3 eval/corpus_drift.py            # write eval/corpus-drift.json
    python3 eval/corpus_drift.py --check    # fail when the record no longer matches the disk
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time

OUT = os.path.dirname(os.path.abspath(__file__))
MANIFEST = os.path.join(OUT, "corpus-manifest.json")
RECORD = os.path.join(OUT, "corpus-drift.json")
SNAPSHOT = "2026-12-24"


def measure() -> dict:
    with open(MANIFEST, encoding="utf-8") as fh:
        manifest = json.load(fh)
    halves = {}
    for half, root in (("kits", "/workspace/corpus/kitx"), ("legit", "/workspace/corpus/legit")):
        rows = manifest.get(half) or []
        missing = changed = 0
        seen = set()
        for row in rows:
            path = row.get("path", "")
            seen.add(path)
            if not os.path.exists(path):
                missing += 1
                continue
            with open(path, "rb") as fh:
                if hashlib.sha256(fh.read()).hexdigest() != row.get("sha256"):
                    changed += 1
        extra = 0
        if os.path.isdir(root):
            extra = sum(1 for name in os.listdir(root)
                        if os.path.isfile(os.path.join(root, name))
                        and os.path.join(root, name) not in seen)
        on_disk = sum(1 for row in rows if os.path.exists(row.get("path", ""))) + extra
        halves[half] = {"in_snapshot": len(rows), "missing": missing, "changed": changed,
                        "identical": len(rows) - missing - changed,
                        "on_disk_and_not_in_snapshot": extra, "files_on_disk": on_disk}
    record = {
        "snapshot": SNAPSHOT,
        "measured": time.strftime("%Y-%m-%d", time.gmtime()),
        # The page states the year in prose ("measured on 1 January 2027"), and a number on a page
        # has to come from a record, so the year is a field here rather than a string to be parsed.
        "measured_year": int(time.strftime("%Y", time.gmtime())),
        "kits": halves["kits"],
        "legit": halves["legit"],
        "method": ("each page named in eval/corpus-manifest.json, hashed and compared with the hash "
                   "the manifest records for it; a page on disk that the manifest does not name is "
                   "counted too"),
        "means": ("the corpus is a dated snapshot that is not in this repository, so a clone cannot "
                  "re-derive the published numbers from its own files; eval/run.py refuses to "
                  "measure over a corpus that does not match the manifest"),
    }
    return record


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail when the record is stale")
    args = parser.parse_args(argv)
    fresh = measure()
    if args.check:
        try:
            with open(RECORD, encoding="utf-8") as fh:
                committed = json.load(fh)
        except (OSError, ValueError) as exc:
            print("FAIL  eval/corpus-drift.json is missing or unreadable (%s): run "
                  "python3 eval/corpus_drift.py" % exc, file=sys.stderr)
            return 1
        problems = [half for half in ("kits", "legit") if committed.get(half) != fresh[half]]
        if problems:
            print("FAIL  eval/corpus-drift.json disagrees with the disk for %s: %s and the disk says "
                  "%s" % (", ".join(problems), committed.get(problems[0]), fresh[problems[0]]),
                  file=sys.stderr)
            return 1
        print("corpus drift: kits %d of %d identical, legit %d of %d identical"
              % (fresh["kits"]["identical"], fresh["kits"]["in_snapshot"],
                 fresh["legit"]["identical"], fresh["legit"]["in_snapshot"]))
        return 0
    with open(RECORD, "w", encoding="utf-8") as fh:
        json.dump(fresh, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print("wrote eval/corpus-drift.json: kits %d of %d identical, legit %d of %d identical "
          "(%d missing, %d changed)"
          % (fresh["kits"]["identical"], fresh["kits"]["in_snapshot"],
             fresh["legit"]["identical"], fresh["legit"]["in_snapshot"],
             fresh["legit"]["missing"], fresh["legit"]["changed"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
