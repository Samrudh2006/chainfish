"""A second corpus, from a different source, for the message side.

phishing  rf-peixoto/phishing_pot - a public collection of real phishing
          emails gathered by a different collector than the kit corpus, every
          90th sample taken to keep the run short.
ham       Apache SpamAssassin's public easy_ham corpus - real, legitimate
          mailing-list mail from 2002-2003, nothing written for this test.

The question this table answers is narrower than the page table: given a real
message, does the tool pull out the sender infrastructure and a page worth
following, and does it stay quiet on ordinary mail?
"""

from __future__ import annotations

import csv
import glob
import hashlib
import json
import os
import random
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from chainfish import analyze, ingest, verify  # noqa: E402
from chainfish.case import Case  # noqa: E402

OUT = os.path.dirname(os.path.abspath(__file__))
POT = "/workspace/corpus/pot"
HAM = "/workspace/corpus/ham"


def run(path):
    root = tempfile.mkdtemp(prefix="cf-eml-")
    try:
        case = Case(root)
        data = open(path, "rb").read()
        art = case.add_bytes(data, source=os.path.abspath(path), method="read from disk", label="input message")
        if ingest.sniff(data) != "eml":
            return None
        res = analyze.analyse_message(case, art, data)
        res = analyze.score_and_verdict(res)
        res.limits = analyze.limits_for(res, False)
        payload = {"analysis": res.to_dict(), "artefacts": case.artefacts}
        from chainfish import report as report_mod
        report_mod.write_json(root, payload)
        case.seal({"verdict": res.verdict, "score": res.score})
        ok, _ = verify.verify_case(root)
        return {
            "score": res.score,
            "verdict": res.verdict,
            "urls": len(res.urls),
            "landing": len(res.landing_candidates),
            "originating_ip": res.sender.get("originating_ip", ""),
            "hops": len(res.sender.get("hops", []) or []),
            "from_domain": res.sender.get("from_domain", ""),
            "harvest_form": any(f.code.startswith("form-") for f in res.findings),
            "exfil_named": bool(res.indicators.get("telegram_bot_tokens") or res.indicators.get("discord_webhooks")
                                or res.indicators.get("mailto")),
            "findings": len(res.findings),
            "verify_ok": ok,
        }
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main():
    phish = sorted(glob.glob(os.path.join(POT, "*.eml")))
    ham = sorted(glob.glob(os.path.join(HAM, "*")))
    random.Random(7).shuffle(ham)
    ham = ham[:300]
    rows = []
    for label, paths in (("phishing", phish), ("ham", ham)):
        for path in paths:
            result = run(path)
            if not result:
                continue
            rows.append({"label": label, "source": os.path.basename(path),
                         "sha256": hashlib.sha256(open(path, "rb").read()).hexdigest(),
                         "bytes": os.path.getsize(path), **result})
    with open(os.path.join(OUT, "labelled-eml.csv"), "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    def pct(n, d):
        return round(100.0 * n / d, 1) if d else 0.0

    ph = [r for r in rows if r["label"] == "phishing"]
    hm = [r for r in rows if r["label"] == "ham"]
    summary = {
        "phishing": {
            "n": len(ph),
            "with_url": sum(1 for r in ph if r["urls"] > 0),
            "with_originating_ip": sum(1 for r in ph if r["originating_ip"]),
            "with_landing_candidate": sum(1 for r in ph if r["landing"] > 0),
            "with_harvest_form": sum(1 for r in ph if r["harvest_form"]),
            "with_exfil_channel": sum(1 for r in ph if r["exfil_named"]),
            "verify_ok": sum(1 for r in ph if r["verify_ok"]),
            "pct_with_url": pct(sum(1 for r in ph if r["urls"] > 0), len(ph)),
            "pct_with_originating_ip": pct(sum(1 for r in ph if r["originating_ip"]), len(ph)),
            "pct_with_landing_candidate": pct(sum(1 for r in ph if r["landing"] > 0), len(ph)),
        },
        "ham": {
            "n": len(hm),
            "flagged": sum(1 for r in hm if r["verdict"] in ("malicious", "suspicious")),
            "pct_flagged": pct(sum(1 for r in hm if r["verdict"] in ("malicious", "suspicious")), len(hm)),
            "verify_ok": sum(1 for r in hm if r["verify_ok"]),
        },
    }
    json.dump(summary, open(os.path.join(OUT, "labelled-eml-summary.json"), "w"), indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
