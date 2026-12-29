#!/usr/bin/env python3
"""Fail when the second-level list and the README's statement of it disagree.

README's honest limits say how many ccTLD second levels are bundled, because the
gap between that list and the full public suffix list is the thing a reader is
trusting. A count in prose with nothing behind it drifts; this counts the file.

    python3 scripts/check_suffix_list.py
    python3 scripts/check_suffix_list.py --self-test
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

root = pathlib.Path(__file__).resolve().parent.parent
LIST = root / "chainfish/data/public-suffix-second-levels.txt"
README = root / "README.md"


def counted() -> int:
    lines = LIST.read_text(encoding="utf-8").splitlines()
    return len({l.strip().lower() for l in lines if l.strip() and not l.strip().startswith("#")})


def problems(text: str, n: int) -> list:
    out = []
    if not re.search(rf"\b{n} ccTLD second levels\b", text):
        out.append("README does not state that %d ccTLD second levels are bundled" % n)
    if not re.search(r"not the full public suffix list", text, re.I):
        out.append("README does not say the list is not the full public suffix list")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    n = counted()
    text = README.read_text(encoding="utf-8")
    if args.self_test:
        good = "This build bundles %d ccTLD second levels, not the full public suffix list." % n
        bad = "This build bundles 3 ccTLD second levels, not the full public suffix list."
        if problems(good, n):
            print("self-test: a correct sentence was rejected: %s" % problems(good, n))
            return 1
        if not problems(bad, n):
            print("self-test: a wrong count was accepted")
            return 1
        print("self-test: a correct sentence passes and a wrong count fails")
        return 0
    found = problems(text, n)
    if found:
        print("\n".join(found))
        print("counted from chainfish/data/public-suffix-second-levels.txt: %d" % n)
        return 1
    print("suffix list: %d ccTLD second levels bundled, and the README says so" % n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
