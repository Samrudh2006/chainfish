"""The summary in eval/results.json is the count of its own rows, or the build fails.

Re-measuring the kit corpus updated the summary counts and left the per-file rows
from the earlier run: results.json then said 10 detected while its own 29 rows said
9, and eval/thresholds.py - which derives the published curve from those rows -
printed a different number from the summary on the same page. A measurement file
that disagrees with itself is worse than a stale one, because either half can be
quoted.

    python3 scripts/check_results_consistency.py
"""
from __future__ import annotations

import collections
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.path.join(ROOT, "eval", "results.json")


def detected(row, key="chainfish"):
    case = row.get(key) or {}
    return case.get("verdict") in ("malicious", "suspicious") and bool(case.get("harvest_form"))


def main() -> int:
    with open(RESULTS, encoding="utf-8") as fh:
        results = json.load(fh)
    problems = []

    kit_rows = results.get("kit_rows", [])
    legit_rows = results.get("legit_rows", [])
    checks = [
        ("kits", "chainfish_harvest_detected", sum(1 for r in kit_rows if detected(r)), "kit_rows"),
        ("kits", "chainfish_verify_pass", sum(1 for r in kit_rows if (r.get("chainfish") or {}).get("verify_ok")), "kit_rows"),
        ("kits_with_url", "chainfish_harvest_detected",
         sum(1 for r in kit_rows if detected(r, "chainfish_with_url")), "kit_rows"),
        ("kits_with_url", "chainfish_verify_pass",
         sum(1 for r in kit_rows if (r.get("chainfish_with_url") or {}).get("verify_ok")), "kit_rows"),
        ("legit", "chainfish_flagged",
         sum(1 for r in legit_rows if (r.get("chainfish") or {}).get("verdict") in ("malicious", "suspicious")), "legit_rows"),
        ("legit_with_url", "chainfish_flagged",
         sum(1 for r in legit_rows if (r.get("chainfish_with_url") or {}).get("verdict") in ("malicious", "suspicious")), "legit_rows"),
    ]
    for block, field, computed, source in checks:
        stated = results.get(block, {}).get(field)
        if stated is None:
            continue
        if stated != computed:
            problems.append("%s.%s says %s and its own %s give %s"
                            % (block, field, stated, source, computed))
    for block, rows in (("kits", kit_rows), ("legit", legit_rows)):
        stated_n = results.get(block, {}).get("n")
        if stated_n is not None and stated_n != len(rows):
            problems.append("%s.n says %s and there are %d rows" % (block, stated_n, len(rows)))

    # The rows must be the sample the manifest pins: a re-measurement that adds or drops
    # a file leaves a row no count refers to, or a count with no row behind it.
    manifest_path = os.path.join(ROOT, "eval", "corpus-manifest.json")
    if os.path.exists(manifest_path):
        with open(manifest_path, encoding="utf-8") as fh:
            manifest = json.load(fh)
        for block, rows in (("kits", kit_rows), ("legit", legit_rows)):
            pinned = {entry["sha256"] for entry in manifest.get(block, [])}
            present = {row["sha256"] for row in rows}
            for sha in sorted(present - pinned):
                problems.append("%s has a row for %s that the manifest does not pin" % (block, sha[:12]))
            for sha in sorted(pinned - present):
                problems.append("%s pins %s and no row measured it" % (block, sha[:12]))

    # A duplicate byte sequence is allowed only when the file says so: two hosts serving
    # the same page is a real observation, but it must not be a silent double count.
    for block, rows in (("kits", kit_rows), ("legit", legit_rows)):
        counts = collections.Counter(row["sha256"] for row in rows)
        declared = {d["sha256"] for d in results.get(block, {}).get("duplicate_byte_sets", [])}
        for sha, times in counts.items():
            if times > 1 and sha not in declared:
                problems.append("%s counts %s %d times and does not declare it as a duplicate byte set"
                                % (block, sha[:12], times))
        stated_distinct = results.get(block, {}).get("distinct_sha256")
        if stated_distinct is not None and stated_distinct != len(counts):
            problems.append("%s.distinct_sha256 says %s and the rows hold %d distinct byte sequences"
                            % (block, stated_distinct, len(counts)))

    # Every row has to carry what the counts are derived from, or a count can be right
    # because the rows are empty rather than because the pages were measured.
    for row in kit_rows + legit_rows:
        for key in ("chainfish", "chainfish_with_url"):
            case = row.get(key)
            if not isinstance(case, dict) or "verdict" not in case or "score" not in case:
                problems.append("%s has no %s verdict/score, so no count can be derived from it"
                                % (row.get("kit") or row.get("host") or row["sha256"][:12], key))

    # The derived curve must be the curve these rows produce.
    thresholds_path = os.path.join(ROOT, "eval", "thresholds.json")
    if os.path.exists(thresholds_path):
        with open(thresholds_path, encoding="utf-8") as fh:
            committed = json.load(fh).get("rows", [])
        for entry in committed:
            threshold = entry["threshold"]
            kits_flagged = sum(1 for r in kit_rows if (r.get("chainfish") or {}).get("score", -1) >= threshold)
            legit_flagged = sum(1 for r in legit_rows if (r.get("chainfish") or {}).get("score", -1) >= threshold)
            if entry.get("kits_flagged") != kits_flagged:
                problems.append("thresholds.json says %d kits at %d and the rows give %d"
                                % (entry.get("kits_flagged"), threshold, kits_flagged))
            if entry.get("legit_flagged") != legit_flagged:
                problems.append("thresholds.json says %d login pages at %d and the rows give %d"
                                % (entry.get("legit_flagged"), threshold, legit_flagged))

    if problems:
        for problem in problems:
            print("FAIL  %s" % problem, file=sys.stderr)
        print("\nRe-run the measurement that produces the rows, then update the summary from it.",
              file=sys.stderr)
        return 1
    print("results.json agrees with itself: %d kit rows and %d login rows produce every stated count"
          % (len(kit_rows), len(legit_rows)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
