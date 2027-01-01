"""Run the analyser on the two sample pages the console ships, and record the result.

The run card on the page and the console's dropdown both claim what these samples score.
This script produces the file that claim is checked against, so the numbers on the page
come from a run rather than from a person typing them.

    python3 eval/demo_run.py
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from chainfish import cli, verify  # noqa: E402

CASES = [
    {"key": "malicious", "input": "samples/office365-demo.html",
     "page_url": "https://login-office365.example/"},
    {"key": "legit", "input": "samples/legit-login-demo.html",
     "page_url": "https://github.com/login"},
]


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fingerprint  # noqa: E402

def run_case(case):
    case_dir = tempfile.mkdtemp(prefix="chainfish-demo-")
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(["analyze", case["input"], "--page-url", case["page_url"],
                             "--out", case_dir])
        if code != 0:
            raise SystemExit("analyser exited %d on %s" % (code, case["input"]))
        with open(os.path.join(case_dir, "report.json"), encoding="utf-8") as fh:
            report = json.load(fh)
        analysis = report["analysis"]
        ok, lines = verify.verify_case(case_dir)
        return {
            "key": case["key"],
            "input": case["input"],
            "page_url": case["page_url"],
            "verdict": analysis["verdict"],
            "score": analysis["score"],
            "artefacts": len(report["artefacts"]),
            "sha256": report["artefacts"][0]["sha256"],
            "findings": [
                {"severity": f["severity"], "title": f["title"],
                 "artefact": (f["evidence"][0]["artefact"] if f["evidence"] else None),
                 "offset": (f["evidence"][0]["offset"] if f["evidence"] else None)}
                for f in sorted(analysis["findings"], key=lambda x: -x["severity"])
            ],
            "harvest_targets": [
                {"method": t["method"], "action": t["action_resolved"],
                 "cross_origin": t["cross_origin"]}
                for t in analysis["harvest_targets"]
            ],
            "verify": "PASS" if ok else "FAIL",
            "verify_checks": len(lines),
        }
    finally:
        shutil.rmtree(case_dir, ignore_errors=True)


def main():
    out = {"tool": "chainfish",
           "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "cases": [run_case(c) for c in CASES]}
    path = os.path.join(ROOT, "eval", "demo-run.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(fingerprint.stamp(out, "eval/demo_run.py"), fh, indent=2, sort_keys=True)
        fh.write("\n")
    for c in out["cases"]:
        print("%-10s %-22s %3d/100  %d findings  verify %s"
              % (c["key"], c["verdict"], c["score"], len(c["findings"]), c["verify"]))
    print("wrote %s" % os.path.relpath(path, ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
