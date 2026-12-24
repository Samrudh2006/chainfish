"""One passive GET, recorded as evidence.

This is the only part of ChainFish that touches the network, it is opt-in, and
it does three things and no more: it asks for the page once, it stores the bytes
it got, and it records the request and response headers with a timestamp. It
never submits a form, never sends credentials, never runs the page's JavaScript
and never follows a link the page contains.
"""

from __future__ import annotations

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


def get(url: str) -> Tuple[List[Dict[str, object]], bytes, Dict[str, str]]:
    """Fetch a URL once. Returns (hops, body, final_headers).

    Each hop is a dict with url, status, request headers, response headers and
    the bytes received at that hop, so a redirect chain is preserved rather than
    collapsed into 'the page I ended up on'.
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
            with urllib.request.urlopen(req, timeout=20) as resp:
                body = resp.read(MAX_BYTES)
                hops.append({
                    "url": current,
                    "status": resp.status,
                    "request_headers": dict(req.header_items()),
                    "response_headers": dict(resp.headers.items()),
                    "bytes": len(body),
                })
                if resp.status in {301, 302, 303, 307, 308}:
                    location = resp.headers.get("Location")
                    if location:
                        from urllib.parse import urljoin

                        current = urljoin(current, location)
                        continue
                return hops, body, dict(resp.headers.items())
        except urllib.error.HTTPError as exc:
            body = exc.read(MAX_BYTES) if exc.fp else b""
            hops.append({
                "url": current,
                "status": exc.code,
                "request_headers": dict(req.header_items()),
                "response_headers": dict(exc.headers.items()) if exc.headers else {},
                "bytes": len(body),
            })
            return hops, body, dict(exc.headers.items()) if exc.headers else {}
        except (urllib.error.URLError, TimeoutError, socket.timeout) as exc:
            raise Refused("fetch failed: %s" % exc)
    raise Refused("more than %d redirects" % MAX_REDIRECTS)
