"""figures.json is what the files that own the figures say, or the build fails.

A published figure has to be traceable to a measurement without pinning a commit: the
commit is provenance, the file at HEAD is the gate. figures.json is generated from
eval/results.json and eval/phreshphish.json by eval/figures.py, and this guard fails
when the committed copy and the files disagree - so a figure cannot be edited by hand
and cannot be left behind by a re-measurement.

    python3 scripts/check_figures.py
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "eval"))

import figures  # noqa: E402


def main() -> int:
    wanted = figures.build()
    try:
        with open(os.path.join(ROOT, "figures.json"), encoding="utf-8") as fh:
            have = json.load(fh)
    except (OSError, ValueError) as exc:
        print("FAIL  figures.json is missing or unreadable: %s" % exc, file=sys.stderr)
        return 1

    problems = []
    if have.get("figures") is None:
        problems.append("figures.json has no figures list")
    have_by_name = {f.get("name"): f for f in have.get("figures", [])}
    want_by_name = {f["name"]: f for f in wanted["figures"]}
    for name in sorted(set(have_by_name) - set(want_by_name)):
        problems.append("figures.json publishes %r, which no measurement produces any more" % name)
    for name in sorted(set(want_by_name) - set(have_by_name)):
        problems.append("figures.json is missing %r, which the measurements produce" % name)
    for name in sorted(set(have_by_name) & set(want_by_name)):
        h, w = have_by_name[name], want_by_name[name]
        if h.get("value") != w["value"]:
            problems.append("%s: figures.json says %r and %s (%s) gives %r"
                            % (name, h.get("value"), w["file"], w["key"], w["value"]))
        for field in ("file", "key", "note"):
            if h.get(field) != w[field]:
                problems.append("%s: %s is %r in figures.json and %r in the measurement"
                                % (name, field, h.get(field), w[field]))
        if not str(h.get("note") or "").strip():
            problems.append("%s: a figure with no note does not say what it measures" % name)

    if problems:
        for problem in problems:
            print("FAIL  %s" % problem, file=sys.stderr)
        print("\nRun python3 eval/figures.py to regenerate it from the files that own the figures.",
              file=sys.stderr)
        return 1
    print("figures: %d published figures, each matching the file and key it names"
          % len(want_by_name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
