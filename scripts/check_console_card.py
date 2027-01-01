#!/usr/bin/env python3
"""The verdict card prints the address it used, or says it had none - never a phrase.

The bug this exists for was on the stranger path and looked like an answer. The console's card
carried a template string that never got its value: after a visitor pasted a page and typed the
address it was served from, the card read

    ADDRESS
    with the page address

while the terminal block underneath printed `--page-url https://login-microsoft365.example/`. The
address had reached the engine; only the card's field was unsubstituted. A blank field reads as a
gap. A phrase in that slot reads as a fact, and the reader has no way to tell it is not one.

So the check is about the class, not that one string:

* no placeholder phrase the card used to emit may appear anywhere in the page;
* every `address:` passed to showVerdict has to be an expression, not a quoted phrase - a literal
  there is the bug's shape, whatever words it uses;
* the card has to escape the value, because the value is now a URL the visitor typed.

    python3 scripts/check_console_card.py
    python3 scripts/check_console_card.py --self-test   # break it, require the failure

Exit 0 verified, 1 wrong and named, 3 cannot decide (the page is missing).
"""
from __future__ import annotations

import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONSOLE = os.path.join(ROOT, "docs", "console.html")

# Phrases the card emitted in the slot where the address belongs. They are not banned words in
# general - they are banned *here*, because this card is the place a value goes.
PLACEHOLDERS = (
    "with the page address",
    "with the sample's page address",
    "without a page address",
)


def problems(text: str) -> list:
    found = []
    for phrase in PLACEHOLDERS:
        if phrase in text:
            found.append("the card can print %r where the address belongs; print the address or "
                         "say there was none" % phrase)
    literals = re.findall(r"address:\s*[\"']", text)
    if literals:
        found.append("%d showVerdict call(s) pass a quoted phrase as the address; pass the URL "
                     "itself (or an empty string when there is none)" % len(literals))
    slot = re.search(r'class="lab">address</span><b>\'\s*\+\s*([^+]+?)\s*\+', text)
    if not slot:
        found.append("the card's address slot is gone, so this check has nothing to read")
    elif "esc(" not in slot.group(1):
        found.append("the address slot inserts %r without escaping it; the value is a URL the "
                     "visitor typed" % slot.group(1).strip())
    # The address has to be a string by the time the card draws it. The first fix for the
    # phrase bug passed `ownSourceUrl`, which was assigned `!!url` - a boolean - so the card
    # threw "s.replace is not a function" and drew the published result instead of the
    # visitor's. A variable handed to the card may not be a boolean coercion.
    for name in set(re.findall(r"address:\s*([A-Za-z_$][\w$]*)", text)):
        for value in re.findall(r"\b%s\s*=\s*([^;]+);" % re.escape(name), text):
            if "!!" in value or value.strip() in ("true", "false"):
                found.append("%s is assigned %r and handed to the card as the address; the card "
                             "escapes it, so it has to be a string" % (name, value.strip()))
    calls = len(re.findall(r"showVerdict\(", text)) - 1  # the definition itself is not a call
    return found


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="the verdict card prints the address it used")
    parser.add_argument("--self-test", action="store_true",
                        help="break the page in memory and require the failure")
    args = parser.parse_args(argv)
    if not os.path.exists(CONSOLE):
        print("cannot decide: docs/console.html is not in this tree", file=sys.stderr)
        return 3
    with open(CONSOLE, encoding="utf-8") as fh:
        text = fh.read()
    calls = len(re.findall(r"showVerdict\(", text)) - 1
    if args.self_test:
        broken = text.replace('address: ownSourceUrl || ""', 'address: "with the page address"', 1)
        if broken == text:
            print("self-test: the address argument is gone, so the break changed nothing",
                  file=sys.stderr)
            return 1
        found = problems(broken)
        if not found:
            print("self-test: a card that prints a phrase instead of the address passed",
                  file=sys.stderr)
            return 1
        boolean = text.replace("      ownSourceUrl = url;", "      ownSourceUrl = !!url;", 1)
        if boolean == text or not any("has to be a string" in line for line in problems(boolean)):
            print("self-test: a boolean handed to the card as the address passed", file=sys.stderr)
            return 1
        print("self-test: the broken card is refused (%s), and so is a boolean address"
              % found[0])
        return 0
    found = problems(text)
    if found:
        for line in found:
            print("FAIL  " + line)
        return 1
    print("console card: %d showVerdict call(s) pass a real address, the slot escapes it, and "
          "none of the %d placeholder phrases the card used to print is in the page"
          % (calls, len(PLACEHOLDERS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
