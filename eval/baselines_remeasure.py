"""Re-run the two detection baselines over the kit corpus, restored by sha256.

eval/baselines.json holds the phishkit-analyzer and password-grep figures from the run
at 65f969a, because that run could not import phishkit. The kit corpus is not committed,
so those figures have been unrepeatable from this repository alone: the row cited a file
rather than a measurement anyone could redo.

This restores the 29 kit pages from the same public release eval/kits_remeasure.py uses,
pinned by the same sha256s, and runs both baselines over exactly those bytes with the
functions eval/run.py defines - the same PASSWORD regex, the same score >= 30 rule - so
the numbers in docs/COMPARISON.md come from a run a reader can repeat.

The 41 login pages are not restored here: they were fetched once each from Tranco top-800
domains and their bytes change, so their half of each row stays the 2026-12-24 figure and
says so.

    git clone --depth 1 https://github.com/btcodes101/PhishingKitAnalysis /tmp/kitrepo
    PYTHONPATH=/path/to/phishkit-analyzer python3 eval/baselines_remeasure.py --repo /tmp/kitrepo
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import run as harness  # noqa: E402
from kits_remeasure import restore  # noqa: E402

OUT = os.path.join(HERE, "baselines-kits-live.json")


def main(argv=None):
    parser = argparse.ArgumentParser(description="re-run the baselines on the restored kits")
    parser.add_argument("--repo", required=True, help="checkout of the PhishingKitAnalysis repository")
    args = parser.parse_args(argv)
    manifest = json.load(open(os.path.join(HERE, "corpus-manifest.json"), encoding="utf-8"))["kits"]
    work = tempfile.mkdtemp(prefix="cf-baselines-")
    try:
        pages, missing = restore(manifest, args.repo, work)
        rows = []
        for page in pages:
            rows.append({
                "kit": page["kit"],
                "sha256": page["sha256"],
                "password_grep": harness.run_password_grep(page["path"]),
                "phishkit": harness.run_phishkit(page["path"]),
            })
    finally:
        shutil.rmtree(work, ignore_errors=True)
    phishkit_rows = [r for r in rows if "error" not in r["phishkit"]]
    summary = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": ("github.com/btcodes101/PhishingKitAnalysis (APWG eCrime 2022 leaky kits), "
                   "pages pinned by sha256 in eval/corpus-manifest.json"),
        "method": ("eval/run.py's run_password_grep and run_phishkit on each restored page; "
                   "password-grep flags on the PASSWORD regex, phishkit-analyzer on score >= 30"),
        "restored": len(pages),
        "missing": missing,
        "password_grep_flagged": sum(1 for r in rows if r["password_grep"]["flagged"]),
        "phishkit_flagged": sum(1 for r in phishkit_rows if r["phishkit"]["flagged"]),
        "phishkit_errors": len(rows) - len(phishkit_rows),
        "n": len(rows),
        "legit_note": ("the 41 login pages are not restored here; their figures stay the "
                       "2026-12-24 run recorded in eval/baselines.json"),
        "rows": rows,
    }
    json.dump(summary, open(OUT, "w", encoding="utf-8"), indent=2)
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2))


if __name__ == "__main__":
    main()
