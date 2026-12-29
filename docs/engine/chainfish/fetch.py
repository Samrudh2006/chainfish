"""One passive GET, recorded as evidence.

This is the only part of ChainFish that touches the network, it is opt-in, and
it does three things and no more: it asks for the address once - and once more
for each redirect the server answers with, up to five, so a chain is recorded hop
by hop rather than collapsed - it stores the bytes it got, and it records the
request and response headers with a timestamp. It never submits a form, never
sends credentials, never runs the page's JavaScript and never requests anything
the page's own markup points at.
"""

from __future__ import annotations

import hashlib
import ipaddress
import socket
import urllib.error
import urllib.request
from typing import Dict, List, Tuple
from urllib.parse import urlsplit

USER_AGENT = "ChainFish/1.0 (passive phishing analysis; no form submission)"
MAX_BYTES = 3 * 1024 * 1024
MAX_REDIRECTS = 5


class Refused(Exception):
    pass


def _check_host(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"}:
        raise Refused("only http and https are fetched")
    host = parts.hostname or ""
    if not host:
        raise Refused("no host in URL")
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise Refused("host does not resolve: %s" % exc)
    for info in infos:
        addr = info[4][0]
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            continue
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise Refused("refusing to fetch %s: it resolves to the private address %s" % (host, addr))


def server_facts(url: str, timeout: float = 10.0) -> Dict[str, object]:
    """What the server itself showed at capture time, and how it was asked.

    A page can be changed or taken down minutes after it is captured; the address
    it answered from and the certificate it presented cannot be, so they are the
    provenance that survives. Everything here is recorded with the method that
    produced it - the endpoint, the resolver answer, the handshake mode - because
    a fingerprint without a method line is a number nobody can check.

    The certificate is read twice: once in a verified handshake, which also gives
    the parsed subject and validity, and, when that fails, once with validation
    off so the bytes can still be hashed. Which of the two produced the fields is
    recorded in ``verified`` and ``verify_error``: a kit on a hostname it does not
    own usually has a certificate that does not validate, and that failure is
    itself a fact worth keeping rather than a reason to record nothing.
    """
    # Imported here, not at module scope: Pyodide does not ship ssl, and a
    # top-level import took the whole browser console down with
    # "No module named 'ssl'" even for a run that never touched the network.
    import ssl

    parts = urlsplit(url)
    host = parts.hostname or ""
    if not host:
        raise Refused("no host in URL")
    scheme = parts.scheme
    port = parts.port or (443 if scheme == "https" else 80)
    facts: Dict[str, object] = {
        "endpoint": "%s:%d" % (host, port),
        "scheme": scheme,
        "observed_at": _now(),
        "method": "TCP connect and DNS resolve only; no application data sent",
        "resolved": [],
        "verified": None,
        "verify_error": None,
        "tls": None,
        "certificate_der": None,
    }
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
        facts["resolved"] = sorted({info[4][0] for info in infos})
    except socket.gaierror as exc:
        facts["resolve_error"] = str(exc)
    if scheme != "https":
        return facts
    facts["method"] = "TLS handshake with SNI %s; no application data sent" % host
    context = ssl.create_default_context()
    try:
        with socket.create_connection((host, port), timeout=timeout) as raw:
            with context.wrap_socket(raw, server_hostname=host) as tls:
                der = tls.getpeercert(binary_form=True)
                facts["verified"] = True
                facts["tls"] = _cert_facts(tls.getpeercert(), der)
                facts["certificate_der"] = der
        return facts
    except ssl.SSLCertVerificationError as exc:
        facts["verified"] = False
        facts["verify_error"] = str(exc)
    except (ssl.SSLError, OSError) as exc:
        facts["verified"] = False
        facts["verify_error"] = "handshake failed: %s" % exc
        return facts
    # The certificate did not validate. Read the bytes anyway, validation off, and
    # say so: these are the bytes that host presented, not a trusted identity.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    try:
        with socket.create_connection((host, port), timeout=timeout) as raw:
            with context.wrap_socket(raw, server_hostname=host) as tls:
                der = tls.getpeercert(binary_form=True)
                facts["certificate_der"] = der
                facts["tls"] = _cert_facts(None, der)
                facts["method"] += " (second handshake, certificate validation off, because the first failed)"
    except (ssl.SSLError, OSError) as exc:
        facts["verify_error"] = "%s; second handshake also failed: %s" % (facts["verify_error"], exc)
    return facts


def _now() -> str:
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _cert_facts(parsed: Dict[str, object], der: bytes) -> Dict[str, object]:
    """The certificate as facts. Parsed fields when the handshake validated, and
    the DER digest either way, which is the part that is checkable later."""
    facts: Dict[str, object] = {"sha256_der": hashlib.sha256(der).hexdigest() if der else None}
    if parsed:
        subject = dict(x[0] for x in parsed.get("subject", ()))  # type: ignore[union-attr]
        issuer = dict(x[0] for x in parsed.get("issuer", ()))  # type: ignore[union-attr]
        facts.update({
            "subject": {k: v for k, v in subject.items()},
            "issuer": {k: v for k, v in issuer.items()},
            "not_before": parsed.get("notBefore"),
            "not_after": parsed.get("notAfter"),
            "san": [v for k, v in parsed.get("subjectAltName", ())],  # type: ignore[union-attr]
        })
    return facts


class _RedirectAsResponse(urllib.request.HTTPRedirectHandler):
    """Turn a redirect into the response it is, so the loop below records it.

    urllib follows redirects by default and hands back only the final response,
    which collapsed a chain into "the page I ended up on" - the one thing the
    evidence is supposed to keep. Returning None here makes urllib raise the
    redirect as an HTTPError instead, and the loop records that hop and asks for
    the next one itself.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_REDIRECTS_ARE_RESPONSES = urllib.request.build_opener(_RedirectAsResponse)

REDIRECT_CODES = {301, 302, 303, 307, 308}


def get(url: str) -> Tuple[List[Dict[str, object]], bytes, Dict[str, str]]:
    """Fetch a URL, once per hop. Returns (hops, body, final_headers).

    One GET is made for the address asked for, and one more for each redirect the
    server answers with, up to MAX_REDIRECTS. Nothing the page's own markup points
    at is ever requested. Each hop is a dict with url, status, request headers,
    response headers and the bytes received at that hop, so a redirect chain is
    recorded hop by hop rather than collapsed into "the page I ended up on".
    """
    hops: List[Dict[str, object]] = []
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        _check_host(current)
        req = urllib.request.Request(current, method="GET", headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.1",
            "Accept-Language": "en",
            "Cache-Control": "no-cache",
        })
        try:
            with _REDIRECTS_ARE_RESPONSES.open(req, timeout=20) as resp:
                body = resp.read(MAX_BYTES)
                hops.append({
                    "url": current,
                    "status": resp.status,
                    "request_headers": dict(req.header_items()),
                    "response_headers": dict(resp.headers.items()),
                    "bytes": len(body),
                })
                return hops, body, dict(resp.headers.items())
        except urllib.error.HTTPError as exc:
            body = exc.read(MAX_BYTES) if exc.fp else b""
            headers = dict(exc.headers.items()) if exc.headers else {}
            hops.append({
                "url": current,
                "status": exc.code,
                "request_headers": dict(req.header_items()),
                "response_headers": headers,
                "bytes": len(body),
            })
            if exc.code in REDIRECT_CODES and headers.get("Location"):
                from urllib.parse import urljoin

                current = urljoin(current, headers["Location"])
                continue
            return hops, body, headers
        except (urllib.error.URLError, TimeoutError, socket.timeout) as exc:
            raise Refused("fetch failed: %s" % exc)
    raise Refused("more than %d redirects" % MAX_REDIRECTS)
