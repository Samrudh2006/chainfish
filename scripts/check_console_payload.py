#!/usr/bin/env python3
"""What the console downloads is measured, and the page quotes the measurement.

The console told a visitor the Python runtime was "~10 MB". Nobody had measured it. The
browser's own transfer sizes, summed over every request the page makes before it is ready,
come to 5.98 MB in total and 5.31 MB of that is the runtime, so the sentence was overstating
the cost by about two thirds - the safe direction to be wrong in, and still wrong.

The two figures the page quotes are derived here from the rows in eval/pyodide-payload.json,
not from the summary fields, so a summary that drifts from its own rows fails too.

    python3 scripts/check_console_payload.py
    python3 scripts/check_console_payload.py --self-test
"""

from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONSOLE = os.path.join(ROOT, "docs", "console.html")
PAYLOAD = os.path.join(ROOT, "eval", "pyodide-payload.json")


def figures(payload: dict) -> dict:
    rows = payload["rows"]
    total = sum(r["bytes"] for r in rows)
    runtime = sum(r["bytes"] for r in rows if "cdn.jsdelivr.net" in r["url"])
    return {"rows": len(rows), "total": total, "runtime": runtime,
            "total_mb": round(total / 1048576), "runtime_mb": round(runtime / 1048576, 1)}


def problems(page: str, payload: dict) -> list:
    out = []
    try:
        f = figures(payload)
    except (KeyError, TypeError) as exc:
        return ["payload: eval/pyodide-payload.json has no readable rows (%s)" % exc]
    if f["rows"] != payload.get("requests"):
        out.append("payload: %d rows but the summary says %s requests" % (f["rows"], payload.get("requests")))
    if f["total"] != payload.get("total_bytes"):
        out.append("payload: the rows sum to %d bytes but the summary says %s" % (f["total"], payload.get("total_bytes")))
    if f["runtime"] != payload.get("runtime_bytes"):
        out.append("payload: the runtime rows sum to %d bytes but the summary says %s"
                   % (f["runtime"], payload.get("runtime_bytes")))
    total_sentence = "about %d MB, once, fetched from" % f["total_mb"]
    if total_sentence not in page:
        out.append("page: the status line no longer says %r (the measured total)" % total_sentence)
    runtime_sentence = "(~%s MB) is fetched when you press run" % f["runtime_mb"]
    if runtime_sentence not in page:
        out.append("page: the hint no longer says %r (the measured runtime)" % runtime_sentence)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    page = open(CONSOLE, encoding="utf-8").read()
    payload = json.load(open(PAYLOAD, encoding="utf-8"))

    if args.self_test:
        found = problems(page, payload)
        if found:
            print("self-test: the committed files do not pass: %s" % "; ".join(found))
            return 1
        f = figures(payload)
        stale = page.replace("about %d MB" % f["total_mb"], "about 10 MB")
        if stale == page:
            print("self-test: the size figure was not changed, so the break changed nothing",
                  file=sys.stderr)
            return 1
        if not problems(stale, payload):
            print("self-test: a page that quotes an unmeasured figure was accepted")
            return 1
        inflated = dict(payload, total_bytes=payload["total_bytes"] + 1)
        if not problems(page, inflated):
            print("self-test: a summary that disagrees with its own rows was accepted")
            return 1
        short = dict(payload, rows=payload["rows"][:-1])
        if not problems(page, short):
            print("self-test: a payload with a row dropped was accepted")
            return 1
        print("self-test: the page and the payload agree, and three breakages are caught")
        return 0

    found = problems(page, payload)
    if found:
        print("\n".join(found))
        return 1
    f = figures(payload)
    print("console-payload: %d requests, %d bytes (%.2f MB) on the wire, %d of them the runtime "
          "(%.2f MB); the page quotes both"
          % (f["rows"], f["total"], f["total"] / 1048576, f["runtime"], f["runtime"] / 1048576))
    return 0


if __name__ == "__main__":
    sys.exit(main())
