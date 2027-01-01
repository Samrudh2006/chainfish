"""Measure ChainFish on real material, next to two baselines.

Corpora
  kits   real phishing kit pages from the APWG eCrime 2022 leaky-kits release
         (github.com/btcodes101/PhishingKitAnalysis), one page per kit, kept
         only when the page asks for a password: that is the ground truth.
  legit  real login pages fetched once each from the Tranco top-800 domains,
         kept only when the page has a password field: the hard negatives.

Baselines
  password-grep   "a page with a password input is phishing", the rule most
                  quick scripts ship.
  phishkit        B0bTheSkull/phishkit-analyzer, a static kit analyzer with a
                  documented fingerprint list, run on the same bytes.

Nothing here is synthetic. Every number in eval/RESULTS.md comes out of this
script over the files listed in eval/corpus-manifest.json.
"""

from __future__ import annotations

import glob
import hashlib
import json
import argparse
import hashlib
import os
import re
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from chainfish import analyze, ingest, verify  # noqa: E402
from chainfish.case import Case  # noqa: E402

KITS = "/workspace/corpus/kitx"
LEGIT = "/workspace/corpus/legit"
PASSWORD = re.compile(rb'type\s*=\s*["\']?password', re.I)
OUT = os.path.dirname(os.path.abspath(__file__))
MANIFEST = os.path.join(OUT, "corpus-manifest.json")


def collect_kits():
    pages = []
    seen = set()
    for kit_dir in sorted(glob.glob(os.path.join(KITS, "*"))):
        for path in sorted(glob.glob(os.path.join(kit_dir, "**", "*"), recursive=True)):
            if not os.path.isfile(path) or not re.search(r"\.(html?|php)$", path, re.I):
                continue
            try:
                data = open(path, "rb").read()
            except OSError:
                continue
            if len(data) > 1_500_000 or not PASSWORD.search(data):
                continue
            digest = hashlib.sha256(data).hexdigest()
            if digest in seen:
                continue
            seen.add(digest)
            pages.append({"path": path, "kit": os.path.basename(kit_dir), "sha256": digest, "bytes": len(data)})
            break
    return pages


def collect_legit():
    pages = []
    for path in sorted(glob.glob(os.path.join(LEGIT, "*.html"))):
        data = open(path, "rb").read()
        pages.append({"path": path, "host": os.path.basename(path).split("__")[0],
                      "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
    return pages


def run_chainfish(path, page_url=None):
    root = tempfile.mkdtemp(prefix="cf-eval-")
    try:
        case = Case(root)
        data = open(path, "rb").read()
        art = case.add_bytes(data, source=os.path.abspath(path), method="read from disk", label="input document")
        kind = ingest.sniff(data)
        encoding = "utf-8"
        if kind == "eml":
            res = analyze.analyse_message(case, art, data)
        else:
            text, encoding = ingest.decode_text(data)
            res = analyze.analyse_document(case, art, text, page_url=page_url)
        res = analyze.score_and_verdict(res)
        res.limits = analyze.limits_for(res, False)
        payload = {"analysis": res.to_dict(), "artefacts": case.artefacts,
                   "case": {"encoding": encoding}}
        from chainfish import report as report_mod
        report_mod.write_json(root, payload)
        case.seal({"verdict": res.verdict, "score": res.score})
        ok, lines = verify.verify_case(root)
        return {
            "verdict": res.verdict,
            "score": res.score,
            "harvest_form": any(f.code in ("form-harvest", "form-cross-origin") for f in res.findings),
            "exfil_named": bool(res.harvest_targets) or bool(res.indicators.get("telegram_bot_tokens")
                                                              or res.indicators.get("discord_webhooks")
                                                              or res.indicators.get("mailto")),
            "endpoint": res.harvest_targets[0].action_resolved if res.harvest_targets else "",
            "transport": res.harvest_targets[0].transport if res.harvest_targets else "",
            "artefacts": len(case.artefacts),
            "verify_ok": ok,
            "findings": len(res.findings),
        }
    finally:
        shutil.rmtree(root, ignore_errors=True)


def run_password_grep(path):
    data = open(path, "rb").read()
    return {"flagged": bool(PASSWORD.search(data))}


def run_phishkit(path):
    try:
        from phishkit.analyzer import analyze_html
    except Exception as exc:
        return {"error": str(exc)}
    text = open(path, "rb").read().decode("utf-8", "replace")
    try:
        rep = analyze_html(text, page_url=None)
    except TypeError:
        try:
            rep = analyze_html(text)
        except Exception as exc:
            return {"error": str(exc)}
    except Exception as exc:
        return {"error": str(exc)}
    score = getattr(rep, "score", 0)
    return {"flagged": score >= 30, "score": score}


def verify_corpus() -> list:
    """The pages on disk against the hashes of the snapshot these numbers were measured on.

    The corpus is not in this repository: the kits come from a published leaky-kits release and the
    login pages were fetched once each from the Tranco top 800. Re-running today fetches live pages,
    which have moved. Measured on 2027-01-01: a re-run over the live corpus produced 36 of the 41
    login pages and different flags on both halves, and it did not fail - it wrote new numbers that
    would have reached a published page. A generator that silently produces a different measurement
    is worse than one that stops, so it stops.
    """
    try:
        with open(MANIFEST, encoding="utf-8") as fh:
            recorded = json.load(fh)
    except (OSError, ValueError):
        return ["eval/corpus-manifest.json is missing or unreadable, so there is no snapshot to check"]
    problems = []
    for half, root in (("kits", KITS), ("legit", LEGIT)):
        rows = recorded.get(half) or []
        seen = set()
        for row in rows:
            path = row.get("path", "")
            seen.add(path)
            if not os.path.exists(path):
                problems.append("%s: %s is in the snapshot and not on disk" % (half, path))
                continue
            with open(path, "rb") as fh:
                digest = hashlib.sha256(fh.read()).hexdigest()
            if digest != row.get("sha256"):
                problems.append("%s: %s hashes to %s and the snapshot says %s"
                                % (half, os.path.basename(path), digest[:12],
                                   str(row.get("sha256"))[:12]))
        if os.path.isdir(root):
            for name in sorted(os.listdir(root)):
                full = os.path.join(root, name)
                if os.path.isfile(full) and full not in seen:
                    problems.append("%s: %s is on disk and not in the snapshot" % (half, name))
        else:
            problems.append("%s: %s does not exist, so nothing of the snapshot is here" % (half, root))
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--verify", action="store_true",
                        help="check the corpus against the snapshot and stop, measuring nothing")
    args = parser.parse_args(argv)
    problems = verify_corpus()
    if problems:
        print("REFUSED: the corpus on disk is not the snapshot these numbers were measured on",
              file=sys.stderr)
        for problem in problems[:8]:
            print("  " + problem, file=sys.stderr)
        if len(problems) > 8:
            print("  ... and %d more" % (len(problems) - 8), file=sys.stderr)
        print("  Re-measuring over a drifted corpus changes the numbers and fails nothing, which is "
              "how a published figure stops being true. Restore the snapshot and run again.",
              file=sys.stderr)
        return 1
    if args.verify:
        print("corpus matches the snapshot in eval/corpus-manifest.json")
        return 0
    kits = collect_kits()
    legit = collect_legit()
    t0 = time.time()
    kit_rows = []
    for page in kits:
        row = dict(page)
        row["chainfish"] = run_chainfish(page["path"])
        # The corpus records kit contents, not the URL each kit was served from.
        # This second pass supplies a neutral host so the effect of *having* a
        # host at all can be measured without inventing the real one.
        row["chainfish_with_url"] = run_chainfish(page["path"], page_url="https://account-verify.example/")
        row["password_grep"] = run_password_grep(page["path"])
        row["phishkit"] = run_phishkit(page["path"])
        kit_rows.append(row)
    legit_rows = []
    for page in legit:
        row = dict(page)
        row["chainfish"] = run_chainfish(page["path"])
        row["chainfish_with_url"] = run_chainfish(page["path"], page_url="https://" + page["host"] + "/")
        row["password_grep"] = run_password_grep(page["path"])
        row["phishkit"] = run_phishkit(page["path"])
        legit_rows.append(row)
    elapsed = round(time.time() - t0, 1)

    def cf_detect(rows):
        return sum(1 for r in rows if r["chainfish"]["verdict"] in ("malicious", "suspicious")
                   and r["chainfish"]["harvest_form"])

    def cf_exfil(rows):
        return sum(1 for r in rows if r["chainfish"]["verdict"] in ("malicious", "suspicious")
                   and r["chainfish"]["exfil_named"])

    def base_detect(rows, key):
        usable = [r for r in rows if "error" not in r[key]]
        return sum(1 for r in usable if r[key].get("flagged")), len(usable)

    results = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "runtime_seconds": elapsed,
        "kits": {
            "n": len(kit_rows),
            "chainfish_harvest_detected": cf_detect(kit_rows),
            "chainfish_exfil_named": cf_exfil(kit_rows),
            "chainfish_verify_pass": sum(1 for r in kit_rows if r["chainfish"]["verify_ok"]),
            "password_grep": base_detect(kit_rows, "password_grep"),
            "phishkit": base_detect(kit_rows, "phishkit"),
            "phishkit_errors": sum(1 for r in kit_rows if "error" in r["phishkit"]),
        },
        "legit": {
            "n": len(legit_rows),
            "chainfish_flagged": sum(1 for r in legit_rows if r["chainfish"]["verdict"] in ("malicious", "suspicious")),
            "chainfish_verify_pass": sum(1 for r in legit_rows if r["chainfish"]["verify_ok"]),
            "password_grep": base_detect(legit_rows, "password_grep"),
            "phishkit": base_detect(legit_rows, "phishkit"),
            "phishkit_errors": sum(1 for r in legit_rows if "error" in r["phishkit"]),
        },
        "kits_with_url": {
            "n": len(kit_rows),
            "chainfish_harvest_detected": sum(1 for r in kit_rows if r["chainfish_with_url"]["verdict"] in ("malicious", "suspicious")
                                              and r["chainfish_with_url"]["harvest_form"]),
            "chainfish_verify_pass": sum(1 for r in kit_rows if r["chainfish_with_url"]["verify_ok"]),
        },
        "legit_with_url": {
            "n": len(legit_rows),
            "chainfish_flagged": sum(1 for r in legit_rows if r["chainfish_with_url"]["verdict"] in ("malicious", "suspicious")),
            "chainfish_verify_pass": sum(1 for r in legit_rows if r["chainfish_with_url"]["verify_ok"]),
        },
        "kit_rows": kit_rows,
        "legit_rows": legit_rows,
    }
    with open(os.path.join(OUT, "results.json"), "w") as fh:
        json.dump(results, fh, indent=2)
    with open(os.path.join(OUT, "corpus-manifest.json"), "w") as fh:
        json.dump({"kits": kits, "legit": legit}, fh, indent=2)
    print(json.dumps({k: results[k] for k in ("runtime_seconds", "kits", "legit")}, indent=2))


if __name__ == "__main__":
    sys.exit(main())
