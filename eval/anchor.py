"""Measure what the anchor buys, by running the attack it exists to stop.

A bare hash chain has a known edge: an attacker who can edit a case can also
recompute every hash in it, so the edited pack verifies. This script builds a
pack, anchors it, then plays that attacker - edits the verdict, rewrites the
whole chain - and asks both verifiers. The chain alone passes the edited pack.
The anchored check does not. That difference is the claim, and it is measured
here rather than asserted in prose.

    python3 eval/anchor.py              # the pages committed in samples/
    python3 eval/anchor.py --corpus     # the 20-case corpus, when it is present

Writes eval/anchor.json, which is the file docs/index.html and docs/facts.html
take their numbers from.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from chainfish import anchor, verify  # noqa: E402
from chainfish.case import GENESIS, entry_hash, sha256_file  # noqa: E402

import custody  # noqa: E402


def reseal(root):
    """Do what an attacker with write access to the pack does.

    Rewrite every ledger hash from the pack's current contents, so the chain is
    internally consistent again. Nothing here is clever: that is the point.
    """
    manifest_path = os.path.join(root, "manifest.json")
    manifest_sha = sha256_file(manifest_path)
    ledger_path = os.path.join(root, "ledger.jsonl")
    with open(ledger_path, "r", encoding="utf-8") as fh:
        entries = [json.loads(line) for line in fh if line.strip()]
    prev = GENESIS
    for entry in entries:
        entry.pop("hash", None)
        entry["prev"] = prev
        if entry.get("action") == "seal":
            entry["manifest_sha256"] = manifest_sha
        if entry.get("action") == "report":
            for key, name in (("report_sha256", "report.json"),
                              ("report_md_sha256", "report.md"),
                              ("report_html_sha256", "report.html")):
                if key in entry:
                    path = os.path.join(root, name)
                    entry[key] = sha256_file(path) if os.path.exists(path) else None
        entry["hash"] = entry_hash(entry)
        prev = entry["hash"]
    with open(ledger_path, "w", encoding="utf-8") as fh:
        for entry in entries:
            fh.write(json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n")


def edit_verdict(root):
    path = os.path.join(root, "report.json")
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    data["analysis"]["score"] = 0
    data["analysis"]["verdict"] = "clean"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
        fh.write("\n")


def drop_anchor_entry(anchor_path, case_id):
    """Remove one case's line and re-chain the rest, as an attacker would."""
    kept = [e for e in anchor.read_anchors(anchor_path) if str(e.get("case")) != case_id]
    prev = GENESIS
    for i, entry in enumerate(kept):
        entry["seq"] = i + 1
        entry["prev"] = prev
        entry["hash"] = entry_hash(entry)
        prev = entry["hash"]
    with open(anchor_path, "w", encoding="utf-8") as fh:
        for entry in kept:
            fh.write(json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n")


def edit_anchor_line(anchor_path):
    """Change the root of the last anchor entry, leaving the hashes alone."""
    entries = anchor.read_anchors(anchor_path)
    if not entries:
        return False
    entries[-1]["root"] = "0" * 64
    with open(anchor_path, "w", encoding="utf-8") as fh:
        for entry in entries:
            fh.write(json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n")
    return True


def samples(use_corpus):
    if use_corpus:
        kits = sorted(glob.glob("/workspace/corpus/kitx/*/**/*.html", recursive=True))[:10]
        legit = sorted(glob.glob("/workspace/corpus/legit/*.html"))[:10]
        return kits + legit
    return sorted(glob.glob(os.path.join(ROOT, "samples", "*.html")))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--corpus", action="store_true",
                        help="use the 20-case corpus at /workspace/corpus when it is present")
    args = parser.parse_args(argv)

    paths = samples(args.corpus)
    if not paths:
        raise SystemExit("no samples to run")
    work = tempfile.mkdtemp(prefix="cf-anchor-")
    anchor_path = os.path.join(work, "anchors.jsonl")
    rows = []
    for path in paths:
        root, res, case = custody.build_case(path)
        case_id = case.case_id
        entry = anchor.append(anchor_path, root, case_id,
                              sha256_file(os.path.join(root, "manifest.json")),
                              len(case.artefacts), case._seq)
        at_capture = anchor.verify_anchor(root, anchor_path)[0]

        # the attack: change the verdict, then rewrite every hash in the pack
        attacked = root + "-attacked"
        shutil.copytree(root, attacked)
        edit_verdict(attacked)
        reseal(attacked)
        bare_after = verify.verify_case(attacked)[0]
        anchored_after = anchor.verify_anchor(attacked, anchor_path)[0]

        # second attack: drop the case's line from the anchor file, re-chaining it
        dropped_path = os.path.join(work, "dropped-%s.jsonl" % os.path.basename(root))
        shutil.copyfile(anchor_path, dropped_path)
        drop_anchor_entry(dropped_path, case_id)
        dropped_caught = not anchor.verify_anchor(attacked, dropped_path)[0]

        # third attack: edit the anchor entry itself, leaving its hash behind
        edited_path = os.path.join(work, "edited-%s.jsonl" % os.path.basename(root))
        shutil.copyfile(anchor_path, edited_path)
        edit_anchor_line(edited_path)
        edited_caught = not anchor.verify_anchor(root, edited_path)[0]

        rows.append({
            "path": os.path.relpath(path, ROOT) if path.startswith(ROOT) else path,
            "case": case_id,
            "root": entry["root"],
            "verify_at_capture": verify.verify_case(root)[0],
            "anchored_at_capture": at_capture,
            "after_reseal_chain_alone": bare_after,
            "after_reseal_anchored": anchored_after,
            "anchor_entry_removed_caught": dropped_caught,
            "anchor_entry_edited_caught": edited_caught,
        })
        shutil.rmtree(root, ignore_errors=True)
        shutil.rmtree(attacked, ignore_errors=True)
    shutil.rmtree(work, ignore_errors=True)

    n = len(rows)
    summary = {
        "samples": n,
        "source": ("/workspace/corpus (29 kit pages, 41 login pages, first 20)" if args.corpus
                   else "samples/ - the pages committed in this repository"),
        "anchored_at_capture_pass": sum(1 for r in rows if r["anchored_at_capture"]),
        "resealed_pack_passes_chain_alone": sum(1 for r in rows if r["after_reseal_chain_alone"]),
        "resealed_pack_caught_by_anchor": sum(1 for r in rows if not r["after_reseal_anchored"]),
        "anchor_entry_removed_caught": sum(1 for r in rows if r["anchor_entry_removed_caught"]),
        "anchor_entry_edited_caught": sum(1 for r in rows if r["anchor_entry_edited_caught"]),
        "rows": rows,
    }
    with open(os.path.join(HERE, "anchor.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)
        fh.write("\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
