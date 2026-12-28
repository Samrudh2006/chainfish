"""The figures this project publishes, in one machine-readable file.

The hub that lists these projects used to pin each figure to a commit, which makes
a commit the gate on whether a page may publish a number. A commit is provenance:
the thing that decides whether a figure is current is the file that owns it, at HEAD.

figures.json is generated from those files and nothing else - eval/results.json for
the two corpora, eval/phreshphish.json for the openly licensed one - so a figure can
only be what the measurement says. scripts/check_figures.py fails when the committed
figures.json and the files disagree.

    python3 eval/figures.py            # rewrite figures.json
    python3 eval/figures.py --check    # exit 1 if it is out of date
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "figures.json")


def _load(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as fh:
        return json.load(fh)


def build():
    results = _load("results.json")
    phresh = _load("phreshphish.json")
    kits, kits_url = results["kits"], results["kits_with_url"]
    legit, legit_url = results["legit"], results["legit_with_url"]

    def pct(part, whole):
        return round(part / whole * 100, 1) if whole else 0.0

    figures = [
        {"name": "case packs verifying end to end",
         "value": "%d of %d" % (kits["chainfish_verify_pass"], kits["n"]),
         "file": "eval/results.json", "key": "kits.chainfish_verify_pass",
         "note": "every kit case pack re-verifies against its own record; kits.n is the sample size"},
        {"name": "kit pages detected without a URL",
         "value": "%d of %d (%.1f%%)" % (kits["chainfish_harvest_detected"], kits["n"],
                                          pct(kits["chainfish_harvest_detected"], kits["n"])),
         "file": "eval/results.json", "key": "kits.chainfish_harvest_detected",
         "note": "verdict malicious or suspicious with a named harvesting form, bare file"},
        {"name": "kit pages detected with a page URL",
         "value": "%d of %d (%.1f%%)" % (kits_url["chainfish_harvest_detected"], kits_url["n"],
                                          pct(kits_url["chainfish_harvest_detected"], kits_url["n"])),
         "file": "eval/results.json", "key": "kits_with_url.chainfish_harvest_detected",
         "note": "same pages with a neutral placeholder host, so the effect of having a host is isolated"},
        {"name": "real login pages flagged without a URL",
         "value": "%d of %d (%.1f%%)" % (legit["chainfish_flagged"], legit["n"],
                                          pct(legit["chainfish_flagged"], legit["n"])),
         "file": "eval/results.json", "key": "legit.chainfish_flagged",
         "note": "false positives on real login pages; %d of these captures are distinct byte sequences"
                 % legit.get("distinct_sha256", legit["n"])},
        {"name": "real login pages flagged with a page URL",
         "value": "%d of %d (%.1f%%)" % (legit_url["chainfish_flagged"], legit_url["n"],
                                          pct(legit_url["chainfish_flagged"], legit_url["n"])),
         "file": "eval/results.json", "key": "legit_with_url.chainfish_flagged",
         "note": "the tool's own URL supplied; the cost of the host signals"},
        {"name": "openly licensed corpus, phishing pages detected",
         "value": "%d of %d (%.1f%%)" % (phresh["phish_detected"], phresh["sample"]["phish"],
                                          phresh["phish_rate_pct"]),
         "file": "eval/phreshphish.json", "key": "phish_detected",
         "note": "PhreshPhish test split, CC-BY-4.0, bare file; the worst number this project publishes"},
        {"name": "openly licensed corpus, benign pages flagged",
         "value": "%d of %d (%.1f%%)" % (phresh["benign_flagged"], phresh["sample"]["benign"],
                                          phresh["benign_rate_pct"]),
         "file": "eval/phreshphish.json", "key": "benign_flagged",
         "note": "same sample, benign label"},
    ]
    return {"generated_by": "eval/figures.py",
            "how_to_read": "each figure names the file that owns it and the key inside that file; "
                           "the value here is derived from those, so a figure that disagrees with its "
                           "file is a bug and scripts/check_figures.py fails on it",
            "figures": figures}


def main(argv=None):
    parser = argparse.ArgumentParser(description="write or check figures.json")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    wanted = build()
    if args.check:
        try:
            with open(OUT, encoding="utf-8") as fh:
                have = json.load(fh)
        except (OSError, ValueError):
            print("figures.json is missing or unreadable; run python3 eval/figures.py", file=sys.stderr)
            return 1
        if have != wanted:
            print("figures.json disagrees with the files that own the figures; "
                  "run python3 eval/figures.py", file=sys.stderr)
            return 1
        print("figures.json matches the files that own every figure (%d figures)" % len(wanted["figures"]))
        return 0
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(wanted, fh, indent=1)
        fh.write("\n")
    print("wrote figures.json with %d figures" % len(wanted["figures"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
