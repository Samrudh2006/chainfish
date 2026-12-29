"""Case directory: content-addressed evidence store plus a hash-chained ledger.

Layout of a case:

    <case>/objects/<sha256>     raw bytes exactly as captured
    <case>/manifest.json        one record per artefact (id, hash, source, time)
    <case>/ledger.jsonl         append-only chain; each entry hashes the previous
    <case>/report.{json,md,html}
    <case>/verify.txt           result of the last `chainfish verify`

The ledger is the part that makes the pack defensible. Each entry carries the
SHA-256 of the previous entry, so removing, reordering or editing any entry
breaks every hash after it. The manifest itself is sealed into the ledger when
the case is closed, which pins the artefact list to the same chain.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

GENESIS = "0" * 64
LEDGER_NAME = "ledger.jsonl"
MANIFEST_NAME = "manifest.json"


def utcnow() -> str:
    """Timestamp used in the ledger. Always UTC, always explicit."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical(obj: Any) -> bytes:
    """Byte-stable serialisation used for every hash in the pack."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def entry_hash(entry: Dict[str, Any]) -> str:
    body = {k: v for k, v in entry.items() if k != "hash"}
    return hashlib.sha256(canonical(body)).hexdigest()


def media_type_for(data: bytes, hint: Optional[str] = None) -> str:
    if hint:
        return hint
    head = data[:512].lstrip()
    if head.startswith(b"%PDF"):
        return "application/pdf"
    if head[:2] == b"PK":
        return "application/zip"
    if head.startswith(b"<"):
        return "text/html"
    if b"Received:" in data[:4096] or b"Return-Path:" in data[:4096]:
        return "message/rfc822"
    try:
        data[:4096].decode("utf-8")
        return "text/plain"
    except UnicodeDecodeError:
        return "application/octet-stream"


class Case:
    """A case directory under construction."""

    def __init__(self, root: str, case_id: Optional[str] = None, created: Optional[str] = None):
        self.root = os.path.abspath(root)
        self.objects = os.path.join(self.root, "objects")
        os.makedirs(self.objects, exist_ok=True)
        self.ledger_path = os.path.join(self.root, LEDGER_NAME)
        self.manifest_path = os.path.join(self.root, MANIFEST_NAME)
        self.case_id = case_id or "case-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.created = created or utcnow()
        self.artefacts: List[Dict[str, Any]] = []
        self._last_hash = GENESIS
        self._seq = 0
        if os.path.exists(self.ledger_path):
            self._load_tail()

    # -- ledger ---------------------------------------------------------
    def _load_tail(self) -> None:
        with open(self.ledger_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                entry = json.loads(line)
                self._last_hash = entry.get("hash", GENESIS)
                self._seq = entry.get("seq", self._seq)

    def append(self, action: str, **fields: Any) -> Dict[str, Any]:
        self._seq += 1
        entry = {
            "seq": self._seq,
            "ts": utcnow(),
            "case": self.case_id,
            "action": action,
            "prev": self._last_hash,
        }
        entry.update(fields)
        entry["hash"] = entry_hash(entry)
        with open(self.ledger_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n")
        self._last_hash = entry["hash"]
        return entry

    # -- artefacts ------------------------------------------------------
    def add_bytes(self, data: bytes, *, source: str, method: str, label: str,
                  media_type: Optional[str] = None, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        digest = sha256_bytes(data)
        path = os.path.join(self.objects, digest)
        if not os.path.exists(path):
            with open(path, "wb") as fh:
                fh.write(data)
        art = {
            "id": "art-%03d" % (len(self.artefacts) + 1),
            "sha256": digest,
            "size": len(data),
            "media_type": media_type_for(data, media_type),
            "label": label,
            "source": source,
            "method": method,
            "captured_at": utcnow(),
        }
        if extra:
            art.update(extra)
        self.artefacts.append(art)
        self.append("capture", artefact=art["id"], sha256=digest, source=source, method=method, size=len(data))
        self.write_manifest()
        return art

    def add_file(self, path: str, *, label: str, method: str = "read from disk",
                 source: Optional[str] = None) -> Dict[str, Any]:
        with open(path, "rb") as fh:
            data = fh.read()
        return self.add_bytes(data, source=source or path, method=method, label=label)

    def write_manifest(self) -> str:
        payload = {
            "case_id": self.case_id,
            "created": self.created,
            "tool": "chainfish",
            "artefacts": self.artefacts,
        }
        with open(self.manifest_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, sort_keys=True)
            fh.write("\n")
        return sha256_file(self.manifest_path)

    def seal(self, extra: Optional[Dict[str, Any]] = None) -> str:
        """Close the case: pin the manifest into the ledger."""
        digest = self.write_manifest()
        self.append("seal", manifest_sha256=digest, artefacts=len(self.artefacts), **(extra or {}))
        return digest

    # -- readback -------------------------------------------------------
    def read_artefact(self, art: Dict[str, Any]) -> bytes:
        with open(os.path.join(self.objects, art["sha256"]), "rb") as fh:
            return fh.read()
