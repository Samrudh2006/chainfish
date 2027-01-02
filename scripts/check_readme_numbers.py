#!/usr/bin/env python3
"""Every number the README states must be one a committed measurement produces.

The README is the first thing a stranger reads and the only page the repository page
renders directly. Nothing checked its numbers: docs/index.html and docs/facts.html have
a guard, the README had none, so a figure could be corrected in the eval and left stale
in the README where more people would see it.

This reads every "N of M" and every percentage in the README and requires each to be a
pair or a rate the committed measurement files produce, using the same pair set the
facts-page guard builds. A number that is not a measurement - a count of files in an
example, a version - is listed in ALLOWED with the reason it is not one.

    python3 scripts/check_readme_numbers.py
"""
from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import check_page  # noqa: E402  (the pair set lives beside the page it was built for)

README = os.path.join(ROOT, "README.md")

# Numbers in the README that are not measurements of this tool's corpora. Each one
# needs a reason: a number with no reason is either a measurement that should be
# derived or a claim that should not be in the README.
ALLOWED = {
    ("0", "300"): "the throttle note: 0 of 300 requests in a minute, a rate limit the "
                  "service documents, not a measurement of this tool",
}


def demo_pairs(pairs: set) -> set:
    """The demo case pack's own counts, which the README states beside it.

    eval/demo-run.json records one case: its artefacts and the number of checks the
    verification re-derived on that pack. The README quotes both as "N of N", so they
    belong in the set rather than in ALLOWED as unexplained numbers.
    """
    import json
    with open(os.path.join(ROOT, "eval", "demo-run.json"), encoding="utf-8") as fh:
        demo = json.load(fh)
    for case in demo.get("cases") or []:
        artefacts = case.get("artefacts")
        checks = case.get("verify_checks")
        if isinstance(artefacts, int):
            pairs.add((artefacts, artefacts))
        if isinstance(checks, int):
            pairs.add((checks, checks))
    return pairs


def refetch_pairs(pairs: set) -> set:
    """The refetch's own counts, which the README states beside the corpus figures.

    eval/legit-live.json records how many of the 36 refetched login pages each tool
    flagged. Those are not the corpus's bytes - the README says so in the sentence - but
    they are committed measurements, so their counts and rate belong in the set instead of
    being waved through or left unstated.
    """
    import json
    try:
        with open(os.path.join(ROOT, "eval", "legit-live.json"), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return pairs
    measured = data.get("measured") or {}
    total = measured.get("n")
    if isinstance(total, int) and total:
        for key in ("chainfish_flagged", "chainfish_bare_flagged", "phishkit_flagged",
                    "password_grep_flagged", "kit_hunter_flagged"):
            count = measured.get(key)
            if isinstance(count, int):
                pairs.add((count, total))
    return pairs


def refetch_curve_pairs(pairs: set) -> set:
    """The refetch curve's counts, which the README states band by band.

    eval/thresholds-refetch.json is derived from two committed measurement files, so its
    counts are measurements rather than restatements; the README quotes four of them.
    """
    import json
    try:
        with open(os.path.join(ROOT, "eval", "thresholds-refetch.json"), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return pairs
    for row in data.get("rows") or []:
        for flagged, total in ((row.get("kits_flagged"), row.get("kits_n")),
                               (row.get("legit_flagged"), row.get("legit_n"))):
            if isinstance(flagged, int) and isinstance(total, int) and total:
                pairs.add((flagged, total))
    return pairs


ROW = re.compile(r"^\|\s*(\d+)(?:\s*\([^)]*\))?\s*\|\s*(\d+)/(\d+)\s*\(([\d.]+)%\)\s*\|"
                 r"\s*(\d+)/(\d+)\s*\(([\d.]+)%\)\s*\|(?:[^|]*\|)?\s*$", re.M)


def threshold_rows(text: str, pairs: set) -> list:
    """The README's threshold table, checked row by row against eval/thresholds.json.

    A pair set is not enough here: 20/29 is a real figure - it is the kit detection with
    a page URL - so a threshold table row that says 20/29 at band 25 passes a pair check
    while disagreeing with the curve the file records. This is the same trap the facts
    page had, and the same fix.
    """
    import json
    problems = []
    with open(os.path.join(ROOT, "eval", "thresholds.json"), encoding="utf-8") as fh:
        curve = {row["threshold"]: row for row in json.load(fh)["rows"]}
    found = list(ROW.finditer(text))
    if not found:
        return ["README no longer states the threshold table, and it is the tool's main claim"]
    for match in found:
        band = int(match.group(1))
        row = curve.get(band)
        if row is None:
            problems.append("README states a threshold of %d and eval/thresholds.json has no row "
                            "there" % band)
            continue
        for label, said, counted, total, pct in (
                ("kits flagged", int(match.group(2)), row["kits_flagged"], row["kits_n"],
                 float(match.group(4))),
                ("login pages flagged", int(match.group(5)), row["legit_flagged"], row["legit_n"],
                 float(match.group(7)))):
            if (said, total) != (counted, row["kits_n"] if label == "kits flagged" else row["legit_n"]):
                problems.append("README says %d/%d %s at threshold %d and eval/thresholds.json "
                                "says %d/%d" % (said, total, label, band, counted,
                                                row["kits_n"] if label == "kits flagged"
                                                else row["legit_n"]))
            expected = round(100 * counted / (row["kits_n"] if label == "kits flagged"
                                              else row["legit_n"]), 1)
            if abs(expected - pct) > 0.05:
                problems.append("README says %.1f%% %s at threshold %d and the counts give %.1f%%"
                                % (pct, label, band, expected))
    return problems


WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
         "eight": 8, "nine": 9, "ten": 10}


# The two dated sentences about login pages, each a sequence of four figures tied to the four
# thresholds in order. A pair set cannot check them: 11 of 36 is a real figure here (chainfish
# with a URL), and 27 of 36 is a real figure too, so a swapped or substituted figure passes a
# membership test while contradicting the record the sentence is about. Measured 2 Jan 2027: the
# December sentence could be reordered and the refetch sentence could read 11 of 36, both green.
DECEMBER = re.compile(r"(\d+) of (\d+), (\d+) of (\d+), (\d+) of (\d+) and (\d+) of (\d+) "
                      r"real login pages flagged at the four thresholds")
REFETCH = re.compile(r"refetch on\s+2026-12-29 that flagged (\d+) of (\d+), (\d+) of (\d+), "
                     r"(\d+) of (\d+) and (\d+) of (\d+)")

# In threshold order, which is the order both sentences state them in.
ORDER = (15, 25, 40, 55)


def sequence_problems(text: str, pattern, record: str, what: str) -> list:
    import json
    with open(os.path.join(ROOT, "eval", record), encoding="utf-8") as fh:
        rows = {row["threshold"]: row for row in json.load(fh)["rows"]}
    found = list(pattern.finditer(text))
    if not found:
        return ["README no longer states %s, and that sentence is a dated finding" % what]
    problems = []
    for match in found:
        said = [(int(match.group(i)), int(match.group(i + 1))) for i in (1, 3, 5, 7)]
        for band, (count, total) in zip(ORDER, said):
            row = rows.get(band)
            if row is None:
                problems.append("%s has no row at threshold %d" % (record, band))
                continue
            if (count, total) != (row["legit_flagged"], row["legit_n"]):
                problems.append("README states %d of %d at threshold %d in %s, and %s records "
                                "%d of %d" % (count, total, band, what, record,
                                              row["legit_flagged"], row["legit_n"]))
    return problems


def comparison_claim(text: str) -> list:
    """A claim about "the N free tools compared in docs/COMPARISON.md" has to match that file.

    The README carried "no free tool in this category does this", which nothing can check.
    A named list makes the claim falsifiable, and this keeps the count in the sentence and
    the rows in the file from drifting apart.
    """
    problems = []
    path = os.path.join(ROOT, "docs", "COMPARISON.md")
    try:
        with open(path, encoding="utf-8") as fh:
            comparison = fh.read()
    except OSError:
        return ["README points at docs/COMPARISON.md and the file is not there"]
    section = comparison.split("## The comparison", 1)
    if len(section) != 2:
        return ["docs/COMPARISON.md has no '## The comparison' section"]
    table = section[1].split("\n## ", 1)[0]
    rows = [line for line in table.splitlines()
            if line.startswith("| ") and not line.startswith("| Tool") and "---" not in line]
    claims = re.findall(r"of the (\w+) free tools compared in `?docs/COMPARISON\.md`?", text)
    if not claims:
        return ["README no longer makes a claim about docs/COMPARISON.md, so the comparison "
                "has nothing pointing at it"]
    for word in claims:
        said = WORDS.get(word.lower())
        if said is None:
            problems.append("README says 'of the %s free tools compared', which is not a number "
                            "this check can count" % word)
        elif said != len(rows):
            problems.append("README says the comparison covers %s free tools and docs/COMPARISON.md "
                            "has %d rows" % (word, len(rows)))
    for superlative in ("no free tool", "no other tool", "the only tool"):
        if superlative in text:
            problems.append("README still says %r, which is a claim no file can check" % superlative)
    return problems


def main() -> int:
    with open(README, encoding="utf-8") as fh:
        text = fh.read()
    # A badge URL carries a version like 3.8%2B, which is not a figure the README states.
    text = re.sub(r"https?://\S+", " ", text)
    pairs = refetch_curve_pairs(refetch_pairs(demo_pairs(check_page.known_pairs())))
    rates = {round(100 * count / total, 1) for count, total in pairs if total}
    problems = []
    seen = set()
    for found in re.finditer(r"(\d[\d,]*) of (\d[\d,]*)", text):
        pair = (found.group(1).replace(",", ""), found.group(2).replace(",", ""))
        if pair in seen:
            continue
        seen.add(pair)
        if (int(pair[0]), int(pair[1])) in pairs:
            continue
        if pair in ALLOWED:
            continue
        problems.append("README states %s of %s, which no committed result produces"
                        % pair)
    for found in re.finditer(r"([\d.]+)%", text):
        value = round(float(found.group(1)), 1)
        if value in rates:
            continue
        problems.append("README states %s%%, which no committed count produces" % found.group(1))
    problems += threshold_rows(text, pairs)
    problems += sequence_problems(text, DECEMBER, "december-corpus.json",
                                  "the December login-page sentence")
    problems += sequence_problems(text, REFETCH, "thresholds-refetch.json",
                                  "the 2026-12-29 refetch sentence")
    problems += comparison_claim(text)

    if problems:
        for problem in sorted(set(problems)):
            print("readme: " + problem, file=sys.stderr)
        return 1
    print("readme: every stated pair and rate is one the committed measurements produce "
          "(%d pairs, %d rates)" % (len(seen), len(rates)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
