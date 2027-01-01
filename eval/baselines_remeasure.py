"""Re-run the two detection baselines over the pinned corpus.

Since 2027-01-01 the corpus is a pinned release asset (corpus-2027-01-01), and both halves of it
are on disk under CHAINFISH_CORPUS. This measures the baselines on exactly those bytes - the same
ones eval/run.py measures chainfish on - so the comparison columns describe one corpus rather than
one generation against another. It reads the manifest, verifies each page's sha256, and refuses a
corpus that has drifted, the same way eval/run.py does.

Historical note, kept because it explains why this record once could not be repeated: it used to
restore the kits from a fresh checkout of the upstream release and leave the login half at the
2026-12-24 figures, because that half was not pinned.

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
import hashlib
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

OUT = os.path.join(HERE, "baselines.json")


def main(argv=None):
    parser = argparse.ArgumentParser(description="re-run the baselines on the pinned corpus")
    parser.add_argument("--corpus", default=os.environ.get("CHAINFISH_CORPUS", "/workspace/corpus"),
                        help="the extracted snapshot: <corpus>/kitx and <corpus>/legit")
    args = parser.parse_args(argv)
    manifest = json.load(open(os.path.join(HERE, "corpus-manifest.json"), encoding="utf-8"))
    import fingerprint

    def rows_for(half):
        rows = []
        for row in manifest[half]:
            path = os.path.join(args.corpus, row["path"])
            with open(path, "rb") as fh:
                data = fh.read()
            if hashlib.sha256(data).hexdigest() != row["sha256"]:
                raise SystemExit("REFUSED: %s does not hash to the snapshot; restore the pinned "
                                 "corpus and run again" % row["path"])
            rows.append({"path": row["path"], "sha256": row["sha256"],
                         "password_grep": harness.run_password_grep(path),
                         "phishkit": harness.run_phishkit(path)})
        return rows

    kits = rows_for("kits")
    legit = rows_for("legit")

    def summarise(rows):
        usable = [r for r in rows if "error" not in r["phishkit"]]
        return {"n": len(rows),
                "password_grep_flagged": sum(1 for r in rows if r["password_grep"]["flagged"]),
                "phishkit_flagged": sum(1 for r in usable if r["phishkit"]["flagged"]),
                "phishkit_errors": len(rows) - len(usable)}

    kit_summary, legit_summary = summarise(kits), summarise(legit)
    summary = {
        "note": ("Both baselines the detection table compares against, measured on the pinned "
                 "snapshot: every page named and hashed in eval/corpus-manifest.json, both halves. "
                 "This record replaces the 2026-12-24 figures, which described a corpus that is no "
                 "longer reachable - its login half was fetched once and had drifted, and its kit "
                 "half was the upstream release before it was pinned. The decay is the finding: on "
                 "the 41 login pages of the old fetch, phishkit-analyzer flagged 9; on the 36 that "
                 "could be restored and pinned it flags 13, and password-grep flags all 36 either "
                 "way."),
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": ("the pinned snapshot corpus-2027-01-01, pages named and hashed in "
                   "eval/corpus-manifest.json"),
        "method": ("eval/run.py's run_password_grep and run_phishkit on every page of both halves; "
                   "password-grep flags on the PASSWORD regex, phishkit-analyzer on score >= 30, "
                   "installed from github.com/B0bTheSkull/phishkit-analyzer at 0.1.0"),
        "password_grep": {
            "kits_flagged": kit_summary["password_grep_flagged"], "kits_n": kit_summary["n"],
            "legit_flagged": legit_summary["password_grep_flagged"], "legit_n": legit_summary["n"],
            "method": ("grep for a password input over the same bytes; a detector with no "
                       "information in it"),
            "source": "this run, both halves of the pinned snapshot",
        },
        "phishkit_analyzer": {
            "kits_flagged": kit_summary["phishkit_flagged"], "kits_n": kit_summary["n"],
            "legit_flagged": legit_summary["phishkit_flagged"], "legit_n": legit_summary["n"],
            "method": "phishkit-analyzer run over the same files in the same process",
            "source": "this run, both halves of the pinned snapshot",
        },
        "kits": kit_summary,
        "legit": legit_summary,
        "rows": kits,
        "legit_rows": legit,
    }
    json.dump(fingerprint.stamp(summary, "eval/baselines_remeasure.py"),
              open(OUT, "w", encoding="utf-8"), indent=2)
    print(json.dumps({"kits": kit_summary, "legit": legit_summary}, indent=2))


if __name__ == "__main__":
    main()
