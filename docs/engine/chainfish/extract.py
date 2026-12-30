"""Indicators pulled out of a document, with the byte offset of every match.

Offsets are the reason this module exists. A finding that says "there is a
Telegram token somewhere in this page" cannot be checked; a finding that says
"art-002, byte 4812" can be re-read from the evidence store byte for byte.
"""

from __future__ import annotations

import os

import re
from typing import Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlsplit, urlunsplit

URL_RE = re.compile(r"(?i)\b(?:https?|ftp)://[^\s<>\"'`\)\]\}]+")
PROTO_REL_RE = re.compile(r"(?<![:/\w])//[a-z0-9][a-z0-9.\-]*\.[a-z]{2,}[^\s<>\"'`]*", re.I)
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
DOMAIN_RE = re.compile(r"\b(?:[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}\b", re.I)
TELEGRAM_RE = re.compile(r"api\.telegram\.org/bot(\d{6,12}:[A-Za-z0-9_\-]{30,})")
DISCORD_RE = re.compile(r"discord(?:app)?\.com/api/webhooks/(\d{6,25})/([A-Za-z0-9_\-]{20,})")
PHP_ENDPOINT_RE = re.compile(r"(?i)\.(?:php|asp|aspx|jsp|cgi)(?:[?#]|$)")

SHORTENERS = {
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "ow.ly", "buff.ly",
    "cutt.ly", "rb.gy", "shorturl.at", "rebrand.ly", "s.id", "tiny.cc",
}
FREE_HOSTS = {
    "000webhostapp.com", "weebly.com", "wixsite.com", "blogspot.com", "github.io",
    "netlify.app", "vercel.app", "pages.dev", "workers.dev", "web.app",
    "firebaseapp.com", "glitch.me", "repl.co", "ngrok.io", "ngrok-free.app",
    "r2.dev", "s3.amazonaws.com", "blob.core.windows.net",
}
HIGH_ABUSE_TLDS = {
    "zip", "mov", "tk", "ml", "ga", "cf", "gq", "top", "xyz", "icu", "buzz",
    "click", "link", "live", "rest", "shop", "cam", "sbs", "cfd", "lol",
    "autos", "bond", "monster", "quest", "beauty", "hair", "makeup", "skin",
}


def host_of(url: str) -> str:
    """The host a URL names, or "" when it names none.

    A scheme that is not http or https has no host to compare a brand against, and reading one
    out of it invented facts: "javascript:alert(1)" was read as the host "javascript", which then
    appeared in a finding as "javascript is not in the Tranco top 100k", and "mailto:a@b.c" was
    read as the host "b.c" because the address looked like userinfo. A page address is http or
    https; anything else is not an address this tool can reason about.
    """
    try:
        # A scheme is letters, digits, "+", "-" and "." before a colon - except that
        # "login.example:8080" is a host and a port, so a scheme followed by digits only is a port.
        scheme = re.match(r"^([A-Za-z][A-Za-z0-9+.\-]*):", url or "")
        if scheme and not re.match(r"^[A-Za-z][A-Za-z0-9+.\-]*:\d+($|/)", url or ""):
            if scheme.group(1).lower() not in ("http", "https"):
                return ""
        parts = urlsplit(url if "://" in url else "http://" + url)
        return (parts.hostname or "").lower().strip(".")
    except ValueError:
        return ""


SECOND_LEVELS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                  "data", "public-suffix-second-levels.txt")
_SECOND_LEVELS = None


def second_levels() -> set:
    """The ccTLD second levels this build knows, loaded once.

    Not the Public Suffix List: a short bundled list of the second levels the
    brands and captures here actually appear under. A second level missing from
    it makes registrable() report one label too high, which can only miss an
    ownership, never invent one.
    """
    global _SECOND_LEVELS
    if _SECOND_LEVELS is None:
        _SECOND_LEVELS = set()
        try:
            with open(SECOND_LEVELS_PATH, "r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip().lower()
                    if line and not line.startswith("#"):
                        _SECOND_LEVELS.add(line)
        except OSError:
            pass
    return _SECOND_LEVELS


def registrable(host: str) -> str:
    """Registrable domain: the last two labels, or three under a known second level.

    A full public-suffix list is not bundled (it changes weekly), so this uses the
    short list in data/public-suffix-second-levels.txt. Without that list a host
    like www.paypal.co.uk came back as "co.uk", which threw away the label that
    carries the brand and made the brand rule call PayPal's own UK sign-in an
    impostor. Every place this approximation matters says so in the output.
    """
    labels = [l for l in (host or "").split(".") if l]
    if len(labels) <= 2:
        return ".".join(labels)
    if ".".join(labels[-2:]) in second_levels():
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def normalise(url: str) -> str:
    if url.startswith("//"):
        url = "http:" + url
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    scheme = (parts.scheme or "http").lower()
    netloc = parts.netloc.lower()
    return urlunsplit((scheme, netloc, parts.path or "/", parts.query, ""))


def defang(url: str) -> str:
    out = url.replace("http://", "hxxp://").replace("https://", "hxxps://")
    out = out.replace("@", "[at]")
    host = host_of(url)
    if host:
        out = out.replace(host, host.replace(".", "[.]"))
    return out


def find_all(text: str, pattern: re.Pattern, limit: int = 5000) -> List[Tuple[int, str]]:
    out: List[Tuple[int, str]] = []
    for m in pattern.finditer(text or ""):
        out.append((m.start(), m.group(0)))
        if len(out) >= limit:
            break
    return out


def urls(text: str, limit: int = 5000) -> List[Tuple[int, str]]:
    seen: Dict[str, int] = {}
    out: List[Tuple[int, str]] = []
    for offset, raw in find_all(text, URL_RE, limit):
        cleaned = raw.rstrip(".,;:!?")
        if cleaned not in seen:
            seen[cleaned] = offset
            out.append((offset, cleaned))
    for offset, raw in find_all(text, PROTO_REL_RE, limit):
        cleaned = "http:" + raw.rstrip(".,;:!?")
        if cleaned not in seen:
            seen[cleaned] = offset
            out.append((offset, cleaned))
    return out


def classify(url: str) -> Dict[str, object]:
    """Facts about a URL that matter for a phishing verdict."""
    host = host_of(url)
    reg = registrable(host)
    tld = host.rsplit(".", 1)[-1].lower() if "." in host else ""
    try:
        path = urlsplit(url).path
    except ValueError:
        path = ""
    return {
        "host": host,
        "registrable": reg,
        "tld": tld,
        "is_ip": bool(re.fullmatch(r"(?:\d{1,3}\.){3}\d{1,3}", host)),
        "is_punycode": host.startswith("xn--") or ".xn--" in host,
        "is_shortener": reg in SHORTENERS,
        "is_free_host": reg in FREE_HOSTS,
        "high_abuse_tld": tld in HIGH_ABUSE_TLDS,
        "php_endpoint": bool(PHP_ENDPOINT_RE.search(path or url)),
        "has_credentials_in_url": bool(re.search(r"(?i)(password|passwd|pwd|token|session)=", url)),
    }


def emails(text: str, limit: int = 2000) -> List[Tuple[int, str]]:
    return find_all(text, EMAIL_RE, limit)


def ips(text: str, limit: int = 2000) -> List[Tuple[int, str]]:
    out = []
    for offset, ip in find_all(text, IPV4_RE, limit):
        octets = [int(p) for p in ip.split(".")]
        if all(0 <= o <= 255 for o in octets):
            out.append((offset, ip))
    return out


def telegram_tokens(text: str) -> List[Tuple[int, str]]:
    return [(m.start(), m.group(1)) for m in TELEGRAM_RE.finditer(text or "")]


def discord_webhooks(text: str) -> List[Tuple[int, str]]:
    return [(m.start(), m.group(0)) for m in DISCORD_RE.finditer(text or "")]


def mailto_targets(text: str) -> List[Tuple[int, str]]:
    return [(m.start(), m.group(1)) for m in re.finditer(r"(?i)mailto:([^\s\"'<>?]+)", text or "")]


# Only these last labels count as a domain. Without this, "window.location.hash.substr"
# reads as a domain named "hash.substr", which is exactly the kind of noise that
# makes an IOC list untrustworthy.
TLDS = set("""
com net org io co in uk de fr ru cn jp br au ca us info biz xyz top site online shop
store app dev cloud live link click tk ml ga cf gq zip mov cam sbs cfd lol buzz icu rest
quest monster bond autos beauty hair makeup skin pro plus support services solutions
network systems email digital agency media news blog wiki tech space website fun life
world today center expert pw cc tv me ly gl to ws su eu asia one vip win bid loan date
faith review science party trade webcam accountant cricket download racing stream gdn
mom lat uno soy work men host press pub rock social software studio zone academy
foundation institute church community care clinic dental doctor hospital health
insurance bank finance capital credit loans money exchange market trading casino poker
bet games play football soccer help desk art design city school university travel
""".split())

SKIP_EXT = {"html", "htm", "php", "js", "css", "png", "jpg", "jpeg", "gif", "svg", "txt",
            "ico", "woff", "woff2", "ttf", "eot", "json", "map", "mp4", "webp", "xml", "pdf"}


def domains(text: str, limit: int = 3000) -> List[Tuple[int, str]]:
    out: List[Tuple[int, str]] = []
    seen = set()
    for offset, dom in find_all(text, DOMAIN_RE, limit):
        dom = dom.lower().strip(".")
        if dom in seen:
            continue
        if re.fullmatch(r"(?:\d{1,3}\.){3}\d{1,3}", dom):
            continue
        tld = dom.rsplit(".", 1)[-1]
        if tld in SKIP_EXT or tld not in TLDS:
            continue
        seen.add(dom)
        out.append((offset, dom))
    return out


def unique(items: Iterable[str]) -> List[str]:
    seen = set()
    out = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out
