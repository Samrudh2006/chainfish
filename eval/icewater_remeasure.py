"""Match the Icewater ruleset against the same bytes the other rows use.

The comparison row for Icewater used to say 200 of its 16,432 rule files were compiled,
because compiling the rest was assumed to be a longer measurement than the row had had.
It is not: yara-python compiles the whole set in about a second. This compiles every
rule file, matches the two sample pages and the 29 kit pages restored by sha256, and
writes what fired.

    git clone --depth 1 https://github.com/SupportIntelligence/Icewater /tmp/icewater
    git clone --depth 1 https://github.com/btcodes101/PhishingKitAnalysis /tmp/kitrepo
    python3 eval/icewater_remeasure.py --rules /tmp/icewater --repo /tmp/kitrepo
"""
from __future__ import annotations

import argparse
import glob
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

from kits_remeasure import restore  # noqa: E402
import fingerprint  # noqa: E402

OUT = os.path.join(HERE, "icewater-live.json")


def main(argv=None):
    parser = argparse.ArgumentParser(description="match Icewater against the corpus")
    parser.add_argument("--rules", required=True, help="checkout of the Icewater repository")
    parser.add_argument("--repo", default="",
                        help="checkout of the PhishingKitAnalysis repository; not needed when "
                             "CHAINFISH_CORPUS names the pinned snapshot")
    parser.add_argument("--legit-dir", default=None,
                        help="directory of refetched login pages (eval/legit_refetch.py) to measure false positives on")
    args = parser.parse_args(argv)
    import yara

    files = sorted(glob.glob(os.path.join(args.rules, "**", "*.yar"), recursive=True) +
                   glob.glob(os.path.join(args.rules, "**", "*.yara"), recursive=True))
    started = time.time()
    rules = yara.compile(filepaths={str(i): f for i, f in enumerate(files)})
    compile_seconds = round(time.time() - started, 1)
    rule_count = sum(1 for _ in rules)

    samples = [os.path.join(ROOT, "samples", name)
               for name in ("office365-demo.html", "legit-login-demo.html")]
    manifest = json.load(open(os.path.join(HERE, "corpus-manifest.json"), encoding="utf-8"))["kits"]
    work = tempfile.mkdtemp(prefix="cf-icewater-")
    try:
        pages, missing = restore(manifest, args.repo, work)
        targets = [("sample", s, None) for s in samples if os.path.exists(s)]
        targets += [("kit", p["path"], p["kit"]) for p in pages]
        rows = []
        for kind, path, kit in targets:
            try:
                hits = [m.rule for m in rules.match(path, timeout=60)]
            except Exception as exc:  # a match timeout is a result, not a crash
                rows.append({"kind": kind, "kit": kit, "path": os.path.basename(path),
                             "error": str(exc)[:120]})
                continue
            rows.append({"kind": kind, "kit": kit, "path": os.path.basename(path), "hits": hits})
    finally:
        shutil.rmtree(work, ignore_errors=True)

    legit_rows = []
    if args.legit_dir and os.path.isdir(args.legit_dir):
        for name in sorted(os.listdir(args.legit_dir)):
            if not name.endswith(".html"):
                continue
            path = os.path.join(args.legit_dir, name)
            try:
                hits = [m.rule for m in rules.match(path, timeout=60)]
            except Exception as exc:
                legit_rows.append({"page": name, "error": str(exc)[:120]})
                continue
            legit_rows.append({"page": name, "hits": hits})
    kits = [r for r in rows if r["kind"] == "kit" and "error" not in r]
    summary = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": "github.com/SupportIntelligence/Icewater rules; pages from eval/corpus-manifest.json",
        "method": ("yara.compile over every .yar/.yara in the checkout, then rules.match on each page; "
                   "a page is flagged when at least one rule matches"),
        "rule_files": len(files),
        "rules_compiled": rule_count,
        "compile_seconds": compile_seconds,
        "kits_flagged": sum(1 for r in kits if r.get("hits")),
        "kits_n": len(kits),
        "samples": [r for r in rows if r["kind"] == "sample"],
        "legit_n": len(legit_rows),
        "legit_flagged": sum(1 for r in legit_rows if r.get("hits")),
        "legit_rows": legit_rows,
        "missing": missing,
        "rows": rows,
    }
    json.dump(fingerprint.stamp(summary, "eval/icewater_remeasure.py"),
              open(OUT, "w", encoding="utf-8"), indent=2)
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2))


if __name__ == "__main__":
    main()
