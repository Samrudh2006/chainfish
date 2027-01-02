#!/usr/bin/env python3
"""The gate's duration is a range, and the number in the docs has to be the record's range.

Three runs of the same tree on the same box took 46.3 s, 89.5 s and 45.4 s (eval/gate-duration.json,
2 Jan 2027). A document that says "64 s" is quoting one moment; a budget sized against one moment
is sized against nothing. So the record carries every run, and this holds the stated figure to the
record's minimum and maximum.

    python3 scripts/check_gate_duration.py
    python3 scripts/check_gate_duration.py --self-test

Exit 0 verified, 1 wrong and named, 3 cannot decide (the record or the document is missing).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOC = os.path.join(ROOT, "docs", "GUARDS.md")
RECORD = os.path.join(ROOT, "eval", "gate-duration.json")


def stated(text: str):
    """The three ranges the document states: total, fault sweep, network."""
    total = re.search(r"gate takes\s+([\d.]+) s to\s+([\d.]+) s", text, re.I)
    sweep = re.search(r"fault sweep is\s+([\d.]+) s to\s+([\d.]+) s", text, re.I)
    net = re.search(r"network is\s+([\d.]+) s to\s+([\d.]+) s", text, re.I)
    if not (total and sweep and net):
        return None
    return (tuple(float(x) for x in total.groups()),
            tuple(float(x) for x in sweep.groups()),
            tuple(float(x) for x in net.groups()))


def problems(text: str, record: dict) -> list:
    found = []
    runs = [run.get("seconds") for run in record.get("runs") or []]
    if len(runs) < 3:
        found.append("eval/gate-duration.json carries %d run(s), and a range needs at least three"
                     % len(runs))
        return found
    low, high = min(runs), max(runs)
    if record.get("min_seconds") != low or record.get("max_seconds") != high:
        found.append("eval/gate-duration.json says %s to %s s and its own runs are %s to %s s"
                     % (record.get("min_seconds"), record.get("max_seconds"), low, high))
    # The swing list has to be what the per-guard numbers produce, not what someone typed beside
    # them: recompute it and compare. A guard whose slowest run is more than twice its median is a
    # candidate for its own bound; the list is the fleet's, and a stale one would name the wrong
    # guards.
    # Ranked by the absolute difference, not the ratio, and nothing below 50 ms is ranked at all:
    # a 1.4 s outlier on a 25 ms guard and a 1.4 s outlier on a 40 s guard are not the same finding,
    # and ranking by ratio leads the list with the cheapest guards. The ratio is still carried, and
    # a guard has to be more than 2x its median as well as 50 ms above it to be listed.
    recomputed = sorted(
        ({"guard": guard, "delta_seconds": round(v["max"] - v["median"], 3),
          "ratio": round(v["max"] / v["median"], 1)}
         for guard, v in (record.get("per_guard") or {}).items()
         if v.get("median") and round(v["max"] / v["median"], 1) > 2
         and v["max"] - v["median"] >= 0.05),
        key=lambda s: -s["delta_seconds"])
    swing = record.get("swing") or {}
    stated_swing = [{"guard": s.get("guard"), "delta_seconds": s.get("delta_seconds"),
                     "ratio": s.get("ratio")} for s in swing.get("guards") or []]
    if stated_swing != recomputed:
        found.append("eval/gate-duration.json's swing list is %s and its own per-guard numbers give %s"
                     % ([s["guard"] for s in stated_swing], [s["guard"] for s in recomputed]))
    said_swing = re.search(r"([\d]+) of ([\d]+) timed guards swing more than 2x", text)
    composition = record.get("composition") or {}
    if not composition.get("runs"):
        found.append("eval/gate-duration.json does not separate the gate's own time from the fault "
                     "sweep's, and the sweep's share is the number that decides where it runs")
    if not said_swing:
        found.append("docs/GUARDS.md no longer states how many timed guards swing more than 2x")
    elif (int(said_swing.group(1)), int(said_swing.group(2))) != (len(recomputed), len(record.get("per_guard") or {})):
        found.append("docs/GUARDS.md says %s of %s guards swing more than 2x and the record's own "
                     "numbers say %d of %d" % (said_swing.group(1), said_swing.group(2),
                                               len(recomputed), len(record.get("per_guard") or {})))

    sweep_runs = [run.get("fault_sweep_seconds") for run in record.get("runs") or []
                  if run.get("fault_sweep_seconds") is not None]
    if not sweep_runs:
        found.append("eval/gate-duration.json does not record the fault sweep's own seconds, and "
                     "the sweep is the stage whose duration moves")
        return found
    network = (record.get("network") or {}).get("seconds_in_ci_profile")
    if network is None:
        found.append("eval/gate-duration.json does not say what the network costs in this profile")
        return found
    said = stated(text)
    if said is None:
        found.append("docs/GUARDS.md no longer states the gate's range, the sweep's range and the "
                     "network's, and those sentences are the claim this checks")
        return found
    total_said, sweep_said, net_said = said
    if total_said != (low, high):
        found.append("docs/GUARDS.md says %s to %s s for the gate and the record's runs say %s to "
                     "%s s" % (total_said[0], total_said[1], low, high))
    if sweep_said != (min(sweep_runs), max(sweep_runs)):
        found.append("docs/GUARDS.md says the fault sweep is %s to %s s and the record says %s to "
                     "%s s" % (sweep_said[0], sweep_said[1], min(sweep_runs), max(sweep_runs)))
    if net_said != (network, network):
        found.append("docs/GUARDS.md says the network is %s to %s s and the record says %s s in "
                     "this profile" % (net_said[0], net_said[1], network))
    return found


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)
    if not (os.path.exists(DOC) and os.path.exists(RECORD)):
        print("cannot decide: docs/GUARDS.md or eval/gate-duration.json is not in this tree",
              file=sys.stderr)
        return 3
    text = open(DOC, encoding="utf-8").read()
    record = json.load(open(RECORD, encoding="utf-8"))
    if args.self_test:
        low = record["range"]["min_seconds"]
        high = record["range"]["max_seconds"]
        wrong = text.replace("%s s to %s s" % (low, high), "%s s to %s s" % (low, high + 20), 1)
        if wrong == text:
            print("self-test: the range was not changed, so the break changed nothing",
                  file=sys.stderr)
            return 1
        if not problems(wrong, record):
            print("FAIL: a range the record does not produce was accepted", file=sys.stderr)
            return 1
        worse = dict(record, per_guard=dict(record["per_guard"]))
        name = next(iter(worse["per_guard"]))
        worse["per_guard"][name] = dict(worse["per_guard"][name],
                                        max=round(worse["per_guard"][name]["median"] + 5.0, 3))
        if not problems(text, worse):
            print("FAIL: a guard whose slowest run is five times its median was not reported as a "
                  "swing", file=sys.stderr)
            return 1
        fewer = dict(record, runs=record["runs"][:2])
        if not problems(text, fewer):
            print("FAIL: a record with two runs was accepted as a range", file=sys.stderr)
            return 1
        print("self-test: a wrong range, a record with fewer than three runs, and a guard whose "
              "slowest run is five times its median left out of the swing list are all refused")
        return 0
    found = problems(text, record)
    for line in found:
        print("FAIL: " + line, file=sys.stderr)
    if found:
        return 1
    sweep = record["fault_sweep"]
    print("gate duration: %s to %s s across %d run(s), median %s s, of which the fault sweep is "
          "%s to %s s and the network %s s in this profile, on %s"
          % (record["range"]["min_seconds"], record["range"]["max_seconds"], len(record["runs"]),
             record["range"]["median_seconds"], sweep["min"], sweep["max"],
             record["network"]["seconds_in_ci_profile"], record["host"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
