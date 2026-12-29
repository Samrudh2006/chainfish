"""The shipped engine has to be the package, byte for byte.

The console runs the copy in docs/engine/. That copy is what a visitor actually
executes, so a stale copy means the page promises something the code does not do -
and no local run would show it, because a local run imports the package.

    python3 scripts/check_engine_sync.py
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import sync_engine  # noqa: E402


def console_files() -> list:
    """The files docs/console.html asks the browser to load.

    The page names them one by one, so a file added to the package and copied into
    docs/engine/ but never named here is a file the browser engine silently does
    without: the tab would run with an empty data directory and disagree with the
    command line while every sync check passed. That is how the ccTLD second-level
    list nearly shipped.
    """
    import re

    html = open(os.path.join(sync_engine.ROOT, "docs", "console.html"), encoding="utf-8").read()
    block = re.search(r"var ENGINE = \[(.*?)\];", html, re.S)
    return re.findall(r'"([^"]+)"', block.group(1)) if block else []


def unlisted() -> list:
    """Files under docs/engine/ that the page never loads."""
    root = os.path.join(sync_engine.TARGET)
    listed = set(console_files())
    out = []
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            if name.endswith((".pyc", ".pyo")):
                continue
            rel = os.path.relpath(os.path.join(dirpath, name), sync_engine.TARGET)
            rel = "chainfish/" + rel.replace(os.sep, "/")
            if rel not in listed:
                out.append(rel)
    return sorted(out)


def main() -> int:
    rc = sync_engine.check()
    missing = unlisted()
    if missing:
        print("docs/console.html does not load %d file(s) the engine ships: %s"
              % (len(missing), ", ".join(missing)))
        return 1
    print("console loads all %d engine files" % len(console_files()))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
