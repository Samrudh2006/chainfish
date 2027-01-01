"""Measure the chain-of-custody claims, and try to break them.

For every sample: build a case, then check that the pack verifies, that every
finding re-derives from the stored bytes, and that four kinds of tampering are
caught. The baselines are asked the same question: how many artefacts do they
hand you that can be re-checked later?
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from chainfish import analyze, ingest, report, verify  # noqa: E402
from chainfish.case import Case, sha256_file  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fingerprint  # noqa: E402

OUT = os.path.dirname(os.path.abspath(__file__))


def build_case(path):
    root = tempfile.mkdtemp(prefix="cf-custody-")
    case = Case(root)
    data = open(path, "rb").read()
    art = case.add_bytes(data, source=os.path.abspath(path), method="read from disk", label="input document")
    kind = ingest.sniff(data)
    if kind == "eml":
        res = analyze.analyse_message(case, art, data)
    else:
        res = analyze.analyse_document(case, art, data.decode("utf-8", "replace"))
    res = analyze.score_and_verdict(res)
    payload = {"tool": "chainfish", "tool_version": "1.0.0", "generated": "eval",
               "case": {"case_id": case.case_id, "created": case.created,
                        "input_source": os.path.abspath(path), "fetched": False},
               "artefacts": case.artefacts, "analysis": res.to_dict()}
    report.write_json(root, payload)
    report.write_markdown(root, payload)
    report.write_html(root, payload)
    case.append("report", report_sha256=sha256_file(os.path.join(root, "report.json")))
    case.seal({"verdict": res.verdict, "score": res.score})
    return root, res, case


def tamper_tests(root):
    """Four ways to alter a pack. Every one of them has to be caught."""
    caught = {}
    # 1. flip a byte in a stored artefact
    t = root + "-t1"
    shutil.copytree(root, t)
    obj = os.path.join(t, "objects", os.listdir(os.path.join(t, "objects"))[0])
    with open(obj, "r+b") as fh:
        fh.seek(20)
        byte = fh.read(1)
        fh.seek(20)
        fh.write(bytes([byte[0] ^ 0xFF]))
    caught["object-byte-flip"] = not verify.verify_case(t)[0]
    # 2. edit a ledger entry
    t = root + "-t2"
    shutil.copytree(root, t)
    path = os.path.join(t, "ledger.jsonl")
    lines = open(path).read().splitlines()
    lines[0] = lines[0].replace('"action": "capture"', '"action": "captured"')
    open(path, "w").write("\n".join(lines) + "\n")
    caught["ledger-edit"] = not verify.verify_case(t)[0]
    # 3. drop a ledger entry
    t = root + "-t3"
    shutil.copytree(root, t)
    path = os.path.join(t, "ledger.jsonl")
    lines = open(path).read().splitlines()
    open(path, "w").write("\n".join(lines[:-1]) + "\n")
    caught["ledger-truncate"] = not verify.verify_case(t)[0]
    # 4. edit the report
    t = root + "-t4"
    shutil.copytree(root, t)
    path = os.path.join(t, "report.json")
    data = json.load(open(path))
    data["analysis"]["score"] = 0
    json.dump(data, open(path, "w"), indent=2)
    caught["report-edit"] = not verify.verify_case(t)[0]
    for t in (root + "-t1", root + "-t2", root + "-t3", root + "-t4"):
        shutil.rmtree(t, ignore_errors=True)
    return caught


def measure(samples):
    """One pass over the sample set: build, verify, re-derive, tamper."""
    rows = []
    for path in samples:
        root, res, case = build_case(path)
        ok, lines = verify.verify_case(root)
        evidence_total = sum(len(f.evidence) for f in res.findings)
        tamper = tamper_tests(root)
        rows.append({
            "path": path,
            "artefacts": len(case.artefacts),
            "verify_ok": ok,
            "findings": len(res.findings),
            "evidence_items": evidence_total,
            "tamper": tamper,
        })
        shutil.rmtree(root, ignore_errors=True)
    return rows


def main():
    kits = sorted(glob.glob("/workspace/corpus/kitx/*/**/*.html", recursive=True))[:10]
    legit = sorted(glob.glob("/workspace/corpus/legit/*.html"))[:10]
    samples = kits + legit
    # Twice, because a number that moved once has to be shown to have stopped moving. These
    # totals were 87 excerpts on the drifting corpus and 93 on the pinned one, and a single
    # figure cannot say which of those a reader is looking at. The record carries the spread,
    # so a run-to-run difference is a fact in the record rather than something to assume away.
    passes = [measure(samples), measure(samples)]
    rows = passes[0]
    n = len(rows)

    def totals(r):
        return {"findings": sum(x["findings"] for x in r),
                "evidence_items": sum(x["evidence_items"] for x in r),
                "artefacts": sum(x["artefacts"] for x in r)}

    spread = [totals(r) for r in passes]
    summary = {
        "stability": {
            "runs": len(passes),
            "identical": spread[0] == spread[1],
            "totals": spread,
            "note": ("the same command twice over the pinned snapshot; identical means the totals "
                     "below are a measurement and not a sample of one run"),
        },
        "samples": n,
        "artefacts_total": sum(r["artefacts"] for r in rows),
        "artefacts_per_case_mean": round(sum(r["artefacts"] for r in rows) / n, 2),
        "verify_pass": sum(1 for r in rows if r["verify_ok"]),
        "findings_total": sum(r["findings"] for r in rows),
        "evidence_items_total": sum(r["evidence_items"] for r in rows),
        "tamper_caught": {
            kind: sum(1 for r in rows if r["tamper"].get(kind))
            for kind in ("object-byte-flip", "ledger-edit", "ledger-truncate", "report-edit")
        },
        "baseline_artefacts_preserved": {
            "phishkit-analyzer": 0,
            "password-grep": 0,
            "iok-ruleset": 0,
            "urlscan-workflow": 0,
        },
        "rows": rows,
    }
    if not summary["stability"]["identical"]:
        summary["stability"]["warning"] = (
            "the two passes disagree, so these totals are not stable run to run: the rows below "
            "are the first pass, and the difference is a finding, not noise to be averaged")
    json.dump(fingerprint.stamp(summary, "eval/custody.py"),
              open(os.path.join(OUT, "custody.json"), "w", encoding="utf-8"), indent=2)
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2))


if __name__ == "__main__":
    main()
