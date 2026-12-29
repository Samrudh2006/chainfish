"""What host-not-common is worth: the 80-page corpus at three weights.

The finding "Password form on a host outside the top 100k sites" is 16 points at
severity 3, and the README says absence from that list proves nothing on its own.
Before deciding whether it should carry that weight, it was measured three ways on
the same sample, with everything else held:

    severity 3 (as shipped) | severity 1 | severity 0 (displayed, not scored)

    python3 eval/weight_probe.py --shard /tmp/test-000.parquet

The measured answer, 2026-12-30: the published bare-file numbers do not move at
any of the three weights - 1 of 40 phishing caught, 4 of 40 benign flagged. The
difference is in the with_url curve, where severity 3 costs one benign flag at
the 25, 40 and 55 bands and buys the only phishing detection at the 70 band.
Severity 1 and exclusion are identical on this sample, so the finding's weight
below 3 is a constant that adds nothing at the published operating point.
"""
import json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import phreshphish as pp
from chainfish import analyze, ingest
from chainfish.case import Case

THRESHOLDS = (15, 25, 40, 55, 70)

def run(rows, severity):
    work = tempfile.mkdtemp(prefix="cf-wp-")
    out = []
    for row in rows:
        rec = {}
        for mode, page_url in (("bare", None), ("with_url", row["url"])):
            root = os.path.join(work, "case-%s-%s" % (row["sha256"][:12], mode))
            case = Case(root)
            art = case.add_bytes(row["html"], source=row["url"], method="probe", label="page")
            kind = ingest.sniff(row["html"])
            if kind == "eml":
                res = analyze.analyse_message(case, art, row["html"])
            else:
                res = analyze.analyse_document(case, art, row["html"].decode("utf-8", "replace"), page_url=page_url)
            for f in res.findings:
                if f.code == "host-not-common":
                    f.severity = severity
            res = analyze.score_and_verdict(res)
            rec[mode] = {"verdict": res.verdict, "score": res.score}
        out.append({"label": row["label"], **rec})
    return out

def summarise(results):
    phish = [r for r in results if r["label"] == "phish"]
    benign = [r for r in results if r["label"] == "benign"]
    det = lambda rows, mode: sum(1 for r in rows if r[mode]["verdict"] in ("malicious", "suspicious"))
    curve = []
    for mode in ("bare", "with_url"):
        for t in THRESHOLDS:
            curve.append({"mode": mode, "threshold": t,
                          "phish": sum(1 for r in phish if r[mode]["score"] >= t),
                          "benign": sum(1 for r in benign if r[mode]["score"] >= t)})
    return {"phish_detected": det(phish, "bare"), "benign_flagged": det(benign, "bare"),
            "phish_detected_with_url": det(phish, "with_url"),
            "benign_flagged_with_url": det(benign, "with_url"),
            "curve": curve}

if __name__ == "__main__":
    rows = pp.sample("/tmp/test-000.parquet", 40)
    print("sample", len(rows), "phish", sum(1 for r in rows if r["label"] == "phish"), file=sys.stderr)
    out = {}
    for name, sev in (("severity3_as_shipped", 3), ("severity1", 1), ("excluded_from_score", 0)):
        out[name] = summarise(run(rows, sev))
        print(name, json.dumps({k: v for k, v in out[name].items() if k != "curve"}), file=sys.stderr)
    json.dump(out, open("/tmp/weight_probe.json", "w"), indent=2)
