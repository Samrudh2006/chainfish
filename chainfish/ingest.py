"""Turn raw bytes into a structure the analyser can reason about.

Two inputs matter for this tool: a saved message (.eml) and a saved page
(.html, or the source of one). Both are parsed with the standard library only,
so the tool installs anywhere Python runs and never executes what it reads.
"""

from __future__ import annotations

import codecs
import email
import email.policy
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Dict, List, Optional, Tuple

from . import extract

def decode_text(data: bytes) -> Tuple[str, str]:
    """Bytes to text, honouring a byte-order mark and nothing else.

    A kit saved out of a browser as UTF-16 used to be decoded as UTF-8 with
    replacement characters, which turned every marker in it into noise and scored
    the page zero. The BOM says what the file is; without one, the UTF-8 path is
    kept, because guessing an encoding is how a detector starts seeing things.
    """
    if data.startswith(codecs.BOM_UTF8):
        return data.decode("utf-8-sig", "replace"), "utf-8-sig"
    if data.startswith(codecs.BOM_UTF16_LE) or data.startswith(codecs.BOM_UTF16_BE):
        return data.decode("utf-16", "replace"), "utf-16"
    if data.startswith(codecs.BOM_UTF32_LE) or data.startswith(codecs.BOM_UTF32_BE):
        return data.decode("utf-32", "replace"), "utf-32"
    return data.decode("utf-8", "replace"), "utf-8"


RECEIVED_IP_RE = re.compile(r"\[?(\d{1,3}(?:\.\d{1,3}){3})\]?")


@dataclass
class Form:
    index: int
    action: str = ""
    method: str = "get"
    inputs: List[Dict[str, str]] = field(default_factory=list)
    offset: int = 0
    text: str = ""

    @property
    def has_password(self) -> bool:
        return any(i.get("type", "").lower() == "password" for i in self.inputs)

    @property
    def has_otp(self) -> bool:
        return any(re.search(r"(?i)(otp|2fa|mfa|code|token)", i.get("name", "") + i.get("id", "")) for i in self.inputs)

    @property
    def field_names(self) -> List[str]:
        return [i.get("name") or i.get("id") or i.get("type", "") for i in self.inputs]


@dataclass
class Page:
    title: str = ""
    base: str = ""
    forms: List[Form] = field(default_factory=list)
    scripts: List[Tuple[int, str]] = field(default_factory=list)
    iframes: List[Tuple[int, str]] = field(default_factory=list)
    metas: List[Tuple[int, str]] = field(default_factory=list)
    anchors: List[Tuple[int, str, str]] = field(default_factory=list)
    links: List[Tuple[int, str]] = field(default_factory=list)
    handlers: List[Tuple[int, str]] = field(default_factory=list)
    text: str = ""
    raw: str = ""

    @property
    def script_text(self) -> str:
        return "\n".join(body for _, body in self.scripts)


@dataclass
class Message:
    headers: Dict[str, str] = field(default_factory=dict)
    header_list: List[Tuple[str, str]] = field(default_factory=list)
    received: List[str] = field(default_factory=list)
    hops: List[Dict[str, object]] = field(default_factory=list)
    plain: str = ""
    html: str = ""
    attachments: List[Dict[str, object]] = field(default_factory=list)


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.page = Page()
        self._line_starts = [0]
        self._in_script = False
        self._script_start = 0
        self._script_buf: List[str] = []
        self._in_title = False
        self._title_buf: List[str] = []
        self._text_buf: List[str] = []
        self._form: Optional[Form] = None
        self._form_text: List[str] = []
        self._anchor: Optional[Dict[str, object]] = None

    # -- offset helpers -------------------------------------------------
    def _feed_offsets(self, data: str) -> None:
        pos = 0
        for line in data.splitlines(keepends=True):
            pos += len(line)
            self._line_starts.append(pos)

    def _offset(self) -> int:
        line, col = self.getpos()
        if line - 1 < len(self._line_starts):
            return self._line_starts[line - 1] + col
        return 0

    # -- handlers -------------------------------------------------------
    def handle_starttag(self, tag: str, attrs_list: List[Tuple[str, Optional[str]]]) -> None:
        attrs = {k.lower(): (v or "") for k, v in attrs_list}
        off = self._offset()
        if tag == "title":
            self._in_title = True
        elif tag == "base" and attrs.get("href"):
            self.page.base = attrs["href"]
        elif tag == "script":
            self._in_script = True
            self._script_start = off
            self._script_buf = []
            if attrs.get("src"):
                self.page.links.append((off, attrs["src"]))
        elif tag == "form":
            self._form = Form(index=len(self.page.forms) + 1, action=attrs.get("action", ""),
                              method=(attrs.get("method") or "get").lower(), offset=off)
            self._form_text = []
        elif tag == "input" and self._form is not None:
            self._form.inputs.append({"type": attrs.get("type", "text"), "name": attrs.get("name", ""),
                                      "id": attrs.get("id", ""), "value": attrs.get("value", "")})
        elif tag == "iframe" and attrs.get("src"):
            self.page.iframes.append((off, attrs["src"]))
        elif tag == "meta":
            content = attrs.get("content", "")
            if attrs.get("http-equiv", "").lower() == "refresh" or "url=" in content.lower():
                self.page.metas.append((off, content))
        elif tag == "a" and attrs.get("href"):
            self._anchor = {"offset": off, "href": attrs["href"], "text": []}
        elif tag == "link" and attrs.get("href"):
            self.page.links.append((off, attrs["href"]))
        for key in ("onsubmit", "onclick", "onload"):
            if attrs.get(key):
                self.page.handlers.append((off, attrs[key]))

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "script":
            self._in_script = False
            body = "".join(self._script_buf)
            if body.strip():
                self.page.scripts.append((self._script_start, body))
        elif tag == "form" and self._form is not None:
            self._form.text = " ".join(self._form_text)[:400]
            self.page.forms.append(self._form)
            self._form = None
        elif tag == "a" and self._anchor is not None:
            self.page.anchors.append((int(self._anchor["offset"]), str(self._anchor["href"]),
                                      " ".join(self._anchor["text"])[:200]))
            self._anchor = None

    def handle_data(self, data: str) -> None:
        if self._in_script:
            self._script_buf.append(data)
            return
        if self._in_title:
            self._title_buf.append(data)
        self._text_buf.append(data)
        if self._form is not None:
            self._form_text.append(data)
        if self._anchor is not None:
            self._anchor["text"].append(data)

    def close(self) -> None:  # type: ignore[override]
        super().close()
        self.page.title = " ".join("".join(self._title_buf).split())[:300]
        self.page.text = " ".join(" ".join(self._text_buf).split())[:200_000]


def parse_page(text: str) -> Page:
    parser = _PageParser()
    parser._feed_offsets(text)
    try:
        parser.feed(text)
        parser.close()
    except Exception:
        pass
    parser.page.raw = text
    return parser.page


def parse_message(data: bytes) -> Message:
    msg = email.message_from_bytes(data, policy=email.policy.default)
    out = Message()
    for name, value in msg.items():
        out.header_list.append((name, str(value)))
        out.headers.setdefault(name.lower(), str(value))
    out.received = [v for k, v in out.header_list if k.lower() == "received"]
    for raw in out.received:
        ips = RECEIVED_IP_RE.findall(raw)
        frm = re.search(r"from\s+([^\s;]+)", raw, re.I)
        by = re.search(r"by\s+([^\s;]+)", raw, re.I)
        out.hops.append({
            "from": frm.group(1) if frm else "",
            "by": by.group(1) if by else "",
            "ips": ips,
            "raw": " ".join(raw.split())[:400],
        })
    for part in msg.walk():
        ctype = part.get_content_type()
        if part.is_multipart():
            continue
        disposition = (part.get("Content-Disposition") or "").lower()
        filename = part.get_filename()
        if filename or "attachment" in disposition:
            payload = part.get_payload(decode=True) or b""
            out.attachments.append({
                "filename": filename or "(unnamed)",
                "content_type": ctype,
                "size": len(payload),
                "bytes": payload,
                "sha256": __import__("hashlib").sha256(payload).hexdigest(),
            })
            continue
        if ctype == "text/plain" and not out.plain:
            out.plain = _decode(part)
        elif ctype == "text/html" and not out.html:
            out.html = _decode(part)
    if not out.html and "<html" in out.plain.lower():
        out.html = out.plain
    return out


def _decode(part) -> str:
    try:
        return part.get_content()
    except Exception:
        payload = part.get_payload(decode=True) or b""
        charset = part.get_content_charset() or "utf-8"
        try:
            return payload.decode(charset, "replace")
        except LookupError:
            return payload.decode("utf-8", "replace")


def sniff(data: bytes) -> str:
    head = data[:8192]
    lowered = head.lower()
    if b"received:" in lowered[:4096] or b"return-path:" in lowered[:4096] or b"message-id:" in lowered[:4096]:
        return "eml"
    stripped = head.lstrip()
    if stripped[:1] == b"<" or b"<html" in lowered or b"<form" in lowered:
        return "html"
    return "text"


def page_urls(page: Page) -> List[Tuple[int, str, str]]:
    """Every URL on the page with the place it came from: (offset, url, origin)."""
    out: List[Tuple[int, str, str]] = []
    for off, href in page.links:
        out.append((off, href, "link"))
    for off, src in page.iframes:
        out.append((off, src, "iframe"))
    for off, content in page.metas:
        m = re.search(r"(?i)url\s*=\s*['\"]?([^'\";\s]+)", content)
        if m:
            out.append((off, m.group(1), "meta-refresh"))
    for off, href, _text in page.anchors:
        out.append((off, href, "anchor"))
    for off, body in page.scripts:
        for sub_off, url in extract.urls(body):
            out.append((off + sub_off, url, "script"))
    for off, body in page.handlers:
        for sub_off, url in extract.urls(body):
            out.append((off + sub_off, url, "handler"))
    for off, url in extract.urls(page.text):
        out.append((off, url, "text"))
    return out
