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


def main() -> int:
    return sync_engine.check()


if __name__ == "__main__":
    raise SystemExit(main())
