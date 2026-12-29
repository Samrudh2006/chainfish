"""Brands that phishing kits copy, with the domains the real brand uses.

The check is deliberately narrow: a brand name has to appear in the page title
or its visible text, the page has to be asking for a password, and the host has
to be outside the brand's own domains. A page that says "Microsoft" on
login.microsoftonline.com is not an impersonation, and this module will not
call it one.
"""

from __future__ import annotations

import unicodedata
from typing import Dict, List, Optional

BRANDS: Dict[str, Dict[str, object]] = {
    "microsoft": {"tokens": ["microsoft", "office 365", "office365", "outlook", "onedrive", "sharepoint"],
                  "domains": ["microsoft.com", "microsoftonline.com", "office.com", "office365.com", "live.com", "outlook.com", "sharepoint.com", "azure.com"]},
    "google": {"tokens": ["google", "gmail", "google workspace", "youtube"],
               "domains": ["google.com", "gmail.com", "googleusercontent.com", "youtube.com", "withgoogle.com"]},
    "apple": {"tokens": ["apple", "icloud", "apple id"],
              "domains": ["apple.com", "icloud.com", "appleid.apple.com"]},
    "paypal": {"tokens": ["paypal"], "domains": ["paypal.com", "paypal.me", "paypalobjects.com"]},
    "amazon": {"tokens": ["amazon", "prime video", "aws"],
               "domains": ["amazon.com", "amazon.in", "amazon.co.uk", "aws.amazon.com", "primevideo.com"]},
    "netflix": {"tokens": ["netflix"], "domains": ["netflix.com", "nflxvideo.net"]},
    "facebook": {"tokens": ["facebook", "meta business"], "domains": ["facebook.com", "fb.com", "meta.com"]},
    "instagram": {"tokens": ["instagram"], "domains": ["instagram.com"]},
    "whatsapp": {"tokens": ["whatsapp"], "domains": ["whatsapp.com", "wa.me"]},
    "linkedin": {"tokens": ["linkedin"], "domains": ["linkedin.com"]},
    "dhl": {"tokens": ["dhl"], "domains": ["dhl.com", "dhl.de"]},
    "fedex": {"tokens": ["fedex"], "domains": ["fedex.com"]},
    "ups": {"tokens": ["ups ", "united parcel service"], "domains": ["ups.com"]},
    "usps": {"tokens": ["usps", "united states postal"], "domains": ["usps.com"]},
    "india-post": {"tokens": ["india post", "indian post"], "domains": ["indiapost.gov.in"]},
    "icici": {"tokens": ["icici"], "domains": ["icicibank.com"]},
    "hdfc": {"tokens": ["hdfc"], "domains": ["hdfcbank.com"]},
    "sbi": {"tokens": ["state bank of india", "sbi"], "domains": ["onlinesbi.sbi", "sbi.co.in", "onlinesbi.com"]},
    "axis": {"tokens": ["axis bank"], "domains": ["axisbank.com"]},
    "kotak": {"tokens": ["kotak"], "domains": ["kotak.com"]},
    "steam": {"tokens": ["steam", "steamcommunity"], "domains": ["steampowered.com", "steamcommunity.com"]},
    "coinbase": {"tokens": ["coinbase"], "domains": ["coinbase.com"]},
    "binance": {"tokens": ["binance"], "domains": ["binance.com"]},
    "metamask": {"tokens": ["metamask"], "domains": ["metamask.io"]},
    "adobe": {"tokens": ["adobe"], "domains": ["adobe.com"]},
    "dropbox": {"tokens": ["dropbox"], "domains": ["dropbox.com"]},
    "docusign": {"tokens": ["docusign"], "domains": ["docusign.com", "docusign.net"]},
    "zoom": {"tokens": ["zoom"], "domains": ["zoom.us", "zoom.com"]},
    "shopify": {"tokens": ["shopify"], "domains": ["shopify.com", "myshopify.com"]},
    "wise": {"tokens": ["wise"], "domains": ["wise.com", "transferwise.com"]},
    "revolut": {"tokens": ["revolut"], "domains": ["revolut.com"]},
    "telegram": {"tokens": ["telegram"], "domains": ["telegram.org", "t.me"]},
    "twitter": {"tokens": ["twitter", " x.com"], "domains": ["twitter.com", "x.com"]},
    "irctc": {"tokens": ["irctc"], "domains": ["irctc.co.in"]},
    "epfo": {"tokens": ["epfo", "provident fund"], "domains": ["epfindia.gov.in"]},
    "trezor": {"tokens": ["trezor"], "domains": ["trezor.io"]},
}


def fold(text: str) -> str:
    """Lowercase, with diacritics removed.

    Phishing pages mangle brand names to defeat the obvious match: "Trezor" with a
    tilde on the o is Trezor, and a matcher that compares raw text sees no brand at
    all. NFKD splits an accented letter into its base plus a combining mark, so
    dropping the marks recovers the name the attacker was hiding.
    """
    decomposed = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()


def _labels_of(domain: str) -> List[str]:
    parts = [p for p in domain.split(".") if p]
    return parts[:-1] if len(parts) > 1 else parts


def owns(name: str, host: str) -> bool:
    """Does this host belong to the brand?

    Brand domains are matched by label, not by suffix, so amazon.co.jp and
    google.co.in count as the brand's own even though only amazon.com and
    google.com are listed. A label has to match exactly: 'notamazon.com' does
    not belong to Amazon.
    """
    spec = BRANDS.get(name)
    if not spec:
        return False
    host_labels = [l for l in (host or "").lower().split(".") if l]
    if not host_labels:
        return False
    for domain in spec["domains"]:  # type: ignore[union-attr]
        for label in _labels_of(domain):
            if label in host_labels:
                return True
    return False


def matches(text: str, host: str) -> List[str]:
    """Brands named in the text that do not own the host."""
    lowered = fold(text)
    found: List[str] = []
    for name, spec in BRANDS.items():
        tokens = spec["tokens"]  # type: ignore[assignment]
        if not any(fold(tok) in lowered for tok in tokens):  # type: ignore[union-attr]
            continue
        if owns(name, host):
            continue
        found.append(name)
    return found


def official(name: str) -> Optional[str]:
    spec = BRANDS.get(name)
    if not spec:
        return None
    domains = spec["domains"]  # type: ignore[assignment]
    return domains[0] if domains else None  # type: ignore[index]
