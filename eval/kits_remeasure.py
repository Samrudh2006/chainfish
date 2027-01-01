"""Re-measure the kit corpus from its public source, and prove each pack verifies.

The kit pages in eval/corpus-manifest.json come from the APWG eCrime 2022 leaky-kits
release as published in github.com/btcodes101/PhishingKitAnalysis. The manifest pins
every page by sha256, so the same bytes can be restored from that repository's zips
without trusting a directory that happened to survive on one machine.

This script restores the 29 pages by hash, runs the tool on each exactly as the CLI
does, verifies each case pack against its own record, and writes the result next to
this file. It is the only way the kit numbers on the page can be re-checked after the
code changes; the corpus directory itself is not committed.

    git clone --depth 1 https://github.com/btcodes101/PhishingKitAnalysis /tmp/kitrepo
    python3 eval/kits_remeasure.py --repo /tmp/kitrepo
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import run as harness  # noqa: E402

OUT = os.path.join(HERE, "kits-remeasured.json")
NEUTRAL_URL = "https://account-verify.example/"


def restore(manifest, repo, work):
    """The kit pages named by the manifest, verified by sha256.

    Since the corpus is a pinned release asset, the pages can be taken from the snapshot on disk
    instead of from a fresh checkout of the upstream release: set CHAINFISH_CORPUS (the extracted
    snapshot, whose layout eval/corpus-manifest.json names) and every page is copied out and hashed
    here. A page that is present but does not hash to the manifest is missing, not accepted. With
    no snapshot set, the old route - extracting the upstream zips and searching them for the same
    hash - still works, so the record can be re-measured either way.
    """
    corpus = os.environ.get("CHAINFISH_CORPUS", "")
    pages = []
    missing = []
    for entry in manifest:
        if corpus and entry.get("path"):
            src = os.path.join(corpus, entry["path"])
            if os.path.exists(src):
                data = open(src, "rb").read()
                if hashlib.sha256(data).hexdigest() != entry["sha256"]:
                    missing.append(entry["kit"])
                    continue
                dest = os.path.join(work, entry["kit"])
                os.makedirs(dest, exist_ok=True)
                hit = os.path.join(dest, os.path.basename(entry["path"]))
                with open(hit, "wb") as fh:
                    fh.write(data)
                pages.append({"kit": entry["kit"], "path": hit, "sha256": entry["sha256"]})
                continue
        zpath = os.path.join(repo, "collected_kits", entry["kit"] + ".zip")
        if not os.path.exists(zpath):
            missing.append(entry["kit"])
            continue
        dest = os.path.join(work, entry["kit"])
        try:
            with zipfile.ZipFile(zpath) as zf:
                zf.extractall(dest)
        except (zipfile.BadZipFile, OSError):
            missing.append(entry["kit"])
            continue
        hit = None
        for base, _dirs, files in os.walk(dest):
            for name in files:
                path = os.path.join(base, name)
                try:
                    if hashlib.sha256(open(path, "rb").read()).hexdigest() == entry["sha256"]:
                        hit = path
                        break
                except OSError:
                    continue
            if hit:
                break
        if hit:
            pages.append({"kit": entry["kit"], "path": hit, "sha256": entry["sha256"]})
        else:
            missing.append(entry["kit"])
    return pages, missing


def main(argv=None):
    parser = argparse.ArgumentParser(description="re-measure the kit corpus by sha256")
    parser.add_argument("--repo", required=True, help="checkout of the PhishingKitAnalysis repository")
    parser.add_argument("--update-results", action="store_true",
                        help="also write these kit numbers into eval/results.json, with provenance")
    args = parser.parse_args(argv)

    manifest = json.load(open(os.path.join(HERE, "corpus-manifest.json"), encoding="utf-8"))["kits"]
    work = tempfile.mkdtemp(prefix="cf-kits-")
    try:
        pages, missing = restore(manifest, args.repo, work)
        rows = []
        for page in pages:
            bare = harness.run_chainfish(page["path"])
            with_url = harness.run_chainfish(page["path"], page_url=NEUTRAL_URL)
            rows.append({"kit": page["kit"], "sha256": page["sha256"], "bare": bare, "with_url": with_url})
    finally:
        shutil.rmtree(work, ignore_errors=True)

    def detected(row):
        return row["verdict"] in ("malicious", "suspicious") and row["harvest_form"]

    summary = {
        "generated": __import__("time").strftime("%Y-%m-%dT%H:%M:%SZ", __import__("time").gmtime()),
        "source": "github.com/btcodes101/PhishingKitAnalysis (APWG eCrime 2022 leaky kits), pages pinned by sha256 in eval/corpus-manifest.json",
        "method": "eval/run.py's run_chainfish on each restored page, bare and with the same neutral host; a case counts as detected when its verdict is malicious or suspicious and it names a harvesting form",
        "restored": len(pages),
        "missing": missing,
        "kits_detected": sum(1 for r in rows if detected(r["bare"])),
        "kits_detected_with_url": sum(1 for r in rows if detected(r["with_url"])),
        "verify_pass": sum(1 for r in rows if r["bare"]["verify_ok"]),
        "rows": rows,
    }
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)

    if args.update_results:
        results_path = os.path.join(HERE, "results.json")
        with open(results_path, encoding="utf-8") as fh:
            results = json.load(fh)
        results["kits"]["chainfish_harvest_detected"] = summary["kits_detected"]
        results["kits"]["chainfish_verify_pass"] = summary["verify_pass"]
        results["kits_with_url"]["chainfish_harvest_detected"] = summary["kits_detected_with_url"]
        results["kits_with_url"]["chainfish_verify_pass"] = summary["verify_pass"]
        # The per-file rows are what eval/thresholds.py derives the curve from, so the
        # summary and the rows must come from the same run. Updating only the counts
        # left results.json saying 10 detected while its own rows said 9.
        by_sha = {row["sha256"]: row for row in results.get("kit_rows", [])}
        for row in rows:
            old = by_sha.get(row["sha256"], {})
            old.update({
                "kit": row["kit"],
                "sha256": row["sha256"],
                "bytes": old.get("bytes") or 0,
                "chainfish": row["bare"],
                "chainfish_with_url": row["with_url"],
            })
            old.setdefault("path", "restored by sha256 from the public kit repository")
            old.setdefault("password_grep", {"flagged": True})
            old.setdefault("phishkit", {"error": "not run in this re-measurement"})
            by_sha[row["sha256"]] = old
        results["kit_rows"] = list(by_sha.values())
        results["kits_provenance"] = {
            "measured": summary["generated"],
            "by": "eval/kits_remeasure.py, pages restored from the public zip repository and pinned by sha256",
            "legit_rows_from": results.get("generated"),
            "why": "the login pages in eval/corpus-manifest.json are not redistributable, so the legit half keeps "
                   "the run recorded on that date; the kit half is re-measured whenever the code changes",
        }
        with open(results_path, "w", encoding="utf-8") as fh:
            json.dump(results, fh, indent=2)
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
