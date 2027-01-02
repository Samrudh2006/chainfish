#!/usr/bin/env python3
"""The published sample report must be the run recorded beside it, inputs included.

The page used to carry a verdict, a score, five findings and a sha256 that no run in this
repository produced, and nothing read them: changing the headline score by one point passed
the whole gate. It is generated now, and this holds it to its record on both halves - the
three inputs (file, page URL, run date) and the outputs (verdict, score, finding list).

    python3 scripts/check_sample_report.py
    python3 scripts/check_sample_report.py --self-test
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECORD = os.path.join(ROOT, "eval", "sample-report.json")
PAGE = os.path.join(ROOT, "docs", "sample-report.html")


def problems(record: dict, page: str) -> list:
    out = []
    if not record.get("findings"):
        return ["eval/sample-report.json records no findings"]
    # the three inputs
    for label, key in (("Input", "input"), ("Page URL", "page_url"), ("Run at", "generated")):
        m = re.search(r"<div>%s</div><div[^>]*>([^<]*)</div>" % label, page)
        if not m:
            out.append("the page states no %s line" % label)
        elif m.group(1).strip() != str(record[key]).strip():
            out.append("%s: the page says %r and the record says %r"
                       % (label, m.group(1).strip(), record[key]))
    # the outputs
    if record["verdict"].upper() not in page:
        out.append("the page does not state the verdict %s" % record["verdict"].upper())
    if "<strong>%d/100</strong>" % record["score"] not in page:
        out.append("the page does not state the score %d/100" % record["score"])
    rows = re.findall(r'<td data-l="sev">(\d+)</td><td data-l="finding">([^<]*)</td>', page)
    got = [(int(s), t.strip()) for s, t in rows]
    want = [(f["severity"], f["title"]) for f in record["findings"]]
    if got != want:
        out.append("the finding list differs: page %s, record %s" % (got, want))
    if record["artefact_sha256"][:12] not in page:
        out.append("the page does not carry the artefact sha256 %s" % record["artefact_sha256"][:12])
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    record = json.load(open(RECORD, encoding="utf-8"))
    page = open(PAGE, encoding="utf-8").read()
    if args.self_test:
        if problems(record, page):
            print("self-test: the committed page does not match its record: %s" % problems(record, page))
            return 1
        bad_score = page.replace("<strong>%d/100</strong>" % record["score"], "<strong>%d/100</strong>" % (record["score"] + 1))
        if bad_score == page:
            print("self-test: the score was not changed, so the break changed nothing",
                  file=sys.stderr)
            return 1
        if not problems(record, bad_score):
            print("self-test: a wrong score was accepted")
            return 1
        bad_url = page.replace(record["page_url"], "https://example.invalid/")
        if bad_url == page:
            print("self-test: the page URL was not changed, so the break changed nothing",
                  file=sys.stderr)
            return 1
        if not problems(record, bad_url):
            print("self-test: a changed page URL was accepted")
            return 1
        bad_row = re.sub(r'<td data-l="sev">\d+</td>', '<td data-l="sev">1</td>', page, count=1)
        if not problems(record, bad_row):
            print("self-test: a changed finding severity was accepted")
            return 1
        print("self-test: the page passes, and a changed score, URL or severity each fail")
        return 0
    found = problems(record, page)
    if found:
        print("\n".join(found))
        print("regenerate: python3 eval/sample_report.py")
        return 1
    print("sample report: verdict %s, %d/100, %d findings, and the three inputs it ran on"
          % (record["verdict"], record["score"], len(record["findings"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
