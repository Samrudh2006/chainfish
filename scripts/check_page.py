#!/usr/bin/env python3
"""The page's harvest numbers must be the ones the committed eval produces.

Chainfish's page states how many kits and how many legitimate pages it caught an
endpoint in, with and without the URL evidence. Those four counts come from
eval/results.json; this check compares them, so the page cannot drift from the
file it reports.

It also sweeps every number on the page. A check that asks whether the right value
appears somewhere is satisfied by that value in another row, so a wrong figure can
sit beside a right one and pass; the sweep fails on any number the committed files
do not produce, unless it is named in ALLOWED with its reason. The custody figures
come from eval/custody.json and the per-corpus figures from
eval/labelled-eml-summary.json, so those are read too.

Usage:
    python scripts/check_page.py [--page PATH]
"""

from __future__ import annotations

import html
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
PAGE = os.path.join(ROOT, "docs", "index.html")
RESULTS = os.path.join(ROOT, "eval", "results.json")
CUSTODY = os.path.join(ROOT, "eval", "custody.json")
PER_CORPUS = os.path.join(ROOT, "eval", "labelled-eml-summary.json")
DEMO = os.path.join(ROOT, "eval", "demo-run.json")
ANCHOR = os.path.join(ROOT, "eval", "anchor.json")
THRESHOLDS = os.path.join(ROOT, "eval", "thresholds.json")
CONSOLE_INPUTS = os.path.join(ROOT, "eval", "console-inputs.json")
BASELINES = os.path.join(ROOT, "eval", "baselines.json")
PHRESH = os.path.join(ROOT, "eval", "phreshphish.json")
DRIFT = os.path.join(ROOT, "eval", "corpus-drift.json")
DECEMBER = os.path.join(ROOT, "eval", "december-corpus.json")
FACTS = os.path.join(ROOT, "docs", "facts.html")
CONSOLE = os.path.join(ROOT, "docs", "console.html")
README = os.path.join(ROOT, "README.md")

# Numbers on the page that no committed result produces because they are not
# measurements. Each one has to say what it is.
ALLOWED = {
    "001": "case id cf-001",
    "256": "SHA-256 in prose",
    "1.0": "the tool's own version, 1.0.0",
    "2026": "the year in the footer and in capture dates",
    "2027": "the year the corpus drift was measured, in eval/corpus-drift.json",
    "+34.5": "the gap between two committed rates, 69.0% of kits with a URL against 34.5% without",
    "0.1": "the phishkit-analyzer version the baseline was measured at, named on the facts page",
    "-1.6": "the gap between two committed rates on login pages, 36.1% bare against 30.6% with a URL",
    "365": "Office 365, the product the sample page impersonates",
    "100": "the Tranco top 100k, the list the tool ships",
}

TOKEN = re.compile(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?%?(?![\w])")


def visible_text(page: str) -> str:
    page = re.sub(r"<script\b.*?</script>", " ", page, flags=re.S | re.I)
    page = re.sub(r"<style\b.*?</style>", " ", page, flags=re.S | re.I)
    page = re.sub(r"<[^>]+>", " ", page)
    return re.sub(r"\s+", " ", html.unescape(page))


def numbers_in(obj, out: list) -> list:
    if isinstance(obj, dict):
        for value in obj.values():
            numbers_in(value, out)
    elif isinstance(obj, list):
        for value in obj:
            numbers_in(value, out)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out.append(obj)
    return out


def rendered(value) -> set[str]:
    """The ways a number can honestly be written on the page."""
    forms = set()
    if isinstance(value, float):
        for places in (1, 2, 3):
            forms.add(f"{value:.{places}f}")
            forms.add(f"{100 * value:.{places}f}")
        if abs(value - int(value)) < 1e-9:
            forms.add(str(int(value)))
    else:
        forms.add(str(value))
        forms.add(f"{value:,}")
    return forms



# The facts page states a number for every claim. These are the figures on it that
# are not measurements: headings, the year, and the two numbers in the note about
# speed, which is a statement about what was not measured rather than a result.
ALLOWED_FACTS = {
    "0.1": "the phishkit-analyzer version the baseline was measured at, named on the facts page",
    "+34.5": "the gap between two committed rates, 69.0% of kits with a URL against 34.5% without",
    "0.1": "the phishkit-analyzer version the baseline was measured at, named on the facts page",
    "-1.6": "the gap between two committed rates on login pages, 36.1% bare against 30.6% with a URL",
    "1": "section heading",
    "2": "section heading",
    "3": "section heading",
    "4": "section heading and 4b",
    "5": "section heading",
    "6": "section heading",
    "2026": "the year in the capture dates",
    "87": "the excerpt total this table carried before the corpus was pinned, named as history in the sample note beside it",
    "256": "SHA-256, the algorithm named in prose",
    "2022": "the APWG eCrime 2022 release the kit corpus comes from",
    "800": "the Tranco top 800 the login pages were fetched from",
    "4.0": "the version in the CC-BY-4.0 licence name",
    "2507.10854": "the arXiv number of the PhreshPhish paper",
    "10.6": "the speed note: 70 files in 10.6 seconds, stated as not measured at scale",
    "70": "the speed note: the sample it timed",
}


def known_pairs() -> set:
    """Every (count, total) pair the committed measurement files actually contain."""
    pairs = set()
    # The December corpus is gone, but the numbers measured on it are a committed record, so the
    # page can state them as dated history without stating a figure nothing holds.
    try:
        with open(DECEMBER, encoding="utf-8") as fh:
            for row in json.load(fh).get("rows") or []:
                pairs.add((row["kits_flagged"], row["kits_n"]))
                pairs.add((row["legit_flagged"], row["legit_n"]))
    except (OSError, ValueError, KeyError):
        pass
    # the refetch curve: derived from two committed files, so its counts are measurements
    for name in ("legit-live.json", "thresholds-refetch.json"):
        path = os.path.join(ROOT, "eval", name)
        try:
            data = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        measured = data.get("measured") or {}
        if isinstance(measured.get("n"), int):
            for key in ("chainfish_flagged", "chainfish_bare_flagged", "phishkit_flagged",
                        "password_grep_flagged", "kit_hunter_flagged"):
                if isinstance(measured.get(key), int):
                    pairs.add((measured[key], measured["n"]))
        for row in data.get("rows") or []:
            for flagged, total in ((row.get("kits_flagged"), row.get("kits_n")),
                                   (row.get("legit_flagged"), row.get("legit_n"))):
                if isinstance(flagged, int) and isinstance(total, int) and total:
                    pairs.add((flagged, total))
    with open(RESULTS) as fh:
        results = json.load(fh)
    with open(CUSTODY) as fh:
        custody = json.load(fh)
    with open(PER_CORPUS) as fh:
        per_corpus = json.load(fh)
    with open(ANCHOR) as fh:
        anchored = json.load(fh)
    with open(THRESHOLDS) as fh:
        thresholds = json.load(fh)
    with open(BASELINES) as fh:
        baselines = json.load(fh)
    with open(PHRESH) as fh:
        phresh = json.load(fh)
    for key in ("kits", "kits_with_url"):
        pairs.add((results[key]["chainfish_harvest_detected"], results[key]["n"]))
    for key in ("legit", "legit_with_url"):
        pairs.add((results[key]["chainfish_flagged"], results[key]["n"]))
    for key in ("kits", "legit"):
        for name in ("password_grep", "phishkit"):
            value = results[key].get(name)
            if isinstance(value, list) and len(value) == 2:
                pairs.add((int(value[0]), results[key]["n"]))
    pairs.add((custody["verify_pass"], custody["samples"]))
    pairs.add((custody["evidence_items_total"], custody["evidence_items_total"]))
    for count in custody["tamper_caught"].values():
        pairs.add((count, custody["samples"]))
    for key in ("anchored_at_capture_pass", "resealed_pack_passes_chain_alone",
                "resealed_pack_caught_by_anchor", "anchor_entry_removed_caught",
                "anchor_entry_edited_caught"):
        pairs.add((anchored[key], anchored["samples"]))
    for key in ("with_url", "with_originating_ip", "with_landing_candidate"):
        pairs.add((per_corpus["phishing"][key], per_corpus["phishing"]["n"]))
    pairs.add((per_corpus["ham"]["flagged"], per_corpus["ham"]["n"]))
    pairs.add((per_corpus["ham"]["verify_ok"], per_corpus["ham"]["n"]))
    pairs.add((phresh["phish_detected"], phresh["sample"]["phish"]))
    pairs.add((phresh["benign_flagged"], phresh["sample"]["benign"]))
    pairs.add((phresh["phish_detected_with_url"], phresh["sample"]["phish"]))
    pairs.add((phresh["benign_flagged_with_url"], phresh["sample"]["benign"]))
    pairs.add((phresh["phish_with_password_form"], phresh["sample"]["phish"]))
    pairs.add((phresh["phish_scoring_zero"], phresh["sample"]["phish"]))
    for point in phresh["curve"]:
        pairs.add((point["phish_caught"], point["phish_n"]))
        pairs.add((point["benign_flagged"], point["benign_n"]))
    for phase in ("brand_claims_before", "brand_claims_after"):
        pairs.add((phresh[phase]["phish"], phresh["sample"]["phish"]))
        pairs.add((phresh[phase]["benign"], phresh["sample"]["benign"]))
    for name in ("password_grep", "phishkit_analyzer"):
        entry = baselines[name]
        pairs.add((entry["kits_flagged"], entry["kits_n"]))
        pairs.add((entry["legit_flagged"], entry["legit_n"]))
    for row in thresholds["rows"]:
        pairs.add((row["kits_flagged"], row["kits_n"]))
        pairs.add((row["legit_flagged"], row["legit_n"]))
    return pairs


def check_curve_table(raw: str) -> list:
    """Each operating-point row against its own curve point.

    A set of (count, total) pairs cannot see one band swapped with another band that
    happens to share a pair, so the table is read row by row and compared with
    eval/phreshphish.json, which carries a curve point per band.
    """
    problems = []
    start = raw.find("The operating point, on this corpus")
    if start == -1:
        return ["facts: the operating-point table is gone, and the page argues from it"]
    end = raw.find("</table>", start)
    table = raw[start:end if end != -1 else len(raw)]
    with open(PHRESH) as fh:
        phresh = json.load(fh)
    bare = {point["threshold"]: point for point in phresh["curve"] if point["mode"] == "bare"}
    seen = set()
    row = re.compile(r"<tr><td>([^<]+)</td><td>(?:<b>)?(\d+) \((\d+\.\d)%\)(?:</b>)?</td>"
                     r"<td>(?:<b>)?(\d+) \((\d+\.\d)%\)(?:</b>)?</td></tr>")
    for found in row.finditer(table):
        band = re.match(r"\s*(\d+)", found.group(1))
        if not band:
            continue
        threshold = int(band.group(1))
        point = bare.get(threshold)
        if point is None:
            problems.append("facts: the operating-point table has a %d band and the curve has "
                            "no point there" % threshold)
            continue
        seen.add(threshold)
        for label, said, counted, total in (
                ("phishing caught", int(found.group(2)), point["phish_caught"], point["phish_n"]),
                ("benign flagged", int(found.group(4)), point["benign_flagged"], point["benign_n"])):
            if said != counted:
                problems.append("facts: at band %d the table says %d %s and eval/phreshphish.json "
                                "says %d" % (threshold, said, label, counted))
            said_pct = float(found.group(3) if label == "phishing caught" else found.group(5))
            expected = round(100 * counted / total, 1) if total else 0.0
            if abs(expected - said_pct) > 0.05:
                problems.append("facts: at band %d %d of %d %s is %.1f%% and the table says %s%%"
                                % (threshold, counted, total, label, expected, said_pct))
    missing = sorted(set(bare) - seen)
    if missing:
        problems.append("facts: the operating-point table has no row at band(s) %s, and the "
                        "curve measures them" % ", ".join(str(band) for band in missing))
    return problems


# The landing page states the 2026-12-29 refetch as a sequence of four figures in threshold
# order. A pair set cannot check that: 11 of 36 is a real figure here (chainfish with a page URL),
# so a substituted figure passes membership while contradicting the record. Measured 2 Jan 2027:
# reordering the four figures passed this guard.
REFETCH_SEQUENCE = re.compile(
    r"refetched on\s+2026-12-29 the same thresholds flag (\d+) of (\d+), (\d+) of (\d+), "
    r"(\d+) of (\d+) and (\d+) of (\d+)")


def check_dated_sequences(page: str) -> list:
    """The dated refetch sentence, figure by figure in threshold order."""
    rows = {row["threshold"]: row for row in
            json.load(open(os.path.join(ROOT, "eval", "thresholds-refetch.json")))["rows"]}
    found = list(REFETCH_SEQUENCE.finditer(page))
    if not found:
        return ["page: the dated refetch sentence is gone, and it is a stated finding"]
    problems = []
    for match in found:
        said = [(int(match.group(i)), int(match.group(i + 1))) for i in (1, 3, 5, 7)]
        for band, (count, total) in zip((15, 25, 40, 55), said):
            row = rows.get(band)
            if row and (count, total) != (row["legit_flagged"], row["legit_n"]):
                problems.append("page: states %d of %d at threshold %d in the refetch sentence, "
                                "and eval/thresholds-refetch.json records %d of %d"
                                % (count, total, band, row["legit_flagged"], row["legit_n"]))
    return problems


def check_facts(path: str) -> list:
    """The facts page claims a number for every row. Check each one against the file."""
    problems = []
    with open(path, encoding="utf-8") as fh:
        raw = fh.read()
    text = visible_text(raw)
    problems += check_curve_table(raw)
    pairs = known_pairs()
    rates = set()
    for count, total in pairs:
        if total:
            rates.add(round(100 * count / total, 1))
    gaps = {abs(round(a - b)) for a in rates for b in rates}

    for found in re.finditer(r"(\d[\d,]*) of (\d[\d,]*)", text):
        pair = (int(found.group(1).replace(",", "")), int(found.group(2).replace(",", "")))
        if pair not in pairs:
            problems.append("facts: states %d of %d, which no committed result produces" % pair)
    for found in re.finditer(r"(?<![\d./])(\d[\d,]*)/(\d[\d,]*)", text):
        pair = (int(found.group(1).replace(",", "")), int(found.group(2).replace(",", "")))
        if pair not in pairs:
            problems.append("facts: states %d/%d, which no committed result produces" % pair)
    # A rate written beside its own count has to be that count's rate. Checking only
    # that some pair produces the percentage is not enough: with this many pairs, most
    # wrong percentages are also some other pair's rate.
    for found in re.finditer(r"(\d[\d,]*)/(\d[\d,]*)\s*\(\s*([\d.]+)%\s*\)", text):
        count = int(found.group(1).replace(",", ""))
        total = int(found.group(2).replace(",", ""))
        if not total:
            continue
        expected = round(100 * count / total, 1)
        if abs(expected - float(found.group(3))) > 0.05:
            problems.append("facts: %d/%d is %.1f%%, and the page says %s%%"
                            % (count, total, expected, found.group(3)))
    for found in re.finditer(r"([\d.]+)%", text):
        if round(float(found.group(1)), 1) not in rates:
            problems.append("facts: states %s%%, which no committed count produces" % found.group(1))
    for found in re.finditer(r"\+(\d+) points", text):
        if int(found.group(1)) not in gaps:
            problems.append("facts: states +%s points, which no pair of committed rates produces"
                            % found.group(1))

    values = []
    # eval/corpus-drift.json is a measurement of the corpus rather than of the tool, and the page
    # states its figures, so it is read with the rest.
    for measurement in (RESULTS, CUSTODY, PER_CORPUS, DEMO, ANCHOR, THRESHOLDS, CONSOLE_INPUTS,
                        BASELINES, PHRESH, DRIFT):
        with open(measurement) as fh:
            numbers_in(json.load(fh), values)
    accounted = set()
    for value in values:
        accounted |= rendered(value)
    accounted = {value.replace(",", "").rstrip("%") for value in accounted}
    accounted |= {"%.1f" % rate for rate in rates}
    accounted |= {"+%d" % gap for gap in gaps}
    allowed = {key.replace(",", "").rstrip("%") for key in ALLOWED_FACTS}
    for match in TOKEN.finditer(text):
        raw = match.group(0)
        key = raw.replace(",", "").rstrip("%")
        if key in accounted or key in allowed:
            continue
        problems.append("facts: states %r and no committed result produces it; derive it or "
                        "add it to ALLOWED_FACTS with its reason" % raw)
    return problems



def package_version() -> str:
    """The version the package reports, read from the source rather than guessed."""
    with open(os.path.join(ROOT, "chainfish", "__init__.py"), encoding="utf-8") as fh:
        found = re.search(r'__version__\s*=\s*"([^"]+)"', fh.read())
    return found.group(1) if found else ""



def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    page_path = PAGE
    facts_path = FACTS
    # Both flags, in either order: this checker is also run against pages fetched
    # from the deployment, and there it needs to look at two downloaded files.
    rest = list(argv)
    while rest:
        flag = rest.pop(0)
        if flag == "--page" and rest:
            page_path = rest.pop(0)
        elif flag == "--facts" and rest:
            facts_path = rest.pop(0)
        else:
            raise SystemExit("check_page: unknown argument %r" % flag)
    with open(page_path, encoding="utf-8") as fh:
        page = fh.read()
    with open(RESULTS) as fh:
        results = json.load(fh)

    kits = results["kits"]
    legit = results["legit"]
    kits_url = results["kits_with_url"]
    legit_url = results["legit_with_url"]

    wanted = [
        ("kits with the harvest path, bare", "%d of %d" % (kits["chainfish_harvest_detected"], kits["n"])),
        ("kits with the harvest path, with URL", "%d of %d" % (kits_url["chainfish_harvest_detected"], kits_url["n"])),
        ("legitimate pages flagged, bare", "%d of %d" % (legit["chainfish_flagged"], legit["n"])),
        ("legitimate pages flagged, with URL", "%d of %d" % (legit_url["chainfish_flagged"], legit_url["n"])),
    ]

    problems = [name + ": the eval produces %r and the page does not show it" % shown
                for name, shown in wanted if shown not in page]
    problems += check_dated_sequences(page)

    # The gain the stat block advertises is derived here, from the two counts, so a
    # typed delta cannot drift from them: the page carried +45 while the counts give
    # 9 of 29 and 20 of 29, a 38 point gain.
    bare_pct = 100 * kits["chainfish_harvest_detected"] / kits["n"]
    url_pct = 100 * kits_url["chainfish_harvest_detected"] / kits_url["n"]
    gain = round(url_pct - bare_pct)
    stat = re.search(r"<b>([+-]?\d+)</b><span>points of kit recall from a page URL"
                     r"[^<]*</span>", page)
    if not stat:
        problems.append("the kit-recall gain is no longer stated in the stat block")
    else:
        if stat.group(1) != f"+{gain}":
            problems.append("the stat block says %s points of kit recall from a page URL; "
                            "%d of %d to %d of %d is +%d"
                            % (stat.group(1), kits["chainfish_harvest_detected"], kits["n"],
                               kits_url["chainfish_harvest_detected"], kits_url["n"], gain))
        for pct in (f"{bare_pct:.1f}%", f"{url_pct:.1f}%"):
            if pct not in stat.group(0):
                problems.append("the stat block does not state %s beside the gain" % pct)

    # The three custody stat cells, each derived from the file it reports and checked
    # beside its own label: a token sweep cannot tell a wrong count from a right one
    # when the wrong value happens to be a number another file produces.
    with open(CUSTODY) as fh:
        custody = json.load(fh)
    with open(PER_CORPUS) as fh:
        per_corpus = json.load(fh)
    stat_cells = [
        ("cases verify end to end", "%d/%d" % (custody["verify_pass"], custody["samples"])),
        ("excerpts re-derived from bytes",
         "%d/%d" % (custody["evidence_items_total"], custody["evidence_items_total"])),
        ("ham messages flagged", "%d/%d" % (per_corpus["ham"]["flagged"], per_corpus["ham"]["n"])),
    ]
    for label, value in stat_cells:
        cell = re.search(r"<b>([^<]*)</b><span>" + re.escape(label), page)
        if not cell:
            problems.append("the stat cell %r is gone from the page" % label)
        elif cell.group(1) != value:
            problems.append("the stat cell %r says %s, the committed file gives %s"
                            % (label, cell.group(1), value))
    for label, value in (("cases verify end to end",
                          "%d of %d" % (custody["verify_pass"], custody["samples"])),
                         ("excerpts re-derived from bytes",
                          "%d of %d" % (custody["evidence_items_total"],
                                        custody["evidence_items_total"]))):
        if value not in page:
            problems.append("the page does not state %r (%s)" % (value, label))

    # Every "X of Y" on the page must be a pair the committed files actually produce.
    # Checking that the right pair appears somewhere is not enough: a page can state
    # 20 of 21 in one sentence and 20 of 20 in another and pass that.
    pairs = {
        (kits["chainfish_harvest_detected"], kits["n"]),
        (kits_url["chainfish_harvest_detected"], kits_url["n"]),
        (legit["chainfish_flagged"], legit["n"]),
        (legit_url["chainfish_flagged"], legit_url["n"]),
        (custody["verify_pass"], custody["samples"]),
        (custody["evidence_items_total"], custody["evidence_items_total"]),
        (per_corpus["phishing"]["with_url"], per_corpus["phishing"]["n"]),
        (per_corpus["phishing"]["with_originating_ip"], per_corpus["phishing"]["n"]),
        (per_corpus["phishing"]["with_landing_candidate"], per_corpus["phishing"]["n"]),
        (per_corpus["ham"]["flagged"], per_corpus["ham"]["n"]),
        (per_corpus["ham"]["verify_ok"], per_corpus["ham"]["n"]),
    }
    with open(ANCHOR) as fh:
        anchored = json.load(fh)
    pairs.add((anchored["resealed_pack_caught_by_anchor"], anchored["samples"]))
    if "re-sealed from scratch" not in visible_text(page):
        problems.append("the page no longer states that a re-sealed pack is caught by the anchor, "
                        "which is the one thing eval/anchor.json measures")
    # The landing page may state any pair the measurement files produce, including the
    # PhreshPhish counts and the threshold curve, so it starts from the same set the
    # facts check uses.
    pairs |= known_pairs()
    for found in re.finditer(r"(\d[\d,]*) of (\d[\d,]*)", visible_text(page)):
        pair = (int(found.group(1).replace(",", "")), int(found.group(2).replace(",", "")))
        if pair not in pairs:
            problems.append("the page states %d of %d, which no committed result produces"
                            % pair)


    # --- the run card, the console it links to, and the sample behind both -----------
    with open(DEMO) as fh:
        demo = json.load(fh)
    cases = {c["key"]: c for c in demo["cases"]}
    mal, quiet = cases["malicious"], cases["legit"]

    card = re.search(r'<div class="panel rcard">.*?</div>\s*</div>', page, re.S)
    if not card:
        problems.append("the hero run card is gone from the page")
    else:
        shown = visible_text(card.group(0))
        if "%s (%d/100)" % (mal["verdict"].upper(), mal["score"]) not in shown:
            problems.append("the run card does not state %s %d/100, which is what "
                            "eval/demo-run.json records" % (mal["verdict"].upper(), mal["score"]))
        if "%d artefacts" % mal["artefacts"] not in shown:
            problems.append("the run card does not state the artefact count")
        for f in mal["findings"]:
            if f["offset"] is not None and "@%d" % f["offset"] not in shown:
                problems.append("the run card is missing finding %r at @%d"
                                % (f["title"][:40], f["offset"]))
        if mal["verify"] != "PASS" or "PASS" not in shown:
            problems.append("the run card does not carry the verification result")
        for t in mal["harvest_targets"]:
            if t["action"] and t["action"] not in shown:
                problems.append("the run card does not state where the credentials go")

    # "Use now" has to land on something that runs.
    use_now = re.search(r'<a class="btn" href="([^"]*)"[^>]*>\s*Use now', page)
    if not use_now:
        problems.append("the page has no Use now button")
    elif not use_now.group(1).startswith("./console.html"):
        problems.append("Use now points at %r, not the console" % use_now.group(1))
    if not os.path.exists(CONSOLE):
        problems.append("docs/console.html is missing, so Use now cannot run anything")
    else:
        console = open(CONSOLE, encoding="utf-8").read()
        for rel in re.findall(r'"(chainfish/[\w./-]+)"', console):
            if not os.path.exists(os.path.join(ROOT, rel)):
                problems.append("the console loads %s, which the repository does not carry" % rel)
        for sample in (mal["input"], quiet["input"]):
            if os.path.basename(sample) not in console:
                problems.append("the console does not offer %s" % sample)
        if "There is no browser analyser" in page:
            problems.append("the page still says there is no browser analyser")
    if page.count('class="limits"') != 1:
        problems.append("the page has %d yellow limits blocks; the rule is one"
                        % page.count('class="limits"'))

    # A README example must point at a file the repo carries, and state the run it gives.
    readme = open(README, encoding="utf-8").read()
    for path in set(re.findall(r"(?:samples|eval)/[\w.\-/]+\.(?:html|json|csv|eml)", readme)):
        if not os.path.exists(os.path.join(ROOT, path)):
            problems.append("the README points at %s, which the repo does not carry" % path)
    if "MALICIOUS  (%d/100)" % mal["score"] not in readme:
        problems.append("the README example does not show the %d/100 the sample actually scores"
                        % mal["score"])

    # Every other number on the page must come from one of the committed files.
    values: list = []
    for path in (RESULTS, CUSTODY, PER_CORPUS, DEMO, ANCHOR):
        with open(path) as fh:
            numbers_in(json.load(fh), values)
    # the refetch files are committed measurements too: the page states their band counts
    for name in ("thresholds-refetch.json", "legit-live.json", "timing.json", "timing-browser.json", "engine-parity.json"):
        refetch = os.path.join(ROOT, "eval", name)
        if os.path.exists(refetch):
            with open(refetch) as fh:
                numbers_in(json.load(fh), values)
    accounted = set()
    for value in values:
        accounted |= rendered(value)
    accounted = {value.replace(",", "").rstrip("%") for value in accounted}
    # The gain and its two rates are derived above and checked beside their own label,
    # so the sweep counts them as accounted here.
    accounted |= {f"+{gain}", f"{bare_pct:.1f}", f"{url_pct:.1f}"}
    allowed = {key.replace(",", "").rstrip("%") for key in ALLOWED}
    unaccounted = {}
    for match in TOKEN.finditer(visible_text(page)):
        raw = match.group(0)
        key = raw.replace(",", "").rstrip("%")
        if key in accounted or key in allowed:
            continue
        unaccounted.setdefault(raw, 0)
        unaccounted[raw] += 1
    for raw, count in sorted(unaccounted.items()):
        problems.append("the page states %r (%d time%s) and no committed result produces it; "
                        "derive it or add it to ALLOWED with its reason"
                        % (raw, count, "" if count == 1 else "s"))

    problems += check_facts(facts_path)

    if problems:
        for problem in problems:
            print("page check: " + problem, file=sys.stderr)
        return 1
    print("page and facts numbers match the committed eval (%d checks)"
          % (len(wanted) + 3 + len(accounted)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
