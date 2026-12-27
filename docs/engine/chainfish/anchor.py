"""Anchor a case root outside the pack.

A hash chain proves a pack is internally consistent. It does not prove the pack
in your hands is the one that was captured: whoever can edit a case can also
recompute every hash in it, and a re-sealed pack verifies. That is not a bug in
the chain, it is the edge of what a chain can claim, and `chainfish verify` on
its own cannot cross it.

The anchor crosses it by writing the pack's root somewhere the pack cannot reach:
a file the analyst keeps, one line per case, at capture time.

    chainfish analyze kit.html --anchor ~/custody/anchors.jsonl
    chainfish verify case-20261227T... --anchor ~/custody/anchors.jsonl

The anchor file is itself a hash chain, so an entry cannot be edited or removed
without breaking the lines after it. What it cannot do is prove anything to
someone who controls the anchor file too, which is why the design is: keep it
off the box the case lives on.
"""

from __future__ import annotations

import hashlib
import json
import os
from typing import Dict, List, Optional, Tuple

from . import __version__
from .case import GENESIS, canonical, sha256_file, utcnow

ANCHOR_NAME = "anchors.jsonl"


def entry_hash(entry: Dict[str, object]) -> str:
    body = {k: v for k, v in entry.items() if k != "hash"}
    return hashlib.sha256(canonical(body)).hexdigest()


def read_anchors(path: str) -> List[Dict[str, object]]:
    entries: List[Dict[str, object]] = []
    if not os.path.exists(path):
        return entries
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                entries.append(json.loads(line))
    return entries


def ledger_root(case_root: str) -> Optional[str]:
    """The hash of the last ledger entry: the one number that covers the pack."""
    path = os.path.join(case_root, "ledger.jsonl")
    if not os.path.exists(path):
        return None
    last = None
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                last = json.loads(line)
    return None if last is None else str(last.get("hash"))


def append(path: str, case_root: str, case_id: str, manifest_sha256: str,
           artefacts: int, entries: int) -> Dict[str, object]:
    """Record this pack's root in the anchor file. Call it at capture, not later."""
    path = os.path.abspath(path)
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    existing = read_anchors(path)
    prev = str(existing[-1]["hash"]) if existing else GENESIS
    entry: Dict[str, object] = {
        "seq": len(existing) + 1,
        "ts": utcnow(),
        "case": case_id,
        "root": ledger_root(case_root),
        "manifest_sha256": manifest_sha256,
        "artefacts": artefacts,
        "ledger_entries": entries,
        "tool": "chainfish",
        "tool_version": __version__,
        "prev": prev,
    }
    entry["hash"] = entry_hash(entry)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n")
    return entry


def verify_anchor(case_root: str, anchor_path: str) -> Tuple[bool, List[str]]:
    """Check a pack against the anchor file, and the anchor file against itself.

    Three separate questions, because they fail for different reasons: is the
    anchor file intact, is this pack in it, and is this pack the one it names.
    """
    lines: List[str] = []
    ok = True
    anchor_path = os.path.abspath(anchor_path)
    if not os.path.exists(anchor_path):
        return False, ["FAIL  no anchor file at %s" % anchor_path]

    entries = read_anchors(anchor_path)
    prev = GENESIS
    chain_ok = True
    for i, entry in enumerate(entries):
        if entry.get("prev") != prev:
            chain_ok = False
            lines.append("FAIL  anchor entry %d: prev does not match the hash before it" % (i + 1))
            break
        if entry_hash(entry) != entry.get("hash"):
            chain_ok = False
            lines.append("FAIL  anchor entry %d: contents do not hash to the recorded hash" % (i + 1))
            break
        prev = str(entry.get("hash"))
    lines.append("%s  anchor chain intact across %d entries" % ("PASS" if chain_ok else "FAIL", len(entries)))
    ok = ok and chain_ok

    manifest_path = os.path.join(case_root, "manifest.json")
    if not os.path.exists(manifest_path):
        return False, lines + ["FAIL  case is missing manifest.json"]
    with open(manifest_path, "r", encoding="utf-8") as fh:
        case_id = str(json.load(fh).get("case_id", ""))

    mine = [e for e in entries if str(e.get("case")) == case_id]
    if not mine:
        return False, lines + ["FAIL  no anchor entry for %s: this pack was never anchored, "
                               "or its entry was removed" % case_id]
    entry = mine[-1]
    lines.append("PASS  %s was anchored at %s" % (case_id, entry.get("ts")))

    root = ledger_root(case_root)
    if root != entry.get("root"):
        ok = False
        lines.append("FAIL  pack root %s does not match the anchored root %s: this pack was "
                     "re-sealed after capture, or it is not the pack that was anchored"
                     % (str(root)[:16], str(entry.get("root"))[:16]))
    else:
        lines.append("PASS  pack root matches the anchored root")

    digest = sha256_file(manifest_path)
    if digest != entry.get("manifest_sha256"):
        ok = False
        lines.append("FAIL  manifest hash does not match the anchored value: the artefact list changed after capture")
    else:
        lines.append("PASS  manifest matches the anchored hash")
    return ok, lines
