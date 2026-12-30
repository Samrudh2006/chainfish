# Guards

`python3 scripts/check_all.py` runs every guard in this repository and prints one verdict line.
The rules below are what makes that line mean something, each learned by a guard that looked
right and was not.

## A guard that cannot fail is a script that prints ok

Every guard carries `--self-test`, and the self-test breaks its own input and requires the
failure. `scripts/check_all.py --self-test` does the same across the page guards. If you add a
guard without one, the guard is a claim, not a check.

## Count, do not assume, and print the count

A pass line carries the number it checked: "17 row(s) with a named source, 40 number(s) checked".
A guard that prints "ok" and nothing else cannot show that it looked at anything, and the day it
looks at nothing reads exactly like the day it passes.

## Enumerate the tree, not a list

`scripts/check_page_complete.py` first checked five writers named inside the guard. Scanning every
script under `scripts/` instead found thirteen plain writes the list had never covered. A list in
a guard is a memory; a glob is a check. Where a write is legitimately plain, the reason goes at
the site (`# write-scope: temp - <reason>`), so the next person editing that file sees it.

## Guard every copy of a number, not the one you fixed

The worked example, and the reason this file exists. On 30 Dec 2026 the bare-file row of the
detection matrix was corrected from 9 flagged / 20 missed to 10 / 19, in `docs/BENCHMARK.md`, with
a guard to hold it. The same row in `README.md` still said 9 and 20, because the guard read one of
the two files that state the measurement.

Fixing that row exposed a third copy: the row beneath it, "Gap between the two", printed +9 points
- the value from before the correction - and +45 points, which was 44.6 rounded by hand. The record
gives 12.5 points and 44.6 points.

Two lessons, and they are different. A number stated in two files needs a check in both, or the
correction propagates nowhere. And a number *derived* from other numbers needs its inputs and its
rounding declared, so it can be recomputed: `docs/readme-arithmetic.json` names the record, the
operation and "half-up to one decimal place", and `scripts/check_readme_row_numbers.py` recomputes
the printed value rather than comparing two numbers it happens to hold.

## Prove a guard by planting the fault

A guard that has only ever passed has not been tested. When `check_page_complete.py` learned to
scan for plain writes, a `scripts/_plant.py` writing `docs/index.html` with a plain `open` was
planted, the guard was watched to exit 1 and name the line, and the file was removed. Do that
rather than reasoning about whether the guard would catch it.

## What a guard does not do

A guard proves the named check exists and runs. It does not prove the check asserts the right
thing, and a mapping that names a test proves the test exists, not that it holds the claim. That
is a human read of the assertion, and it should be said out loud rather than implied.
