#!/usr/bin/env python3
"""The console says the visitor's file never leaves the browser. This holds that sentence.

The page tells a visitor "Nothing is uploaded: the page is read in the browser and never
leaves it", and its meta description says the file never leaves the browser. Both were true
of the code as written and nothing checked them, so they would have stopped being true the
first time someone added a fetch that carried the bytes.

Four rules, each proved able to fail by --self-test:

  1. Every network reach in the page is enumerated with a count. A second fetch is a change
     to what the page contacts, and has to be added here deliberately.
  2. The visitor's bytes reach nothing but the in-tab filesystem: the identifiers that hold
     them never appear in the arguments of a network call.
  3. The claim is still on the page, in the prose and in the meta description, so the guard
     cannot pass by the sentence being deleted.
  4. ?engine= is pinned to this page's own origin. The analyser is what reads the file, so a
     link that points it at another host defeats rules 1 and 2 without touching either.

    python3 scripts/check_console_local.py
    python3 scripts/check_console_local.py --self-test
"""

from __future__ import annotations

import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONSOLE = os.path.join(ROOT, "docs", "console.html")

# Every way this page can reach the network, and how many times each is allowed. The reason
# is printed when the count changes, because the count changing is the thing being reviewed.
NETWORK = {
    "fetch(": (1, "the engine and sample files, from this page's own ./engine/ directory"),
    "loadScript(": (2, "one definition and one call: the Pyodide loader tag"),
    "tag.src =": (1, "the script tag loadScript appends, pointing at the pinned CDN source"),
    "sendBeacon": (0, "a beacon is an upload by definition"),
    "XMLHttpRequest": (0, "a request by hand is not needed and would carry anything"),
    "WebSocket": (0, "a socket is an upload channel"),
    "EventSource": (0, "a stream is not needed and is a network reach"),
    "importScripts": (0, "a worker is a second execution path; add it here deliberately"),
    "new Worker": (0, "a worker is a second execution path; add it here deliberately"),
}

# What holds the visitor's bytes: the FileReader's result, the paste box's text, and the
# `bytes` identifier ownBytes hands on. None of these may appear in a network call.
TAINT = [r"reader\.result", r"ownPaste\.value", r"\bbytes\b"]

ORIGIN_PIN = [
    'URLSearchParams(location.search).get("engine")',
    "new URL(asked, location.href)",
    "resolved.origin !== location.origin",
    "var base = engineBase();",
]


def problems(page: str) -> list:
    out = []
    flat = re.sub(r"\s+", " ", page)

    for primitive, (allowed, why) in NETWORK.items():
        found = page.count(primitive)
        if found != allowed:
            out.append("network: %r appears %d time(s), enumerated as %d (%s)"
                       % (primitive, found, allowed, why))

    calls = re.findall(r"fetch\(([^;]*?)\)", page) + re.findall(r"loadScript\(([^)]*)\)", page)
    for call in calls:
        for taint in TAINT:
            if re.search(taint, call):
                out.append("bytes: %s appears in the argument of a network call: %r"
                           % (taint, call.strip()[:90]))

    if "Nothing is uploaded" not in flat or "never leaves it" not in flat:
        out.append("claim: the console no longer says the page is read in the browser and never leaves it")
    if "the file never leaves the browser" not in flat:
        out.append("claim: the meta description no longer says the file never leaves the browser")

    if "pyodide.FS.writeFile(ownPath, bytes)" not in page:
        out.append("bytes: the visitor's bytes are no longer written to the in-tab filesystem, "
                   "so the rule above would pass with nothing analysed")

    reads = page.count('URLSearchParams(location.search).get("engine")')
    if reads != 1:
        out.append("origin: the engine parameter is read %d times; it must be read in one place" % reads)
    for needle in ORIGIN_PIN[1:]:
        if needle not in page:
            out.append("origin: %r is gone, so ?engine= can point the analyser at another host" % needle)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    page = open(CONSOLE, encoding="utf-8").read()

    if args.self_test:
        found = problems(page)
        if found:
            print("self-test: the committed console does not pass: %s" % "; ".join(found))
            return 1
        mutations = {
            "a fetch that carries the bytes": (
                page.replace("fetch(base + path, { cache: \"no-cache\" })",
                             "fetch(base + path, { cache: \"no-cache\", body: bytes })"), {"bytes"}),
            "a beacon added": (
                page + "\nnavigator.sendBeacon('https://example/', bytes);\n", {"network"}),
            "the prose claim deleted": (
                page.replace("Nothing is uploaded", "Nothing is kept"), {"claim"}),
            "the origin comparison removed": (
                page.replace("resolved.origin !== location.origin", "false"), {"origin"}),
            "the guarded base bypassed": (
                page.replace("var base = engineBase();", "var base = ENGINE_BASE;"), {"origin"}),
            "the bytes never reaching the analyser": (
                page.replace("pyodide.FS.writeFile(ownPath, bytes)",
                             "pyodide.FS.writeFile(ownPath, new Uint8Array())"), {"bytes"}),
        }
        for name, (mutated, expected) in mutations.items():
            tags = {p.split(":")[0] for p in problems(mutated)}
            if not expected <= tags:
                print("self-test: %s was accepted; expected %s, got %s"
                      % (name, sorted(expected), sorted(tags) or "no problem"))
                return 1
        print("self-test: the console passes, and each of %d breakages is caught" % len(mutations))
        return 0

    found = problems(page)
    if found:
        print("\n".join(found))
        return 1
    quiet = sum(page.count(k) for k in ("sendBeacon", "XMLHttpRequest", "WebSocket",
                                        "EventSource", "importScripts", "new Worker"))
    print("console-local: 4 rules; network reaches fetch %d, loadScript %d (one of them the "
          "definition), script tag %d, other primitives %d; 1 origin pin; the visitor's bytes "
          "reach the in-tab filesystem and nothing else"
          % (page.count("fetch("), page.count("loadScript("), page.count("tag.src ="), quiet))
    return 0


if __name__ == "__main__":
    sys.exit(main())
