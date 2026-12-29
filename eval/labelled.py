"""The labelled table: one row per sample, with its label, its verdict and its evidence.

Labels
  kit     a page taken from the APWG eCrime 2022 leaky-kits release that asks for
          a password. Every page in that corpus is a real phishing kit; the label
          comes from the corpus, not from this tool.
  benign  a real login page fetched once from a domain in the Tranco top 800.
          The label comes from the domain, not from this tool.

Each row is published in eval/labelled.csv so a reader can check any single
verdict rather than only the aggregate. Run: python3 eval/labelled.py
"""

from __future__ import annotations

import csv
import glob
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from chainfish import analyze, ingest, verify  # noqa: E402
from chainfish.case import Case  # noqa: E402

OUT = os.path.dirname(os.path.abspath(__file__))
PASSWORD = re.compile(rb'type\s*=\s*["\']?password', re.I)
KITS = "/workspace/corpus/kitx"
LEGIT = "/workspace/corpus/legit"


def kit_samples():
    seen, rows = set(), []
    for kit_dir in sorted(glob.glob(os.path.join(KITS, "*"))):
        for path in sorted(glob.glob(os.path.join(kit_dir, "**", "*"), recursive=True)):
            if not os.path.isfile(path) or not re.search(r"\.(html?|php)$", path, re.I):
                continue
            data = open(path, "rb").read()
            if len(data) > 1_500_000 or not PASSWORD.search(data):
                continue
            digest = hashlib.sha256(data).hexdigest()
            if digest in seen:
                continue
            seen.add(digest)
            rows.append({"label": "kit", "source": os.path.basename(kit_dir) + "/" + os.path.relpath(path, kit_dir),
                         "path": path, "sha256": digest, "bytes": len(data)})
            break
    return rows


def benign_samples():
    rows = []
    for path in sorted(glob.glob(os.path.join(LEGIT, "*.html"))):
        data = open(path, "rb").read()
        host = os.path.basename(path).split("__")[0]
        rows.append({"label": "benign", "source": host, "path": path,
                     "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "url": "https://" + host + "/"})
    return rows


def run(sample, page_url=None):
    root = tempfile.mkdtemp(prefix="cf-lab-")
    try:
        case = Case(root)
        data = open(sample["path"], "rb").read()
        art = case.add_bytes(data, source=os.path.abspath(sample["path"]), method="read from disk", label="input document")
        res = analyze.analyse_document(case, art, data.decode("utf-8", "replace"), page_url=page_url)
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
            "harvest_form": any(f.code in ("form-harvest", "form-cross-origin") for f in res.findings),
            "endpoint": (res.harvest_targets[0].action_resolved if res.harvest_targets else ""),
            "transport": (res.harvest_targets[0].transport if res.harvest_targets else ""),
            "findings": len(res.findings),
            "verify_ok": ok,
        }
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main():
    samples = kit_samples() + benign_samples()
    rows = []
    for s in samples:
        bare = run(s)
        with_url = run(s, page_url=s.get("url") or "https://account-verify.example/")
        rows.append({
            "sample_id": hashlib.sha256((s["label"] + s["source"]).encode()).hexdigest()[:12],
            "label": s["label"],
            "source": s["source"],
            "sha256": s["sha256"],
            "bytes": s["bytes"],
            "bare_score": bare["score"],
            "bare_verdict": bare["verdict"],
            "bare_harvest_form": bare["harvest_form"],
            "bare_endpoint": bare["endpoint"],
            "with_url_score": with_url["score"],
            "with_url_verdict": with_url["verdict"],
            "with_url_endpoint": with_url["endpoint"],
            "with_url_transport": with_url["transport"],
            "verify_ok": bare["verify_ok"] and with_url["verify_ok"],
        })
    path = os.path.join(OUT, "labelled.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    summary = {"n": len(rows), "labels": {}, "thresholds": []}
    for label in ("kit", "benign"):
        subset = [r for r in rows if r["label"] == label]
        summary["labels"][label] = {
            "n": len(subset),
            "verify_ok": sum(1 for r in subset if r["verify_ok"]),
            "endpoint_named_bare": sum(1 for r in subset if r["bare_endpoint"]),
            "endpoint_named_with_url": sum(1 for r in subset if r["with_url_endpoint"]),
        }
    for t in (15, 25, 40, 55, 70):
        kits = [r for r in rows if r["label"] == "kit"]
        benign = [r for r in rows if r["label"] == "benign"]
        summary["thresholds"].append({
            "threshold": t,
            "bare": {
                "tp": sum(1 for r in kits if r["bare_score"] >= t),
                "fp": sum(1 for r in benign if r["bare_score"] >= t),
            },
            "with_url": {
                "tp": sum(1 for r in kits if r["with_url_score"] >= t),
                "fp": sum(1 for r in benign if r["with_url_score"] >= t),
            },
        })
    json.dump(summary, open(os.path.join(OUT, "labelled-summary.json"), "w"), indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
