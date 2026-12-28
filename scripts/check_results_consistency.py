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
