"""Put the committed demo run into the console page, so a visitor sees a result at once.

The console has to load a Python runtime before it can analyse anything, which takes
seconds. Showing an empty page until then wastes the only moment a stranger gives the
page. The demo run is already measured and committed (eval/demo-run.json), so the page
carries a copy of it and renders it immediately, labelled as the published result, then
replaces it with the same page computed in the visitor's own tab.

This script writes that copy. scripts/check_published_embed.py fails when the copy and
eval/demo-run.json disagree, so the embedded numbers cannot rot.

    python3 scripts/embed_published_run.py
"""
from __future__ import annotations

import json
import os
import re
import sys
from atomic_io import atomic_text

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SOURCE = os.path.join(ROOT, "eval", "demo-run.json")
PAGE = os.path.join(ROOT, "docs", "console.html")
START = '<script id="published-run" type="application/json">'
END = "</script>"


def payload():
    with open(SOURCE, encoding="utf-8") as fh:
        data = json.load(fh)
    cases = {}
    for case in data.get("cases", []):
        cases[case["key"]] = {
            "input": case["input"],
            "page_url": case.get("page_url"),
            "verdict": case["verdict"],
            "score": case["score"],
            "sha256": case["sha256"],
            "verify": case.get("verify"),
            "verify_checks": case.get("verify_checks"),
            "findings": [{"severity": f["severity"], "title": f["title"],
                          "artefact": f.get("artefact"), "offset": f.get("offset")}
                         for f in case.get("findings", [])],
        }
    return {"generated": data.get("generated") or "", "cases": cases}


def render(block: str) -> str:
    return START + "\n" + json.dumps(block, indent=1) + "\n" + END


def main() -> int:
    block = payload()
    with open(PAGE, encoding="utf-8") as fh:
        page = fh.read()
    start = page.find(START)
    if start < 0:
        print("console: no published-run block to fill", file=sys.stderr)
        return 1
    end = page.find(END, start) + len(END)
    with atomic_text(PAGE) as fh:
        fh.write(page[:start] + render(block) + page[end:])
    print("console: published run embedded for %s" % ", ".join(sorted(block["cases"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
