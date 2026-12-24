#!/usr/bin/env python3
"""The page's harvest numbers must be the ones the committed eval produces.

Chainfish's page states how many kits and how many legitimate pages it caught an
endpoint in, with and without the URL evidence. Those four counts come from
eval/results.json; this check compares them, so the page cannot drift from the
file it reports.

Usage:
    python scripts/check_page.py
"""

from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "index.html")
RESULTS = os.path.join(ROOT, "eval", "results.json")


def main() -> int:
    with open(PAGE, encoding="utf-8") as fh:
        page = fh.read()
    with open(RESULTS) as fh:
        results = json.load(fh)

    kits = results["kits"]
    legit = results["legit"]
    kits_url = results["kits_with_url"]
    legit_url = results["legit_with_url"]

    wanted = [
        ("kits with the harvest path, bare", "%d of %d" % (kits["chainfish_harvest_detected"], kits["n"])),
        ("kits with the harvest path, with URL", "%d of %d" % (kits_url["chainfish_harvest_detected"], kits_url["n"])),
        ("legitimate pages flagged, bare", "%d of %d" % (legit["chainfish_flagged"], legit["n"])),
        ("legitimate pages flagged, with URL", "%d of %d" % (legit_url["chainfish_flagged"], legit_url["n"])),
    ]

    problems = [name + ": the eval produces %r and the page does not show it" % rendered
                for name, rendered in wanted if rendered not in page]

    if problems:
        for problem in problems:
            print("page check: " + problem, file=sys.stderr)
        return 1
    print("page numbers match the committed eval (%d checks)" % len(wanted))
    return 0


if __name__ == "__main__":
    sys.exit(main())
