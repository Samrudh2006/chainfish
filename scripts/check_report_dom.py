#!/usr/bin/env python3
"""A generated case report must keep every section inside its page container.

report.py wraps each table in a scroll div after the body is built. The findings
table is written as <table class="findings">, so a replace that matched only a
bare "<table>" wrapped its close and not its open. The spare </div> ended .wrap,
and every section after the findings table - the credential table, the
indicators, the evidence table, the limits - rendered outside the page container:
at 1440px the container starts at x=200 and those headings sat at x=0, on every
pack a reader opened. Found 2026-12-31 in a pack built in the browser and
reproduced from the CLI: 21 <div> against 22 </div>.

This builds a real report from the repository's own sample page, then walks the
div tags in order and requires that the page container is never closed before the
document ends and that no <h2> sits outside it. A count of opens against closes
alone would not catch it: a page can stay balanced and still put a heading in the
wrong box.

    python3 scripts/check_report_dom.py
    python3 scripts/check_report_dom.py --self-test

Exit 0 when the report holds, 1 when it does not or when the report could not be
built at all - a sample that no longer renders is a fault in this repository, not
an undecidable comparison.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join("docs", "engine", "samples", "office365-demo.html")
# The legit sample is the one that produces a finding with no evidence, which is the case that
# used to print "None · None… · None offset None" - absence of a value rendered as data.
LEGIT = os.path.join("docs", "engine", "samples", "legit-login-demo.html")
TAG = re.compile(r"<div\b|</div>|<h2\b")


def _visible(document: str) -> str:
    """The document with the parts that cannot hold page structure removed."""
    out = re.sub(r"(?is)<script\b.*?</script>", "", document)
    out = re.sub(r"(?is)<style\b.*?</style>", "", out)
    return re.sub(r"(?is)<!--.*?-->", "", out)


def problems(document: str) -> list:
    out = []
    if '<div class="wrap"' not in document:
        return ["the report has no page container (.wrap): nothing to hold the sections"]
    body = _visible(document)
    opens = len(re.findall(r"<div\b", body))
    closes = len(re.findall(r"</div>", body))
    if opens != closes:
        out.append("%d <div> against %d </div>: the page is not balanced" % (opens, closes))

    depth = 0
    headings = 0
    first_close = None
    for match in TAG.finditer(body):
        tag = match.group(0)
        if tag == "</div>":
            depth -= 1
            if depth < 1 and first_close is None:
                first_close = match.end()
        elif tag == "<h2":
            headings += 1
            if depth < 1:
                text = re.search(r"<h2>(.*?)</h2>", body[match.start():])
                out.append("the heading %r sits outside the page container"
                           % (text.group(1).strip() if text else "(unreadable)"))
        else:
            depth += 1
    if first_close is not None:
        after = re.search(r"<h2>(.*?)</h2>", body[first_close:])
        if after:
            out.append("the page container closes early, before %r: every section after it "
                       "renders outside the container" % after.group(1).strip())
    if headings == 0:
        out.append("the report carries no <h2> headings, so this check examined nothing")
    if depth != 0:
        out.append("the div stack ends at depth %d, not 0" % depth)
    return out


def text_problems(document: str, need_empty_case: bool) -> list:
    """What a reader must never see in the rendered text.

    A finding can carry no evidence, and the formatter printed that absence as data:
    "None · None… · None offset None". The ellipsis on a hash that does not exist reads as a
    value that was cut off, which in a report whose argument is that everything is checkable is
    the worst possible thing to print.
    """
    out = []
    visible = re.sub(r"(?is)<style\b.*?</style>", "", document)
    for needle, why in (("None ·", "an evidence pointer printed the absence of a value as data"),
                        ("offset None", "an evidence pointer printed a missing offset as data"),
                        (">None<", "a cell rendered the word None")):
        if needle in visible:
            out.append("%s (%r appears in the report)" % (why, needle))
    if need_empty_case and "no evidence recorded for this finding" not in visible:
        out.append("the report built from the sample with an evidence-less finding does not say "
                   "that the finding has no evidence")
    return out


def table_problems(document: str) -> list:
    """Every cell in a table with a header row must carry the column name it belongs to.

    Below 720px a table of more than two columns stops being a table: each row becomes a block
    and every value is labelled with its column. The label comes from data-l in the markup, so a
    table written without it stacks into unlabelled values - which is how the evidence table read
    before 2026-12-31, five characters a column and no way to tell the digest from the byte count.
    """
    out = []
    for table in re.findall(r"(?is)<table\b.*?</table>", document):
        if "<th" not in table:
            continue  # no header row, so there are no column names to carry
        cells = re.findall(r"(?is)<td\b([^>]*)>", table)
        missing = [cell for cell in cells if "data-l" not in cell]
        if missing:
            out.append("%d cell(s) in a table with a header row carry no data-l label, so at a "
                       "phone width they stack as unlabelled values" % len(missing))
    return out


def build(outdir: str, sample: str = SAMPLE) -> str:
    """Render a real case pack and return its report.html."""
    proc = subprocess.run([sys.executable, "-m", "chainfish", "analyze", sample, "--out", outdir],
                          cwd=ROOT, capture_output=True, text=True)
    path = os.path.join(outdir, "report.html")
    if proc.returncode != 0 or not os.path.exists(path):
        raise SystemExit("could not build a case report from %s (exit %d):\n%s"
                         % (sample, proc.returncode, (proc.stderr or proc.stdout).strip()))
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true",
                        help="break the report and require this guard to reject it")
    args = parser.parse_args(argv)

    with tempfile.TemporaryDirectory() as tmp:
        document = build(os.path.join(tmp, "with-forms"))
        empty_case = build(os.path.join(tmp, "no-evidence"), LEGIT)

    if args.self_test:
        found = problems(document) + text_problems(document, False) + table_problems(document)
        if found:
            for problem in found:
                print("FAIL  the report this guard builds is already broken: %s" % problem,
                      file=sys.stderr)
            return 1
        cases = {
            "the findings table left unwrapped, which is the fault this guard exists to catch":
                document.replace('<div class="tw"><table class="findings">',
                                 '<table class="findings">'),
            "a close with no open after the first table":
                document.replace("</table>", "</table></div>", 1),
            "no page container at all":
                document.replace('<div class="wrap">', ""),
            "an evidence pointer printing None as data":
                empty_case.replace("no evidence recorded for this finding",
                                   "None · None… · None offset None"),
            "a table cell with no column label":
                document.replace('data-l="Bytes"', "", 1),
        }
        rejected = 0
        for why, broken in cases.items():
            if broken in (document, empty_case):
                print("FAIL  the self-test could not break the report with %s" % why,
                      file=sys.stderr)
                continue
            if problems(broken) or text_problems(broken, False) or table_problems(broken):
                rejected += 1
            else:
                print("FAIL  the guard accepted a report with %s" % why, file=sys.stderr)
        if rejected != len(cases):
            return 1
        print("ok   %d of %d broken reports rejected" % (rejected, len(cases)))
        return 0

    found = problems(document) + text_problems(document, False) + table_problems(document)
    found += problems(empty_case) + text_problems(empty_case, True) + table_problems(empty_case)
    for problem in found:
        print("FAIL  %s" % problem, file=sys.stderr)
    if found:
        return 1
    print("report dom: every section inside the page container, and no finding prints the "
          "absence of evidence as data (%s, %s)" % (SAMPLE, LEGIT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
