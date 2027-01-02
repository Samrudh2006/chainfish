"""Run Kit Hunter over the 29 restored kit pages, in its native directory mode.

The comparison row for Kit Hunter was measured on two sample pages, which is not what
the tool is for: it takes a directory of files and scans each against its bundled tag
files. Pointed at a directory of restored kits it gives a corpus number comparable with
the other rows.

    git clone --depth 1 https://github.com/SteveD3/kit_hunter /tmp/kit_hunter
    sed -i "s|/path/to/tag_files/|/tmp/kit_hunter/tag_files/|g" /tmp/kit_hunter/kit_hunter_2.py
    git clone --depth 1 https://github.com/btcodes101/PhishingKitAnalysis /tmp/kitrepo
    python3 eval/kit_hunter_remeasure.py --kit-hunter /tmp/kit_hunter --repo /tmp/kitrepo
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from kits_remeasure import restore  # noqa: E402
import fingerprint  # noqa: E402

OUT = os.path.join(HERE, "kit-hunter-live.json")


def parse_log(text):
    files = re.findall(r"^\|\s*File:\s*'([^']+)'", text, re.M)
    tags = re.findall(r"reported matches:\s*(\S+)", text)
    lines = [m.group(1) for m in re.finditer(r"^\|\s*Line:\s*'(.*)'\s*$", text, re.M)]
    return {"flagged_files": [os.path.basename(f) for f in files],
            "tag_files_fired": sorted(set(tags)),
            "matched_lines": lines}


def main(argv=None):
    parser = argparse.ArgumentParser(description="run Kit Hunter over the restored kits")
    parser.add_argument("--kit-hunter", required=True, help="checkout of SteveD3/kit_hunter")
    parser.add_argument("--repo", default="",
                        help="checkout of the PhishingKitAnalysis repository; not needed when "
                             "CHAINFISH_CORPUS names the pinned snapshot")
    parser.add_argument("--legit-dir", default="",
                        help="a directory of real login pages to measure the same way, so the "
                             "tool's false positives are measured on the pinned snapshot too "
                             "rather than on a corpus that has drifted since")
    args = parser.parse_args(argv)
    manifest = json.load(open(os.path.join(HERE, "corpus-manifest.json"), encoding="utf-8"))["kits"]
    work = tempfile.mkdtemp(prefix="cf-kh-")
    try:
        pages, missing = restore(manifest, args.repo, work)
        flat = os.path.join(work, "pages")
        os.makedirs(flat, exist_ok=True)
        for page in pages:
            shutil.copyfile(page["path"], os.path.join(flat, page["kit"] + "__" + os.path.basename(page["path"])))
        started = time.time()
        run = subprocess.run([sys.executable, "kit_hunter_2.py", "-d", flat],
                             cwd=args.kit_hunter, capture_output=True, text=True, timeout=900)
        seconds = round(time.time() - started, 1)
        log_path = None
        for match in re.finditer(r"(/\S+Kit_Hunter_Report_\S+\.log)", run.stdout + run.stderr):
            log_path = match.group(1)
        text = open(log_path, encoding="utf-8", errors="replace").read() if log_path else ""
        parsed = parse_log(text)
        summary = {
            "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "source": "github.com/SteveD3/kit_hunter (v2.6.5) over pages restored from eval/corpus-manifest.json",
            "method": ("kit_hunter_2.py -d on the 29 restored kit pages; a page counts as flagged when the "
                       "report lists it under 'files contain known phishing keywords'"),
            "restored": len(pages),
            "missing": missing,
            "exit_code": run.returncode,
            "seconds": seconds,
            "kits_flagged": len(parsed["flagged_files"]),
            "kits_n": len(pages),
            "tag_files_fired": parsed["tag_files_fired"],
            "matched_lines_with_a_form_action": [l.strip() for l in parsed["matched_lines"] if "action=" in l],
            "rows": parsed["flagged_files"],
        }
        if args.legit_dir and os.path.isdir(args.legit_dir):
            legit_dir = os.path.join(work, "legit")
            os.makedirs(legit_dir, exist_ok=True)
            names = sorted(n for n in os.listdir(args.legit_dir) if n.endswith(".html"))
            for name in names:
                shutil.copyfile(os.path.join(args.legit_dir, name), os.path.join(legit_dir, name))
            started = time.time()
            legit_run = subprocess.run([sys.executable, "kit_hunter_2.py", "-d", legit_dir],
                                       cwd=args.kit_hunter, capture_output=True, text=True,
                                       timeout=900)
            summary["legit_seconds"] = round(time.time() - started, 1)
            legit_log = None
            for match in re.finditer(r"(/\S+Kit_Hunter_Report_\S+\.log)", legit_run.stdout + legit_run.stderr):
                legit_log = match.group(1)
            legit_text = open(legit_log, encoding="utf-8", errors="replace").read() if legit_log else ""
            legit_parsed = parse_log(legit_text)
            summary["legit_n"] = len(names)
            summary["legit_flagged"] = len(legit_parsed["flagged_files"])
            summary["legit_rows"] = legit_parsed["flagged_files"]
            summary["legit_source"] = "the login pages in --legit-dir, the same pinned snapshot"
        json.dump(fingerprint.stamp(summary, "eval/kit_hunter_remeasure.py"),
              open(OUT, "w", encoding="utf-8"), indent=2)
        print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2))
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
