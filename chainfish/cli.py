"""Command line interface.

    chainfish analyze <file-or-url> [--out DIR] [--fetch] [--json] [--anchor FILE]
    chainfish verify <case-dir> [--anchor FILE]
    chainfish fingerprints [--json]
    chainfish version

The default is a directory on disk. A URL is only touched with --fetch, and the
tool says so rather than quietly reaching out to whatever it was handed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import textwrap
from datetime import datetime, timezone
from typing import Dict, List, Optional
from urllib.parse import urlsplit

from . import __version__, analyze, anchor, deobf, extract, fetch, ingest, report, verify
from .case import Case, sha256_file, utcnow

BANNER = "chainfish %s  ·  phishing kit analysis with chain of custody" % __version__


def _new_case_root(base: Optional[str]) -> str:
    """A case directory nobody else is using.

    The name was a whole-second timestamp and the directory was created with
    exist_ok, so two analyses started in the same second shared one directory:
    the second appended its ledger entries to the first pack and the mixed pack
    failed its own verification. Analysis is fast enough that a batch of pages
    hits that every time. The name now has to be created, not found.
    """
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if base:
        os.makedirs(base, exist_ok=True)
        return base
    for n in range(1, 1000):
        root = os.path.join(os.getcwd(), "case-" + stamp + ("" if n == 1 else "-%d" % n))
        try:
            os.makedirs(root, exist_ok=False)
            return root
        except FileExistsError:
            continue
    raise SystemExit("cannot create a case directory under %s: 999 names for this second are taken" % os.getcwd())


def _width() -> int:
    """The width the summary is laid out for.

    The summary laid its columns out at fixed widths and printed free text unbounded, so a
    finding's sentence and a collector's URL ran to 116 characters in an 80-column terminal,
    and the terminal then wrapped them wherever it liked - which broke the alignment of the
    columns they sat in. shutil reads COLUMNS first and falls back to the terminal's own
    answer, then to 80, so a captured run and a real one lay out the same.
    """
    return max(40, min(120, shutil.get_terminal_size((80, 24)).columns))


ELIDE_FLOOR = 16


def _elide_path(path: str, room: int) -> str:
    """A path that does not fit its room, cut from the left so its end stays readable.

    The last components name the file; the first ones name a directory the reader already
    knows. macOS hands a project a /var/folders/... temp path 69 characters long before the
    project names anything, so a verdict and a path together run past an 80-column terminal
    on that platform alone. Cutting the right-hand end would hide the part that identifies
    the file, and breaking mid-component reads as a typo. Below ELIDE_FLOOR there is nothing
    worth showing, so this returns nothing and the caller gives the path a line of its own.
    """
    if len(path) <= room:
        return path
    if room < ELIDE_FLOOR:
        return ""
    keep = room - 1  # the ellipsis takes one character
    tail = path[-keep:]
    cut = tail.find(os.sep)
    if cut < 0:
        cut = tail.find("/")
    if 0 <= cut < keep // 2:
        tail = tail[cut:]  # start at a component boundary, never mid-name
    return "…" + tail


def _line_with_path(prefix: str, path: str) -> str:
    """A prefix and a path on one line, the path elided when it does not fit."""
    room = _width() - len(prefix)
    if len(path) <= room:
        return prefix + path
    elided = _elide_path(path, room)
    return (prefix + elided) if elided else ""


def _wrapped(text: object, indent: int) -> List[str]:
    """One value, broken to the summary's width with its continuation lines aligned."""
    return textwrap.wrap(str(text), width=max(8, _width() - indent)) or [""]


def _row(label: str, value: object, label_width: int = 20, indent: int = 2) -> None:
    """A label and a value, with a long value wrapped under itself and not under the label.

    When the value's first word cannot start beside the label without being broken - a path
    in a narrow terminal - the label goes on a line of its own and the value is indented
    under it. Breaking "/tmp/case/report.html" across two lines reads as a typo.
    """
    text = str(value)
    words = text.split()
    room = _width() - (indent + label_width + 1)
    if len(words) == 1 and len(words[0]) > room:
        elided = _elide_path(text, room)
        if elided:
            print((" " * indent) + ("%-*s %s" % (label_width, label, elided)))
            return
    if words and len(words[0]) > room:
        print((" " * indent) + label)
        for line in _wrapped(text, indent + 2):
            print(" " * (indent + 2) + line)
        return
    lines = _wrapped(text, indent + label_width + 1)
    print((" " * indent) + ("%-*s %s" % (label_width, label, lines[0])))
    for line in lines[1:]:
        print(" " * (indent + label_width + 1) + line)


def _print_summary(payload: Dict[str, object], case_root: str) -> None:
    res = payload["analysis"]  # type: ignore[index]
    # The banner is 64 characters and the tagline cannot be broken sensibly, so in a
    # narrower terminal it goes on a line of its own rather than wrapping at the terminal's
    # choosing. A summary that starts with a wrapped banner looks like a broken tool.
    if len(BANNER) <= _width():
        print(BANNER)
    else:
        print("chainfish %s" % __version__)
        for line in _wrapped("phishing kit analysis with chain of custody", 0):
            print(line)
    print("=" * min(74, _width()))
    _row("verdict", "%s  (%d/100)" % (str(res["verdict"]).upper(), res["score"]), 11)
    _row("input", payload["case"]["input_source"], 11)  # type: ignore[index]
    _row("case", case_root, 11)
    _row("evidence", "%d artefacts, all hashed at capture" % len(payload["artefacts"]), 11)  # type: ignore[index]
    print("")
    if res["findings"]:
        print("Findings")
        for f in sorted(res["findings"], key=lambda x: -x["severity"]):
            ev = f["evidence"][0] if f["evidence"] else {}
            # The title column gives way before the line does: 34 characters go to the
            # severity, the artefact id and the offset, and what is left is the title.
            room = max(20, _width() - 34)
            pointer = ("%s @%s" % (ev.get("artefact"), ev.get("offset"))
                       if ev.get("artefact") and ev.get("offset") is not None
                       else "no evidence recorded")
            print("  [%d] %-*s %s" % (f["severity"], room, f["title"][:room], pointer))
            for line in _wrapped(f["why"], 6):
                print("      " + line)
    else:
        print("Findings: none")
    if res["harvest_targets"]:
        print("")
        print("Where the credentials go")
        for t in res["harvest_targets"]:
            tail = ("cross-domain" if t["cross_origin"]
                    else ("to a named host, page address unknown" if t.get("origin_unknown") else str(t["transport"])))
            head = "  form %d  %-6s -> " % (t["form_index"], t["method"].upper())
            endpoint = str(t["action_resolved"] or "(same page)")
            room = max(20, _width() - len(head) - len(tail) - 1)
            if len(endpoint) > room:
                endpoint = endpoint[:room - 1] + "…"
            line = head + endpoint
            if len(line) + 1 + len(tail) <= _width():
                print(line + " " + tail)
            else:
                print(line)
                for piece in _wrapped(tail, 6):
                    print("      " + piece)
    if res["indicators"] and any(res["indicators"].get(k) for k in res["indicators"]):
        print("")
        print("Indicators")
        for key, values in res["indicators"].items():
            if values:
                _row(key, ", ".join(str(v) for v in values[:6]) + ("…" if len(values) > 6 else ""))
    sender = res.get("sender") if isinstance(res, dict) else None
    if sender:
        print("")
        print("Sender infrastructure")
        hops = sender.get("hops") or []
        for label, value in (
            ("from", sender.get("from") or "(none)"),
            ("return-path", sender.get("return_path") or "(none)"),
            ("reply-to", sender.get("reply_to") or "(none)"),
            ("message-id domain", sender.get("message_id_domain") or "(none)"),
            ("subject", (sender.get("subject") or "")[:58]),
            ("received", "%d hops, originating IP %s" % (len(hops), sender.get("originating_ip") or "(none)")),
        ):
            _row(label, value)
        # Quoted, not recomputed: the receiving server's own verdicts are the claim.
        auth = str(sender.get("authentication_results") or "")
        verdicts = []
        for mech in ("spf", "dkim", "dmarc"):
            found = re.search(r"\b%s\s*=\s*([a-z]+)" % mech, auth, re.I)
            verdicts.append("%s=%s" % (mech, found.group(1).lower() if found else "-"))
        _row("authentication", " ".join(verdicts) + " - as the receiving server recorded it")

    print("")
    print("Files")
    for name in ("report.html", "report.md", "report.json", "manifest.json", "ledger.jsonl", "verify.txt"):
        path = os.path.join(case_root, name)
        if os.path.exists(path):
            _row(name, path, 14)
    print("")
    prefix = "Check it yourself: chainfish verify "
    fitted = _line_with_path(prefix, case_root)
    if fitted:
        print(fitted)
    else:
        print(prefix.rstrip())
        for piece in _wrapped(case_root, 2):
            print("  " + piece)


def cmd_analyze(args: argparse.Namespace) -> int:
    page_url = getattr(args, "page_url", None)
    if page_url:
        try:
            scheme = urlsplit(page_url).scheme.lower()
        except ValueError:
            # "http://[::1" is not a URL urlsplit will parse. It is still something a reader
            # typed, so it is warned about below rather than raised at.
            scheme = ""
        if scheme and scheme not in ("http", "https"):
            print("%r is a %s address, not a page address. This tool reads pages that were served\n"
                  "over http or https, and the page URL is what the host rules compare a brand\n"
                  "against. Nothing was analysed." % (page_url, scheme), file=sys.stderr)
            return 2
        if not extract.host_of(page_url):
            # A URL was given and nothing could be read out of it. Saying so and analysing the
            # message alone is honest; dropping it silently would print a score as if the
            # reader's input had been used.
            print("page URL %r could not be read, so no host was compared: the analysis below is "
                  "from the message alone." % page_url, file=sys.stderr)
    target = args.target
    root = _new_case_root(args.out)

    # The anchor is the one thing that must live outside the pack: a file inside the
    # case travels with it and can be rewritten with it, which makes it decoration.
    if args.anchor:
        anchor_path = os.path.abspath(args.anchor)
        case_root = os.path.abspath(root)
        inside = False
        try:
            inside = os.path.commonpath([anchor_path, case_root]) == case_root
        except ValueError:
            inside = anchor_path.startswith(case_root + os.sep)
        if inside:
            print("Refusing to write the anchor inside the case it anchors.\n"
                  "The anchor's whole point is that the pack cannot reach it; a file in the case\n"
                  "directory travels with the pack and can be rewritten with it.\n"
                  "Choose a path outside %s." % case_root, file=sys.stderr)
            return 2
    case = Case(root)
    is_url = target.lower().startswith(("http://", "https://"))
    fetched = False

    if is_url:
        if not args.fetch:
            print("Refusing to touch the network without --fetch.\n"
                  "ChainFish is passive by default: save the page or the message to disk and analyse that,\n"
                  "or re-run with --fetch to make exactly one GET and record it as evidence.", file=sys.stderr)
            return 2
        try:
            hops, body, _headers = fetch.get(target)
        except fetch.Refused as exc:
            print("fetch refused: %s" % exc, file=sys.stderr)
            return 2
        fetched = True
        for hop in hops:
            case.add_bytes(json.dumps(hop, sort_keys=True).encode("utf-8"),
                           source=str(hop["url"]), method="HTTP GET (one request, no form submission)",
                           label="request/response record for hop %s" % hop["url"], media_type="application/json")
        art = case.add_bytes(body, source=target, method="HTTP GET (one request, no form submission)",
                             label="response body", media_type=None)
        # The page can be taken down or changed a minute later; the address it
        # answered from and the certificate it presented are what survive that, so
        # they are captured as artefacts at the same moment as the bytes, each with
        # the method that produced it.
        server = fetch.server_facts(str(hops[-1]["url"]) if hops else target)
        der = server.pop("certificate_der", None)
        if der:
            case.add_bytes(der, source=str(server["endpoint"]),
                           method=str(server["method"]),
                           label="TLS certificate as presented", media_type="application/pkix-cert",
                           extra={"sha256_der": server["tls"]["sha256_der"], "verified": server["verified"]})
        case.add_bytes(json.dumps(server, indent=2, sort_keys=True).encode("utf-8"),
                       source=str(server["endpoint"]), method="derived from the handshake above",
                       label="server facts: endpoint, resolver answer, certificate fields",
                       media_type="application/json")
        data = body
        source_label = target
        page_url = str(hops[-1]["url"]) if hops else target
    else:
        server = None
        if not os.path.exists(target):
            print("no such file: %s" % target, file=sys.stderr)
            return 2
        if os.path.isdir(target):
            print("%s is a directory, not a file: pass a saved page, a saved message, or a URL with --fetch"
                  % target, file=sys.stderr)
            return 2
        try:
            with open(target, "rb") as fh:
                data = fh.read()
        except OSError as exc:
            print("cannot read %s: %s" % (target, exc.strerror or exc), file=sys.stderr)
            return 2
        if not data:
            print("%s is empty (0 bytes): there is nothing to analyse" % target, file=sys.stderr)
            return 2
        art = case.add_bytes(data, source=os.path.abspath(target), method="read from disk", label="input document")
        source_label = os.path.abspath(target)
        page_url = args.page_url

    kind = ingest.sniff(data)
    if kind == "eml":
        result = analyze.analyse_message(case, art, data)
    else:
        text, encoding = ingest.decode_text(data)
        result = analyze.analyse_document(case, art, text, page_url=page_url)
        result.input_kind = "html" if kind == "html" else "text"
    result = analyze.score_and_verdict(result)
    result.limits = analyze.limits_for(result, fetched)

    payload: Dict[str, object] = {
        "tool": "chainfish",
        "tool_version": __version__,
        "generated": utcnow(),
        "case": {
            "case_id": case.case_id,
            "created": case.created,
            "input_source": source_label,
            "fetched": fetched,
            # The codec the analyser used. verify decodes the stored bytes with this,
            # so the evidence offsets it re-derives are the offsets that were recorded.
            "encoding": encoding if not fetched else "utf-8",
        },
        "artefacts": case.artefacts,
        "server": server,
        "analysis": result.to_dict(),
    }
    json_path = report.write_json(root, payload)
    md_path = report.write_markdown(root, payload)
    html_path = report.write_html(root, payload)
    case.append("report",
                report_sha256=sha256_file(json_path),
                report_md_sha256=sha256_file(md_path),
                report_html_sha256=sha256_file(html_path))
    case.seal({"verdict": result.verdict, "score": result.score})
    ok, lines = verify.verify_case(root)
    verify_path = verify.write_verification(root, ok, lines)
    case.append("verify", result="pass" if ok else "fail", checks=len(lines))

    # The anchor is written after the last ledger write, because the number it
    # records is the hash of that entry. Writing it earlier would anchor a pack
    # that the next append then changed.
    anchored = None
    if args.anchor:
        try:
            anchored = anchor.append(args.anchor, root, case.case_id,
                                     sha256_file(os.path.join(root, "manifest.json")),
                                     len(case.artefacts), case._seq)
            aok, alines = anchor.verify_anchor(root, args.anchor)
        except OSError as exc:
            print("the anchor could not be written: %s" % exc, file=sys.stderr)
            return 2
        lines = lines + alines
        ok = ok and aok
        verify.write_verification(root, ok, lines)

    if args.json:
        payload["verification"] = {"ok": ok, "checks": lines}
        print(json.dumps(payload, indent=2, sort_keys=True))
    elif not args.quiet:
        _print_summary(payload, root)
        _row("verify", "%s  (%s)" % ("PASS" if ok else "FAIL", verify_path), 11)
        if anchored:
            print("anchor       %s  root %s…" % (os.path.abspath(args.anchor), str(anchored["root"])[:16]))
        if not ok:
            print("WARNING: verification of this pack failed; see %s" % verify_path, file=sys.stderr)
    return 0 if ok else 1


def cmd_verify(args: argparse.Namespace) -> int:
    ok, lines = verify.verify_case(args.case)
    if args.anchor:
        try:
            aok, alines = anchor.verify_anchor(os.path.abspath(args.case), args.anchor)
        except OSError as exc:
            print("the anchor could not be read: %s" % exc, file=sys.stderr)
            return 2
        lines = lines + alines
        ok = ok and aok
    # verify.txt keeps the line as the record; the terminal gets it wrapped, because a
    # transcript written for the pack is not a layout and a line past the edge is one the
    # terminal breaks wherever it likes.
    if args.json:
        # The exit code stays the answer (0 pass, 1 fail), and the same verdict is in the
        # object, so a script can read either one and they cannot disagree.
        path = verify.write_verification(args.case, ok, lines)
        print(json.dumps({"case": args.case, "ok": ok, "verify_txt": path, "lines": lines},
                         indent=2, sort_keys=True))
        return 0 if ok else 1

    for line in lines:
        head = line[:6] if line[:6].strip() in ("PASS", "FAIL", "SKIP") else ""
        body = line[6:] if head else line
        if head and body.strip() and " " not in body.strip():
            # A verdict and a path, with nothing else on the line: the path is cut from the
            # left rather than broken, and given a line of its own when it cannot be cut.
            fitted = _line_with_path(head, body)
            if fitted:
                print(fitted)
                continue
            print(head.rstrip())
            for piece in _wrapped(body, 2):
                print("  " + piece)
            continue
        for i, piece in enumerate(_wrapped(body, 6 if head else 0)):
            print((head + piece) if (head and i == 0) else ((" " * 6) + piece if head else piece))
    path = verify.write_verification(args.case, ok, lines)
    print("")
    verdict = "%s  " % ("PASS" if ok else "FAIL")
    fitted = _line_with_path(verdict, path)
    if fitted:
        print(fitted)
    else:
        print(verdict.rstrip())
        for piece in _wrapped(path, 2):
            print("  " + piece)
    return 0 if ok else 1


def cmd_fingerprints(args: argparse.Namespace) -> int:
    rules = analyze.load_rules()
    if args.json:
        print(json.dumps(rules, indent=2, sort_keys=True))
        return 0
    for line in _wrapped("%d rules in %s" % (len(rules), analyze.RULES_PATH), 0):
        print(line)
    for rule in rules:
        # The id column gives way in a narrow terminal rather than pushing the line past the
        # edge: "tech-localstorage-capture" alone is 24 characters.
        id_width = max(8, min(24, _width() - 30))
        rid = str(rule["id"])
        if len(rid) > id_width:
            rid = rid[:id_width - 1] + "…"
        head = "  %-*s %-10s sev %d  " % (id_width, rid, rule["kind"], rule["severity"])
        for i, line in enumerate(_wrapped(rule["name"], len(head))):
            print(head + line if i == 0 else " " * len(head) + line)
    return 0


def cmd_version(args: argparse.Namespace) -> int:
    print(__version__)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="chainfish", description=BANNER)
    sub = parser.add_subparsers(dest="command")

    p_an = sub.add_parser("analyze", help="analyse a saved page, message or URL")
    p_an.add_argument("target", help="path to a .eml or .html file, or a URL with --fetch")
    p_an.add_argument("--out", help="case directory to create (default: ./case-<utc timestamp>)")
    p_an.add_argument("--fetch", action="store_true", help="allow one GET per address for a URL target, following at most five redirects")
    p_an.add_argument("--page-url", help="the URL this page was served from, when you know it")
    p_an.add_argument("--json", action="store_true", help="print the whole case as JSON")
    p_an.add_argument("--quiet", action="store_true", help="no console summary")
    p_an.add_argument("--anchor", metavar="FILE",
                      help="append this case's root to an anchor file you keep outside the pack")
    p_an.set_defaults(func=cmd_analyze)

    p_v = sub.add_parser("verify", help="re-check a case directory against its own record")
    p_v.add_argument("case", help="case directory produced by `chainfish analyze`")
    p_v.add_argument("--anchor", metavar="FILE",
                     help="also check the pack against the anchor file written at capture")
    p_v.add_argument("--json", action="store_true",
                     help="print the result as JSON, for a script rather than a reader")
    p_v.set_defaults(func=cmd_verify)

    p_f = sub.add_parser("fingerprints", help="list the kit and technique rules")
    p_f.add_argument("--json", action="store_true")
    p_f.set_defaults(func=cmd_fingerprints)

    p_ver = sub.add_parser("version", help="print the version")
    p_ver.set_defaults(func=cmd_version)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
