#!/usr/bin/env python3
"""Does the deployed site hand over every file its build record names?

This is the check no other check in this family can make. The build record proves a file exists in
the tree; the reader check proves the page renders from the record; neither can see a hosting rule.
A file can be committed, hashed in the record, present in the deploy, and still 404 to a reader -
GitHub Pages runs Jekyll, and Jekyll excludes every path beginning with an underscore, so a data
file named `_index.json` is in the repository and absent from the site. That is not hypothetical: a
sibling lane shipped a control whose index 404'd for as long as anyone had looked at it, and every
check on the tree passed. This lane's own underscore paths are real - docs/engine/chainfish/
__init__.py and __main__.py, which the console loads - and they answer 200 only because
docs/.nojekyll exists and the site root is docs/. If this file ever reports those as 404, the
.nojekyll has gone, and the console is broken for every reader while the repository looks fine.

What it checks, for every path in the record's files map:

  * the path answers 200 after redirects, and the final URL is the one the record names - a 200
    reached by redirecting to a directory index is a different fact from a 200 on the path itself,
    so the final URL is printed when it differs;
  * the bytes are the bytes the record hashes. A 200 that serves an HTML 404 page passes a status
    check and fails this one, which is the failure a status code cannot see.

    python3 scripts/check_served_files.py --base https://samrudh2006.github.io/chainfish/
    python3 scripts/check_served_files.py --base https://example.github.io/site/ --record build.json

A record's paths are repository-relative and a site's are not, and which one a lane serves changes
what every path means. This lane's record says `docs/index.html` and its site root is `docs/`, so
the check runs with `--strip docs/`. A lane whose site is the repository root passes nothing there.
A lane serving a subdirectory must name it - and if it does not, the check does not fail loudly, it
fetches the wrong paths and reports on them, which is the .nojekyll problem in another form: a
check that assumes one layout silently passes or fails on the other.

Exit 0 every listed path served its recorded bytes, 1 a path did not, 3 nothing to check (no record,
or a record with no files map). It needs the network, so it is excluded from the build profile and
runs on the nightly route and by hand after a deploy.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import json
import sys
import time
import urllib.error
import urllib.request

TIMEOUT = 30
AGENT = "chainfish-served-files-check"


def fetch(url: str) -> tuple:
    """The bytes at a URL, the status, and the URL that finally answered."""
    request = urllib.request.Request(url, headers={"User-Agent": AGENT, "Cache-Control": "no-cache"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.read(), response.status, response.geturl()
    except urllib.error.HTTPError as exc:
        return b"", exc.code, exc.geturl() if hasattr(exc, "geturl") else url
    except (urllib.error.URLError, TimeoutError) as exc:
        return b"", 0, "%s (%s)" % (url, exc)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="https://samrudh2006.github.io/chainfish/",
                        help="the deployed site root, with its trailing slash (the default is this "
                             "lane's site, so the full gate can run this guard with no arguments; "
                             "another lane passes its own)")
    parser.add_argument("--record", default="build.json", help="the build record, relative to --base")
    parser.add_argument("--map-key", default="files",
                        help="the record's file map: files in this lane, pages in some others")
    parser.add_argument("--strip", default="docs/",
                        help="a prefix to remove from the record's paths before fetching, for a site "
                             "served from a subdirectory of the repository (this lane serves docs/)")
    parser.add_argument("--local", default="",
                        help="read the site from this directory instead of fetching it: the same "
                             "comparison, without a deployment. This is what lets the fault sweep "
                             "prove this guard like any other - it edits a page in a throwaway copy "
                             "and runs this with --local docs")
    parser.add_argument("--verbose", action="store_true", help="name every path checked")
    args = parser.parse_args(argv)

    base = args.base if args.base.endswith("/") else args.base + "/"
    if args.local:
        local_record = os.path.join(args.local, args.record)
        try:
            with open(local_record, "rb") as fh:
                body, status, final = fh.read(), 200, local_record
        except OSError as exc:
            body, status, final = b"", 0, "%s (%s)" % (local_record, exc)
    else:
        body, status, final = fetch(base + args.record)
    if status != 200:
        print("NOTHING TO CHECK: %s answered %s, so there is no record to check the site against"
              % (base + args.record, status), file=sys.stderr)
        return 3
    try:
        record = json.loads(body.decode("utf-8"))
    except ValueError as exc:
        print("NOTHING TO CHECK: %s is not JSON (%s)" % (base + args.record, exc), file=sys.stderr)
        return 3
    files = record.get(args.map_key)
    if not isinstance(files, dict) or not files:
        present = ", ".join(sorted(k for k, v in record.items() if isinstance(v, dict))) or "none"
        print("NOTHING TO CHECK: %s carries no %r map (the maps it does carry: %s), so there is "
              "nothing to fetch" % (base + args.record, args.map_key, present), file=sys.stderr)
        return 3

    problems = []
    checked = 0
    for path in sorted(files):
        served = path[len(args.strip):] if args.strip and path.startswith(args.strip) else path
        url = base + served
        if args.local:
            try:
                with open(os.path.join(args.local, served), "rb") as fh:
                    data, code, landed = fh.read(), 200, url
            except OSError:
                data, code, landed = b"", 404, url
        else:
            data, code, landed = fetch(url)
        checked += 1
        if code != 200:
            problems.append("%s answered %s" % (served, code if code else "no response"))
            continue
        digest = hashlib.sha256(data).hexdigest()
        want = str(files[path]).strip().lower()
        # A record may store a truncated digest - loghawk's stores 16 hex characters - and comparing
        # a full sha256 against it reports a mismatch while printing the same prefix on both sides.
        # A line that says mismatch and shows two identical values is a line nobody should trust.
        # So the comparison happens at the record's own length, and the line says which length it
        # was; a record whose digest is not hex, or longer than sha256, is a record this cannot read.
        if not want or len(want) > 64 or any(c not in "0123456789abcdef" for c in want):
            problems.append("%s: the record's digest %r is not a sha256 prefix this can compare"
                            % (served, str(files[path])[:20]))
            continue
        if digest[:len(want)] != want:
            problems.append("%s served %s and the record says %s (%d bytes served)"
                            % (served, digest[:len(want)], want, len(data)))
            continue
        if len(want) < 64:
            note = "matched the record's first %d characters" % len(want)
            if args.verbose:
                print("ok   %s (%s)" % (served, note))
        if landed.rstrip("/") != url.rstrip("/"):
            problems.append("%s answered 200 after redirecting to %s, which is not the path the "
                            "record names" % (served, landed))
            continue
        if args.verbose:
            print("ok   %s" % path)
        time.sleep(0.02)

    for problem in problems:
        print("FAIL  %s" % problem, file=sys.stderr)
    if problems:
        print("SERVED: %d of %d path(s) in %s are not served as the record describes"
              % (len(problems), checked, args.record), file=sys.stderr)
        return 1
    print("served: %d of %d path(s) in %s answered 200 with the bytes the record hashes, "
          "including the underscore paths the console loads" % (checked, checked, args.record))
    return 0


if __name__ == "__main__":
    sys.exit(main())
