"""Does the engine in the tab give the same answer as the engine on the command line?

The page says the console analyses your page in the tab, and the CLI is what every published
number was produced with. If the two engines drifted, a visitor would read a verdict this
repository never measured. check_engine_sync.py proves the files are copied; this proves the
answers match.

    python3 eval/engine_parity.py                      # samples only
    python3 eval/engine_parity.py --kit-repo /tmp/kitrepo --kits 3
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import run as harness  # noqa: E402
from kits_remeasure import restore  # noqa: E402

OUT = os.path.join(HERE, "engine-parity.json")


def engine_fingerprint() -> str:
    """One hash over the engine the page actually loads: docs/engine/chainfish/*.py, by name."""
    import hashlib
    folder = os.path.join(ROOT, "docs", "engine", "chainfish")
    digest = hashlib.sha256()
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".py"):
            continue
        digest.update(name.encode("utf-8"))
        digest.update(open(os.path.join(folder, name), "rb").read())
    return digest.hexdigest()


def console_fingerprint() -> str:
    import hashlib
    return hashlib.sha256(open(os.path.join(ROOT, "docs", "console.html"), "rb").read()).hexdigest()
CONSOLE = "https://samrudh2006.github.io/chainfish/console.html"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--url", default=CONSOLE)
    ap.add_argument("--kit-repo", default=None)
    ap.add_argument("--kits", type=int, default=0)
    args = ap.parse_args(argv)
    from playwright.sync_api import sync_playwright

    pages = [("sample", os.path.join(ROOT, "samples", "office365-demo.html")),
             ("sample", os.path.join(ROOT, "samples", "legit-login-demo.html"))]
    work = None
    if args.kit_repo and args.kits:
        manifest = json.load(open(os.path.join(HERE, "corpus-manifest.json"), encoding="utf-8"))["kits"]
        work = tempfile.mkdtemp(prefix="cf-parity-")
        restored, _missing = restore(manifest, args.kit_repo, work)
        pages += [("kit", p["path"]) for p in restored[:args.kits]]

    rows = []
    with sync_playwright() as play:
        browser = play.chromium.launch(executable_path="/usr/bin/google-chrome")
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.goto(args.url, wait_until="load")
        page.wait_for_timeout(1500)
        for kind, path in pages:
            cli = harness.run_chainfish(path)
            text = open(path, encoding="utf-8", errors="replace").read()
            page.fill("#ownpaste", text)
            page.evaluate("() => { const o = document.getElementById('out'); if (o) o.innerText = ''; }")
            page.click("text=Analyse this page", timeout=15000)
            page.wait_for_function(
                "() => document.getElementById('out').innerText.includes('verdict')", timeout=120000)
            out = page.inner_text("#out")
            line = next(l for l in out.splitlines() if "verdict" in l)
            verdict = line.split()[1].lower().replace("-", "-")
            score = int(line.split("(")[1].split("/")[0])
            rows.append({"kind": kind, "page": os.path.basename(path),
                         "cli_verdict": cli["verdict"], "cli_score": cli["score"],
                         "tab_verdict": verdict, "tab_score": score,
                         "agree": (cli["verdict"] == verdict and cli["score"] == score)})
        browser.close()
    if work:
        shutil.rmtree(work, ignore_errors=True)
    summary = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        # Keyed to the engine and the page it measured. Without this the record is a claim about
        # whatever engine existed when it was written: this file was five days old and the engine
        # had changed many times since, and nothing could tell.
        "engine_sha256": engine_fingerprint(),
        "console_sha256": console_fingerprint(),
        "url": args.url,
        "method": ("eval/run.py's run_chainfish against the console's own path: paste the source, click "
                   "Analyse this page, read the verdict line out of the rendered report"),
        "pages": len(rows),
        "agree": sum(1 for r in rows if r["agree"]),
        "rows": rows,
    }
    json.dump(summary, open(OUT, "w", encoding="utf-8"), indent=2)
    for r in rows:
        print("%-8s %-30s cli %-11s %3d   tab %-11s %3d   %s"
              % (r["kind"], r["page"][:30], r["cli_verdict"], r["cli_score"],
                 r["tab_verdict"], r["tab_score"], "agree" if r["agree"] else "DIFFER"))
    print("\n%d of %d agree" % (summary["agree"], summary["pages"]))


if __name__ == "__main__":
    main()
