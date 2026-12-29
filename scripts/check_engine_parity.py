#!/usr/bin/env python3
"""The committed engine-parity record must show the two engines agreeing.

The console tells a visitor that its verdict is one this repository measured. That holds
only while the engine copied into docs/engine and the engine the CLI runs agree, and
eval/engine_parity.py is what checks it by driving the console. This guard keeps the record
honest between runs: a parity file that shows a disagreement, or no pages at all, fails.

    python3 scripts/check_engine_parity.py
    python3 scripts/check_engine_parity.py --self-test
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECORD = os.path.join(ROOT, "eval", "engine-parity.json")
CONSOLE = os.path.join(ROOT, "docs", "console.html")


def problems(path: str) -> list:
    try:
        data = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return ["eval/engine-parity.json is missing or unreadable: %s" % exc]
    rows = data.get("rows") or []
    out = []
    if not rows:
        return ["eval/engine-parity.json records no pages, so it proves nothing"]
    for row in rows:
        if not row.get("agree"):
            out.append("%s: cli %s %s, tab %s %s"
                       % (row.get("page"), row.get("cli_verdict"), row.get("cli_score"),
                          row.get("tab_verdict"), row.get("tab_score")))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)
    if args.self_test:
        data = json.load(open(RECORD, encoding="utf-8"))
        data["rows"][0]["agree"] = False
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump(data, fh)
            broken = fh.name
        try:
            found = problems(broken)
        finally:
            os.unlink(broken)
        if not found:
            print("FAIL: a disagreement in the record passed", file=sys.stderr)
            return 1
        print("ok   a recorded disagreement was rejected")
        return 0
    found = problems(RECORD)
    for line in found:
        print("FAIL: " + line, file=sys.stderr)
    if found:
        return 1
    data = json.load(open(RECORD, encoding="utf-8"))
    page = open(CONSOLE, encoding="utf-8").read()
    said = re.search(r"eval/engine-parity\.json</code>\s*\((\d+) of (\d+)\)", page)
    if not said:
        print("FAIL: docs/console.html no longer states the parity count", file=sys.stderr)
        return 1
    if (int(said.group(1)), int(said.group(2))) != (data["agree"], data["pages"]):
        print("FAIL: docs/console.html says %s of %s and the record says %d of %d"
              % (said.group(1), said.group(2), data["agree"], data["pages"]), file=sys.stderr)
        return 1
    print("engine parity: %d of %d pages give the same verdict and score in the tab as on the "
          "command line" % (data["agree"], data["pages"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
