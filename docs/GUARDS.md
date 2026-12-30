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

## Prove every guard, not one of them

`scripts/check_all.py --self-test` breaks numbers in the index page and requires *some* guard to
reject them. That is a proof of the set and it says nothing about any guard in it: fourteen guards
carried a `--self-test` of their own and nothing ran it, and the other twenty-eight had never been
shown to be able to fail at all.

`scripts/check_guards_fail.py` is the per-guard proof. For every guard it copies the tree into a
temporary directory, runs the guard there unmodified and requires exit 0, plants the fault that
guard exists to catch, runs it again and requires a non-zero exit, then puts the copy back and
requires it to be clean. Each fault lives in `scripts/guard_faults.json` with the file, the exact
text and the reason that break is the thing the guard exists for. The harness refuses a mutation
whose text does not occur exactly once, or that leaves the same sha256 behind, because a fault that
silently does nothing scores a guard as proved when nothing was planted.

39 of 42 guards are proved on every run, with a floor of 39 in `scripts/check_all.json`. The three
that are not: this harness does not fault itself, and `check_live` and `check_readme_render` need a
third-party network, which is the reason the ci profile already excludes them.

**This is why `check_all` takes 65 seconds and not 23.** The cost is deliberate and it is the right
side of the trade: proving 39 guards on every run is worth more than running them faster. A build
that gets three times slower should say so where the next reader looks.

Four things the first fault table got wrong, each of them about guards rather than about the table:

* **A guard's subject is not always the worktree.** `check_svg_claims` and `check_readme_row_numbers`
  read HEAD through `git show`, so an uncommitted edit is invisible to them and their faults have to
  be commits. The same family as the stat cache `check_worktree_matches_index` exists for: the file
  in front of you is not always what the guard is reading.
* **A guard that asks "is everything enumerated" cannot be faulted by adding to the enumeration.** A
  planted `scripts/build_planted.py` answering `--check` was picked up by `check_all` automatically,
  so it was covered and `check_ci_parity` rightly passed. The gap only appears with a script the
  runner does not enumerate.
* **`check_commit_identity` fails in a fresh clone until the clone configures the identity**, because
  it reads the identity about to be committed. That is why the workflow carries that step, and it is
  not a red commit.
* **The harness was caught by two existing guards on its first run** - a plain write with no
  `# write-scope` marker, and an uncommitted tree. The guards did their job on the thing built to
  test them.

## What a guard does not do

A guard proves the named check exists and runs. It does not prove the check asserts the right
thing, and a mapping that names a test proves the test exists, not that it holds the claim. That
is a human read of the assertion, and it should be said out loud rather than implied.
