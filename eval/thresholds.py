"""The threshold sweep on the bare-file run, derived instead of typed.

The facts page prints a table of kits and login pages flagged at four score
thresholds. Those rows were typed by hand, which means they could drift from the
run they claim to report. eval/results.json carries the per-file score for every
sample, so the table is a function of it: this script recomputes it and writes
eval/thresholds.json, which the page guard then checks the page against.

    python3 eval/thresholds.py
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fingerprint  # noqa: E402  (what produced this record, written into it)

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results.json")
OUT = os.path.join(HERE, "thresholds.json")
THRESHOLDS = (15, 25, 40, 55)


def main() -> int:
    with open(RESULTS, encoding="utf-8") as fh:
        results = json.load(fh)
    kits = [int(row["chainfish"]["score"]) for row in results["kit_rows"]]
    legit = [int(row["chainfish"]["score"]) for row in results["legit_rows"]]
    rows = []
    for threshold in THRESHOLDS:
        kits_flagged = sum(1 for score in kits if score >= threshold)
        legit_flagged = sum(1 for score in legit if score >= threshold)
        rows.append({
            "threshold": threshold,
            "kits_flagged": kits_flagged,
            "kits_n": len(kits),
            "kits_pct": round(100 * kits_flagged / len(kits), 1),
            "legit_flagged": legit_flagged,
            "legit_n": len(legit),
            "legit_pct": round(100 * legit_flagged / len(legit), 1),
        })
    payload = {"source": "eval/results.json (per-file chainfish.score, bare-file run)",
               "rows": rows}
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(fingerprint.stamp(payload, "eval/thresholds.py"), fh, indent=2)
        fh.write("\n")
    for row in rows:
        print("%2d  kits %d/%d (%.1f%%)  login %d/%d (%.1f%%)" % (
            row["threshold"], row["kits_flagged"], row["kits_n"], row["kits_pct"],
            row["legit_flagged"], row["legit_n"], row["legit_pct"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
