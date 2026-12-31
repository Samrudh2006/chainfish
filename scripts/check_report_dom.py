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


def build(outdir: str) -> str:
    """Render a real case pack and return its report.html."""
    proc = subprocess.run([sys.executable, "-m", "chainfish", "analyze", SAMPLE, "--out", outdir],
                          cwd=ROOT, capture_output=True, text=True)
    path = os.path.join(outdir, "report.html")
    if proc.returncode != 0 or not os.path.exists(path):
        raise SystemExit("could not build a case report from %s (exit %d):\n%s"
                         % (SAMPLE, proc.returncode, (proc.stderr or proc.stdout).strip()))
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true",
                        help="break the report and require this guard to reject it")
    args = parser.parse_args(argv)

    with tempfile.TemporaryDirectory() as tmp:
        document = build(tmp)

    if args.self_test:
        found = problems(document)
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
        }
        rejected = 0
        for why, broken in cases.items():
            if broken == document:
                print("FAIL  the self-test could not break the report with %s" % why,
                      file=sys.stderr)
                continue
            if problems(broken):
                rejected += 1
            else:
                print("FAIL  the guard accepted a report with %s" % why, file=sys.stderr)
        if rejected != len(cases):
            return 1
        print("ok   %d of %d broken reports rejected" % (rejected, len(cases)))
        return 0

    found = problems(document)
    for problem in found:
        print("FAIL  %s" % problem, file=sys.stderr)
    if found:
        return 1
    print("report dom: every section inside the page container (%s)" % SAMPLE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
