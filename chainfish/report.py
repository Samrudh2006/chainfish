"""Render a case as JSON, Markdown and a single-file HTML report.

The report is written for two readers: an analyst who wants the finding, and
whoever has to accept it as evidence later. Every finding carries the artefact
id, the SHA-256 of the bytes it came from and the offset, so the second reader
can check the first reader's work without trusting either of us.
"""

from __future__ import annotations

import html
import json
import os
import re
from typing import Dict, List

from .analyze import Result
from .case import utcnow


def _fmt_evidence(ev: Dict[str, object]) -> str:
    """One evidence pointer, or a plain statement that there is none.

    A finding can carry no evidence - a page with no harvest context has nothing to point at -
    and the formatter used to print its absence as data: "None · None… · None offset None".
    A reader cannot tell that from a broken pack, and the ellipsis on a hash that does not
    exist reads as a value that was cut off. Found 2026-12-31 in a report built from a fetched
    page, where the one finding was exactly this case.
    """
    if not ev or not any(ev.get(k) not in (None, "") for k in ("artefact", "sha256", "layer", "offset")):
        return "no evidence recorded for this finding"
    digest = str(ev.get("sha256") or "")
    return "%s · %s · %s offset %s" % (
        ev.get("artefact") or "-", (digest[:12] + "…") if digest else "-",
        ev.get("layer") or "-", ev.get("offset") if ev.get("offset") is not None else "-")


def write_json(root: str, payload: Dict[str, object]) -> str:
    path = os.path.join(root, "report.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True)
        fh.write("\n")
    return path


def write_markdown(root: str, payload: Dict[str, object]) -> str:
    res = payload["analysis"]  # type: ignore[index]
    case = payload["case"]  # type: ignore[index]
    lines: List[str] = []
    lines.append("# ChainFish case report")
    lines.append("")
    lines.append("**Case** `%s`  " % case["case_id"])
    lines.append("**Generated** %s  " % payload["generated"])
    # The report travels; the path the analyst kept the file at does not. The bytes are
    # identified by their sha256, and the name is enough for a reader to recognise them.
    # report.json keeps the full path, which is provenance for whoever ran the tool.
    lines.append("**Input** `%s`  " % os.path.basename(str(case["input_source"])))
    lines.append("**Verdict** %s (%d/100)" % (res["verdict"].upper(), res["score"]))
    lines.append("")
    lines.append(res["headline"])
    lines.append("")
    server = payload.get("server") or {}
    if server:
        tls = server.get("tls") or {}
        lines.append("## The server, at capture time")
        lines.append("")
        lines.append("Method: %s  " % server.get("method", "not recorded"))
        lines.append("Endpoint: `%s`  " % server.get("endpoint", ""))
        lines.append("Observed: %s  " % server.get("observed_at", ""))
        lines.append("Resolved: %s  " % (", ".join(server.get("resolved") or []) or "no answer"))
        if tls:
            issuer = (tls.get("issuer") or {}).get("commonName") or "not parsed"
            subject = (tls.get("subject") or {}).get("commonName") or "not parsed"
            lines.append("Certificate: subject `%s`, issued by `%s`, valid %s to %s  " % (
                subject, issuer, tls.get("not_before") or "?", tls.get("not_after") or "?"))
            lines.append("Certificate SHA-256 (DER): `%s`  " % tls.get("sha256_der"))
        if server.get("verified") is False:
            lines.append("**The certificate did not validate:** %s  " % server.get("verify_error"))
            lines.append("The digest above is the certificate that host presented, not a trusted identity.  ")
        lines.append("")
    lines.append("## Findings")
    lines.append("")
    if res["findings"]:
        lines.append("| # | Severity | Finding | Why it matters | Evidence |")
        lines.append("|---|---|---|---|---|")
        for i, f in enumerate(sorted(res["findings"], key=lambda x: -x["severity"]), 1):
            ev = f["evidence"][0] if f["evidence"] else {}
            lines.append("| %d | %d | %s | %s | %s |" % (
                i, f["severity"], f["title"], f["why"], _fmt_evidence(ev)))
    else:
        lines.append("No findings.")
    lines.append("")
    if res["harvest_targets"]:
        lines.append("## Where the credentials go")
        lines.append("")
        lines.append("| Form | Method | Fields | Endpoint | Cross-domain | Transport |")
        lines.append("|---|---|---|---|---|---|")
        for t in res["harvest_targets"]:
            lines.append("| %d | %s | %s | %s | %s | %s |" % (
                t["form_index"], t["method"], ", ".join(t["fields"]) or "(none)",
                t["action_resolved"] or "(same page)",
                "yes" if t["cross_origin"] else ("unknown" if t.get("origin_unknown") else "no"),
                t["transport"]))
        lines.append("")
    if res.get("landing_candidates"):
        lines.append("## Pages to analyse next")
        lines.append("")
        lines.append("Links in this message that are worth a follow-up with `chainfish analyze <url> --fetch`:")
        lines.append("")
        for url in res["landing_candidates"]:
            lines.append("- %s" % url)
        lines.append("")
    if res["sender"]:
        s = res["sender"]
        lines.append("## Sender infrastructure")
        lines.append("")
        for key in ("from", "from_domain", "return_path", "reply_to", "message_id_domain", "originating_ip", "subject", "date"):
            if s.get(key):
                lines.append("- **%s**: %s" % (key, s[key]))
        if s.get("authentication_results"):
            lines.append("- **authentication-results**: %s" % s["authentication_results"])
        if s.get("hops"):
            lines.append("")
            lines.append("| Hop | From | By | IPs |")
            lines.append("|---|---|---|---|")
            for i, hop in enumerate(s["hops"], 1):
                lines.append("| %d | %s | %s | %s |" % (i, hop.get("from", ""), hop.get("by", ""), ", ".join(hop.get("ips", []))))
        lines.append("")
    ind = res["indicators"]
    if any(ind.get(k) for k in ind):
        lines.append("## Indicators")
        lines.append("")
        for key, values in ind.items():
            if not values:
                continue
            lines.append("- **%s**: %s" % (key, ", ".join(str(v) for v in values[:25])))
        lines.append("")
    if res["urls"]:
        lines.append("## Links on the page")
        lines.append("")
        lines.append("| URL (defanged) | Where | Flags |")
        lines.append("|---|---|---|")
        for u in res["urls"][:60]:
            flags = [k for k in ("is_ip", "is_punycode", "is_shortener", "is_free_host", "high_abuse_tld", "has_credentials_in_url") if u.get(k)]
            lines.append("| %s | %s | %s |" % (u["defanged"], u["origin"], ", ".join(flags) or "-"))
        lines.append("")
    lines.append("## Evidence and custody")
    lines.append("")
    lines.append("Every artefact below is stored byte for byte under `objects/<sha256>` in this case directory.")
    lines.append("")
    lines.append("| Artefact | SHA-256 | Bytes | What it is | Where it came from | Captured |")
    lines.append("|---|---|---|---|---|---|")
    for art in payload["artefacts"]:  # type: ignore[index]
        lines.append("| %s | `%s` | %d | %s | %s | %s |" % (
            art["id"], art["sha256"], art["size"], art["label"],
            os.path.basename(str(art["source"])), art["captured_at"]))
    lines.append("")
    lines.append("The ledger is an append-only hash chain: each entry carries the SHA-256 of the entry before it, and the manifest")
    lines.append("was sealed into the ledger when the case closed. Run `chainfish verify .` inside the pack to re-check every")
    lines.append("hash and re-derive")
    lines.append("every finding above from the stored bytes.")
    lines.append("")
    lines.append("## Limits of this analysis")
    lines.append("")
    for limit in res["limits"]:
        lines.append("- %s" % limit)
    lines.append("")
    path = os.path.join(root, "report.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return path


HTML_HEAD = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ChainFish case __CASE_ID__</title>
<style>
:root{--ink:#1b1e22;--muted:#5b6675;--line:#dcdcd8;--bg:#ffffff;--bad:#B3261E;--warn:#9A6A00;--ok:#2F6B4F;--accent:#B3261E}
*{box-sizing:border-box}
body{margin:0;font:16px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:var(--ink);background:#f6f8fb}
.wrap{max-width:1040px;margin:0 auto;padding:32px 20px 80px}
header{display:flex;flex-wrap:wrap;gap:16px;align-items:baseline;justify-content:space-between;border-bottom:2px solid var(--ink);padding-bottom:12px}
h1{font-size:26px;margin:0}
.mono{font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
.card{background:var(--bg);border:1px solid var(--line);border-radius:12px;padding:20px;margin:18px 0}
.badge{display:inline-block;padding:4px 10px;border-radius:999px;font-weight:700;font-size:13px;letter-spacing:.04em}
.malicious{background:#fee4e2;color:var(--bad)}
.suspicious{background:#fef0c7;color:var(--warn)}
.weak-signal,.no-signal{background:#e8f5ee;color:var(--ok)}
table{width:100%;min-width:560px;border-collapse:collapse;font-size:14px}
.tw{overflow-x:auto}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere}
th{background:#f0f3f8;font-weight:600;white-space:nowrap}
code{background:#f0f3f8;padding:1px 5px;border-radius:4px;font-size:13px}
.small{color:var(--muted);font-size:13px}
.kv{display:grid;grid-template-columns:220px 1fr;gap:6px 16px;font-size:14px}
/* A grid item's min-width is auto, so one unbreakable token - a certificate digest, an
   IPv6 address - widens the column past the card and drags the whole page sideways.
   Measured 2026-12-31 on a report built from a fetched page: 156px of overflow at 390px,
   nothing at 1440. The findings tables already carried this rule; the key/value grid,
   which only appears on a fetched case, did not. */
.kv div{min-width:0;overflow-wrap:anywhere}
.kv div:nth-child(odd){color:var(--muted)}
h2{font-size:18px;margin:26px 0 8px}
ul{margin:8px 0 8px 18px;padding:0}
@media (max-width:720px){
  .kv{grid-template-columns:1fr}
  .wrap{padding:20px 14px 60px}
  /* A finding is a title, a reason and an excerpt. Side by side on a phone, the reason -
     the column that explains why the finding matters - is the one pushed off the card,
     so each finding becomes a block and the reason sits under its title where it is read. */
  table.findings{min-width:0}
  table.findings thead,table.findings tr:first-child{display:none}
  table.findings tr{display:block;border-bottom:1px solid var(--line);padding:10px 0}
  table.findings td{display:block;border:0;padding:2px 0}
  table.findings td[data-l]::before{content:attr(data-l) ": ";color:var(--muted);font-size:12px}
  table.findings td[data-l="#"],table.findings td[data-l="Sev"]{display:inline-block;margin-right:12px}
  /* The evidence table has six columns. Sharing 390px between six leaves about five characters
     a line - contained, and unreadable. Below this width one artefact is one block with its
     fields labelled, which is the shape the findings table already takes. */
  table.evidence{min-width:0}
  table.evidence thead,table.evidence tr:first-child{display:none}
  table.evidence tr{display:block;border-bottom:1px solid var(--line);padding:10px 0}
  table.evidence td{display:block;border:0;padding:2px 0}
  table.evidence td[data-l]::before{content:attr(data-l) ": ";color:var(--muted);font-size:12px}
}
</style></head><body><div class="wrap">
"""


def write_html(root: str, payload: Dict[str, object]) -> str:
    res = payload["analysis"]  # type: ignore[index]
    case = payload["case"]  # type: ignore[index]
    e = html.escape
    out: List[str] = [HTML_HEAD.replace("__CASE_ID__", e(str(case["case_id"])))]
    out.append('<header><div><h1>ChainFish case report</h1><div class="small mono">%s</div></div>' % e(str(case["case_id"])))
    out.append('<div><span class="badge %s">%s</span> <strong>%d/100</strong></div></header>' % (
        e(res["verdict"]), e(res["verdict"].upper()), res["score"]))
    out.append('<div class="card"><p style="margin:0 0 12px">%s</p>' % e(res["headline"]))
    out.append('<div class="kv">')
    # Basename for the same reason as the Markdown: the pack travels and the analyst's
    # directory does not. report.json keeps the full path.
    for label, value in (("Input", os.path.basename(str(case["input_source"]))), ("Generated", payload["generated"]),
                         ("Artefacts", "%d, all hashed at capture" % len(payload["artefacts"])),
                         ("Analysis", "static, no JavaScript executed, no form submitted")):
        out.append("<div>%s</div><div>%s</div>" % (e(label), e(str(value))))
    out.append("</div></div>")

    server = payload.get("server") or {}
    if server:
        tls = server.get("tls") or {}
        out.append('<h2>The server, at capture time</h2><div class="card"><div class="kv">')
        out.append('<div><b>method</b> %s</div>' % html.escape(str(server.get("method", ""))))
        out.append('<div><b>endpoint</b> <code>%s</code></div>' % html.escape(str(server.get("endpoint", ""))))
        out.append('<div><b>observed</b> %s</div>' % html.escape(str(server.get("observed_at", ""))))
        out.append('<div><b>resolved</b> %s</div>' % html.escape(", ".join(server.get("resolved") or []) or "no answer"))
        if tls:
            out.append('<div><b>certificate subject</b> %s</div>' % html.escape(str((tls.get("subject") or {}).get("commonName") or "not parsed")))
            out.append('<div><b>issued by</b> %s</div>' % html.escape(str((tls.get("issuer") or {}).get("commonName") or "not parsed")))
            out.append('<div><b>valid</b> %s to %s</div>' % (html.escape(str(tls.get("not_before") or "?")), html.escape(str(tls.get("not_after") or "?"))))
            out.append('<div><b>certificate SHA-256 (DER)</b> <code>%s</code></div>' % html.escape(str(tls.get("sha256_der"))))
        if server.get("verified") is False:
            out.append('<div><b>did not validate</b> %s - the digest is what the host presented, not a trusted identity</div>' % html.escape(str(server.get("verify_error"))))
        out.append('</div></div>')
    out.append('<h2>Findings</h2><div class="card">')
    if res["findings"]:
        out.append('<table class="findings"><tr><th>#</th><th>Sev</th><th>Finding</th><th>Why it matters</th><th>Evidence</th></tr>')
        for i, f in enumerate(sorted(res["findings"], key=lambda x: -x["severity"]), 1):
            ev = f["evidence"][0] if f["evidence"] else {}
            out.append("<tr><td data-l=\"#\">%d</td><td data-l=\"Sev\">%d</td><td data-l=\"Finding\">%s</td>"
                       "<td data-l=\"Why it matters\">%s</td><td data-l=\"Evidence\" class=\"mono small\">%s</td></tr>" % (
                i, f["severity"], e(f["title"]), e(f["why"]), e(_fmt_evidence(ev))))
        out.append("</table>")
    else:
        out.append("<p>No findings.</p>")
    out.append("</div>")

    if res["harvest_targets"]:
        out.append('<h2>Where the credentials go</h2><div class="card"><table class="evidence">')
        out.append('<tr><th>Form</th><th>Method</th><th>Fields</th><th>Endpoint</th>'
                   '<th>Cross-domain</th><th>Transport</th></tr>')
        for t in res["harvest_targets"]:
            out.append('<tr><td data-l="Form">%d</td><td data-l="Method">%s</td>'
                       '<td data-l="Fields">%s</td><td data-l="Endpoint" class="mono small">%s</td>'
                       '<td data-l="Cross-domain">%s</td><td data-l="Transport">%s</td></tr>' % (
                t["form_index"], e(t["method"]), e(", ".join(t["fields"]) or "(none)"),
                e(t["action_resolved"] or "(same page)"),
                "yes" if t["cross_origin"] else ("unknown" if t.get("origin_unknown") else "no"),
                e(t["transport"])))
        out.append("</table></div>")

    if res.get("landing_candidates"):
        out.append('<h2>Pages to analyse next</h2><div class="card"><ul>')
        for url in res["landing_candidates"]:
            out.append('<li class="mono small">%s</li>' % e(url))
        out.append("</ul></div>")
    if res["sender"]:
        s = res["sender"]
        out.append('<h2>Sender infrastructure</h2><div class="card"><div class="kv">')
        for key in ("from", "from_domain", "return_path", "reply_to", "message_id_domain", "originating_ip", "subject", "date"):
            if s.get(key):
                out.append("<div>%s</div><div>%s</div>" % (e(key), e(str(s[key]))))
        out.append("</div>")
        if s.get("authentication_results"):
            out.append('<p class="small mono">%s</p>' % e(str(s["authentication_results"])))
        if s.get("hops"):
            out.append('<table class="evidence"><tr><th>Hop</th><th>From</th><th>By</th><th>IPs</th></tr>')
            for i, hop in enumerate(s["hops"], 1):
                out.append('<tr><td data-l="Hop">%d</td><td data-l="From">%s</td>'
                           '<td data-l="By">%s</td><td data-l="IPs" class="mono">%s</td></tr>' % (
                               i, e(str(hop.get("from", ""))), e(str(hop.get("by", ""))),
                               e(", ".join(hop.get("ips", [])))))
            out.append("</table>")
        out.append("</div>")

    ind = res["indicators"]
    if any(ind.get(k) for k in ind):
        out.append('<h2>Indicators</h2><div class="card"><ul>')
        for key, values in ind.items():
            if values:
                out.append("<li><strong>%s</strong>: <span class=\"mono small\">%s</span></li>" % (
                    e(key), e(", ".join(str(v) for v in values[:25]))))
        out.append("</ul></div>")

    out.append('<h2>Evidence and custody</h2><div class="card">')
    out.append('<p class="small">Each artefact is stored byte for byte under <code>objects/&lt;sha256&gt;</code>. '
               'The ledger is an append-only hash chain and the manifest was sealed into it when the case closed.</p>')
    # Every cell carries its column name. Six columns sharing a 390px phone leave about five
    # characters a line, which is contained but unreadable; below 720px the table stops being a
    # table and each artefact becomes a block with its fields labelled, the way the findings
    # table already behaves. The label lives in the markup so the stacking can use it.
    out.append('<table class="evidence"><tr><th>Artefact</th><th>SHA-256</th><th>Bytes</th>'
               '<th>What</th><th>Where from</th><th>Captured (UTC)</th></tr>')
    for art in payload["artefacts"]:  # type: ignore[index]
        out.append('<tr><td data-l="Artefact">%s</td><td data-l="SHA-256" class="mono small">%s</td>'
                   '<td data-l="Bytes">%d</td><td data-l="What">%s</td>'
                   '<td data-l="Where from" class="mono small">%s</td>'
                   '<td data-l="Captured (UTC)" class="small">%s</td></tr>' % (
                       e(art["id"]), e(art["sha256"]), art["size"], e(art["label"]),
                       e(os.path.basename(str(art["source"]))), e(art["captured_at"])))
    out.append("</table>")
    # The pack travels: it is downloaded from the console, mailed on, opened on another
    # machine. An absolute path in it names a directory that exists on the machine that
    # built it and nowhere else - a visitor who downloaded a pack read
    # "chainfish verify /work/case-own" and had no /work to run it in. Inside the pack the
    # command that works is the one run from inside the pack.
    out.append('<p class="small">Re-check the whole pack with <code>chainfish verify .</code> from inside it. It '
               'recomputes every hash, walks the chain and re-derives every evidence excerpt above.</p></div>')

    out.append('<h2>Limits of this analysis</h2><div class="card"><ul>')
    for limit in res["limits"]:
        out.append("<li>%s</li>" % e(limit))
    out.append("</ul></div>")
    out.append('<p class="small">Generated by ChainFish %s at %s.</p>' % (e(str(payload["tool_version"])), e(str(payload["generated"]))))
    out.append("</div></body></html>")
    path = os.path.join(root, "report.html")
    # Every table goes into a scroll container of its own. A six-column evidence table has a
    # natural width of about 640px, and on a phone the choice was between scrolling the whole
    # page sideways and squeezing the columns until "Sev" wrapped one letter per line. The pack
    # is read on phones, so the table scrolls inside its card and the page does not move.
    # Measured 2026-12-31, before this: 1273px of content in a 390px viewport.
    # Match the open tag whether or not it carries attributes. The findings table is
    # <table class="findings">, so a bare "<table>" replace wrapped its close and not
    # its open: the spare </div> ended .wrap, and every section after the findings table
    # - the credential table, the indicators, the limits - rendered outside the page
    # container, flush left. Found 2026-12-31 on a pack built in the browser and
    # reproduced from the CLI: 21 <div> against 22 </div>.
    document = re.sub(r"<table(?=[\s>])", '<div class="tw"><table', "\n".join(out))
    document = document.replace("</table>", "</table></div>")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(document)
    return path
