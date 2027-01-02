#!/usr/bin/env python3
"""Report README table rows that state a number their own named source file does not carry.

This is a report, not a guard, until it has been refined and tested: its resolver is still
naive about percentages stored as fractions, JSON pointers that stop short of the node holding
the number, and a source cell that is prose. A guard that reports 37 problems, most of them
noise, is one people switch off. docs/readme-check-findings.md records the first run.

A README row is a claim with a footnote: "Read from `eval/results.json` -> `suites[0]`".
The page guards check the built pages; this checks the markdown the pages are built from,
row by row, against the file each row names. Three failures, worded apart because they are
different defects:

  STALE                     the row states a number its named source does not carry, so the
                            number is from a run that has moved;
  UNOWNED                   the row states numbers and names no source, so nothing can ever
                            check it - the case where nobody chose the file;
  RIGHT NUMBER, WRONG COLUMN
                            the row states a number that is real, but belongs to a different
                            row's source. A pair check passes this; a column check catches it.

A table with no source column is outside this check entirely, and the summary counts those rows
rather than leaving them implied: "0 problems" over four rows is not a pass over a README of
sixty-six, and a reader should be able to see the difference without opening the file.

Cross-repository rows name the repository in the source cell: `loghawk:eval/results.json`.
Such a source is read at the commit this repository pins that repository at, not at its
origin/main, because a number checked against a newer commit than the one drawn is stale in
the way the pin exists to prevent.

    python3 scripts/readme_numbers_report.py --repo .
    python3 scripts/readme_numbers_report.py --repo ../loghawk --ref origin/main
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
# A pointer may name a key with a hyphen in it: eval/custody.json stores
# tamper_caught.object-byte-flip, and a class without "-" stopped the pointer at "object" and
# reported the row as naming a file that does not resolve.
SOURCE = re.compile(r"`?(?:([A-Za-z0-9_.-]+):)?`?`?([\w./-]+\.(?:json|csv|md|txt|html))`?"
                    r"(?:\s*(?:->|→)\s*`?([\w.\[\]-]+)`?)?")
CELL = re.compile(r"^\|(.*)\|\s*$")
POINTER = re.compile(r"([A-Za-z_][\w-]*)((?:\[\d+\])*)")
SOURCE_HEADER = re.compile(r"read from|source", re.I)


def git(repo: str, *args: str) -> str:
    result = subprocess.run(["git", "-C", repo] + list(args), capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit("git %s failed in %s: %s" % (" ".join(args), repo, result.stderr.strip()))
    return result.stdout


def norm(number: str) -> str:
    number = str(number).replace(",", "").rstrip(".")
    if "." in number:
        number = number.rstrip("0").rstrip(".")
    return number


def rounds_to(stated: str, known: set[str]) -> bool:
    """Does a number written to fewer places match a source value written to more?

    A row says 0.413 and the file says 0.4134. Comparing the strings calls that stale, and it
    is not: the row rounded. Only the places the row actually wrote are compared.
    """
    try:
        value = float(stated.replace(",", ""))
    except ValueError:
        return False
    places = len(stated.split(".")[1]) if "." in stated else 0
    if places == 0:
        return False
    for other in known:
        try:
            theirs = float(other)
        except ValueError:
            continue
        if abs(round(theirs, places) - value) < 1e-9:
            return True
    return False


def scaled(stated: str, known: set[str]) -> tuple[float, str] | None:
    """A row in MB against a file in bytes, or the reverse."""
    try:
        value = float(stated.replace(",", ""))
    except ValueError:
        return None
    # Only a byte count against a megabyte count, and only when the byte count is large enough
    # that the conversion is unambiguous. A "1 against 1004" match is arithmetic, not a unit.
    for factor, name in ((1e6, "bytes against MB"), (1e-6, "MB against bytes")):
        for other in known:
            try:
                theirs = float(other)
            except ValueError:
                continue
            if abs(theirs) < 1e5 and factor < 1:
                continue
            if theirs and abs(theirs * factor - value) <= max(abs(value) * 0.001, 0.05):
                return (theirs, name)
    return None


def numbers_of(node) -> set[str]:
    """Every number in a pointed node, including numbers inside strings."""
    out: set[str] = set()
    if isinstance(node, dict):
        for value in node.values():
            out |= numbers_of(value)
    elif isinstance(node, list):
        for value in node:
            out |= numbers_of(value)
    elif isinstance(node, bool) or node is None:
        pass
    elif isinstance(node, (int, float)):
        out.add(norm(str(node)))
    else:
        out |= {norm(n) for n in NUMBER.findall(str(node))}
    return out


def walk(doc, pointer: str):
    node = doc
    if not pointer:
        return node
    for name, indexes in POINTER.findall(pointer):
        if isinstance(node, dict) and name in node:
            node = node[name]
        else:
            return None
        for index in re.findall(r"\[(\d+)\]", indexes):
            if isinstance(node, list) and int(index) < len(node):
                node = node[int(index)]
            else:
                return None
    return node


def pin_of(repo: str, other: str) -> str | None:
    for path in ("figures.json", "results/figures.json"):
        try:
            doc = json.loads(git(repo, "show", "HEAD:%s" % path))
        except (SystemExit, ValueError):
            continue
        spec = (doc.get("tools") or {}).get(other) or {}
        commit = (spec.get("source") or {}).get("commit")
        if commit:
            return commit
    return None


def source_numbers(repo: str, name: str, path: str, pointer: str, cache: dict) -> set[str] | None:
    key = (name, path, pointer)
    if key in cache:
        return cache[key]
    target = repo
    # HEAD, not origin/main. On a push to the base branch origin/main is the commit before this
    # one, so a commit that fixes a stale row would be checked against the text it replaces and
    # could never pass. A sibling repository is still read at its pin: that is a different
    # question, and the pin is what makes a cross-repository number reproducible.
    ref = "HEAD"
    # A lane that writes "phishscope/weights.json" inside phishscope means weights.json: the
    # path repeats the repository it is already in. Strip it rather than resolve a doubled path.
    own = os.path.basename(repo.rstrip("/"))
    strip = (name or own).lower()
    # A path may repeat the repository it is already in ("phishscope/weights.json" inside
    # phishscope) or may genuinely live in a subdirectory of that name. Try the path as written
    # first, then the stripped one, so neither reading is lost.
    candidates = [path]
    if path.lower().startswith(strip + "/"):
        candidates.append(path[len(strip) + 1:])
    if name and name != own:
        target = os.path.join(os.path.dirname(os.path.abspath(repo)), name)
        if not os.path.isdir(target):
            cache[key] = None
            return None
        ref = pin_of(repo, name) or "origin/main"
    raw = None
    for candidate in candidates:
        result = subprocess.run(["git", "-C", target, "show", "%s:%s" % (ref, candidate)],
                                capture_output=True, text=True)
        if result.returncode == 0:
            raw = result.stdout
            path = candidate
            break
    if raw is None:
        cache[key] = None
        return None
    if path.endswith(".json"):
        try:
            node = walk(json.loads(raw), pointer)
        except ValueError:
            cache[key] = None
            return None
        cache[key] = numbers_of(node) if node is not None else None
    else:
        # In a CSV a comma separates fields, so it is not a thousands separator: reading
        # "191,0,191,0.0" as one number hid 191 entirely and reported the row as stale.
        text = raw.replace(",", " ") if path.endswith(".csv") else raw
        cache[key] = {norm(n) for n in NUMBER.findall(text)}
    return cache[key]


def rows_of(text: str):
    """(row label, cells, header cells) for every markdown table row with a source column."""
    header = None
    for line in text.splitlines():
        if line.startswith("#"):
            section = line.lstrip("#").strip()
            header = None
            yield ("section", section, None)
            continue
        if not line.strip().startswith("|"):
            header = None
            continue
        cells = [c.strip() for c in CELL.match(line.strip()).group(1).split("|")] if CELL.match(line.strip()) else []
        if not cells or all(set(c) <= set("-: ") for c in cells):
            continue
        if header is None:
            header = cells
            continue
        yield ("row", header, cells)


# HEAD, not origin/main. On a push to the base branch origin/main is the commit before this
# one, so a commit that fixes a stale row would be checked against the text it replaces and
# could never pass. A sibling repository is still read at its pin: that is a different
# question, and the pin is what makes a cross-repository number reproducible.
def check(repo: str, ref: str = "HEAD") -> tuple[list[str], int, int, int]:
    text = git(repo, "show", "%s:README.md" % ref)
    problems: list[str] = []
    cache: dict = {}
    notes: list[str] = []
    claims = {}
    try:
        claims = json.loads(git(repo, "show", "%s:docs/readme-claims.json" % ref))
    except (SystemExit, ValueError):
        claims = {}
    sections = {k.lower(): v for k, v in (claims.get("sections") or {}).items()}
    # A row can be declared not-a-detection-figure - a self-test count, a generator case count -
    # in docs/readme-claims.json. Such a row is reported as a NOTE, not as stale: a check that
    # cannot tell a self-test count from a detection figure must say so rather than make a lane
    # reword a correct sentence to get past it.
    not_figures = {k.lower(): v for k, v in (claims.get("not_detection_figures") or {}).items()}
    parsed = []
    notes: list[str] = []
    section = ""
    outside = 0
    for kind, header, cells in rows_of(text):
        if kind == "section":
            section = header
            continue
        if not any(SOURCE_HEADER.search(h) for h in header):
            # A table with no source column is outside this check, and a summary that says
            # "0 problems" without saying so reads as a pass over the whole README. Counted,
            # not failed: most such tables are prose or images, and turning them into problems
            # is how a report gets switched off.
            if any(NUMBER.search(c) for c in cells):
                outside += 1
            continue
        column = next(i for i, h in enumerate(header) if SOURCE_HEADER.search(h))
        if column >= len(cells):
            continue
        label = cells[0].replace("*", "").strip()
        # The first cell is IN the comparison. It is where a README row states the figure the row
        # is about - "| 40 (default "suspicious") | 10/29 (34.5%) |" - and dropping it meant this
        # guard compared the detail cells and never the claim. Found in the fleet on a README that
        # went from 38 numbers checked to 69 once its first cell was included.
        body = [c for i, c in enumerate(cells) if i != column]
        # A one-digit number ("1 of 300", "0 false positives") appears in every file on the
        # page; it cannot be evidence that a row is stale or in the wrong column.
        if label.lower() in not_figures:
            notes.append("NOTE %r: %s - not compared against a result file" %
                         (label, not_figures[label.lower()]))
            continue
        # "per 1,000 events" is a scale, not a measurement: 1,000 appears in every row that
        # states a rate, so it says nothing about where a number belongs.
        body = [re.sub(r"per\s+1,?000", "per thousand", cell) for cell in body]
        # Single digits are kept: 9 artefacts and 6 scenarios are figures this table exists to
        # check, and a length filter dropped every one of them before the comparison - the guard
        # was green over exactly the numbers a reader would see drift first. Only 0 and 1 are
        # skipped, because they are prose noise ("0 problems", "1 of 300") rather than values.
        stated = {norm(n) for cell in body for n in NUMBER.findall(cell)
                  if norm(n) not in ("0", "1")}
        found = SOURCE.findall(cells[column])
        matches = []
        for name, path, pointer in found:
            if not name and sections.get(section.lower()):
                name = sections[section.lower()]
            matches.append((name, path, pointer))
        # A row may name more than one file - the metrics in one, the corpus total in another.
        # Every named file is read and their numbers are unioned; a row is only unowned when it
        # names none.
        parsed.append((label, stated, matches))

    owned: list[tuple[str, set[str]]] = []
    for label, stated, matches in parsed:
        if not matches:
            if stated:
                problems.append("UNOWNED %r: states %s and names no source file, so nothing can "
                                "check it" % (label, ", ".join(sorted(stated)[:4])))
            continue
        known: set[str] = set()
        resolved = False
        for name, path, pointer in matches:
            numbers = source_numbers(repo, name, path, pointer or "", cache)
            if numbers is None:
                problems.append("UNOWNED %r: names %s%s, which does not resolve" %
                                (label, (name + ":" if name else ""), path))
                continue
            resolved = True
            known |= numbers
        if not resolved:
            continue
        owned.append((label, known))

    checked = 0
    for label, stated, matches in parsed:
        if not matches:
            continue
        known = set()
        names = []
        for name, path, pointer in matches:
            numbers = source_numbers(repo, name, path, pointer or "", cache)
            if numbers is None:
                continue
            known |= numbers
            names.append("%s%s" % (name + ":" if name else "", path))
        if not names:
            continue
        name = names[0]
        for number in sorted(stated):
            checked += 1
            if number in known or rounds_to(number, known):
                continue
            # A small integer turns up in half the files on a page: 5 and 50 are not evidence
            # that a number sat under the wrong header. Only a distinctive number - three or
            # more digits, or a decimal - is worth calling a column error.
            distinctive = len(number.split(".")[0]) >= 3 or "." in number
            elsewhere = [other for other, theirs in owned
                         if other != label and number in theirs] if distinctive else []
            unit = None
            try:
                value = float(number)
            except ValueError:
                value = None
            if value is not None and ("." in number or value != int(value)):
                for other_unit, label_unit in ((value / 100, "a fraction"), (value * 100, "a percentage")):
                    if ("%g" % other_unit) in known:
                        unit = (other_unit, label_unit)
                        break
            if unit is None:
                scale = scaled(number, known)
                if scale is not None:
                    problems.append("NOTE UNIT %r: states %s, and the source carries %g - %s" %
                                    (label, number, scale[0], scale[1]))
                    continue
            if unit is not None:
                problems.append("UNIT %r: states %s, and the source carries %g - the row says a "
                                "percentage where the file stores %s, or the reverse"
                                % (label, number, unit[0], "a fraction" if unit[1] == "a fraction"
                                   else "a percentage"))
                continue
            if elsewhere:
                problems.append("RIGHT NUMBER, WRONG COLUMN %r: states %s, which is real but belongs "
                                "to %r" % (label, number, elsewhere[0]))
            else:
                problems.append("STALE %r: states %s and %s does not carry it" %
                                (label, number, ", ".join(names)))
    # A unit mismatch is information, not a defect: the row states the right number in the unit
    # a reader wants and the file stores it in another. It is printed as a note and does not fail.
    problems = notes + [("NOTE " + p if p.startswith("UNIT ") else p) for p in problems]
    return problems, len(parsed), checked, outside



def _node(repo: str, ref: str, path: str, pointer: str, cache: dict):
    if (path, pointer) in cache:
        return cache[(path, pointer)]
    try:
        doc = json.loads(git(repo, "show", "%s:%s" % (ref, path)))
    except (SystemExit, ValueError):
        cache[(path, pointer)] = None
        return None
    value = walk(doc, pointer)
    cache[(path, pointer)] = value
    return value


def _pct(numerator: float, denominator: float) -> str:
    from decimal import Decimal, ROUND_HALF_UP
    if not denominator:
        return "?"
    value = (Decimal(str(numerator)) * 100 / Decimal(str(denominator))).quantize(
        Decimal("0.1"), rounding=ROUND_HALF_UP)
    return "%s%%" % value


def arithmetic_problems(repo: str, ref: str, text: str, cache: dict) -> list:
    """Rows whose numbers are computed, recomputed from the record they name.

    A row with no source cell is not necessarily unsourced: the detection table prints
    percentages of counts that eval/results.json holds. The declaration says which counts, which
    operation and which rounding, so this recomputes the printed value rather than comparing two
    numbers it happens to hold - a percentage that moved because a count moved is the case it
    exists for.
    """
    path = os.path.join(repo, "docs", "readme-arithmetic.json")
    if not os.path.exists(path):
        return []
    declared = json.load(open(path, encoding="utf-8")).get("rows") or []
    out = []
    for row in declared:
        label = row.get("label", "")
        line = next((l for l in text.split("\n") if l.startswith("| %s |" % label)), None)
        if line is None:
            out.append("ARITHMETIC %r: the declaration names a row the page does not carry" % label)
            continue
        for column in row.get("columns") or []:
            operation = column.get("operation")
            if operation == "percent":
                num = _node(repo, ref, column["numerator"][0], column["numerator"][1], cache)
                den = _node(repo, ref, column["denominator"][0], column["denominator"][1], cache)
                if num is None or den is None:
                    out.append("ARITHMETIC %r: the record does not carry the counts" % label)
                    continue
                want = _pct(num, den)
            elif operation == "gap":
                ln, ld = column["left"][1], column["left"][2]
                rn, rd = column["right"][1], column["right"][2]
                lnum = _node(repo, ref, column["left"][0], ln, cache)
                lden = _node(repo, ref, column["left"][0], ld, cache)
                rnum = _node(repo, ref, column["right"][0], rn, cache)
                rden = _node(repo, ref, column["right"][0], rd, cache)
                if None in (lnum, lden, rnum, rden):
                    out.append("ARITHMETIC %r: the record does not carry the counts" % label)
                    continue
                from decimal import Decimal, ROUND_HALF_UP
                left = Decimal(str(lnum)) * 100 / Decimal(str(lden))
                right = Decimal(str(rnum)) * 100 / Decimal(str(rden))
                want = "%s points" % (left - right).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
            else:
                out.append("ARITHMETIC %r: unknown operation %r" % (label, operation))
                continue
            if want not in line:
                printed = column.get("printed", "")
                out.append("ARITHMETIC %r: the page says %r and the record gives %s"
                           % (label, printed or "something else", want))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", default=".")
    ap.add_argument("--ref", default="HEAD", help="git ref to read (default HEAD)")
    args = ap.parse_args(argv)
    repo = os.path.abspath(args.repo)
    name = os.path.basename(repo.rstrip("/"))
    try:
        problems, rows, checked, outside = check(repo, args.ref)
    except SystemExit as exc:
        # A repo with no such table is a comparison this guard did not make, not one it made and
        # found clean. Returning 0 here meant a repository with no table at all read as a pass -
        # the same shape as check_readme_render's skipped network checks, which also returned 0
        # until 2 Jan 2027.
        print("undecided %s: %s" % (name, exc))
        return 3
    # A unit note is not a defect: the row states the right number in the unit a reader wants,
    # and the file stores it in another. It is worth printing and not worth failing.
    problems = list(problems) + arithmetic_problems(repo, args.ref, git(repo, "show", "%s:README.md" % args.ref), {})
    notes = [p for p in problems if p.startswith("NOTE")]
    failures = [p for p in problems if not p.startswith("NOTE")]
    for note in notes:
        print("  .", note)
    for problem in failures:
        print("  -", problem)
    kinds = {}
    for problem in failures:
        kinds[problem.split(" ")[0].rstrip(":")] = kinds.get(problem.split(" ")[0].rstrip(":"), 0) + 1
    print("%-14s %d row(s) with a named source, %d number(s) checked, %d problem(s), %d note(s), "
          "%d row(s) in tables that name no source (not checked)%s"
          % (name, rows, checked, len(failures), len(notes), outside,
             "".join(" %s=%d" % (k, v) for k, v in sorted(kinds.items()))))
    if checked == 0:
        print("  - EXAMINED NOTHING %s: no row with a named source and a number, so this run is "
              "not a pass" % name)
        return 1
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
