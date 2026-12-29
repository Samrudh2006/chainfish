"""Generate docs/sample-report.html from a real run, and record what it ran on.

The page used to be hand-written HTML carrying a verdict, a score, five findings and a
sha256 that nothing in the repository produced. Measured on 2026-12-30: its score and
finding list could not be reproduced from any run, its first finding's why-line named a
host from a different case, and changing its headline score by one point and running the
full gate changed nothing - no guard could see the page's central claim.

This runs the CLI on a pinned kit page with a stated page URL, writes the record to
eval/sample-report.json, and emits the page from that record. The page states its three
inputs beside the report - the file, the page URL, and the date - because without the URL
the score is unreachable even with the same bytes.

    python3 eval/sample_report.py

The page URL is the neutral placeholder the kit corpus already uses: the corpus records
what each kit contained, not the address it was served from, so supplying a real host would
be inventing evidence.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
from html import escape

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from chainfish import cli, verify  # noqa: E402

RECORD = os.path.join(HERE, "sample-report.json")
PAGE = os.path.join(ROOT, "docs", "sample-report.html")

KIT_ID = "01182022234529-CN4E"
INPUT = "/workspace/corpus/kitx/%s/CN4E/cn4/index.html" % KIT_ID
PAGE_URL = "https://account-verify.example/"
PAGE_URL_NOTE = ("a placeholder: the kit corpus records what each kit contained, not the "
                 "address it was served from, so no real host is implied")

BADGE = {"malicious": "malicious", "suspicious": "suspicious",
         "weak-signal": "weak-signal", "no-signal": "no-signal"}


def run():
    out = tempfile.mkdtemp(prefix="chainfish-sample-")
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(["analyze", INPUT, "--page-url", PAGE_URL, "--out", out])
        if code != 0:
            raise SystemExit("analyser exited %d on %s" % (code, INPUT))
        report = json.load(open(os.path.join(out, "report.json"), encoding="utf-8"))
        ok, lines = verify.verify_case(out)
    finally:
        shutil.rmtree(out, ignore_errors=True)
    a = report["analysis"]
    art = report["artefacts"][0]
    return {
        "input": INPUT,
        "kit_id": KIT_ID,
        "page_url": PAGE_URL,
        "page_url_note": PAGE_URL_NOTE,
        "generated": report["generated"],
        "tool_version": report["tool_version"],
        "case_id": report["case"]["case_id"],
        "verdict": a["verdict"],
        "score": a["score"],
        "headline": a["headline"],
        "artefacts": [{"id": x["id"], "sha256": x["sha256"], "size": x["size"],
                       "label": x["label"], "method": x["method"], "captured_at": x["captured_at"]}
                      for x in report["artefacts"]],
        "findings": [{"severity": f["severity"], "title": f["title"], "why": f["why"],
                      "artefact": (f["evidence"][0]["artefact"] if f["evidence"] else ""),
                      "offset": (f["evidence"][0]["offset"] if f["evidence"] else "")}
                     for f in sorted(a["findings"], key=lambda x: -x["severity"])],
        "harvest_targets": [{"method": t["method"], "action": t["action_resolved"],
                             "cross_origin": t["cross_origin"], "transport": t["transport"],
                             "fields": t["fields"]} for t in a["harvest_targets"]],
        "indicators": a["indicators"],
        "limits": a["limits"],
        "verify": "PASS" if ok else "FAIL",
        "verify_checks": len(lines),
        "artefact_sha256": art["sha256"],
    }


def render(rec) -> str:
    rows = "".join(
        '<tr><td data-l="#">%d</td><td data-l="sev">%d</td><td data-l="finding">%s</td>'
        '<td data-l="why it matters">%s</td><td data-l="evidence">%s &middot; %s&hellip; &middot; raw offset %s</td></tr>'
        % (i, f["severity"], escape(f["title"]), escape(f["why"]), escape(str(f["artefact"])),
           rec["artefact_sha256"][:12], f["offset"])
        for i, f in enumerate(rec["findings"], 1))
    targets = "".join(
        '<tr><td data-l="form">%d</td><td data-l="method">%s</td><td data-l="fields">%s</td>'
        '<td data-l="endpoint">%s</td><td data-l="cross-domain">%s</td><td data-l="transport">%s</td></tr>'
        % (i, escape(t["method"].upper()), escape(", ".join(t["fields"])), escape(t["action"]),
           "yes" if t["cross_origin"] else "no", escape(t["transport"]))
        for i, t in enumerate(rec["harvest_targets"], 1))
    arts = "".join(
        '<tr><td data-l="artefact">%s</td><td data-l="sha-256">%s</td><td data-l="bytes">%d</td>'
        '<td data-l="what">%s</td><td data-l="where from">%s</td><td data-l="captured (utc)">%s</td></tr>'
        % (escape(a["id"]), escape(a["sha256"]), a["size"], escape(a["label"]),
           escape(a["method"]), escape(a["captured_at"]))
        for a in rec["artefacts"])
    ind = rec["indicators"]
    ind_lines = "".join('<li><b>%s</b> %s</li>' % (escape(k.replace("_", " ")), escape(", ".join(v)))
                        for k, v in sorted(ind.items()) if v)
    limits = "".join("<li>%s</li>" % escape(x) for x in rec["limits"])
    style = open(os.path.join(HERE, "sample_report_style.css"), encoding="utf-8").read()
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ChainFish case {case_id}</title><meta name="description" content="A full ChainFish case report: the verdict, every finding with its artefact and byte offset, the three inputs it was run on, and the custody chain a second party can verify.">
<style>{style}</style></head>
<body><div class="wrap" role="main">

<header><div><h1>ChainFish case report</h1><div class="small mono">{case_id}</div></div>
<div><span class="badge {badge}">{verdict}</span> <strong>{score}/100</strong></div></header>
<div class="card"><p style="margin:0 0 12px">{headline}</p>
<div class="kv">
<div>Input</div><div class="mono">{input}</div>
<div>Page URL</div><div class="mono">{page_url}</div>
<div>Run at</div><div>{generated}</div>
<div>Artefacts</div><div>{n_artefacts}, all hashed at capture</div>
<div>Analysis</div><div>static, no JavaScript executed, no form submitted</div>
<div>Verify</div><div>{verify} &middot; {verify_checks} checks on this case</div>
</div>
<p class="small" style="margin:12px 0 0">The page URL is {page_url_note}. The file is the kit page
<code>{kit_id}</code> restored by sha256 from the pinned release; without the URL the host rules cannot
fire, and with a different URL the score would be a different score. Those three lines are what make
this report reproducible rather than a picture of one.</p></div>

<h2>Findings</h2>
<div class="card"><div class="tscroll"><table class="stack"><tr><th>#</th><th>Sev</th><th>Finding</th><th>Why it matters</th><th>Evidence</th></tr>
{rows}
</table></div></div>

<h2>Where the credentials go</h2>
<div class="card"><div class="tscroll"><table class="stack"><tr><th>Form</th><th>Method</th><th>Fields</th><th>Endpoint</th><th>Cross-domain</th><th>Transport</th></tr>
{targets}
</table></div></div>

<h2>Indicators</h2>
<div class="card"><ul>{ind_lines}</ul></div>

<h2>Evidence and custody</h2>
<div class="card">
<p class="small">Each artefact is stored byte for byte under <code>objects/&lt;sha256&gt;</code>. The ledger is an append-only hash chain and the manifest was sealed into it when the case closed.</p>
<div class="tscroll"><table class="stack"><tr><th>Artefact</th><th>SHA-256</th><th>Bytes</th><th>What</th><th>Where from</th><th>Captured (UTC)</th></tr>
{arts}
</table></div>
<p class="small">Re-check the whole pack with <code>chainfish verify &lt;case&gt;</code>. It recomputes every hash, walks the chain and re-derives every evidence excerpt above.</p></div>

<h2>Limits of this analysis</h2><div class="card"><ul>
{limits}
</ul></div>
<p class="small">Generated by ChainFish {tool_version} at {generated}, from the run recorded in <code>eval/sample-report.json</code>.</p>
</div></body></html>
""".format(case_id=escape(rec["case_id"]), badge=BADGE.get(rec["verdict"], "weak-signal"),
           verdict=escape(rec["verdict"].upper()), score=rec["score"],
           headline=escape(rec["headline"]), input=escape(rec["input"]),
           page_url=escape(rec["page_url"]), generated=escape(rec["generated"]),
           n_artefacts=len(rec["artefacts"]), verify=rec["verify"],
           verify_checks=rec["verify_checks"], page_url_note=escape(rec["page_url_note"]),
           kit_id=escape(rec["kit_id"]), rows=rows, targets=targets, ind_lines=ind_lines,
           arts=arts, limits=limits, tool_version=escape(rec["tool_version"]), style=style)


def main() -> int:
    if not os.path.exists(INPUT):
        print("the pinned kit page is not on disk: %s" % INPUT)
        print("restore it with: git clone --depth 1 https://github.com/btcodes101/PhishingKitAnalysis /tmp/kitrepo && python3 eval/kits_remeasure.py --repo /tmp/kitrepo")
        return 2
    rec = run()
    json.dump(rec, open(RECORD, "w", encoding="utf-8"), indent=2, sort_keys=True)
    open(RECORD, "a", encoding="utf-8").write("\n")
    open(PAGE, "w", encoding="utf-8").write(render(rec))
    print("%-12s %3d/100  %d findings  verify %s  -> docs/sample-report.html"
          % (rec["verdict"], rec["score"], len(rec["findings"]), rec["verify"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
