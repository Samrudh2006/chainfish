# Guards

> Fleet-wide rules - the ones that are about how a guard, a landing or an edit goes wrong in any repository - live in the canonical set at https://github.com/Samrudh2006/soc-suite/blob/main/docs/FLEET-NOTES.md. This file carries only the rules specific to this project.

`python3 scripts/check_all.py` runs every guard in this repository and prints one verdict line.
The rules below are what makes that line mean something, each learned by a guard that looked
right and was not.

## A check that is new cannot be its own evidence

Fleet note, 2 Jan 2027, and the incident is mine: a change that added a premise check to the fault
sweep was pushed with the gate green, and the change was wrong. It reported eight correct faults as
"changed nothing", because the fingerprint it compared did not see a commit, an index flag or an
already-modified file. The gate could not have caught that - a check cannot validate itself with the
premise it introduces. The evidence has to come from outside it: a hand-run against a known-wrong
case, or a case written before the change that now behaves differently. Here it was replacing
`check_test_count.py`'s fault command with `pass` and reading the refusal, and it happened after the
push rather than before it. Run that case first.

## A pass is not a broken guard until the fault touched what the guard reads

Fleet note, kept here because FLEET-NOTES is not reachable from this lane's box: it belongs beside
"a crash is not a refusal". On 2 Jan 2027 `check_live.py`'s new self-test added a comment to the
head of the page and the guard passed it. That was the guard being right - `check_page.py` compares
claims, not bytes, and a comment is not a claim - so the break had to be a page cut to 60% of itself
before it proved anything. Taking that pass for a broken guard would have led to weakening a correct
check. When a planted fault passes, the first question is whether the fault touched what the guard
reads, not whether the guard can fail.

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

## A guard's self-test runs where the guard runs

A guard's `--self-test` is its own proof that it can still fail, and it goes quiet in two ways:
the break stops landing, or nobody runs it. Both happened here. `check_console_timings.py` broke
the console's speed sentence by replacing the literal "in 99 ms and a 1 MB page"; the sample was
re-measured at 89 ms on 2 Jan 2027, the replace matched nothing, the page came back unchanged and
the case was red from then on. `check_benchmark_numbers.py` did the same with a README matrix row
pinned to December's figures. Neither was noticed, because the gate ran the guards without
`--self-test`.

So `scripts/check_all.py` now calls every guard that takes `--self-test` with it, right after the
guard itself passes, and a red self-test fails the run and names the guard. Measured 2 Jan 2027:
49 self-tests, floor 49 in `scripts/check_all.json`. The full gate takes 44.3 s to 58.0 s on one quiet 1-vCPU box, median 53.2 s across three timed
runs of the same tree, of which the fault sweep is 13.7 s to 23.8 s and the network is 0.0 s to
0.0 s, because the guards that fetch are excluded from the ci profile and run nightly
(eval/gate-duration.json). So the ci profile, which is the gate without the sweep, is 30.6 s to
34.4 s. A fourth run was killed at 105 s with the sweep still going, which is why the sweep has its
own line and its own range rather than hiding inside the total.
`scripts/check_gate_duration.py` holds these sentences to that record.

4 of 63 timed guards swing more than 2x with a difference of at least 50 ms, ranked by the
difference: `check_test_count.py` 1.402 s, `check_test_parity.py` 1.262 s,
`check_published_embed.py` 0.369 s and `check_readme_numbers.py` 0.094 s. Ranking by ratio instead
would lead with the cheapest guards - check_test_count swings 19.7x between 0.025 s and 1.477 s, and
25 ms is below the noise floor of a shared box, so that row would say nothing about the guard. The
rule is both: more than 2x the median and at least 50 ms above it, ranked by the difference.
`check_gate_duration.py` recomputes the list from the per-guard numbers and refuses one that does
not match, so a guard that starts swinging appears at the next measurement.

The fault sweep left the ci profile on 2 Jan 2027. It plants a fault in every guard and runs each
one twice, which took 95 s against a gate of 44.3 s to 58.0 s without it: 73% of the worst run. It
is a proof about the harness rather than about the tree, so `check_all.json` excludes it from `ci`
with its route named, `nightly.yml` runs the full gate with no profile every night, and a landing
that touches a `scripts/check_*.py` or `scripts/guard_faults.json` runs it by hand. The gate now
prints `profile ci: 4 excluded, 61 run` or `profile full: every guard run`, so a green says which
one it was. `eval/gate-duration.json` keeps the two times apart in its `composition` block. Three things are not called and each says why where it is declared: `check_guards_fail.py`
plants every guard's fault, which is the sweep this run already makes; builders and renderers are
guards by their `--check` comparison and their other flags write (`render_figures.py --self-test`
rewrote `results/figures.json`, which the write check caught); and a guard that parses its own
arguments and prints "unknown argument" has no self-test to run.

Write a break that derives from the record it breaks. A self-test that replaces a literal is a
self-test with an expiry date, and the date is whenever the figure is next measured.

Two more were converted on 2 Jan 2027 and the measurement is worth keeping, because it is the
worse shape of the same fault. `check_scores.py --self-test` replaced the literal
`| facts.html | 100 | 100 | 100 | 100 | 0 |` with a 99. With that row moved to 97, as a fresh
Lighthouse run would move it, the replace matched nothing, the page came back unchanged, and the
case printed `ok   a wrong score was rejected` and exited 0: the mismatch it "caught" was the
table's own, already there before the break. A dead break that still reports ok is worse than one
that reports red, because nothing at all is asking to look. `check_comparison_table.py` had the
same literal for its chainfish cell and reported `the chainfish row is gone, so the break changed
nothing`, which is the honest failure.

Both now read the cell off the row as it stands and refuse if the row was not changed. Measured
with the same moved cells: the derived breaks still land (`12 of 29 where the record says 10 of
29`, `96 stated where the record says 97`) and the old code still reports what it reported.

`scripts/check_self_test_breaks_land.py` now reads every guard's self-test for that proof, so the
rule is checked rather than remembered: a `.replace(` that builds a broken document must be
followed within a few lines by a check that the document changed. Measured 2 Jan 2027: 13 planted
replaces across 7 guards, each proven; the eight that were not were given the check in the same
commit; the one exception is named with its reason (`check_console_verdict_parse.py` rewrites a
regex pattern, not a document). Its own fault is in `guard_faults.json`, and the sweep proves it:
60 of 64 guards fail when their fault is planted.

The four that are not faulted are named by the harness rather than left as a count, because a
guard whose planted fault does not fail it is either a guard that cannot detect the thing it
exists to detect or a guard that is not fault-injectable at all, and those are different findings:

* `check_guards_fail.py`, this harness: it does not fault itself. Its `--self-test` proves it
  reports an unproved guard and refuses a fault that changes nothing.
* `check_live.py` and `check_readme_render.py`: they need a third-party network, so
  `check_all.json` excludes them from the build and names their nightly route.

`check_live.py` cannot be faulted by the sweep without a deployment, so it proves its own two
refusals instead, in one `--self-test`: a page that disagrees with this checkout exits 1 and names
it, and a page that cannot be read exits 3 and claims nothing. Both in the same run, because the
distinction is the reason the case exists - a guard that reported 1 for a fetch that failed would
send a reader looking for a fault that is not there. A doctored page was tried first by adding a
comment to the head, and the guard passed it, correctly: check_page compares claims, not bytes.

`check_readme_render.py` gets the same treatment and it turned up a worse fault than a missing
fault. Its remote checks were skipped when the network was unavailable and the run still returned 0:
a README whose live link answered 500 on a Tuesday read green. It takes `--fixture` now
(`{url: status}`, 0 meaning no answer), its `--self-test` proves every cited link answering 404
exits 1 and every link unreachable exits 3 in one run, and a run that skipped a remote check
returns 3 with the count rather than a pass. Links that cannot be pointed at a fixture are declared
in `guard_faults.json` with their reason rather than treated as one all-or-nothing guard.

`check_served_files.py` used to be the third of those, and the one carrying a proof by hand rather
than by machine. It takes `--local <dir>` now: the same comparison, read from a directory instead
of fetched. So the sweep proves it like any other guard - the fault adds one byte to
`docs/index.html` in the throwaway copy and runs it with `--local docs`, and the guard exits 1 with
`SERVED: 1 of 54 path(s) in build.json are not served as the record describes`. Measured 2 Jan 2027:
2.3 s, and the census went from four guards not faulted to three.

The census's own proximity rule is checked too. Requiring a check "within a few lines" is
satisfied by accident, because the next case's check sits there. A break now has to be followed by
a comparison that names the variable the replace produced, and the guard's `--self-test` carries
three sources: one that proves its break landed, one with no check at all, and one whose only
nearby check names another variable. The last two must be refused.

## A fault sweep has three outcomes, and each has its own counter

`scripts/check_guards_fail.py` used to have one counter for everything that was not a proof, and one
floor over the sum. On 2 Jan 2027 that hid two different facts. A fault whose text had expired
(premise gone) landed in the same list as a guard that did not catch its fault, and the floor
absorbed it; and one number for the whole sweep, 240 s per subprocess, meant a guard that hung
stalled the run for four minutes and the run died as a whole without saying which one.

Three outcomes now, counted apart:

* **the fault could not be planted** - every premise is checked against this tree before a copy is
  made, and a missing one prints `FAIL premise ...` and fails the run whatever the floor says.
* **the guard did not catch it** - the fault landed and the guard still exited 0. This is the one
  the floor is for.
* **the guard did not answer** - it exceeded its own bound, is named with that bound, and the sweep
  carries on. Any of these makes the run exit 3 (cannot decide) rather than 1, because a slow box
  is not a wrong tree, and the floor is applied to proved plus did-not-answer so a slow box cannot
  read as a fault that has been removed.

The bound is derived rather than chosen: twenty times that guard's median from
`eval/gate-duration.json`, never below 30 s, never above the old 240 s. Measured 2 Jan 2027: the
slowest guard in the record takes 23.8 s and most take under 2 s, so a guard that used to be given
240 s is now given 30 s, and the whole sweep is bounded by the sum of its guards rather than by
65 times the worst case. `CHAINFISH_FAULT_TIMEOUT` overrides the bound, which is how the hang path
is proved: at 0.05 s the sweep reports 22 guards that did not answer, names each with its bound,
and exits 3.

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

**This is why `check_all` takes 65 seconds and not 23** (measured 2026-12-30 at 42 guards; it
grows with the guard count, which is rule 5 below). The cost is deliberate and it is the right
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

## The twelve-lane rules, and which of them are closed here

Eight rules came out of twelve hours of every lane finding the same faults from different ends.
This is where each one stands in this repository, so the next person does not have to guess.

1. **A declaration is a claim.** Closed: every `skip` in `scripts/guard_faults.json` carries
   either `is_self` or a `verify` block naming a file and the strings its reason rests on, and
   `check_guards_fail.py` fails the run when a skip has no verifier or when its strings are not
   in the file. A reason nobody checks is how a guard stops being proved while the output still
   reads as honest.
2. **A crash is not a verdict.** Closed: the harness rejects a non-zero exit that carries a
   traceback, and requires output in the guard's own words.
3. **Never read `$?` after a pipe.** No repository exposure - `check_all.py` reads
   `returncode` directly. It was a habit in shell calls made while working on this repository,
   and every guard run here is read from a redirected file with `rc=$?` after a plain command.
   `scripts/push.sh` closes the same hole where it matters most: it proves the credential with
   a dry-run push *before* the commit, pushes, and then reads the sha back from origin instead
   of trusting an exit status. A push that fails after a commit leaves a real commit on disk
   that is not on origin, which is the one state this repository's rules say must never exist.
   A read is not a proof either: this repository is public, so `git ls-remote` succeeds with no
   credential at all and would pass a broken token.
   And a line that is always red teaches a lane to ignore it: `check_guards_fail.py --only`
   used to apply the whole-set floor, so every single-guard run came back failing and the one
   line worth reading was the one nobody would read. `--only` does not apply the floor now;
   the floor is about the set.
   The same family, from the other end: a backtick inside a double-quoted `-m` is command
   substitution in your own shell, not text. A commit message that quoted a command lost the
   command and ran it instead - `git clone --depth 1` printed its usage into the commit and left
   the sentence with a hole in it (92336cf). Write messages with single quotes or a heredoc.
4. **A mutation must land inside the subject.** Closed: a fault names its file and its exact
   text, refuses a text that occurs more than once, and proves the sha256 changed. Two guards
   read HEAD rather than the worktree, so their faults are commits.
5. **A structure sized for a growing set stops working.** Open, and named: `check_all` runs
   every guard twice, and its runtime grows with the guard count. That cost is deliberate while
   the set is small and will need a different shape - sharding, or a clean pass shared across
   the run - when a lane starts waiting on it. Measured 2026-12-31, before guessing at the
   shape: the 46 guards that run without the harness cost 24.7s together, and two of them -
   `check_test_count` at 6.6s and `check_test_parity` at 7.4s - were 14.0s of it, both because
   they ran the whole suite to learn how many tests it collects. They collect it now (the
   loader CI uses, `countTestCases`, no test body run): 0.15s and 0.56s, the same count, and the
   whole gate went 37s to 26s on this machine. The doubling itself stays: a guard run clean and
   then run against its fault is what a proof costs, and the seconds per guard are printed so
   the next slow one is named rather than guessed at.
6. **`git status` can lie after a rollback.** Closed: the harness restores by comparing the
   bytes of every file it touched and copies the lane's own edits back from the real tree, after
   watching the copy's status call a modified file clean.
7. **A comment that states a number rots.** Partly: the measurements in these documents are
   dated where they are stated, and the ones in code are dated as that code is touched.
8. **A probe that is wrong looks exactly like a product that is broken.** Closed in practice: a
   probe that had not started served a 404, and the 404 read as "the pack does not scroll".
   Every browser probe here now checks the HTTP status before it measures anything.
9. **A check that lists what differs from HEAD cannot see a file that is not in HEAD.** Closed:
   `check_staged.py` asked `git diff HEAD --name-only`, so two brand-new files read as "the tree
   matches HEAD, so there is nothing to check and nothing to commit" - the strong sentence,
   printed over a gap, in a repository that then shipped a changelog describing a module and a
   test it did not carry. Untracked files are asked for separately now (`git ls-files --others
   --exclude-standard`), `--intends-all` names each one and refuses, the repo-wide sweep names
   them without refusing, and `tests/test_staged.py` holds the four cases.
10. **A rewrite erases commits that are pinned - another repository's and this one's.** Not a
   chainfish defect, a fleet one, and it has two halves. Two lanes rewrote history, the erased
   shas were pinned elsewhere, and every downstream clone reported those figures unverifiable:
   three jobs red from one erased sha, with nothing wrong in the pages. The other half is a
   repository pinning its own commits - a figures file, a document, a served page - which breaks
   the same way and is easier to miss, because the pin and the rewrite live in the same history.
   After a rewrite, search every repository for the erased shas, including the one you rewrote,
   and re-read each number at the new commit rather than assuming it survived. This repository's
   own record, checked 2026-12-31: 265 commits, linear, no merges, and every commit named in this
   document resolves (`92336cf`, `9113a89`, `baf5eea`).
11. **On a network volume, `git status` and `git add` can both be wrong about the same file.**
   Not the object store - the index. Files differed from HEAD by blob hash while `git status`
   reported some of them and `git add` staged some of them, and `git fsck` was clean throughout.
   `git hash-object` compared against `git ls-tree HEAD` is what sees it. Here: commits are made
   from a clone on local disk, and `check_staged.py` compares blob hashes rather than reading the
   status output at all.

12. **Four exit codes, and 2 belongs to argparse.** 0 verified, 1 wrong and named, 2 usage
   error from argparse and from nothing else, 3 cannot decide - no network, no credential, an
   absent object, a page that would not fetch, a fixture that is not there. A script that
   invents 2 for "could not fetch" collides with the one code every caller already reads as "I
   invoked this wrong", and a caller that retries on "anything not 0 or 1" breaks the first
   time a usage error appears. `check_live.py` printed "unverified: ..." and exited 0, which is
   the same fault in the other direction: a comparison that could not be made read as a
   comparison that agreed. It exits 3 now, and `check_all` prints a 3 as "undecided" while
   still failing the gate - so a lagging deploy is visible as a thing to look at, not as a
   pass and not as a page that is wrong.
   The same distinction has to hold one level up: **an aggregate inherits the codes of what it
   aggregates, and must not flatten 3 into 1.** `check_all` counts an undecided guard apart from
   a failure, prints "N undecided, M passed, K failed", and exits 3 when nothing actually failed
   and something could not be decided - 1 wins when both happen, because a known fault outranks
   an unknown one. Without that, a full local gate is red for a minute after every push, and a
   line that is red for a boring reason is how a real failure gets waved through.

## Run it where it will be read, not where it was written

A check that passed in the session it was written has not been checked. It has to run at the
new HEAD, in a fresh checkout, because that is the only state a reader ever sees.

The build stamp is the worked example, and the answer to it is a naming problem rather than an
ordering rule. A file cannot contain the commit that contains it, so a stamp that tried to name
its own commit could never be true. The field is `generated_from_commit`, and it means the commit
whose tree these pages were generated from: the commit the record lands on top of, one behind the
commit that carries it, by construction. With that meaning a page change and its stamp land in
one commit, the check asserts what it can actually assert - the page hashes to the published hash,
and the name is exactly the commit before the newest real change to a published file - and the
intermediate commit that used to fail `build_stamp` does not exist to fail. What is accepted is
that one position and nothing older; a stamp-only commit, which would name a commit with no page
change behind it, is refused by the same rule.

The same shape covers two more from the fleet: a guard run in `--write` mode says nothing about
its `--check` mode, and a test that compares a recorded value against one computed now agrees
only before the commit that writes it.

The same rule reached a place nobody had run. `check_headings.py`, `check_svg_bounds.py` and
`check_theme_control.py` named each page they were handed with a bare `os.path.relpath(path, ROOT)`.
Their self-tests hand them a file in a temp directory, and on Windows a temp directory is on `C:`
while the checkout is on `D:`, so `relpath` raised `ValueError: path is on mount 'C:', start on
mount 'D:'` and the self-test could not run at all. Three guards, one Windows job, the first time
anything ran them there. They name a file with a helper that falls back to the basename when the
two paths are on different mounts, and `tests/test_page_names.py` holds the fallback measured on a
machine where the mounts are the same, by making `relpath` raise.

## A record has to say what it measured

eval/engine-parity.json is the evidence behind the console's claim that its verdict is one this
repository measured. Its rows said 5 of 5 and nothing else: no engine, no page, no date that
anything compared. It was five days old, the engine had changed many times underneath it, and the
guard could not tell - so the page was quoting a measurement of a tool that no longer existed.

The record now carries a fingerprint of the engine the page loads (docs/engine/chainfish/*.py, by
name) and of docs/console.html, and the guard refuses a record whose fingerprint is not the current
one, naming both. The planted fault edits one byte of the engine copy, which is exactly what
happens every time the package is synced. The same shape as the build stamp: a record is a claim
about a specific artefact, and an artefact that changes invalidates the claim rather than
inheriting it.

## A page that reads the tool's text is coupled to it

The console promotes a visitor's own verdict by matching the tool's printed summary with a
regular expression. That makes the printed format an interface between two files, and nothing
checked it. When the summary began indenting its labels by two spaces, the page's pattern -
anchored to a "verdict" at column zero - stopped matching, so `showVerdict` hid the panel instead
of filling it: the reader's own score appeared only inside the terminal transcript, under a larger
"published verdict MALICIOUS 100/100" for a different page. The panel kept the demo's numbers in
the DOM the whole time, which is why nothing looked broken.

`scripts/check_console_verdict_parse.py` runs the command line, takes the patterns the page
actually carries, and requires them to match; its self-test requires a column-zero pattern to be
refused against the indented summary. The wider rule: when one artefact parses another's text,
that format is an interface, and an interface nobody exercises is one that breaks quietly. The
verdict that gets promoted is the reader's own, labelled "your verdict" and carrying the input it
came from and whether a page address was used, so promoting it does not promote a bare number.

## Measure the smallest phone, and know what you are counting

The overflow measurement ran at 1440, 1100, 390 and 360 - never at 320, the width of the smallest
phone still in use. At 320 two pages were wrong: the sample report carried 35px of content past the
viewport because its key/value grid let one unbreakable URL widen the column, and the landing page
pushed a column header 20px past the edge. Both were fixed, and 320 is now a measured width in the
record the guard reads.

The same run taught the other half. On the landing page the only remaining "element past the edge"
was a table's last column header - invisible, because below 640px a stacked table hides its header
row with clip and a 1px box so a screen reader still reads the column names. That box has a layout
position, so the probe counted it. It now skips an element that is clipped, hidden or display:none,
or whose ancestor is, and anything inside a `<pre>` that is counted separately. Correcting a
measurement and fixing a page are different acts, and a red that names something a reader cannot
see is the measurement's fault.

## Contained is not readable

The evidence table has six columns. At 390px they shared the width down to about five characters
each: "requests/re sponse record for https://exa mple.co m". Nothing overflowed, so every rule this
repository had was satisfied, and the cell was still unreadable. The findings table had already
answered that shape below 720px - each finding becomes a block with its fields labelled - and the
evidence table, the credential table and the sender hops table had not.

All three now carry `class="evidence"` and a `data-l` label on every cell, and the same block
layout applies to them at that width: one artefact per block, "SHA-256: ...", "Bytes: ...", "Where
from: ...". `scripts/check_report_dom.py` refuses a table that has a header row and a cell without a
`data-l` label, because that cell would stack as an unlabelled value; its self-test includes that
break. Named by the user reading a phone render on 2026-12-31, which is the check no guard could
have made: the measurement said the page did not overflow, and the page was right and the reading
was wrong.

## Absence is not a value

A finding can carry no evidence: a page that asks for nothing has no harvesting context to point
at. The evidence formatter printed that absence as data - `None · None… · None offset None` - so a
reader saw four missing values wearing the shape of a pointer, and an ellipsis on a hash that does
not exist, which reads as a value that was cut off. In a report whose argument is that everything
can be checked, printing a truncation mark on nothing is the worst thing to print. It now says "no
evidence recorded for this finding", and the command line says "no evidence recorded" in the place
where it used to print `- @-`.

`scripts/check_report_dom.py` builds a report from the sample that produces such a finding and
requires the report to say so and to contain no `None ·`, `offset None` or `>None<` anywhere in its
visible text. Found 2026-12-31 in a report built from a fetched page, where the one finding was
exactly this case and the pack had never been read by a person.

## A machine-readable answer and a status are the same answer

`analyze` and `fingerprints` took `--json` and `verify` did not, so a script that wanted the
tool's verdict as JSON had to scrape the human transcript for the one command that answers "is
this pack still intact". Found on 2026-12-31 by running the three commands the way a script would.

The flag is the small half. The half that matters is that the object and the exit code agree: a
tampered pack must exit 1 and carry `"ok": false`, an intact one must exit 0 and carry
`"ok": true`. A version that printed the object and always exited 0 reads as a pass to every
caller that checks the status, which is most of them. `scripts/check_cli_json.py` runs all three
commands, parses their stdout, tampers one byte of a pack and requires both answers to change
together - and its planted fault is exactly that disagreement.

## A summary laid out for a terminal is laid out for the terminal it is in

The command line printed its summary at fixed column widths and its free text unbounded. On this
repository's own sample page the worst line was 116 characters: the collector line, and the
sentence explaining why a finding matters. An 80-column terminal then breaks those lines wherever
it likes, usually inside the aligned columns, so a stranger's first run looks like a tool that
cannot lay out its own output.

`_width()` reads COLUMNS first and the terminal's own answer second, then holds the result to
40..120, and every value printed beside a label wraps under itself rather than under the label. A
path that does not fit its room is elided from the left, `…/case/verify.txt`, because the last
components name the file and the first ones name a directory the reader already knows; cutting the
right-hand end would hide the part that identifies it, and breaking mid-component reads as a typo.
Below sixteen characters of room there is nothing worth showing, so the path gets a line of its own
instead.

`scripts/check_cli_width.py` runs analyze, verify and fingerprints at 80, 60 and 40 columns and
fails on any line wider than the width it was given - 476 lines examined today, widest 80. The
fault it exists for is the clamp returning a fixed width, which is what the code did before.

The guard's fixture is part of what it measures, and the first version got that wrong: it built its
case under the platform's temp directory, macOS handed it a 69-character `/var/folders/...` path
before the fixture named anything, and the guard went red on macOS and Windows for a reason that had
nothing to do with the layout. The fixture now lives under `/tmp` where that exists, the guard fails
outright if its own fixture path is longer than 60 characters, and it builds one path over 80
characters on every platform and requires the verdict line to keep its tail and be elided - so the
elision is proved on Linux rather than only where the platform happens to produce a long path. A
guard that fails for the wrong reason is one people learn to ignore, and the fix for a red like that
is both: correct the fixture, and answer the complaint it made.

## A name is not an address, and a tag is not a commit

Two defects from the fleet audit on 2026-12-31, neither of which this repository had, and neither
of which anything here would have caught.

The first: a lane constructed `samrudh@users.noreply.github.com` from his first name and committed
under it four times. That address belongs to a different, real person (github.com/samrudh, in
Pune), so the forge credited the commits to a stranger and the repository's contributor list now
names two people. An address is never derived from a name, however plausible the pattern looks.
His is `samrudhdwivedula12@gmail.com`; the noreply form, if it is ever needed, is read from the
account (`samrudh2006@users.noreply.github.com`) and not typed. This repository requires the exact
address on every commit, so a derived one fails here, which is the point.

The second: a commit message can credit someone the commit identity does not. Twenty-two commits
on another repository carry `Co-Authored-By: Claude <noreply@anthropic.com>`. A trailer is not a
contributor as far as the forge's contributor list is concerned, so nothing on the site shows it;
`git log` does. And an annotated tag has a tagger identity of its own, separate from the commit it
points at: one repository's v0.1.0 tag was made by "Instinct Agent <agent@instinct.com>" while the
commit under it was clean.

`scripts/check_commit_hygiene.py` reads every commit message for a co-author trailer of any kind
and every tag's tagger, and its `--self-test` builds a throwaway repository, makes both faults and
requires them refused. Before a push, `git log --format='%an <%ae> | %cn <%ce>'` over the range is
the one command that shows what the forge will show. The committer field matters as much as the
author: the forge reads the author for its contributor list and the committer for what it says
about who wrote the object.

## Wrap the open and the close with the same rule

The case report wraps every table in its own scroll container after the body is built, because a
six-column evidence table is about 640px wide and the pack is read on a phone. The wrapping was a
string replace on the bare open tag, `<table>`, paired with a replace on every close, `</table>`.
The findings table is written as `<table class="findings">`, so its close was wrapped and its open
was not. One spare `</div>` closed `.wrap` a section early, and everything after the findings
table - the credential table, the indicators, the evidence table, the limits - rendered outside the
page container: at 1440px the container starts at x=200 and those headings sat at x=0. It was in
every case pack, including the ones built in the browser, and nothing went red, because the page
still had content and the pack still opened.

Found 2026-12-31 by opening a downloaded pack as a page instead of reading its text. The rule is
that a transform pairing an open with a close has to match both by the same pattern: if the open
matches only the bare tag, the first element that carries an attribute takes the close without the
open. `scripts/check_report_dom.py` builds a real report and walks its div tags, requiring that the
container is never closed before the document ends and that no heading sits outside it. A count of
opens against closes is not enough on its own: a page can stay balanced and still put a heading in
the wrong box.

## Prove the gate can refuse

A gate nobody has seen refuse is a gate nobody knows works, and the commonest way to get one is to
write the checks, watch them pass on a good tree, and never plant a fault. `scripts/land.py` is this
lane's landing gate: it runs `scripts/check_all.py` with `--failed-file` and `--undecided-file`, so
the guard names arrive as data rather than as prose to be parsed, and it refuses on any failure, on
any guard that could not decide, on a generator whose `--check` is stale, and on a `land_skip.json`
entry that names a guard which is not in the tree.

`scripts/land_selftest.py` plants the faults and removes them in a `finally`, then passes `--dry-run`
so nothing is pushed. Two things it learned the hard way on 2027-01-01. First, a red suite has to be
planted by changing a value inside an existing test, not by adding a test file: a new file moves the
test count, the count guards fail first, and the gate refuses naming them, which is a correct refusal
that proves the wrong half. Second, a selftest that has only ever passed proves nothing either, so it
was run once against a stub gate that exits 0 - five named failures, exit 1 - before its pass was
believed.

Cannot-decide is a refusal here. A guard that exits 3 stops the landing exactly as a failing guard
does, unless it is named in `scripts/land_skip.json` with the reason it cannot pass before a commit
exists. The three deferrals there are the index reader, the fault harness and the live-site
comparison, and the gate refuses a skip entry that no longer names a guard in the tree, so the file
cannot outlive what it excuses.

Every script offering `--write` is declared in `scripts/land.json` under `generators` with either its
`--check` command or the reason it cannot be checked offline. That is the checkable form: five
scripts offer `--write`, and a sixth added without an entry is a gap a reader can find with
`grep -ln -- '--write' scripts/*.py`.

## The build record is one spelling, the record lands alone, and the page has to meet it

`docs/build.json` carries `commit`, `generated` and `files`: the full sha of the commit whose files
the record describes, the UTC moment it was written, and every served path mapped to the sha256 of
its bytes. The field was `generated_from_commit` until 2027-01-01. Nine of sixteen tools the hub
lists named a commit and six different keys were in use for it, which is the kind of drift that
costs nothing today and costs everything the moment one job reads them all; the standard is
soc-suite `docs/land-gate-handoff.md` at 54ba4f7, and this lane owed the rename.

The position is the part that took three attempts. The hub's test is a relationship between two
commits: the diff between the commit the record names and the deployed head is the record file and
nothing else. So a landing is two commits - the change, then the record naming it - and only that
shape passes. Three shapes were tried here and two of them failed the test:

* the change and the record in one commit (this lane's form until 2027-01-01): the diff carries the
  page as well as the record, so the record describes files that were never served;
* the record naming "the last commit that changed a page": on a landing that changes a page that
  names a commit two changes back, and the diff carries the page in between;
* the record naming its parent, landing alone on top of it: the shape that passes.

`scripts/build_stamp.py --check` applies that diff test rather than an adjective. While a change is
uncommitted the record is stale by construction and the check says so ("stale by design") - that is
the only state where a stale record is not a fault, and it is what lets the landing gate run on the
change commit. At the tip, with nothing uncommitted, the diff rule is the whole answer, so a record
rewritten over a clean tree and naming an older commit is refused.

The `<meta name="build">` tag is gone, and it was the reason the record could not land alone: every
rewrite of the record rewrote the tag, so the record commit's diff always contained the page. The
rendered line in the footer, read from the record by `docs/build.js`, says the same thing to a
reader and does not have to move with it.

The record being right is not the page being right. `docs/build.js` renders "build <short>
generated <when>, <n> files hashed" from that record at load, and `tools/build_reader_check.js`
loads it against a stub DOM with `fetch` serving this checkout's own files: it fails on a rendered
`undefined`, `NaN` or `[object Object]`, on a page that never shows the sha, on a line that is not
the standard shape, and on a script that threw. It runs in CI after the record is written, because
the writer and the reader agreeing on a key name is not a thing either of them can see - `ganana`
served `build  generated undefined, undefined files hashed` for its first hour with every other
check green.

One more thing worth writing down: this was the fourth lane to discover the standard's precise form
by landing against it rather than by reading it. That is an argument for the hand-off stating the
two-commit form explicitly, and against any rule phrased as an adjective - "stale", "clean" - when
what is being tested is a relationship between two commits.

## Prove the gate can refuse

A gate nobody has seen refuse is a gate nobody knows works, and the commonest way to get one is to
write the checks, watch them pass on a good tree, and never plant a fault. `scripts/land.py` is this
lane's landing gate: it runs `scripts/check_all.py` with `--failed-file` and `--undecided-file`, so
the guard names arrive as data rather than as prose to be parsed, and it refuses on any failure, on
any guard that could not decide, on a generator whose `--check` is stale, and on a `land_skip.json`
entry that names a guard which is not in the tree.

`scripts/land_selftest.py` plants the faults and removes them in a `finally`, then passes `--dry-run`
so nothing is pushed. Two things it learned the hard way on 2027-01-01. First, a red suite has to be
planted by changing a value inside an existing test, not by adding a test file: a new file moves the
test count, the count guards fail first, and the gate refuses naming them, which is a correct refusal
that proves the wrong half. Second, a selftest that has only ever passed proves nothing either, so it
was run once against a stub gate that exits 0 - five named failures, exit 1 - before its pass was
believed.

Cannot-decide is a refusal here. A guard that exits 3 stops the landing exactly as a failing guard
does, unless it is named in `scripts/land_skip.json` with the reason it cannot pass before a commit
exists. The three deferrals there are the index reader, the fault harness and the live-site
comparison, and the gate refuses a skip entry that no longer names a guard in the tree, so the file
cannot outlive what it excuses.

Every script offering `--write` is declared in `scripts/land.json` under `generators` with either its
`--check` command or the reason it cannot be checked offline. That is the checkable form: five
scripts offer `--write`, and a sixth added without an entry is a gap a reader can find with
`grep -ln -- '--write' scripts/*.py`.

## The build record is one spelling, and the page has to meet it

`docs/build.json` carries `commit`, `generated` and `files`: the full sha of the commit whose tree
these pages were generated from, the UTC moment the record was written, and every served path
mapped to the sha256 of its bytes. The field was `generated_from_commit` until 2027-01-01. Nine of
sixteen tools the hub lists named a commit and six different keys were in use for it, which is the
kind of drift that costs nothing today and costs everything the moment one job reads them all; the
standard is soc-suite `docs/land-gate-handoff.md` at 54ba4f7, and this lane is one of the two that
owed the rename. `scripts/build_stamp.py --check` refuses the old name, a `commit` that is not 40
hex, a `generated` that is not UTC ISO-8601, and a `files` map that lists a subset of what serves -
a subset is a claim about the files the writer chose.

The record being right is not the page being right. `docs/build.js` renders "build <short>
generated <when>, <n> files hashed" from that record at load, and `tools/build_reader_check.js`
loads it against a stub DOM with `fetch` serving this checkout's own files: it fails on a rendered
`undefined`, `NaN` or `[object Object]`, on a page that never shows the sha, on a line that is not
the standard shape, and on a script that threw. It runs in CI after the record is written, because
the writer and the reader agreeing on a key name is not a thing either of them can see - `ganana`
served `build  generated undefined, undefined files hashed` for its first hour with every other
check green.

One position had to be made explicit. The record is written before the landing commit exists, so
before the landing it names HEAD; after the landing it names the parent of the newest published
change. `--check` accepts the first only while the tree carries a page change the record is
stamping, so a stamp rewritten over a clean tree - the stamp-only commit - is still refused.

One more thing the record's `commit` field means, settled 2027-01-01 when the hub read this lane's
record as one behind its deploy: the record names the commit whose files it describes, and that is
the commit before the landing, because the only difference between the two is the record itself. A
hub comparing the field to the deployed commit should accept an ancestor whose only difference from
it is the record file, which keeps a stale record detectable - one naming a commit two page changes
back fails that test - and does not make every landing look wrong.

And the landing is not amended afterwards. An amend after a push puts on main a sha that no gate
judged, which is the fault the branch-and-CI path exists to prevent; trading a documented
one-behind position for an unjudged sha is the wrong direction. The position is written down here so
the next run does not rediscover it and quietly work around it.

## What a guard does not do

A guard proves the named check exists and runs. It does not prove the check asserts the right
thing, and a mapping that names a test proves the test exists, not that it holds the claim. That
is a human read of the assertion, and it should be said out loud rather than implied.

## A label where a value belongs is worse than a blank

The console's verdict card prints what the run was given: the input, the address it was served
from, the runtime. On 2 Jan 2027 both stranger-path screenshots showed the same field:

    ADDRESS
    with the page address

The address had reached the engine - the terminal block underneath printed
`--page-url https://login-microsoft365.example/` - and the card's own template string had never
been substituted. A blank field reads as a gap the reader can see. A phrase in that slot reads as
a fact, and nothing on the page says otherwise.

`scripts/check_console_card.py` now reads the page for the class rather than that string: none of
the three placeholder phrases may appear anywhere in it, every `address:` handed to `showVerdict`
must be an expression rather than a quoted phrase (a literal there is the bug's shape whatever
words it uses), and the slot has to escape the value, because the value is now a URL the visitor
typed. Its fault in `scripts/guard_faults.json` puts the phrase back and requires the refusal.

## What was measured here and deliberately left alone

The console has no CSS grid and no WebGL: `grep -c` over `docs/console.html` returns 0 for
`grid-template-columns`, 0 for `canvas` and 0 for `webgl`. It is a flex layout with a paste box and
a terminal block. The span-12-inside-`minmax(0,1fr)` track hazard and the track-count-at-390
reading therefore do not apply to it, and no grid was added to make them apply. Measured at a
390x844 viewport with a mobile user agent on 2 Jan 2027: the verdict card, the case-pack download
link and the terminal block all sit inside the viewport, nothing overflows.

## The stranger's path is a step with a name, and it leaves a record

Static checks over a page cannot see a value of the wrong type at run time. On 2 Jan 2027 the
console's verdict card was handed a boolean where the address belongs; `scripts/check_console_card.py`
passed, `grep` passed, the unit tests passed, and the live page answered a visitor with the
published result and a TypeError for four minutes.

So the landing path now has a named step for the console: `eval/console_visit.py` opens
`docs/console.html` in Chrome at 390x844 with a mobile user agent, pastes a page, types the address
it was served from, presses **Analyse this page**, and reads the verdict card off the rendered page.
It writes `eval/console-visit.json` with the console's sha256, the card's rows, the layout width,
and `measured_by`.

`scripts/check_console_visit.py` is the guard that makes that record load-bearing: it refuses when
the record was made against different bytes than the page in the tree. A console edit therefore has
to be walked again, by a run and not by an assumption, and a reader can tell which it was - the
record either names the current page or the guard says it does not. It is cheap enough for every
gate because it reads the record; only the visit itself needs Chrome and the CDN.

The rule, in one line: a claim about what a page does for a person is measured by driving the page,
and the measurement is stored where the next change will trip over it.

## A claim about installing is measured by installing it

The bar this repository is held to says a stranger clones it, installs it and runs it from a
terminal. That sentence sat on the page for a year with nothing behind it: every published number
came from running the checkout in place, which is a different thing from installing the package.

`eval/package_install.py` measures it the way a stranger would meet it - `git archive HEAD` (the
committed tree, not the working copy), a fresh `venv`, `pip install .` into it, then the entry
point run from a third directory that is neither the checkout nor the package. It records the
version, the entry point, the install time, the verdict and score, whether they match the command
line's row in `eval/engine-parity.json`, and every path the run wrote outside the virtual
environment (the case directory it leaves in the caller's directory is named there rather than
hidden).

`scripts/check_package_install.py` reads that record and refuses when the package has moved since:
a version bump, a renamed console script, or a change to the command line's answer for the sample
all invalidate it. Measured on 2 Jan 2027: chainfish 1.0.0 installed from the committed tree in
2.55 s, and answered WEAK-SIGNAL 29/100 in 0.07 s from an unrelated directory - the same verdict
and score the command line gives for the same page.

## A fault that pins a rendered value has an expiry date

The console-timings fault used to edit the page's literal `in 99 ms`. On 2 Jan 2027 the timing was
re-measured and the page began to say `in 89 ms`, so the fault no longer landed - and a fault that
does not land exactly once cannot say what it broke. The same shape was sitting in the
package-install fault, pinned to `version = "1.0.0"`, waiting for the first version bump.

Both now derive their mutation from the record the guard compares against: the timings fault reads
`eval/timing-browser.json`, takes the sample's warm median, and writes that number plus nine into
the page; the package-install fault reads the version in `eval/package-install.json` and writes it
with `-planted` appended. Re-measuring or bumping the version leaves both faults landing, which is
the property that matters - the fault's job is to prove the guard catches a wrong value, not to
remember which value was wrong today.

Where a literal is genuinely stable - a code path, a page title - a literal fault is fine. Where
the value is a measurement or a release number, derive it.

## A long test night that dies with "Too many links"

A test run that fails with `cannot create directory '/tmp/...': Too many links`, or any `mkdtemp`
error in that shape, is /tmp exhaustion and not the change under test: enough directories were
created and never removed that the next command cannot start at all. The suite avoids it by making
one temporary root per run (`tests/temp_root.py`, `_RUN_ROOT`) and one numbered directory per case
under it, removed once when the process exits - so a case that calls `tempfile.mkdtemp()` directly
is the thing to fix, not the machine.

## The four guards that are not proved to fail, and why

`check_guards_fail.py` prints "57 of 61 guards proved to fail", and the question a reader should
ask is what the other four are. They are named here rather than left as arithmetic.

| guard | why it has no planted fault |
| --- | --- |
| `scripts/check_guards_fail.py` | it is the harness. Faulting itself would be it proving itself; its `--self-test` is what covers it - it proves the harness reports an unproved guard and refuses a fault that changes nothing. |
| `scripts/check_live.py` | it fetches the deployed site over the network. `check_all.json` excludes it from the build for that reason and names its nightly route; a fault would have to break the live site to be observable, which is not a fault, it is an outage. |
| `scripts/check_readme_render.py` | it HEADs every URL the README cites, so it depends on third-party hosts staying up. Same exclusion, same nightly route. |
| `scripts/check_served_files.py` | it fetches every path in the served build record. Its refusal is proved by hand instead of by the harness: a doctored copy served locally gives exit 1 naming the changed byte and the missing file, and a base with no record gives exit 3. |

Three of the four cannot be faulted inside a build because they need the network or a deployment;
the fourth is the harness. That is the whole reason the count is 57 and not 61, and a new guard
added to that list needs a row here saying why it cannot be faulted.

## A landing of N commits has N-1 commits that cannot be green

The two-commit landing - the change, then `docs/build.json` alone on top of it - means the change
commit is red at the record step by construction: its record still names the previous landing, so
`build_stamp` refuses it. Measured on 2 Jan 2027 at b683f24, the sweep's change commit on its own:
tests red, `pages` cancelled, and the only failing guard `build_stamp` with "the record names
ad3c74e35 and the tree differs from it by 4 file(s)". Nothing the change touched was implicated.
keyhawk's sweep commit failed the same step the same night, and its lane nearly reported it as a
defect.

Two rules follow, and they are the same rule seen from both ends:

* **Never leave a landing stopped between the change and its record.** A lane that stops there has
  published a commit that cannot be green, and the next person to read the branch finds a red that
  looks like a defect in the change.
* **A red at the record step on a middle commit is a question about the record, not the change.**
  Before touching anything, look above the failing sha: if the record landed there, the red is the
  landing's shape and there is nothing to fix. If it did not, the landing is incomplete - and then
  the fix is the record, not the change.

The way to answer it without reasoning about it: check the failing sha out in a worktree and run
the gate there. That names the guard and the files, which is what turned this from a suspicion into
a sentence on 2 Jan.

## A pair that exists somewhere is not a figure in the right place

The README and the landing page both state dated sequences - the 2026-12-24 login figures at four
thresholds, and the 2026-12-29 refetch at the same four. Both guards checked those figures as
members of the set of pairs the eval produces, and that is not the same question. Measured on
2 Jan 2027: reordering the four December figures passed both guards, and writing `11 of 36` where
the refetch records `10 of 36` passed as well, because 11 of 36 is a real figure in this repository
- it is chainfish's own count on login pages with a page URL.

Both sentences are now read as sequences, in threshold order, against the record that owns each
one: `eval/december-corpus.json` for the December figures and `eval/thresholds-refetch.json` for
the refetch. A substitution or a reorder now names the band and both numbers.

The general shape, which this file already stated for the threshold table: a set of (count, total)
pairs answers "does this number exist", and a sentence that ties a number to a band, a date or a
corpus is asking "is this the number for that band". Where a figure has an owner, check it against
the owner rather than against the set.

## Report the sha with the ref you read it from

Twice on 2 Jan 2027 this lane reported a head that was no longer the tip: a5b280e was superseded by
a sweep landing, and fd67cf1 by a mistaken push of the fleet canonical `scripts/push.sh` and its
revert. Both times the green was real and both times the sentence "the head is X" had expired
before it was read.

"ef4a407, read from `git ls-remote origin/main`" is a claim a reader can check in one command.
"head is fd67cf1" is a claim that silently expires, and the lane that made it looks careless even
when its work was right. So: name the sha, name the ref it came from, and name the time. It costs
six words and it is the difference between a report and a guess.

The same applies to anything a guard compares against a remote: `check_live` prints the deployment
record's sha beside this checkout's, and when they differ it says so and still confirms whether the
bytes match. That is the shape - both halves, no hiding - rather than a single word like "green".

## When this clone's object store goes bad, heal it and require fsck clean before committing

Twice on 2 Jan 2027, in this sandbox, a landing died at the record step with
`fatal: loose object <sha> ... is corrupt`. The commit before it had succeeded, so the tree was
fine and the failure looked like a git problem rather than a corruption - which it was, and which
means the next command is not "try again".

The order that works:

1. Delete the corrupt object file named in the message, under `.git/objects/<xx>/<rest>`.
2. Run `git fsck --no-progress`. It will usually now report `broken link from tree <a> to tree <b>`
   and `missing tree <b>`: deleting the corrupt copy removed the only local copy of something a
   tree still points at.
3. Heal from the remote, which is authoritative: `git clone --bare <origin> /tmp/heal`, then copy
   the `.pack` and `.idx` from `/tmp/heal/objects/pack/` into `.git/objects/pack/`.
4. Run `git fsck --no-progress` again and **require it clean** - no broken links, no missing
   objects. Dangling blobs are normal and are not a problem.
5. Only then rebuild the record and commit.

The rule is step 4: heal, fsck, commit - never commit on the assumption that the heal worked. A
record written over a half-healed store is the one kind of damage this repository cannot detect
later, because the record is what everything else is checked against.

Two lanes hit this in one night, which is why it is written down rather than remembered.
