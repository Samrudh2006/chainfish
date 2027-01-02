"""How long one analysis takes, on a sample, on the largest kit, and on a 1 MB page.

The page says nothing about speed, and a visitor deciding whether to paste a page into a
tab is asking exactly that. These are wall-clock numbers from this machine, recorded with
the corpus they were measured on so the claim is checkable rather than felt.

The 1 MB page is a real kit with its own bytes padded inside an HTML comment, so the
parser still walks a page rather than a blob of noise.

    python3 eval/timing.py
    python3 eval/timing.py --kit-repo /tmp/kitrepo   # restore the kit corpus first
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import run as harness  # noqa: E402
from kits_remeasure import restore  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fingerprint  # noqa: E402

OUT = os.path.join(HERE, "timing.json")


def measure(path, runs):
    times = []
    for _ in range(runs):
        started = time.perf_counter()
        harness.run_chainfish(path)
        times.append((time.perf_counter() - started) * 1000)
    return {"min_ms": round(min(times), 1), "median_ms": round(statistics.median(times), 1),
            "max_ms": round(max(times), 1), "runs": runs, "bytes": os.path.getsize(path)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--kit-repo", default=None, help="checkout of the PhishingKitAnalysis repository")
    parser.add_argument("--runs", type=int, default=7)
    args = parser.parse_args(argv)
    rows = {}
    for name in ("office365-demo.html", "legit-login-demo.html"):
        rows[name] = measure(os.path.join(ROOT, "samples", name), args.runs)
    if args.kit_repo:
        manifest = json.load(open(os.path.join(HERE, "corpus-manifest.json"), encoding="utf-8"))["kits"]
        work = tempfile.mkdtemp(prefix="cf-timing-")
        try:
            pages, _missing = restore(manifest, args.kit_repo, work)
            biggest = max(pages, key=lambda p: os.path.getsize(p["path"]))
            rows["largest kit (%s)" % biggest["kit"]] = measure(biggest["path"], args.runs)
            data = open(biggest["path"], "rb").read()
            pad = b"<!--" + b"x" * (1024 * 1024 - len(data) - 8) + b"-->"
            big = os.path.join(work, "one-megabyte.html")
            with open(big, "wb") as fh:
                fh.write(data + pad)
            rows["1 MB page"] = measure(big, args.runs)
        finally:
            import shutil
            shutil.rmtree(work, ignore_errors=True)
    summary = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "method": ("eval/run.py's run_chainfish, which is the same call the CLI makes: read the bytes, "
                   "hash them into a case, analyse, score, seal and verify the pack"),
        "machine": "one Linux container, Python 3, no GPU; wall clock, best and median of %d runs" % args.runs,
        "rows": rows,
    }
    json.dump(fingerprint.stamp(summary, "eval/timing.py"),
              open(OUT, "w", encoding="utf-8"), indent=2)
    for name, row in rows.items():
        print("%-40s %6d B  min %7.1f ms  median %7.1f ms" % (name, row["bytes"], row["min_ms"], row["median_ms"]))


if __name__ == "__main__":
    main()
