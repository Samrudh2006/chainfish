"""Live record of what server_facts reads from real hosts.

The certificate capture is the part of a case that survives the page being
changed or taken down, so it is checked against hosts that are up right now and
the result is committed. Two hosts, deliberately: one whose certificate
validates, and one that answers plain HTTP, which is the case where there is no
certificate to read and the record must say so rather than look empty.

    python3 scripts/probe_server.py            # print
    python3 scripts/probe_server.py --write    # record eval/server-probe.json
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from chainfish import fetch  # noqa: E402
from atomic_io import atomic_text

TARGETS = ["https://example.com/", "http://example.com/"]
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eval", "server-probe.json")


def main() -> int:
    records = []
    for url in TARGETS:
        try:
            facts = fetch.server_facts(url)
        except fetch.Refused as exc:
            records.append({"url": url, "error": str(exc)})
            continue
        facts.pop("certificate_der", None)
        facts["url"] = url
        records.append(facts)
        tls = facts.get("tls") or {}
        print("%-24s %-14s verified=%s cert=%s resolved=%d" % (
            url, facts["endpoint"], facts["verified"],
            (tls.get("sha256_der") or "none")[:16], len(facts.get("resolved") or [])))
    if "--write" in sys.argv:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with atomic_text(OUT) as fh:
            json.dump({"probed_at": records[0].get("observed_at") if records else None, "records": records}, fh, indent=2, sort_keys=True)
            fh.write("\n")
        print("wrote %s" % OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
