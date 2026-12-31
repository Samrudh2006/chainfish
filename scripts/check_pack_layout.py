#!/usr/bin/env python3
"""The case pack must not scroll sideways at the widths a reader opens it at.

eval/pack_layout.py builds a real case and drives Chrome at 390px and 1440px over
the pack's report.html. This reads what it recorded and fails when a width carries
more content than its viewport, when a width is missing from the record, or when
the recorded count disagrees with the rows - a pack nobody opened as a page is how
1273px of content sat in a 390px viewport without anything going red.

    python3 scripts/check_pack_layout.py
    python3 scripts/check_pack_layout.py --self-test
"""

from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECORD = os.path.join(ROOT, "eval", "pack-layout.json")
WIDTHS = (390, 1440)


def problems(record: dict) -> list:
    out = []
    if not record:
        return ["eval/pack-layout.json is missing: nothing has opened the case pack at a "
                "width a reader uses"]
    pages = record.get("pages") or []
    if not pages:
        return ["eval/pack-layout.json records no page: nothing has opened the pack at all"]
    # Two shapes, and each has to be there: a pack built from a saved page, and one carrying
    # the server block a fetch records. The second went unmeasured until 2026-12-31, and a
    # fetched pack was 156px wider than a 390px viewport the whole time.
    labels = " ".join(page.get("page") or "" for page in pages)
    if "server block" not in labels:
        out.append("the record has no measurement of a pack carrying the server block a fetch "
                   "records, which is the only shape that renders that card")
    if len(pages) < 2:
        out.append("the record measures %d page(s); both pack shapes have to be opened" % len(pages))
    counted = 0
    for page in pages:
        label = (page.get("page") or "(unnamed page)")[:60]
        rows = page.get("widths") or []
        seen = {row.get("width") for row in rows}
        for width in WIDTHS:
            if width not in seen:
                out.append("%s: the record has no measurement at %dpx" % (label, width))
        for row in rows:
            overflow = row.get("scrollWidth", 0) - row.get("clientWidth", 0)
            if overflow > 0:
                out.append("%s: at %dpx the pack carries %dpx of content in a %dpx viewport"
                           % (label, row.get("width"), row.get("scrollWidth"), row.get("clientWidth")))
            if row.get("innerWidth") != row.get("width"):
                out.append("%s: the %dpx run reported an innerWidth of %r, so it did not measure "
                           "the width it says it did" % (label, row.get("width"), row.get("innerWidth")))
        here = sum(1 for row in rows if row.get("scrollWidth", 0) > row.get("clientWidth", 0))
        counted += here
        if page.get("widths_that_scroll_sideways") != here:
            out.append("%s: the record says %r width(s) scroll and its own rows say %d"
                       % (label, page.get("widths_that_scroll_sideways"), here))
    if record.get("pages_that_scroll_sideways") != counted:
        out.append("the record says %r page-width(s) scroll and its own rows say %d"
                   % (record.get("pages_that_scroll_sideways"), counted))
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true",
                        help="break the record and require this guard to reject it")
    args = parser.parse_args(argv)
    with open(RECORD, encoding="utf-8") as fh:
        record = json.load(fh)
    pages = list(record.get("pages") or [])
    rows = [row for page in pages for row in (page.get("widths") or [])]

    if args.self_test:
        broken = 0
        first = json.loads(json.dumps(pages[0]))
        cases = {
            "a width that scrolls sideways": dict(record, pages=[
                dict(first, widths=[dict(first["widths"][0], scrollWidth=first["widths"][0]["clientWidth"] + 40)]
                     + first["widths"][1:], widths_that_scroll_sideways=1)] + pages[1:]),
            "a width missing from the record": dict(record, pages=[dict(first, widths=first["widths"][:1])] + pages[1:]),
            "a run that measured a different width": dict(record, pages=[
                dict(first, widths=[dict(first["widths"][0], innerWidth=1)] + first["widths"][1:])] + pages[1:]),
            "a count that disagrees with the rows": dict(record, pages_that_scroll_sideways=2),
            "a record with only the saved-page shape": dict(record, pages=[dict(first, page="report.html")]),
        }
        for why, case in cases.items():
            if problems(case):
                broken += 1
            else:
                print("FAIL the guard accepted a record with %s" % why, file=sys.stderr)
        if broken != len(cases):
            return 1
        print("ok   %d of %d broken records rejected" % (broken, len(cases)))
        return 0

    found = problems(record)
    for problem in found:
        print("FAIL  %s" % problem, file=sys.stderr)
    if found:
        return 1
    print("pack layout: %d page(s) and %d widths measured, none scrolls sideways (%s)"
          % (len(pages), len(rows), ", ".join("%dpx" % row["width"] for row in rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
