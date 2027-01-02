# Every copy of a number is a claim

This is a fleet note, written in chainfish because chainfish is where the last two instances were
measured. It is not about one repository. It is about a failure that produced five separate
findings in a single night, in three different repositories, and each one looked like a different
bug until they were written down together.

## The rule

A number in a sentence is a claim about the record that produced it. A copy of that number is a
second claim, and nothing keeps the two in step unless something checks the copy against the
owner. A copy that no record owns will drift, and it will drift silently, because the number was
right once.

## The five instances, 2026-12-31 to 2027-01-02

1. **keyhawk, the recall claim.** A recall figure in prose that its own measurement did not
   produce. Reported by that lane; the copy had outlived the run it described.
2. **keyhawk, the judgement count.** The same shape on a count rather than a rate: the sentence
   and the record disagreed, and only one of them was ever regenerated.
3. **loghawk, the action expectation.** A guard compared digests and printed them truncated to
   sixteen characters, so a difference in the tail was invisible and the guard reported "same"
   while the values differed. The rule that came out of it: a guard that reports a difference has
   to show the difference.
4. **chainfish, the side-by-side table.** Two cells in `docs/COMPARISON.md` - the table whose whole
   argument is "read across the row" - stated login-page figures that no run produced: chainfish
   said 10 of 36 where `eval/results.json` records 13, phishkit-analyzer said 14 where
   `eval/baselines.json` records 13. The prose below the table repeated both. Nothing checked the
   table at all. Fixed and guarded by `scripts/check_comparison_table.py`, which also refuses a row
   that no record owns.
5. **chainfish, the dated sequences.** The README and the landing page state the 2026-12-24 login
   figures and the 2026-12-29 refetch, four bands each. Both guards checked those figures as
   members of the set of pairs the eval produces, and membership is the wrong question: reordering
   the four December figures passed both guards, and writing `11 of 36` where the refetch records
   `10 of 36` passed too, because 11 of 36 is a real chainfish figure - for a different column.
   Fixed by reading each sentence as a sequence in threshold order against
   `eval/december-corpus.json` and `eval/thresholds-refetch.json`.

## The two failure modes

* **A copy nobody owns.** The number was right when it was typed and the record moved. Caught by
  guarding every copy: `scripts/check_page.py`, `scripts/check_readme_numbers.py`,
  `scripts/check_comparison_table.py`, `scripts/check_svg_claims.py`, `scripts/check_figures.py`.
* **A right number in the wrong place.** The number exists in the records, so a membership check
  passes, and the sentence still lies because the figure belongs to another band, column, corpus
  or date. Caught only by checking against the owner of that specific place.

## What to do when a number is added

0. **Add the row before adding the number.** The coverage map above has one row per document
   naming the guard that reads it and the record it is checked against. A number that arrives with
   no row is a number nothing will check, and the row is a ten-second act that prevents it. This
   is a rule, not a closing line: no row, no number.
1. Name the record that produces it, or do not write it.
2. Check the copy against that record, not against the set of numbers that exist.
3. If the figure is one of a series - bands, thresholds, columns, dates - check the series in
   order, so a swap fails.
4. Prove the check by breaking the copy and requiring the failure. A check that has never failed
   is a claim about a guard.
5. If the figure is dated history on a corpus that no longer exists, keep it and say so: the decay
   is the finding, and a number with an archive behind it is worth more than a larger number
   without one.

## Who owns a number, by document

The sweep of 2 Jan 2027 asked, for every served page and doc, which guard reads its figures. The
answer is below, and it is the map to use before adding a number: put it where an existing guard
will read it, or add the guard.

| page or doc | the guard that reads it | checked against |
| --- | --- | --- |
| `README.md` | `scripts/check_readme_numbers.py` | the pair set the facts page uses, plus `eval/december-corpus.json` and `eval/thresholds-refetch.json` for the dated sequences |
| `docs/index.html` | `scripts/check_page.py` | `eval/results.json`, `eval/thresholds.json`, `eval/thresholds-refetch.json` |
| `docs/facts.html` | `scripts/check_page.py --facts` | the same records, row by row |
| `docs/COMPARISON.md` | `scripts/check_comparison_table.py`, `scripts/check_comparison_rows.py` | `results.json`, `baselines.json`, `kit-hunter-live.json`, `icewater-live.json` |
| `docs/BENCHMARK.md` | `scripts/check_benchmark_numbers.py` | `eval/labelled-summary.json`, `eval/labelled-eml-summary.json` |
| `docs/SCORES.md` | `scripts/check_scores.py` | `eval/lighthouse.json` |
| `docs/sample-report.html` | `scripts/check_sample_report.py` | `eval/sample_report.py`, by regeneration |
| `docs/console.html` | `check_console_timings.py`, `check_console_card.py`, `check_console_visit.py`, `check_engine_parity.py`, `check_console_refusal.py` | `eval/timing*.json`, `eval/engine-parity.json`, `eval/console-refusal.json`, `eval/console-visit.json` |
| the SVG charts | `scripts/check_svg_claims.py`, `scripts/check_figures.py` | the record each figure names |
| `docs/GUARDS.md` (the gate's duration, and which guards swing) | `scripts/check_gate_duration.py` | `eval/gate-duration.json`, three timed runs and the per-guard swing list |
| `docs/privacy.html`, `docs/terms.html`, `docs/404.html`, `CHANGELOG.md`, `docs/INCIDENTS.md` | none, and none needed | these carry CSS values, dates and diff line counts, not measurements of the tool |

Each of the guarded rows was proved by breaking one figure in it on 2 Jan 2027 and requiring the
refusal: `docs/BENCHMARK.md` 147 of 157 to 146 of 157, `docs/SCORES.md` one lighthouse column
100 to 99, `docs/sample-report.html` 32/100 to 33/100. Each was refused by its own guard with a
message naming the figure and the record.

The sweep found no measurement without an owner. That is worth stating plainly, because the
absence of a finding is a result: the gap tonight was never a missing guard, it was a guard asking
the wrong question.
