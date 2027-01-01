# chainfish corpus re-snapshot: state at 2027-01-01 14:33 IST

Done and safe on GitHub:
- Release `corpus-2027-01-01` on Samrudh2006/chainfish, asset corpus-2027-01-01.tar.gz, 10417268 bytes,
  sha256 6c224a912123e866cba67cb9fbfabb62438adf1f49328571342302f27cdcf707, verified by downloading it back.
- Annotated tag corpus-2027-01-01 pushed (tagger: Venkata Satya Samrudh Dwivedula).

Done in this working tree, NOT committed:
- eval/run.py: corpus root from CHAINFISH_CORPUS, manifest paths relative, `--verify` and `--pin`,
  distinct_sha256 + duplicate_byte_sets back in the legit summary.
- eval/corpus-manifest.json: re-pinned to the 2027-01-01 corpus (29 kits, 36 login pages) and carries the
  archive block naming the release URL and sha256.
- eval/results.json re-measured: kits 29, login 36, chainfish_flagged 13, runtime 39.3s.
- eval/thresholds.json, docs/img/*.svg, results/figures.json regenerated from it.

Remaining, in order:
1. Rewrite the prose that explains the December numbers rather than renumbering it: README lines ~174-183,
   ~242-263 (the "login column does not reproduce" argument, the matrix, the threshold table, the baselines
   line), docs/facts.html (corpus paragraph, threshold table, percentages), docs/index.html (10 of 41,
   11 of 36, 24.4%), docs/svg-claims.json + regenerate the header svg, and the README alt text.
2. Then: python3 scripts/check_all.py --quiet until green; two-commit landing (change, then record alone).
3. Then the served-files check (fleet reference), then fingerprints, then the comparison table.

Guard messages name every mismatch precisely:
  python3 scripts/check_benchmark_numbers.py / check_readme_numbers.py / check_page.py / check_header_svg.py

## Shape the parent asked for (2027-01-01 14:34)

- Lead with the current numbers against the pinned snapshot, and give the reader the means to check:
  the archive URL, its sha256, and the unpack command (`tar xzf corpus-2027-01-01.tar.gz`,
  `CHAINFISH_CORPUS=./corpus python3 eval/run.py --verify`).
- Keep the December paragraph, dated, labelled as measured against a corpus that no longer exists,
  with the refetch comparison (34 of 36, 27 of 36, 10 of 36, 5 of 36) as the record of what those
  sources did over three weeks.
- Join them with one sentence: the login column changed from 41 to 36 because the snapshot was
  re-taken on 1 January 2027, and the difference is itself the measurement - these are live login
  screens and a corpus of them decays. A number with an archive behind it is worth more than a
  larger number without one; say that rather than apologising for the change.
- Re-read the guards as well as the prose: docs/svg-claims.json, the threshold table and the header
  svg all derive from numbers that just moved, and a guard still carrying 41 is the fault we have
  spent the day on.
