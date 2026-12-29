"""What host-not-common is worth on the kit corpus, at two weights.

eval/weight_probe.py measured the finding on the 80-page PhreshPhish sample and found
it adding nothing at the published operating point. That sample is 40 redirect stubs,
which is exactly the corpus where a host-reputation signal cannot help, so the same
question was asked of the corpus this tool is sold on: the 29 restored kit pages and the
login pages, bare and with a URL, at every published band.

    python3 eval/kits_remeasure.py --repo /tmp/kitrepo    # restore the kits
    python3 eval/legit_refetch.py --out /workspace/corpus/legit
    python3 eval/corpus_probe.py

Measured 2026-12-30, severity 3 against severity 1:

    kits,  bare, 15/25/40/55       27 21 10 4  ->  27 21 10 4   (identical)
    kits,  with URL, 25/40/55      29 21 10    ->  22 12 6      (moves)
    login, bare, 15/25/40/55       35 29 13 2  ->  35 29 13 2   (identical)
    login, with URL, 15/25/40/55   35 28 11 5  ->  35 28 11 5   (identical)

At severity 3 the finding carries 9 of the 21 kit detections at the 40 band with a URL,
and dropping it buys nothing on the login column at any band. It stays at 3, and the
sentence says what it is worth instead of the weight pretending it is worth nothing.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import run as harness  # noqa: E402
from chainfish import analyze, ingest  # noqa: E402
from chainfish.case import Case  # noqa: E402

THRESHOLDS = (15, 25, 40, 55)


def analyse(path: str, page_url, severity: int):
    data = open(path, "rb").read()
    case = Case(tempfile.mkdtemp())
    art = case.add_bytes(data, source=path, method="probe", label="page")
    if ingest.sniff(data) == "eml":
        res = analyze.analyse_message(case, art, data)
    else:
        res = analyze.analyse_document(case, art, data.decode("utf-8", "replace"), page_url=page_url)
    for f in res.findings:
        if f.code == "host-not-common":
            f.severity = severity
    return analyze.score_and_verdict(res)


def measure(severity: int) -> dict:
    out = {}
    for group, pages, neutral in (("kit", harness.collect_kits(), "https://account-verify.example/"),
                                  ("login", harness.collect_legit(), None)):
        scores = {"bare": [], "url": []}
        for page in pages:
            url = neutral if group == "kit" else "https://" + page["host"] + "/"
            scores["bare"].append(analyse(page["path"], None, severity).score)
            scores["url"].append(analyse(page["path"], url, severity).score)
        for mode, values in scores.items():
            for t in THRESHOLDS:
                out["%s_%s_%d" % (group, mode, t)] = sum(1 for s in values if s >= t)
    return out


def main() -> int:
    rows = {str(sev): measure(sev) for sev in (3, 1)}
    json.dump(rows, open(os.path.join(HERE, "corpus-probe.json"), "w"), indent=2, sort_keys=True)
    moved = [k for k in rows["3"] if rows["3"][k] != rows["1"][k]]
    for key in sorted(rows["3"]):
        flag = "  MOVED" if key in moved else ""
        print("%-18s severity 3: %3d   severity 1: %3d%s" % (key, rows["3"][key], rows["1"][key], flag))
    print("%d of %d cells move when the finding drops to severity 1" % (len(moved), len(rows["3"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
