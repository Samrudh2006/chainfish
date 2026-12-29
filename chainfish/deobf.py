"""Peel the encoding layers kits use to hide strings from simple scanners.

Nothing here executes JavaScript. Every layer is a pure text transform, and the
analyser keeps the original bytes untouched: decoded text is only ever used to
look for strings, and every match still reports the offset in the layer it was
found in.
"""

from __future__ import annotations

import base64
import binascii
import html
import re
from typing import List, Tuple

MAX_LAYER_CHARS = 4_000_000

_BACKSLASH_HEX = re.compile(r"\\x([0-9a-fA-F]{2})")
_BACKSLASH_UNI = re.compile(r"\\u([0-9a-fA-F]{4})")
_CONCAT = re.compile(r"""(["'])\s*\+\s*\1""")
_CHARCODE = re.compile(r"String\.fromCharCode\(([0-9,\s]{4,})\)")
_ATOB = re.compile(r"atob\(\s*['\"]([A-Za-z0-9+/=]{16,})['\"]\s*\)")
_UNESCAPE = re.compile(r"unescape\(\s*['\"]([^'\"]{8,})['\"]\s*\)")
_B64_BLOB = re.compile(r"['\"]([A-Za-z0-9+/]{60,}={0,2})['\"]")
_HEX_BLOB = re.compile(r"['\"]((?:[0-9a-fA-F]{2}){24,})['\"]")


def _from_charcodes(text: str) -> str:
    def repl(m: re.Match) -> str:
        try:
            codes = [int(x) for x in m.group(1).replace(" ", "").split(",") if x]
            return "".join(chr(c) for c in codes if 0 < c < 0x110000)
        except (ValueError, TypeError):
            return m.group(0)

    return _CHARCODE.sub(repl, text)


def _atob(text: str) -> str:
    def repl(m: re.Match) -> str:
        try:
            return base64.b64decode(m.group(1) + "===", validate=False).decode("utf-8", "replace")
        except (binascii.Error, ValueError):
            return m.group(0)

    return _ATOB.sub(repl, text)


def _unescape_calls(text: str) -> str:
    def repl(m: re.Match) -> str:
        from urllib.parse import unquote

        return unquote(m.group(1))

    return _UNESCAPE.sub(repl, text)


def _b64_blobs(text: str) -> str:
    out = [text]
    for m in _B64_BLOB.finditer(text):
        blob = m.group(1)
        try:
            raw = base64.b64decode(blob + "===", validate=False)
        except (binascii.Error, ValueError):
            continue
        try:
            decoded = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        printable = sum(ch.isprintable() or ch in "\r\n\t" for ch in decoded)
        if decoded and printable / len(decoded) > 0.85:
            out.append(decoded)
    return "\n".join(out)


def _hex_blobs(text: str) -> str:
    out = [text]
    for m in _HEX_BLOB.finditer(text):
        try:
            decoded = bytes.fromhex(m.group(1)).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            continue
        if decoded and sum(ch.isprintable() or ch in "\r\n\t" for ch in decoded) / len(decoded) > 0.85:
            out.append(decoded)
    return "\n".join(out)


def one_pass(text: str) -> str:
    """Apply every decoder once. Repeated passes catch layered encodings."""
    out = text
    out = html.unescape(out)
    out = _BACKSLASH_HEX.sub(lambda m: chr(int(m.group(1), 16)), out)
    out = _BACKSLASH_UNI.sub(lambda m: chr(int(m.group(1), 16)), out)
    out = _CONCAT.sub(lambda m: m.group(1), out)
    out = _from_charcodes(out)
    out = _atob(out)
    out = _unescape_calls(out)
    out = _b64_blobs(out)
    out = _hex_blobs(out)
    return out


def layers(text: str, rounds: int = 3) -> List[Tuple[str, str]]:
    """Return [(layer_name, text)] starting with the original text.

    The first element is always ("raw", <original>). Each further layer is the
    result of one more decoding pass, named "decoded-1", "decoded-2", ...
    """
    result: List[Tuple[str, str]] = [("raw", text)]
    current = text
    for i in range(1, rounds + 1):
        if len(current) > MAX_LAYER_CHARS:
            break
        nxt = one_pass(current)
        if nxt == current:
            break
        result.append(("decoded-%d" % i, nxt))
        current = nxt
    return result


def obfuscation_markers(text: str) -> List[str]:
    """Cheap flags for 'this page is hiding itself', reported as evidence."""
    markers = []
    if _ATOB.search(text) or "atob(" in text:
        markers.append("base64-decode-in-js")
    if "eval(function(p,a,c,k,e,d)" in text.replace(" ", ""):
        markers.append("dean-edwards-packer")
    if _CHARCODE.search(text) or "String.fromCharCode" in text:
        markers.append("charcode-build")
    if re.search(r"\\x[0-9a-fA-F]{2}\\x[0-9a-fA-F]{2}\\x[0-9a-fA-F]{2}", text):
        markers.append("hex-escaped-strings")
    if re.search(r"document\.write\(\s*unescape\(", text):
        markers.append("document-write-unescape")
    return markers
