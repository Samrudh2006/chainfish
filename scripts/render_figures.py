#!/usr/bin/env python3
"""Publish every figure this tool stands behind as a file a reader can open at HEAD.

A figure used to be cited by the commit that produced it. A commit is provenance:
it says where a number came from, and it stops being a useful gate the moment a
history is rewritten or a clone is shallow, because then a correct number looks
untraceable. This file is the gate instead. Each figure names the file it lives in
and the keys inside it, so anyone - a person, a hub page, a guard - can read the
value at HEAD and compare.

    python3 scripts/render_figures.py            # write results/figures.json
    python3 scripts/render_figures.py --check    # fail when a value disagrees

A figure that is not derivable from a file (a superseded number kept in prose so
the correction stays visible) carries "derivable": false and must still appear in
the file it names, so it cannot quietly disappear either.

The check resolves the published keys against the published file, not against the
table below, so a figure that was pointed at the wrong key fails as well.

A figure the hub lists under a name of its own carries "hub_name": the hub's label,
so the hub can match this entry without either side guessing. A label is only written
down when this repository knows which number the label means; a label that could be
either of two curves is left off and reported instead.
"""
from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results", "figures.json")

RESULTS = "eval/results.json"
PHRESH = "eval/phreshphish.json"
CUSTODY = "eval/custody.json"
THRESHOLDS = "eval/thresholds.json"
FACTS = "docs/facts.html"


def _of_n(part, whole):
    return "%d of %d" % (part, whole)


def _of_n_pct(part, whole):
    return "%d of %d (%.1f%%)" % (part, whole, round(part / whole * 100.0, 1) if whole else 0.0)


# (name, file, keys, renderer, note). The first key is the figure; the second is the
# sample it is out of.
FIGURES = [
    ("case packs verifying end to end", RESULTS,
     ["kits.chainfish_verify_pass", "kits.n"], _of_n,
     "every kit case pack re-verifies against its own record"),
    ("kit pages detected without a URL", RESULTS,
     ["kits.chainfish_harvest_detected", "kits.n"], _of_n_pct,
     "verdict malicious or suspicious with a named harvesting form, bare file"),
    ("kit pages detected with a page URL", RESULTS,
     ["kits_with_url.chainfish_harvest_detected", "kits_with_url.n"], _of_n_pct,
     "same pages with a neutral placeholder host, so the effect of having a host is isolated"),
    ("benign samples verifying end to end", RESULTS,
     ["legit.chainfish_verify_pass", "legit.n"], _of_n,
     "every benign login page re-verifies against its own record; the sample the "
     "false-positive figures are out of"),
    ("real login pages flagged without a URL", RESULTS,
     ["legit.chainfish_flagged", "legit.n"], _of_n_pct,
     "false positives on real login pages; the host is not supplied"),
    ("real login pages flagged with a page URL", RESULTS,
     ["legit_with_url.chainfish_flagged", "legit_with_url.n"], _of_n_pct,
     "the tool's own URL supplied; the cost of the host signals"),
    ("distinct login page captures", RESULTS,
     ["legit.distinct_sha256", "legit.n"], _of_n,
     "wpguardian.com and wpguardian.io serve byte-identical pages; both are counted, "
     "because the host is part of what the tool judges"),
    ("openly licensed corpus, phishing pages detected", PHRESH,
     ["phish_detected", "sample.phish"], _of_n_pct,
     "PhreshPhish test split, CC-BY-4.0, bare file; the worst number this project publishes"),
    ("openly licensed corpus, benign pages flagged", PHRESH,
     ["benign_flagged", "sample.benign"], _of_n_pct,
     "same sample, benign label"),
    ("openly licensed corpus, phishing pages detected with the URL", PHRESH,
     ["phish_detected_with_url", "sample.phish"], _of_n_pct,
     "same pages with a neutral placeholder host; the host signals are what move this column"),
    ("openly licensed corpus, benign pages flagged with the URL", PHRESH,
     ["benign_flagged_with_url", "sample.benign"], _of_n_pct,
     "the price of the same host signals on the benign column"),
    ("phishing pages carrying a credential form", PHRESH,
     ["phish_with_password_form", "sample.phish"], _of_n,
     "the rule needs a form to fire; most of these pages are redirect or interstitial stubs"),
    ("phishing pages scoring zero", PHRESH,
     ["phish_scoring_zero", "sample.phish"], _of_n,
     "the measured cause of the detection number above, not an excuse for it"),
    ("true positives at threshold 15", THRESHOLDS,
     ["rows.{row}.kits_flagged", "rows.{row}.kits_n"], _of_n,
     "kit pages flagged at the 15 band, bare file; the default band is 40 and flags 10 of 29"),
    ("false positives at threshold 15", THRESHOLDS,
     ["rows.{row}.legit_flagged", "rows.{row}.legit_n"], _of_n,
     "real login pages flagged at the same band, bare file; the price of the low cutoff"),
    ("custody case packs verifying end to end", CUSTODY,
     ["verify_pass", "samples"], _of_n,
     "twenty kits sealed, then re-verified from the pack alone"),
    ("ledger truncation caught", CUSTODY,
     ["tamper_caught.ledger-truncate", "samples"], _of_n,
     "the last entry of the ledger removed, one case at a time"),
]

# The hub lists some of these under a name of its own. Written down only where this
# repository knows which number the hub's label means; nothing is guessed here.
HUB = {
    "case packs verifying end to end": "Kit samples verified",
    "benign samples verifying end to end": "Benign samples verified",
    "true positives at threshold 15": "True positives at threshold 15",
    "false positives at threshold 15": "False positives at threshold 15",
}

# Kept in prose because there is no field to read: these were measured, written into
# the page, and are not carried by any results file. The correction is the point, so
# they stay published rather than being dropped for being inconvenient to derive.
SUPERSEDED = [
    ("phishing detection at the weak-signal band, before and after the URL signals", "9 of 40 to 16 of 40",
     FACTS, "superseded: the band was measured by hand on this sample and no results file carries it"),
    ("phishing pages a redirect rule fired on", "0 of 40",
     FACTS, "reverted rather than shipped: a rule that fires on nothing is a feature without evidence"),
    ("phishing pages whose title names a brand the host does not own, after diacritic folding",
     "0 of 40 to 9 of 40", FACTS, "the matcher got better; the score did not"),
    ("benign pages whose title names a brand the host does not own, after diacritic folding",
     "0 of 40 to 1 of 40", FACTS, "the other direction of the same change"),
]


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
        return json.load(handle)


def _resolve(document, key):
    node = document
    for part in key.split("."):
        node = node[int(part)] if isinstance(node, list) else node[part]
    return node


def _row(document, threshold):
    """The index of the threshold row this file holds, found by value and not by position.

    The keys of a threshold figure name that row by index, so a reordering in the file
    has to be noticed here rather than quietly publishing a different band.
    """
    for index, row in enumerate(document.get("rows") or []):
        if row.get("threshold") == threshold:
            return index
    raise SystemExit("figures: %s has no row at threshold %s, so the figures that name it "
                     "cannot be published" % (THRESHOLDS, threshold))


def _version():
    try:
        with open(os.path.join(ROOT, "chainfish", "__init__.py"), encoding="utf-8") as handle:
            found = re.search(r'__version__\s*=\s*"([^"]+)"', handle.read())
        return found.group(1) if found else None
    except OSError:
        return None


def build():
    figures = []
    for name, rel, keys, render, note in FIGURES:
        document = _read(rel)
        if any("{row}" in key for key in keys):
            keys = [key.replace("{row}", str(_row(document, 15))) for key in keys]
        values = [_resolve(document, key) for key in keys]
        figure = {
            "name": name,
            "value": render(*values),
            "file": rel,
            "keys": keys,
            "computed": values,
            "note": note,
            "derivable": True,
        }
        if name in HUB:
            figure["hub_name"] = HUB[name]
        figures.append(figure)
    for name, value, rel, note in SUPERSEDED:
        figures.append({
            "name": name,
            "value": value,
            "file": rel,
            "keys": [],
            "computed": None,
            "note": note,
            "derivable": False,
        })
    return {
        "_comment": "Every figure this tool publishes, with the file it lives in and the keys inside it. "
                    "A citation reads this file at HEAD; a commit is provenance, not the gate.",
        "tool": "chainfish",
        "version": _version(),
        "measurement_generated": _read(RESULTS).get("generated"),
        "figures": figures,
    }


def check():
    try:
        with open(OUT, encoding="utf-8") as handle:
            published = json.load(handle)
    except (OSError, ValueError) as exc:
        print("figures: results/figures.json is missing or unreadable (%s); "
              "run python3 scripts/render_figures.py" % exc, file=sys.stderr)
        return 1

    problems = []
    have = {f.get("name"): f for f in published.get("figures") or []}
    table = {name: (rel, keys, render, note) for name, rel, keys, render, note in FIGURES}
    prose = {name: (value, rel, note) for name, value, rel, note in SUPERSEDED}

    for name in sorted(set(have) - set(table) - set(prose)):
        problems.append("%r is published and no measurement produces it any more" % name)
    for name in sorted((set(table) | set(prose)) - set(have)):
        problems.append("%r is not published in results/figures.json" % name)

    for name in sorted(set(have) & set(table)):
        entry = have[name]
        rel, keys, render, note = table[name]
        try:
            document = _read(entry.get("file") or "")
            if any("{row}" in key for key in keys):
                keys = [key.replace("{row}", str(_row(document, 15))) for key in keys]
            values = [_resolve(document, key) for key in (entry.get("keys") or [])]
            says = render(*values)
        except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
            problems.append("%r points at %r / %r, which cannot be read (%s)"
                            % (name, entry.get("file"), entry.get("keys"), exc))
            continue
        if entry.get("value") != says:
            problems.append("%r publishes %s; %s (%s) says %s"
                            % (name, entry.get("value"), entry.get("file"),
                               ", ".join(entry.get("keys") or []), says))
        if (entry.get("file"), entry.get("keys"), entry.get("note")) != (rel, keys, note):
            problems.append("%r does not name the file, keys and note the measurement is written against"
                            % name)
        if entry.get("derivable") is not True:
            problems.append("%r is derivable from its file and is published as not derivable" % name)
        if entry.get("hub_name") != HUB.get(name):
            problems.append("%r is published under the hub label %r and this repository says %r"
                            % (name, entry.get("hub_name"), HUB.get(name)))

    for name in sorted(set(have) & set(prose)):
        entry = have[name]
        value, rel, note = prose[name]
        try:
            with open(os.path.join(ROOT, entry.get("file") or ""), encoding="utf-8") as handle:
                body = handle.read()
        except OSError as exc:
            problems.append("%r names %r, which cannot be read (%s)" % (name, entry.get("file"), exc))
            continue
        if entry.get("value") != value:
            problems.append("%r publishes %s; %s explains %s" % (name, entry.get("value"), rel, value))
        if entry.get("value") not in body:
            problems.append("%r is superseded prose in %s, and %s is no longer in it"
                            % (name, rel, entry.get("value")))
        if entry.get("derivable") is not False:
            problems.append("%r has no field to read and is published as derivable" % name)

    labels = [f.get("hub_name") for f in have.values() if f.get("hub_name")]
    for label in sorted({l for l in labels if labels.count(l) > 1}):
        problems.append("two figures claim the hub label %r; one of them is mapped wrong" % label)

    if problems:
        for problem in problems:
            print("figures: " + problem, file=sys.stderr)
        return 1
    print("figures: %d published, every derivable value matches the file and key it names at HEAD"
          % len(have))
    return 0


def main():
    if "--check" in sys.argv[1:]:
        return check()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(build(), handle, indent=1)
        handle.write("\n")
    print("wrote results/figures.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
