"""What produced a measurement record, written into the record itself.

A record that says "29 of 29" without saying what produced it is a claim about a tool that may no
longer exist. The engine changes, the corpus is re-pinned, a rule moves - and the page keeps quoting
a number that describes a chainfish nobody can run. So every record a page quotes carries:

    "measured_by": {
        "script": "eval/run.py",
        "chainfish": "1.0.0",
        "engine_sha256": "<sha256 over docs/engine/chainfish/*.py, by name>"
    }

`scripts/check_record_fingerprints.py` refuses a quoted record whose fingerprint no longer matches
the tree, so the record cannot silently outlive the code that made it: either it is regenerated, or
the guard says which record is stale.

The engine fingerprint is the same one eval/engine_parity.py uses - the published engine the console
loads, hashed by file name and contents - so a record and the parity record describe the same thing.
"""

from __future__ import annotations

import hashlib
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(ROOT, "docs", "engine", "chainfish")


def engine_sha256() -> str:
    """One hash over the published engine: docs/engine/chainfish/*.py, by name."""
    digest = hashlib.sha256()
    for name in sorted(os.listdir(ENGINE)):
        if not name.endswith(".py"):
            continue
        digest.update(name.encode("utf-8"))
        with open(os.path.join(ENGINE, name), "rb") as fh:
            digest.update(fh.read())
    return digest.hexdigest()


def version() -> str:
    import sys
    sys.path.insert(0, ROOT)
    from chainfish import __version__
    return __version__


def stamp(record: dict, script: str) -> dict:
    """Return the record with its fingerprint attached, and nothing else changed."""
    record["measured_by"] = {"script": script, "chainfish": version(),
                             "engine_sha256": engine_sha256()}
    return record
