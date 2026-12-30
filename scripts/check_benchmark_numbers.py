#!/usr/bin/env python3
"""The confusion matrix and the message numbers in docs/BENCHMARK.md must be derived.

The page publishes a four-cell matrix for two runs, a threshold-55 sentence and eight
message figures. Nothing read them: changing "147 of 157" to "148 of 157" and running the
full gate failed only the worktree guard, which objects to any edit, not to a wrong number.
Measured on 2026-12-30 it also carried a real error - the bare-file row said 9 kits flagged
where eval/results.json has 10.

Every figure is recomputed here from the file that owns it.

    python3 scripts/check_benchmark_numbers.py
    python3 scripts/check_benchmark_numbers.py --self-test
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
README = os.path.join(ROOT, "README.md")
PAGE = os.path.join(ROOT, "docs", "BENCHMARK.md")
RESULTS = os.path.join(ROOT, "eval", "results.json")
MESSAGES = os.path.join(ROOT, "eval", "labelled-eml-summary.json")


def matrix(results: dict, key: str, threshold: int) -> tuple:
    kits = results["kit_rows"]
    legit = results["legit_rows"]
    tp = sum(1 for r in kits if int(r[key]["score"]) >= threshold)
    fp = sum(1 for r in legit if int(r[key]["score"]) >= threshold)
    return tp, fp, len(kits) - tp, len(legit) - fp


def problems(page: str, results: dict, messages: dict) -> list:
    out = []
    rows = re.findall(r"^\| (bare file|with `--page-url`) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|$", page, re.M)
    want = {"bare file": matrix(results, "chainfish", 40),
            "with `--page-url`": matrix(results, "chainfish_with_url", 40)}
    if len(rows) != 2:
        out.append("the page does not carry the two-row confusion matrix")
    for name, *cells in rows:
        got = tuple(int(c) for c in cells)
        if name in want and got != want[name]:
            out.append("matrix %r: the page says %s and eval/results.json gives %s"
                       % (name, got, want[name]))
    m = re.search(r"At threshold 55, with a page URL: (\d+) TP, (\d+) FP, (\d+) FN, (\d+) TN", page)
    if not m:
        out.append("the page does not carry the threshold-55 sentence")
    else:
        got = tuple(int(x) for x in m.groups())
        if got != matrix(results, "chainfish_with_url", 55):
            out.append("threshold 55: the page says %s and eval/results.json gives %s"
                       % (got, matrix(results, "chainfish_with_url", 55)))
    p = messages["phishing"]
    h = messages["ham"]
    figures = {
        "with_url": (p["with_url"], p["n"]),
        "originating_ip": (p["with_originating_ip"], p["n"]),
        "landing_candidate": (p["with_landing_candidate"], p["n"]),
        "exfil_channel": (p["with_exfil_channel"], p["n"]),
        "ham_flagged": (h["flagged"], h["n"]),
    }
    for name, (count, total) in figures.items():
        if ("%d of %d" % (count, total)) not in page:
            out.append("the page does not state %d of %d for %s" % (count, total, name))
    # The page prints whole percentages as "93.6%" and a whole number as "(100%)", so the
    # check is on the figure it actually prints rather than on a fixed decimal place.
    for pct in (p["pct_with_url"], p["pct_with_landing_candidate"]):
        if ("%s%%" % pct) not in page:
            out.append("the page does not state the percentage %s%%" % pct)
    if "(%d%%)" % round(p["pct_with_originating_ip"]) not in page:
        out.append("the page does not state the percentage %d%%" % round(p["pct_with_originating_ip"]))
    if "%d of %d" % (p["verify_ok"] + h["verify_ok"], p["n"] + h["n"]) not in page:
        out.append("the page does not state the evidence-pack figure")
    return out


def readme_problems(text: str, results: dict) -> list:
    """The README carries the same matrix, and it drifted: it said 9/9/20/32 for a year after
    docs/BENCHMARK.md was corrected to 10/9/19/32, because the guard only read the page. Two
    files stating the same measurement is a place to check both."""
    out = []
    rows = re.findall(r"^\| (bare file|with `--page-url`) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|$",
                      text, re.M)
    want = {"bare file": matrix(results, "chainfish", 40),
            "with `--page-url`": matrix(results, "chainfish_with_url", 40)}
    if len(rows) != 2:
        out.append("README.md does not carry the two-row confusion matrix")
    for name, *cells in rows:
        got = tuple(int(c) for c in cells)
        if name in want and got != want[name]:
            out.append("README matrix %r: the page says %s and eval/results.json gives %s"
                       % (name, got, want[name]))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    page = open(PAGE, encoding="utf-8").read()
    results = json.load(open(RESULTS, encoding="utf-8"))
    messages = json.load(open(MESSAGES, encoding="utf-8"))
    readme = open(README, encoding="utf-8").read()
    if args.self_test:
        if readme_problems(readme, results):
            print("self-test: the committed README does not derive: %s" % readme_problems(readme, results))
            return 1
        if problems(page, results, messages):
            print("self-test: the committed page does not derive: %s" % problems(page, results, messages))
            return 1
        tp, fp, fn, tn = matrix(results, "chainfish", 40)
        bad = page.replace("| bare file | %d | %d | %d | %d |" % (tp, fp, fn, tn),
                           "| bare file | %d | %d | %d | %d |" % (tp - 1, fp, fn + 1, tn))
        if not problems(bad, results, messages):
            print("self-test: a one-off matrix row was accepted")
            return 1
        bad2 = page.replace("%d of %d" % (messages["phishing"]["with_url"], messages["phishing"]["n"]),
                            "%d of %d" % (messages["phishing"]["with_url"] + 1, messages["phishing"]["n"]))
        if not problems(bad2, results, messages):
            print("self-test: a changed message count was accepted")
            return 1
        stale = readme.replace("| bare file | 10 | 9 | 19 | 32 |", "| bare file | 9 | 9 | 20 | 32 |")
        if not readme_problems(stale, results):
            print("self-test: the README's superseded matrix was accepted")
            return 1
        print("self-test: the page and the README derive, and a matrix cell, a message count or "
              "the README's old row fails")
        return 0
    found = problems(page, results, messages) + readme_problems(readme, results)
    if found:
        print("\n".join(found))
        return 1
    tp, fp, fn, tn = matrix(results, "chainfish", 40)
    print("benchmark: bare %d/%d/%d/%d and with-URL %s derive from eval/results.json; message figures derive from eval/labelled-eml-summary.json"
          % ((tp, fp, fn, tn) + (matrix(results, "chainfish_with_url", 40),)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
