"""The analysis itself: read a document, name what it does, cite the bytes.

Design rule for this module: nothing here may assert a fact without an
artefact id, the layer the match came from and the character offset inside
that layer. `chainfish verify` re-derives every one of those from the stored
bytes, so a claim that cannot be reproduced fails the pack instead of shipping
inside it.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from . import brands, deobf, extract, ingest
from .case import Case

RULES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rules", "kits.json")
POPULAR_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "popular-domains-top100k.txt")
_POPULAR = None


def popular_domains() -> set:
    """Registrable domains from the Tranco top 100k, loaded once.

    Used only to say 'this host is not one of the web's common sites'. Being on
    the list proves nothing; being off it is one more reason to look closely.
    """
    global _POPULAR
    if _POPULAR is None:
        _POPULAR = set()
        try:
            with open(POPULAR_PATH, "r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip().lower()
                    if line and not line.startswith("#"):
                        _POPULAR.add(line)
        except OSError:
            pass
    return _POPULAR

SEVERITY_WEIGHT = {5: 40, 4: 26, 3: 16, 2: 9, 1: 4}

VERDICT_BANDS = [
    (70, "malicious", "This is a credential-harvesting page or a message built to deliver one."),
    (40, "suspicious", "Several independent kit behaviours are present; treat it as hostile until proven otherwise."),
    (15, "weak-signal", "One or two weak signals. Not enough on its own to call it a kit."),
    (0, "no-signal", "Nothing in this document looks like a phishing kit."),
]

MAX_EXCERPT = 160


@dataclass
class Finding:
    code: str
    title: str
    kind: str
    severity: int
    why: str
    source: str = ""
    evidence: List[Dict[str, object]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "code": self.code,
            "title": self.title,
            "kind": self.kind,
            "severity": self.severity,
            "why": self.why,
            "source": self.source,
            "evidence": self.evidence,
        }


@dataclass
class HarvestTarget:
    form_index: int
    action_raw: str
    action_resolved: str
    method: str
    fields: List[str]
    has_password: bool
    has_otp: bool
    page_host: str
    action_host: str
    cross_origin: bool
    transport: str
    # True when the page's own address was not given, so "different host" cannot be
    # answered: an action host we cannot compare to the page is not the same origin,
    # it is an unknown one, and the difference decides whether credentials are seen
    # leaving the page at all.
    origin_unknown: bool = False
    evidence: Dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, object]:
        return {
            "form_index": self.form_index,
            "action_raw": self.action_raw,
            "action_resolved": self.action_resolved,
            "method": self.method,
            "fields": self.fields,
            "has_password": self.has_password,
            "has_otp": self.has_otp,
            "page_host": self.page_host,
            "action_host": self.action_host,
            "cross_origin": self.cross_origin,
            "origin_unknown": self.origin_unknown,
            "transport": self.transport,
            "evidence": self.evidence,
        }


@dataclass
class Result:
    input_kind: str
    findings: List[Finding] = field(default_factory=list)
    harvest_targets: List[HarvestTarget] = field(default_factory=list)
    urls: List[Dict[str, object]] = field(default_factory=list)
    indicators: Dict[str, List[str]] = field(default_factory=dict)
    sender: Dict[str, object] = field(default_factory=dict)
    page: Dict[str, object] = field(default_factory=dict)
    landing_candidates: List[str] = field(default_factory=list)
    score: int = 0
    verdict: str = "no-signal"
    headline: str = ""
    limits: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "input_kind": self.input_kind,
            "score": self.score,
            "verdict": self.verdict,
            "headline": self.headline,
            "findings": [f.to_dict() for f in self.findings],
            "harvest_targets": [t.to_dict() for t in self.harvest_targets],
            "urls": self.urls,
            "indicators": self.indicators,
            "sender": self.sender,
            "page": self.page,
            "landing_candidates": self.landing_candidates,
            "limits": self.limits,
        }


def load_rules() -> List[Dict[str, object]]:
    with open(RULES_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)["rules"]


def _evidence(art: Dict[str, object], layer: str, offset: int, text: str) -> Dict[str, object]:
    start = max(0, offset - 40)
    excerpt = text[start: offset + MAX_EXCERPT]
    return {
        "artefact": art["id"],
        "sha256": art["sha256"],
        "layer": layer,
        "offset": offset,
        "excerpt_offset": start,
        "excerpt": excerpt,
    }


def _match_rules(text: str, art: Dict[str, object], findings: List[Finding],
                 seen: set, rules: List[Dict[str, object]]) -> None:
    layers = deobf.layers(text)
    for rule in rules:
        if rule["id"] in seen:
            continue
        for pattern in rule["patterns"]:  # type: ignore[union-attr]
            compiled = re.compile(pattern)  # type: ignore[arg-type]
            hit = None
            for layer_name, layer_text in layers:
                m = compiled.search(layer_text)
                if m:
                    hit = (layer_name, m.start(), layer_text)
                    break
            if hit:
                seen.add(rule["id"])
                layer_name, offset, layer_text = hit
                findings.append(Finding(
                    code=rule["id"],  # type: ignore[arg-type]
                    title=rule["name"],  # type: ignore[arg-type]
                    kind=rule["kind"],  # type: ignore[arg-type]
                    severity=int(rule["severity"]),  # type: ignore[arg-type]
                    why=rule["why"],  # type: ignore[arg-type]
                    source=rule.get("source", ""),  # type: ignore[arg-type]
                    evidence=[_evidence(art, layer_name, offset, layer_text)],
                ))
                break


def _resolve(action: str, page_url: Optional[str], base: str) -> str:
    from urllib.parse import urljoin

    if not action:
        return page_url or ""
    if action.lower().startswith("mailto:"):
        return action
    anchor = page_url or (base if base.startswith("http") else "")
    if not anchor:
        return action
    try:
        return urljoin(anchor, action)
    except ValueError:
        return action


def _transport_for(action: str, method: str, page_text: str) -> str:
    low = action.lower()
    if low.startswith("mailto:"):
        return "email-client"
    if "api.telegram.org" in page_text:
        return "telegram"
    if "discord" in page_text and "webhook" in page_text:
        return "discord-webhook"
    if method == "post" and extract.PHP_ENDPOINT_RE.search(low):
        return "http-post-php"
    if method == "post":
        return "http-post"
    return "http-get"


def analyse_document(case: Case, art: Dict[str, object], text: str,
                     page_url: Optional[str] = None, result: Optional[Result] = None) -> Result:
    res = result or Result(input_kind="html")
    rules = load_rules()
    seen: set = {f.code for f in res.findings}

    page = ingest.parse_page(text)
    # The address the host came from: the URL it was fetched from, or the page's own
    # <base href> when there is none. Kept as one string so the host check below cannot
    # read page_url after this line has decided the host came from somewhere else.
    page_address = page_url or page.base or ""
    host = extract.host_of(page_address)
    res.page = {
        "title": page.title,
        "base_href": page.base,
        "page_url": page_url or "",
        "host": host,
        "forms": len(page.forms),
        "scripts": len(page.scripts),
        "iframes": len(page.iframes),
    }

    _match_rules(text, art, res.findings, seen, rules)

    # -- credential-harvesting forms -----------------------------------
    for form in page.forms:
        action = _resolve(form.action, page_url, page.base)
        action_host = extract.host_of(action) if not action.startswith("mailto:") else ""
        cross = bool(action_host and host and extract.registrable(action_host) != extract.registrable(host))
        origin_unknown = bool(action_host and not host)
        transport = _transport_for(action, form.method, text)
        interesting = form.has_password or form.has_otp or transport in {"email-client", "telegram", "discord-webhook"} or (
            form.method == "post" and extract.PHP_ENDPOINT_RE.search(action or ""))
        if not interesting:
            continue
        target = HarvestTarget(
            form_index=form.index,
            action_raw=form.action,
            action_resolved=action,
            method=form.method,
            fields=form.field_names,
            has_password=form.has_password,
            has_otp=form.has_otp,
            page_host=host,
            action_host=action_host,
            cross_origin=cross,
            origin_unknown=origin_unknown,
            transport=transport,
            evidence=_evidence(art, "raw", form.offset, text),
        )
        res.harvest_targets.append(target)

    if res.harvest_targets and "form-harvest" not in seen:
        seen.add("form-harvest")
        primary = res.harvest_targets[0]
        severity = 1
        if primary.cross_origin:
            severity = 4
        elif primary.origin_unknown and (primary.has_password or primary.has_otp):
            # The page did not say where it was served from, so this form posting a
            # password to a named host cannot be shown to be a same-site post. It is
            # not as strong as a proven cross-domain post, and it is not nothing.
            severity = 3
        elif primary.has_password and res.page.get("brands_claimed"):
            severity = 3
        elif primary.has_password and primary.transport.startswith("http-post-php"):
            severity = 2
        res.findings.append(Finding(
            code="form-harvest",
            title="Credential-harvesting form",
            kind="technique",
            severity=severity,
            why="the page collects a password or a second factor and sends it to %s (%s)" % (
                primary.action_resolved or "itself", primary.transport),
            source="",
            evidence=[primary.evidence],
        ))
    if any(t.cross_origin for t in res.harvest_targets) and "form-cross-origin" not in seen:
        seen.add("form-cross-origin")
        t = next(t for t in res.harvest_targets if t.cross_origin)
        res.findings.append(Finding(
            code="form-cross-origin",
            title="Form sends credentials to a different domain",
            kind="technique",
            severity=4,
            why="the page is served from %s but posts the password to %s" % (t.page_host, t.action_host),
            source="",
            evidence=[t.evidence],
        ))

    # -- URLs ----------------------------------------------------------
    seen_urls: Dict[str, Dict[str, object]] = {}
    for offset, url, origin in ingest.page_urls(page):
        norm = extract.normalise(url)
        if norm in seen_urls:
            continue
        info = extract.classify(norm)
        info.update({"url": norm, "defanged": extract.defang(norm), "origin": origin,
                     "evidence": _evidence(art, "raw", offset, text)})
        seen_urls[norm] = info
    res.urls = sorted(seen_urls.values(), key=lambda u: str(u["url"]))[:400]

    risky = [u for u in res.urls if u["is_ip"] or u["is_punycode"] or u["is_shortener"]
             or u["is_free_host"] or u["high_abuse_tld"] or u["has_credentials_in_url"]]
    if risky and "url-risky" not in seen:
        seen.add("url-risky")
        first = risky[0]
        res.findings.append(Finding(
            code="url-risky",
            title="Risky link characteristic",
            kind="technique",
            severity=2,
            why="%s: %s" % (first["url"], ", ".join(k for k in
                             ("is_ip", "is_punycode", "is_shortener", "is_free_host", "high_abuse_tld", "has_credentials_in_url")
                             if first.get(k))),
            evidence=[first["evidence"]],  # type: ignore[list-item]
        ))

    # -- brand impersonation -------------------------------------------
    claimed = brands.matches(page.title, host)
    password_present = bool(re.search(r"(?i)<input[^>]+type\s*=\s*[\"']?password", text))
    res.page["password_field"] = password_present
    if claimed and (res.harvest_targets or password_present) and "brand-impersonation" not in seen:
        seen.add("brand-impersonation")
        res.findings.append(Finding(
            code="brand-impersonation",
            title="Brand name on a page that is not the brand's",
            kind="technique",
            severity=3,
            why="the page names %s but is served from %s, and asks for a password" % (
                ", ".join(claimed), host or "an unknown host"),
            source="",
            evidence=[_evidence(art, "raw", 0, text)],
        ))
    res.page["brands_claimed"] = claimed
    res.page["impersonation"] = "brand-impersonation" in seen

    # -- the address the page was served from ---------------------------
    # The page's own host carries evidence the bytes cannot: an address that names a
    # brand it does not own, a disposable top-level domain, an IP literal, a hyphen
    # chain built to look like a brand. The kit corpus this tool publishes is mostly
    # cloaked landing pages with no form at all, so these are read on their own rather
    # than only as a support act for a password field.
    if host:
        own = extract.classify(page_address if "://" in page_address else "http://" + page_address)
        flags = [k for k in ("is_ip", "is_punycode", "is_shortener", "is_free_host",
                             "high_abuse_tld", "has_credentials_in_url") if own.get(k)]
        if flags and "page-host-risky" not in seen:
            seen.add("page-host-risky")
            res.findings.append(Finding(
                code="page-host-risky",
                title="The page's own address is a risky one",
                kind="technique",
                severity=3 if ("is_ip" in flags or "is_punycode" in flags) else 2,
                why="the page was served from %s: %s" % (host, ", ".join(flags)),
                source="",
                evidence=[],
            ))
        own_reg = extract.registrable(host)
        # Word-level, not substring: "pineapple.com" must not read as Apple, and a
        # host split on dots and hyphens is where a brand name can actually appear.
        host_words = [w for w in re.split(r"[.\-_]+", host) if w]
        brand_in_host = [name for name, entry in brands.BRANDS.items()
                         if any(tok.strip() and tok.strip() in host_words for tok in entry["tokens"])]
        # A brand owns its own domains, and it also owns its label sitting directly
        # under a known ccTLD second level: paypal.co.uk is PayPal's, while
        # paypal.co.uk.example.com and paypal-login.co.uk are not - the label is not
        # the registrable domain's first label in either of those.
        def _owns(name: str) -> bool:
            domains = [d.lower() for d in brands.BRANDS[name]["domains"]]
            if own_reg in domains:
                return True
            parts = own_reg.split(".")
            if len(parts) == 3 and ".".join(parts[1:]) in extract.second_levels():
                return parts[0] in [d.split(".")[0] for d in domains]
            return False

        owned = [name for name in brand_in_host if _owns(name)]
        unowned = [name for name in brand_in_host if name not in owned]
        if unowned and "host-claims-brand" not in seen:
            seen.add("host-claims-brand")
            res.findings.append(Finding(
                code="host-claims-brand",
                title="The host names a brand that does not own it",
                kind="technique",
                # A whole word of the address is someone else's brand. Measured on the
                # same 40 and 40 pages: it fires on 3 of the phishing hosts and none of
                # the benign ones, so it is worth the band on its own rather than being
                # left one point short of it by a coincidence of weights.
                severity=5,
                why="the page was served from %s, which carries the name of %s, and %s does not "
                    "belong to %s" % (host, ", ".join(unowned), own_reg or host, ", ".join(unowned)),
                source="",
                evidence=[],
            ))
        if host.count("-") >= 2 and "host-hyphen-chain" not in seen:
            seen.add("host-hyphen-chain")
            res.findings.append(Finding(
                code="host-hyphen-chain",
                title="Hyphenated host built from several words",
                kind="technique",
                severity=1,
                why="the page was served from %s, which joins %d words with hyphens - the shape "
                    "of a name made to read like a brand at a glance" % (host, host.count("-") + 1),
                source="",
                evidence=[],
            ))

    # -- is this host one of the web's common sites? --------------------
    reg = extract.registrable(host) if host else ""
    res.page["host_in_top100k"] = bool(reg and reg in popular_domains())
    if host and password_present and not res.page["host_in_top100k"] and "host-not-common" not in seen:
        seen.add("host-not-common")
        res.findings.append(Finding(
            code="host-not-common",
            title="Password form on a host outside the top 100k sites",
            kind="technique",
            severity=3,
            why=("%s is not in the Tranco top 100k, and the page asks for a password. Weak on its "
                 "own - most legitimate small sites are absent from that list too - and measured on "
                 "the kit corpus it carries 9 of the 21 URL-mode detections at the 40 band, which is "
                 "what the weight is for (eval/corpus_probe.py)" % (reg or host)),
            source="https://tranco-list.eu/",
            evidence=[_evidence(art, "raw", 0, text)],
        ))

    # -- script-driven posting ------------------------------------------
    js_targets = []
    for pattern in (r"fetch\s*\(\s*['\"`]([^'\"`]+)['\"`]", r"\.open\s*\(\s*['\"]POST['\"]\s*,\s*['\"`]([^'\"`]+)['\"`]"):
        for m in re.finditer(pattern, text):
            resolved = _resolve(m.group(1), page_url, page.base)
            host_t = extract.host_of(resolved)
            if host_t and host and extract.registrable(host_t) != extract.registrable(host):
                js_targets.append((m.start(), resolved, host_t))
    if js_targets and password_present and "js-post-cross-origin" not in seen:
        seen.add("js-post-cross-origin")
        offset, resolved, host_t = js_targets[0]
        res.findings.append(Finding(
            code="js-post-cross-origin",
            title="Script posts the form to another domain",
            kind="exfil",
            severity=4,
            why="the page asks for a password and its script sends data to %s, which is not the page's own host (%s)" % (host_t, host),
            source="",
            evidence=[_evidence(art, "raw", offset, text)],
        ))

    # -- indicators -----------------------------------------------------
    layers = deobf.layers(text)
    flat = "\n".join(t for _, t in layers)
    tokens = extract.telegram_tokens(flat)
    hooks = extract.discord_webhooks(flat)
    mailtos = extract.mailto_targets(flat)
    res.indicators = {
        "telegram_bot_tokens": [t for _, t in tokens],
        "discord_webhooks": [h for _, h in hooks],
        "mailto": extract.unique(m for _, m in mailtos),
        "emails": extract.unique(e for _, e in extract.emails(text))[:50],
        "ipv4": extract.unique(i for _, i in extract.ips(text))[:50],
        "domains": extract.unique(d for _, d in extract.domains(text))[:100],
        "obfuscation": deobf.obfuscation_markers(text),
    }
    return res


def analyse_message(case: Case, art: Dict[str, object], data: bytes) -> Result:
    res = Result(input_kind="eml")
    msg = ingest.parse_message(data)
    from_h = msg.headers.get("from", "")
    return_path = msg.headers.get("return-path", "")
    reply_to = msg.headers.get("reply-to", "")
    message_id = msg.headers.get("message-id", "")
    auth = msg.headers.get("authentication-results", "")

    def addr_domain(value: str) -> str:
        m = re.search(r"@([A-Za-z0-9.\-]+)", value or "")
        return (m.group(1) if m else "").lower().strip(">")

    res.sender = {
        "from": from_h,
        "from_domain": addr_domain(from_h),
        "return_path": return_path,
        "return_path_domain": addr_domain(return_path),
        "reply_to": reply_to,
        "reply_to_domain": addr_domain(reply_to),
        "message_id_domain": addr_domain(message_id),
        "subject": msg.headers.get("subject", ""),
        "date": msg.headers.get("date", ""),
        "authentication_results": " ".join(auth.split())[:600],
        "hops": msg.hops,
        "originating_ip": next((hop["ips"][0] for hop in reversed(msg.hops) if hop.get("ips")), ""),
    }

    if res.sender["from_domain"] and res.sender["return_path_domain"] and \
            extract.registrable(str(res.sender["from_domain"])) != extract.registrable(str(res.sender["return_path_domain"])):
        res.findings.append(Finding(
            code="identity-return-path", title="From domain does not match Return-Path",
            kind="technique", severity=3,
            why="the visible sender is %s while bounces go to %s" % (res.sender["from_domain"], res.sender["return_path_domain"]),
            evidence=[_evidence(art, "raw", 0, data.decode("utf-8", "replace"))],
        ))
    if res.sender["reply_to_domain"] and res.sender["from_domain"] and \
            extract.registrable(str(res.sender["reply_to_domain"])) != extract.registrable(str(res.sender["from_domain"])):
        res.findings.append(Finding(
            code="identity-reply-to", title="Replies would go to a different domain",
            kind="technique", severity=3,
            why="From is %s but Reply-To is %s" % (res.sender["from_domain"], res.sender["reply_to_domain"]),
            evidence=[_evidence(art, "raw", 0, data.decode("utf-8", "replace"))],
        ))
    raw_text = data.decode("utf-8", "replace")
    for mech in ("spf", "dkim", "dmarc"):
        m = re.search(r"\b%s\s*=\s*(pass|fail|softfail|neutral|none|temperror|permerror)" % mech, auth or "", re.I)
        if m and m.group(1).lower() in {"fail", "softfail", "none", "permerror"}:
            res.findings.append(Finding(
                code="auth-%s" % mech, title="%s reported as %s" % (mech.upper(), m.group(1).lower()),
                kind="technique", severity=3 if mech != "dmarc" else 4,
                why="the receiving server's own header records %s=%s for this message" % (mech, m.group(1).lower()),
                evidence=[_evidence(art, "raw", raw_text.find(m.group(0)), raw_text)],
            ))

    if msg.html:
        html_art = case.add_bytes(msg.html.encode("utf-8", "replace"), source=str(art["source"]),
                                  method="HTML part extracted from the message",
                                  label="message HTML body", media_type="text/html")
        analyse_document(case, html_art, msg.html, page_url=None, result=res)
    if msg.plain:
        case.add_bytes(msg.plain.encode("utf-8", "replace"), source=str(art["source"]),
                       method="text part extracted from the message",
                       label="message plain-text body", media_type="text/plain")

    for att in msg.attachments:
        att_art = case.add_bytes(att["bytes"], source=str(art["source"]),
                                 method="attachment extracted from the message",
                                 label="attachment: %s" % att["filename"],
                                 media_type=str(att["content_type"]),
                                 extra={"filename": att["filename"]})
        if str(att["content_type"]) in {"text/html", "application/xhtml+xml"}:
            text = att["bytes"].decode("utf-8", "replace")  # type: ignore[union-attr]
            analyse_document(case, att_art, text, page_url=None, result=res)
        elif re.search(r"\.(?:html?|htm)$", str(att["filename"]), re.I):
            text = att["bytes"].decode("utf-8", "replace")  # type: ignore[union-attr]
            analyse_document(case, att_art, text, page_url=None, result=res)

    if res.urls:
        from_dom = extract.registrable(str(res.sender.get("from_domain") or ""))
        ranked = []
        for u in res.urls:
            host = str(u.get("host") or "")
            if from_dom and extract.registrable(host) == from_dom:
                continue
            weight = sum(1 for k in ("is_ip", "is_punycode", "is_shortener", "is_free_host",
                                     "high_abuse_tld", "has_credentials_in_url") if u.get(k))
            ranked.append((weight, str(u["url"])))
        ranked.sort(key=lambda x: -x[0])
        res.landing_candidates = [u for _, u in ranked[:5]]
    return res


CONTEXT_CODES = {
    "exfil-telegram", "exfil-discord", "exfil-php-mail", "exfil-php-logfile",
    "exfil-static-mailbox", "tech-mailto-form", "tech-geo-block", "tech-antibot",
    "js-post-cross-origin", "host-not-common", "form-cross-origin",
    # A page served from an address that carries a brand's name without owning it is
    # the impersonation itself, not a supporting act: whatever the page asks for is
    # being asked in someone else's name. Measured on 40 phishing and 40 benign pages
    # from PhreshPhish, this fires on 3 of the phishing hosts and 0 of the benign ones.
    "host-claims-brand",
}


def _has_harvest_context(res: Result) -> bool:
    """Is there a reason to think credentials leave for someone else?

    Page hygiene (a cookie read, a redirect, autocomplete off) is present on
    ordinary login pages, so it cannot carry a verdict on its own. A page has
    to show a harvesting context: it names a brand it is not, posts the form
    somewhere else, or carries a channel that collects the fields.
    """
    for f in res.findings:
        if f.code in CONTEXT_CODES:
            return True
    if res.page.get("impersonation"):
        return True
    # An evasion technique that a normal login page has no reason to ship
    # (anti-bot gate, devtools trap, geo filter, decoded payload) is context
    # enough when the page is also asking for a password.
    if res.harvest_targets or res.page.get("password_field"):
        for f in res.findings:
            if f.kind == "evasion" and f.severity >= 2:
                return True
    for target in res.harvest_targets:
        if target.cross_origin:
            return True
        if target.origin_unknown and (target.has_password or target.has_otp):
            return True
    return False


def score_and_verdict(res: Result) -> Result:
    by_code: Dict[str, Finding] = {}
    for f in res.findings:
        if f.code not in by_code or f.severity > by_code[f.code].severity:
            by_code[f.code] = f
    total = 0
    for f in sorted(by_code.values(), key=lambda x: -x.severity):
        total += SEVERITY_WEIGHT.get(f.severity, 0)
    if not _has_harvest_context(res):
        # No harvesting context: the page may still be odd, but it is not a kit.
        total = min(total, 25)
        others = [f for f in res.findings if f.code != "no-harvest-context"]
        why = (
            "page-level signals were found but nothing shows credentials leaving for another party: "
            "no brand mismatch, no cross-domain form target and no collection channel"
            if others else
            "nothing in this document asks for a secret or shows one leaving the page, so there is "
            "no harvesting context to weigh: any other finding here is page hygiene that ordinary "
            "login pages share"
        )
        res.findings.append(Finding(
            code="no-harvest-context",
            title="No harvesting context",
            kind="technique",
            severity=0,
            why=why,
            source="",
            evidence=[],
        ))
    res.score = min(100, total)
    for floor, name, headline in VERDICT_BANDS:
        if res.score >= floor:
            res.verdict, res.headline = name, headline
            break
    # The bottom band's headline used to read "Nothing in this document looks like a
    # phishing kit" whatever the findings were, including on a page that carried a
    # password form and a named collection endpoint. Below the reporting bar is not
    # the same statement as nothing found, and the headline has to say which one it is.
    weighed = [f for f in res.findings if f.severity >= 1]
    if res.verdict == "no-signal" and weighed:
        res.headline = (
            "%d signal%s recorded, together worth %d of the 15 points the weakest verdict needs: "
            "below the bar this tool reports at, and not a clean bill."
            % (len(weighed), "" if len(weighed) == 1 else "s", res.score))
    return res


def limits_for(res: Result, fetched: bool) -> List[str]:
    limits = [
        "Static analysis only: no JavaScript is executed and no form is submitted, so a kit that assembles itself at run time is judged on the text it shipped.",
        "Registrable domains are the last two labels; a public-suffix list is not bundled, so co.uk style second levels are shown as 'co.uk'.",
        "A kit-marker rule reports that a kit's name or a string from it appears in the source. That is a lead, not an attribution to a person or a group.",
    ]
    if fetched:
        limits.append("The address and certificate are what the host presented at the moment of capture, recorded with the method that asked. A certificate that fails validation is kept and labelled as such; it is provenance, not an identity claim.")
    if not fetched:
        limits.append("Nothing was fetched over the network. If a URL was given, only the bytes on disk were analysed.")
    if any(t.origin_unknown for t in res.harvest_targets):
        limits.append("The page's own address was not given, so a form posting to a named host cannot be told apart from a same-site post. It is counted as leaving the page, which is the reading that does not silently clear a kit; give --page-url, or the address field in the console, to settle it.")
    if res.input_kind == "eml":
        limits.append("SPF, DKIM and DMARC verdicts are quoted from the receiving server's Authentication-Results header. They were not recomputed here.")
    return limits
