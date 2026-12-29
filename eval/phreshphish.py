"""A second corpus, openly licensed: PhreshPhish, measured on saved page bytes.

The kit corpus this tool publishes comes from a release whose licence is not one
you could defend in writing. PhreshPhish is CC-BY-4.0, public, no account, and
carries the page HTML itself, so it can be cited, checked and reused.

    https://huggingface.co/datasets/phreshphish/phreshphish   (CC-BY-4.0)
    PhreshPhish: A Real-World, High-Quality, Large-Scale Phishing Website Dataset
    and Benchmark, arXiv:2507.10854

This script reads one shard of the test split, takes a deterministic sample of
each label, writes the page bytes, and runs the same bare-file analysis the kit
table uses: no page URL, no network, no form submission. Detection is the tool's
own definition - verdict malicious or suspicious.

    python3 eval/phreshphish.py --shard /tmp/test-000.parquet --per-label 40

The parquet is not committed: 55 MB of input for a 2 KB result. The row list in
eval/phreshphish.json carries each sample's sha256, so the run can be repeated
from the same public file.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from chainfish import analyze, brands, ingest  # noqa: E402
from chainfish.case import Case  # noqa: E402

OUT = os.path.join(HERE, "phreshphish.json")
LICENCE = "CC-BY-4.0 (huggingface.co/datasets/phreshphish/phreshphish)"
MIN_BYTES, MAX_BYTES = 200, 400_000


def sample(shard, per_label):
    import pyarrow.parquet as pq

    # Streamed in small batches: the shard is 55 MB on disk and its html column is
    # far larger once decompressed, so reading the whole table at once gets the
    # process killed on a modest machine.
    handle = pq.ParquetFile(shard)
    wanted = {"phish": [], "benign": []}
    for batch in handle.iter_batches(batch_size=25, columns=["sha256", "url", "label", "html"]):
        columns = [batch.column(i).to_pylist() for i in range(4)]
        for sha, url, label, html in zip(*columns):
            if label not in wanted or len(wanted[label]) >= per_label:
                continue
            body = (html or "").encode("utf-8", "replace")
            if not (MIN_BYTES <= len(body) <= MAX_BYTES):
                continue
            wanted[label].append({"sha256": sha, "url": url, "label": label,
                                  "bytes": len(body), "html": body})
        if all(len(v) >= per_label for v in wanted.values()):
            break
    return wanted["phish"] + wanted["benign"]


def analyse(row, work, page_url):
    root = os.path.join(work, "case-" + row["sha256"][:12] + ("-url" if page_url else ""))
    case = Case(root)
    art = case.add_bytes(row["html"], source=row["url"], method="phreshphish test split",
                         label="page bytes from the corpus")
    kind = ingest.sniff(row["html"])
    if kind == "eml":
        res = analyze.analyse_message(case, art, row["html"])
    else:
        res = analyze.analyse_document(case, art, row["html"].decode("utf-8", "replace"),
                                       page_url=page_url)
    res = analyze.score_and_verdict(res)
    return {
        "verdict": res.verdict,
        "score": res.score,
        "findings": len(res.findings),
        "harvest_form": any(t.has_password for t in res.harvest_targets),
    }


THRESHOLDS = (15, 25, 40, 55, 70)


def curve(rows):
    """Detection against false positives at every operating point.

    A single threshold hides the decision inside the tool. The curve makes it a
    choice a reader can disagree with: at each point, how many of the 40 phishing
    pages are caught and how many of the 40 benign pages are flagged.
    """
    out = []
    for mode in ("bare", "with_url"):
        for threshold in THRESHOLDS:
            phish = sum(1 for r in rows if r["label"] == "phish" and r[mode]["score"] >= threshold)
            benign = sum(1 for r in rows if r["label"] == "benign" and r[mode]["score"] >= threshold)
            out.append({
                "mode": mode,
                "threshold": threshold,
                "phish_caught": phish,
                "phish_n": sum(1 for r in rows if r["label"] == "phish"),
                "benign_flagged": benign,
                "benign_n": sum(1 for r in rows if r["label"] == "benign"),
            })
    return out


def brand_claims(rows):
    """Pages whose title names a brand the host does not belong to, per label."""
    counts = {"phish": 0, "benign": 0}
    for row in rows:
        title = ""
        found = re.search(r"<title[^>]*>(.*?)</title>", row["html"].decode("utf-8", "replace"),
                          re.S | re.I)
        if found:
            title = found.group(1)
        host = re.sub(r"^https?://", "", row["url"]).split("/")[0]
        if brands.matches(title, host):
            counts[row["label"]] += 1
    return counts


def measure(rows):
    """Both modes on the same bytes: bare, and with the URL the corpus recorded.

    The bare number is the tool's hardest case and the one its README publishes for
    the kit corpus. The URL number is how the tool is actually used - an analyst has
    the link out of the mail - so publishing only one of the two would hide half the
    result.
    """
    out = []
    work = tempfile.mkdtemp(prefix="cf-phresh-")
    for row in rows:
        bare = analyse(row, work, None)
        with_url = analyse(row, work, row["url"])
        out.append({
            "sha256": row["sha256"],
            "url": row["url"],
            "label": row["label"],
            "bytes": row["bytes"],
            "bare": bare,
            "with_url": with_url,
        })
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--shard", required=True, help="a PhreshPhish test-split parquet")
    parser.add_argument("--per-label", type=int, default=40)
    args = parser.parse_args(argv)

    rows = sample(args.shard, args.per_label)
    results = measure(rows)
    phish = [r for r in results if r["label"] == "phish"]
    benign = [r for r in results if r["label"] == "benign"]
    def count(rows_, mode):
        return sum(1 for r in rows_ if r[mode]["verdict"] in ("malicious", "suspicious"))

    detected = count(phish, "bare")
    flagged = count(benign, "bare")
    detected_url = count(phish, "with_url")
    flagged_url = count(benign, "with_url")
    payload = {
        "corpus": "PhreshPhish test split, one shard",
        "licence": LICENCE,
        "shard": os.path.basename(args.shard),
        "method": "bare file, no page URL, no network; detection is verdict malicious or suspicious, the same definition eval/run.py uses",
        "sample": {"phish": len(phish), "benign": len(benign), "per_label_requested": args.per_label},
        "phish_detected": detected,
        "benign_flagged": flagged,
        "phish_rate_pct": round(100 * detected / len(phish), 1) if phish else None,
        "benign_rate_pct": round(100 * flagged / len(benign), 1) if benign else None,
        "phish_detected_with_url": detected_url,
        "benign_flagged_with_url": flagged_url,
        "phish_rate_with_url_pct": round(100 * detected_url / len(phish), 1) if phish else None,
        "benign_rate_with_url_pct": round(100 * flagged_url / len(benign), 1) if benign else None,
        # Why the number is what it is, measured rather than asserted: the rules need a
        # credential form to fire, and most of these pages are redirect or interstitial
        # stubs that carry none.
        # Recorded before the diacritic folding and the trezor entry landed, on this
        # same sample: no page claimed a brand in its title. The "after" figure is
        # computed live by brand_claims().
        "curve": curve(results),
        "brand_claims_before": {"phish": 0, "benign": 0},
        "brand_claims_after": brand_claims(rows),
        "phish_with_password_form": sum(1 for r in phish if r["bare"]["harvest_form"]),
        "phish_scoring_zero": sum(1 for r in phish if r["bare"]["score"] == 0),
        "rows": results,
    }
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
        fh.write("\n")
    print(json.dumps({k: v for k, v in payload.items() if k != "rows"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
