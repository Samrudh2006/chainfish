"""Check a case directory against its own record.

Four questions, answered from the bytes on disk:

1. Does every artefact still hash to what the manifest says?
2. Does the ledger chain still hold, entry by entry?
3. Is the manifest the one that was sealed at the end of the run?
4. Can every finding in the report be re-derived from the stored bytes at the
   offset it claims?

Any 'no' is a failure, and the command exits non-zero.
"""

from __future__ import annotations

import json
import os
from typing import Dict, List, Tuple

from . import deobf, ingest
from .case import GENESIS, entry_hash, sha256_bytes, sha256_file


def _read_ledger(path: str) -> List[Dict[str, object]]:
    entries: List[Dict[str, object]] = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                entries.append(json.loads(line))
    return entries


def verify_case(root: str) -> Tuple[bool, List[str]]:
    root = os.path.abspath(root)
    recorded_encoding = None
    lines: List[str] = []
    ok = True

    manifest_path = os.path.join(root, "manifest.json")
    ledger_path = os.path.join(root, "ledger.jsonl")
    if not os.path.exists(manifest_path) or not os.path.exists(ledger_path):
        return False, ["FAIL  case is missing manifest.json or ledger.jsonl"]

    with open(manifest_path, "r", encoding="utf-8") as fh:
        manifest = json.load(fh)
    artefacts = {a["id"]: a for a in manifest.get("artefacts", [])}

    # 1. objects
    checked = 0
    for art in manifest.get("artefacts", []):
        path = os.path.join(root, "objects", art["sha256"])
        if not os.path.exists(path):
            ok = False
            lines.append("FAIL  %s  object missing for %s" % (art["id"], art["sha256"]))
            continue
        digest = sha256_file(path)
        if digest != art["sha256"]:
            ok = False
            lines.append("FAIL  %s  object hash %s does not match manifest %s" % (art["id"], digest, art["sha256"]))
        elif os.path.getsize(path) != art["size"]:
            ok = False
            lines.append("FAIL  %s  size changed: %d bytes on disk, %d in manifest" % (art["id"], os.path.getsize(path), art["size"]))
        else:
            checked += 1
    lines.append("%s  %d of %d artefacts hash to their recorded SHA-256" % (
        "PASS" if checked == len(artefacts) else "FAIL", checked, len(artefacts)))
    ok = ok and checked == len(artefacts)

    # 2. ledger chain
    entries = _read_ledger(ledger_path)
    prev = GENESIS
    chain_ok = True
    for i, entry in enumerate(entries):
        if entry.get("prev") != prev:
            chain_ok = False
            lines.append("FAIL  ledger entry %d: prev does not match the hash before it" % (i + 1))
            break
        if entry_hash(entry) != entry.get("hash"):
            chain_ok = False
            lines.append("FAIL  ledger entry %d: contents do not hash to the recorded hash" % (i + 1))
            break
        prev = str(entry.get("hash"))
    lines.append("%s  ledger chain intact across %d entries" % ("PASS" if chain_ok else "FAIL", len(entries)))
    ok = ok and chain_ok

    # 3. seal
    seals = [e for e in entries if e.get("action") == "seal"]
    if not seals:
        ok = False
        lines.append("FAIL  no seal entry: the case was never closed")
    else:
        digest = sha256_file(manifest_path)
        if digest != seals[-1].get("manifest_sha256"):
            ok = False
            lines.append("FAIL  manifest hash %s does not match the sealed value %s" % (digest, seals[-1].get("manifest_sha256")))
        else:
            lines.append("PASS  manifest matches the hash sealed into the ledger")

    # 4. findings re-derived from the stored bytes
    report_path = os.path.join(root, "report.json")
    if os.path.exists(report_path):
        with open(report_path, "r", encoding="utf-8") as fh:
            report = json.load(fh)
        case_block = report.get("case") if isinstance(report.get("case"), dict) else {}
        recorded_encoding = case_block.get("encoding") or None
        reproduced = 0
        total = 0
        findings = report.get("analysis", {}).get("findings", []) if isinstance(report.get("analysis"), dict) else report.get("findings", [])
        for finding in findings:
            for ev in finding.get("evidence", []):
                total += 1
                art = artefacts.get(str(ev.get("artefact")))
                if not art:
                    ok = False
                    lines.append("FAIL  %s cites unknown artefact %s" % (finding.get("code"), ev.get("artefact")))
                    continue
                path = os.path.join(root, "objects", art["sha256"])
                if not os.path.exists(path):
                    ok = False
                    continue
                with open(path, "rb") as fh:
                    # Decode the stored bytes exactly the way the analyser decoded
                    # them: the excerpt offsets index text, not bytes. The codec is
                    # recorded in the report when the case is written; without it, a
                    # page saved with a byte-order mark was decoded one way when it was
                    # analysed and another way here, and an intact pack failed.
                    raw = fh.read()
                    codec = recorded_encoding or "utf-8"
                    try:
                        text = raw.decode(codec, "replace")
                    except LookupError:
                        text = ingest.decode_text(raw)[0]
                layer_text = dict(deobf.layers(text)).get(str(ev.get("layer")), "")
                offset = int(ev.get("excerpt_offset", ev.get("offset", 0)))
                excerpt = str(ev.get("excerpt", ""))
                if layer_text[offset: offset + len(excerpt)] == excerpt:
                    reproduced += 1
                else:
                    ok = False
                    lines.append("FAIL  %s: excerpt not found at %s offset %d" % (
                        finding.get("code"), ev.get("layer"), offset))
        lines.append("%s  %d of %d evidence excerpts re-derived from the stored bytes" % (
            "PASS" if reproduced == total else "FAIL", reproduced, total))
        ok = ok and reproduced == total
        report_seals = [e for e in entries if e.get("action") == "report"]
        if report_seals:
            changed = []
            for name, key in (("report.json", "report_sha256"), ("report.md", "report_md_sha256"), ("report.html", "report_html_sha256")):
                path = os.path.join(root, name)
                if not report_seals[-1].get(key):
                    continue
                if not os.path.exists(path) or sha256_file(path) != report_seals[-1].get(key):
                    changed.append(name)
            if changed:
                ok = False
                lines.append("FAIL  changed since it was written into the ledger: %s" % ", ".join(changed))
            else:
                lines.append("PASS  report.json, report.md and report.html match the hashes written into the ledger")
    else:
        lines.append("SKIP  no report.json in this case")

    return ok, lines


def write_verification(root: str, ok: bool, lines: List[str]) -> str:
    from .case import utcnow

    path = os.path.join(root, "verify.txt")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("chainfish verify\n")
        # The transcript travels with the pack, so it names the pack as itself; the
        # terminal still prints the absolute path for whoever ran it.
        fh.write("case: .\n")
        fh.write("time: %s\n" % utcnow())
        fh.write("result: %s\n\n" % ("PASS" if ok else "FAIL"))
        for line in lines:
            fh.write(line + "\n")
    return path
