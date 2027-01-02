#!/usr/bin/env python3
"""Every tool this repository compares itself to is linked to its own page, where it is named.

An unlinked competitor name is an assertion where a checkable claim belongs: the reader is
told what some other tool does and given no way to look. So the rule is mechanical - a name
in the comparison table's first column carries a link, and a name in a page's text sits
inside an anchor. A row that is explicitly not a tool (the one-line password grep detector)
is exempt, and says "not a tool" in its licence cell.

Text inside an attribute is not text a reader can click, so alt text is not required to
carry a link - it is a description of a chart, and the chart's caption is where the names
are linked.

    python3 scripts/check_competitor_links.py              # exit non-zero on an unlinked name
    python3 scripts/check_competitor_links.py --self-test  # prove it rejects one
"""

from __future__ import annotations

import argparse
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMPARISON = os.path.join(ROOT, "docs", "COMPARISON.md")

NAMES = ["phishkit-analyzer", "IOK ruleset", "urlscan", "Kit Hunter", "Icewater"]


def table_rows(text: str) -> list:
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines)
                     if line.strip().lower() == "## the comparison")
    except StopIteration:
        return []
    rows = []
    for line in lines[start + 1:]:
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(set(c) <= set("-: ") and c for c in cells):
                continue
            rows.append(cells)
        elif rows:
            break
    return rows[1:] if rows else []


def mask_tags(page: str) -> str:
    return re.sub(r"<[^>]*>", lambda m: " " * (m.end() - m.start()), page)


def anchor_spans(page: str) -> list:
    return [(m.start(), m.end()) for m in re.finditer(r"<a\b[^>]*>.*?</a>", page, re.S | re.I)]


def problems(comparison: str, pages: dict) -> list:
    out = []
    rows = table_rows(comparison)
    if not rows:
        out.append("docs/COMPARISON.md has no comparison table to check")
    for cells in rows:
        if len(cells) < 2:
            out.append("a table row has fewer than two cells: %r" % (cells,))
            continue
        name, licence = cells[0], cells[1]
        if "not a tool" in licence.lower():
            continue
        if not re.search(r"\[[^\]]+\]\(https://[^)]+\)", name):
            out.append("the table names %r with no link to its own page" % name)
    for path, page in pages.items():
        masked, spans = mask_tags(page), anchor_spans(page)
        for name in NAMES:
            for m in re.finditer(re.escape(name), masked, re.I):
                if any(s <= m.start() < e for s, e in spans):
                    continue
                line = page.count("\n", 0, m.start()) + 1
                out.append("%s line %d names %r outside any link"
                           % (os.path.relpath(path, ROOT), line, m.group(0)))
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true",
                        help="prove the guard rejects an unlinked name and an unlinked row")
    args = parser.parse_args(argv)
    with open(COMPARISON, encoding="utf-8") as fh:
        comparison = fh.read()
    pages = {}
    for path in sorted(glob.glob(os.path.join(ROOT, "docs", "*.html"))):
        with open(path, encoding="utf-8") as fh:
            pages[path] = fh.read()
    if args.self_test:
        # the page that links urlscan in its text, not one that only names it in alt text:
        # breaking an alt-text mention would leave the guard nothing to catch and the
        # self-test would pass for the wrong reason
        pattern = re.compile(r'<a href="https://urlscan\.io/">(urlscan)</a>', re.I)
        linked, broken_page = None, None
        for path, body in sorted(pages.items()):
            broken, count = pattern.subn(r"\1", body, count=1)
            if count:
                linked, broken_page = path, broken
                break
        if linked is None:
            print("FAIL: no page links urlscan in its text, so the self-test proves nothing",
                  file=sys.stderr)
            return 1
        broken_row = comparison.replace(
            "[phishkit-analyzer](https://github.com/B0bTheSkull/phishkit-analyzer)",
            "phishkit-analyzer", 1)
        if broken_row == comparison:
            print("self-test: the linked name was not changed, so the break changed nothing",
                  file=sys.stderr)
            return 1
        cases = [("a name outside any link", comparison, {linked: broken_page}),
                 ("a table row with no link", broken_row, pages)]
        for name, comp, pgs in cases:
            if not problems(comp, pgs):
                print("FAIL: %s and no guard objected" % name, file=sys.stderr)
                return 1
            print("ok   %s was rejected" % name)
        return 0
    found = problems(comparison, pages)
    for line in found:
        print("FAIL: " + line, file=sys.stderr)
    if found:
        return 1
    rows = table_rows(comparison)
    linked_rows = sum(1 for c in rows if re.search(r"\[[^\]]+\]\(https://", c[0]))
    mentions = sum(len(re.findall(re.escape(n), mask_tags(p), re.I))
                   for p in pages.values() for n in NAMES)
    print("competitors: %d of %d table rows link their tool, %d named mentions across %d pages, "
          "every one inside an anchor" % (linked_rows, len(rows), mentions, len(pages)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
