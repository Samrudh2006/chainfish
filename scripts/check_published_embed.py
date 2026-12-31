"""The console's published result is the committed demo run, or the build fails.

The console renders a verdict before its Python runtime loads, from a copy of
eval/demo-run.json embedded in the page. A copy that is not checked is a stale number
waiting to happen - the same fault as the run card that said 81/100 for weeks. This
compares the two and fails on any difference, so the copy can only be what the
measurement says.

    python3 scripts/embed_published_run.py     # after re-running eval/demo_run.py
"""
from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "console.html")
BLOCK = re.compile(r'<script id="published-run" type="application/json">(.*?)</script>', re.S)


def embedded():
    with open(PAGE, encoding="utf-8") as fh:
        page = fh.read()
    found = BLOCK.search(page)
    if not found:
        return None
    return json.loads(found.group(1))


def main() -> int:
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import embed_published_run as embed

    block = embedded()
    if block is None:
        print("FAIL  the console carries no published-run block", file=sys.stderr)
        return 1
    expected = embed.payload()
    cases = expected["cases"]
    if not cases:
        # Zero is a failure, not a pass: a comparison over nothing prints exactly like a
        # comparison that agreed, and the difference is the whole value of the check.
        print("FAIL  eval/demo-run.json carries no cases, so nothing was compared and this is "
              "not a pass", file=sys.stderr)
        return 1
    problems = []
    if block.get("cases", {}).keys() != expected["cases"].keys():
        problems.append("the embedded cases are %s and the demo run has %s"
                        % (sorted(block.get("cases", {})), sorted(expected["cases"])))
    for key, want in expected["cases"].items():
        have = block.get("cases", {}).get(key, {})
        for field in ("verdict", "score", "sha256", "verify", "verify_checks", "input", "page_url"):
            if have.get(field) != want.get(field):
                problems.append("%s: embedded %s is %r, eval/demo-run.json says %r"
                                % (key, field, have.get(field), want.get(field)))
        if len(have.get("findings", [])) != len(want["findings"]):
            problems.append("%s: embedded %d findings, the demo run has %d"
                            % (key, len(have.get("findings", [])), len(want["findings"])))
    if problems:
        for problem in problems:
            print("FAIL  %s" % problem, file=sys.stderr)
        print("\nRun scripts/embed_published_run.py after re-running eval/demo_run.py.", file=sys.stderr)
        return 1
    print("published result: %d case(s) compared, the console's copy matches "
          "eval/demo-run.json for %s" % (len(cases), ", ".join(sorted(cases))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
