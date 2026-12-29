#!/usr/bin/env python3
"""Fail when the README's corpus counts stop matching eval/corpus-manifest.json.

The README claims the baseline flags 29/29 kits and 41/41 login pages. Both are
counts of entries in the committed manifest, so they are counted from it here.
"""
import json
import pathlib
import re

root = pathlib.Path(__file__).resolve().parent.parent
manifest = json.loads((root / "eval/corpus-manifest.json").read_text(encoding="utf-8"))
kits = len({k["kit"] for k in manifest["kits"]})
legit = len(manifest["legit"])
readme = (root / "README.md").read_text(encoding="utf-8")
bad = []
if not re.search(rf"\b{kits}/{kits} kits\b", readme):
    bad.append(f"README does not state {kits}/{kits} kits")
if not re.search(rf"\b{legit}/{legit} login pages\b", readme):
    bad.append(f"README does not state {legit}/{legit} login pages")
if bad:
    print("\n".join(bad))
    print("counted from eval/corpus-manifest.json: kits=%d legit=%d" % (kits, legit))
    raise SystemExit(1)
print(f"README says {kits}/{kits} kits and {legit}/{legit} login pages; the manifest has {kits} and {legit}")
