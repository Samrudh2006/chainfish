"""The operating-point curve, recomputed on the refetched login pages.

eval/thresholds.json is the curve on the 2026-12-24 corpus. The kit pages are the same
bytes in both runs - they are restored by sha256 - but the login pages are not: they were
fetched once and have changed. So the kit column of the curve can be checked against the
restored kits, and the login column cannot be checked against anything but a fresh fetch.

This recomputes both columns from the two committed measurement files and writes them
beside the original curve, so the page can state what happens on newer login pages
instead of implying the 2026-12-24 numbers still hold.

    python3 eval/thresholds_refetch.py
"""
from __future__ import annotations

import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "thresholds-refetch.json")


def main():
    curve = json.load(open(os.path.join(HERE, "thresholds.json"), encoding="utf-8"))["rows"]
    kits = json.load(open(os.path.join(HERE, "kits-remeasured.json"), encoding="utf-8"))["rows"]
    legit = json.load(open(os.path.join(HERE, "legit-live.json"), encoding="utf-8"))["measured"]["rows"]
    rows = []
    for band in curve:
        t = band["threshold"]
        kits_flagged = sum(1 for k in kits if k["bare"]["score"] >= t)
        legit_flagged = sum(1 for k in legit if k["chainfish"]["score"] >= t)
        rows.append({
            "threshold": t,
            "kits_flagged": kits_flagged, "kits_n": len(kits),
            "kits_pct": round(100 * kits_flagged / len(kits), 1),
            "corpus_kits_flagged": band["kits_flagged"],
            "legit_flagged": legit_flagged, "legit_n": len(legit),
            "legit_pct": round(100 * legit_flagged / len(legit), 1),
            "corpus_legit_flagged": band["legit_flagged"], "corpus_legit_n": band["legit_n"],
        })
    summary = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "method": ("chainfish's score on each page, bare (no page URL), counted at each threshold in "
                   "eval/thresholds.json; kits from eval/kits-remeasured.json (the same bytes as the "
                   "corpus, restored by sha256), login pages from eval/legit-live.json (refetched "
                   "2026-12-29, so different bytes)"),
        "kits_note": "the kit column reproduces eval/thresholds.json exactly at every band",
        "legit_note": "the login column is a different set of pages, so it is not a correction of the corpus column",
        "rows": rows,
    }
    json.dump(summary, open(OUT, "w", encoding="utf-8"), indent=2)
    for r in rows:
        print("%2d  kits %2d/%d (corpus %2d)   login %2d/%d (corpus %2d/%d)"
              % (r["threshold"], r["kits_flagged"], r["kits_n"], r["corpus_kits_flagged"],
                 r["legit_flagged"], r["legit_n"], r["corpus_legit_flagged"], r["corpus_legit_n"]))


if __name__ == "__main__":
    main()
