# The free tools in this category, compared

The README used to say the kit analysis "no free tool in this category does". That is not
a claim anyone can check, and a universal negative is how a sentence becomes unfalsifiable.
This file replaces it with a named list: every free tool here is named, and the sentence in
the README is a claim about this list.

Each row was tested by running the tool, not by reading what its own page says about itself.
A tool's own claim about itself is the same class of evidence as a page asserting a number.

## What "this category" means here

A tool in this category takes the bytes of one page you already have - a saved phishing
kit, a login page, an HTML attachment - and tells you what the page does. It is not a feed
of known-bad URLs, not a crawler that finds kits for you, and not a mail gateway.

One row, Kit Hunter, reads a directory of files rather than a single page. It is in the
table because it answers the same question about a folder of saved kits instead of one
page, and its "What it reads" column says so rather than leaving a reader to find out.

## The comparison

| Tool | Licence | What it reads | Tested how | Result on the same bytes | Names the collection endpoint | Produces a verifiable pack |
|---|---|---|---|---|---|---|
| [chainfish](https://github.com/Samrudh2006/chainfish) (this repository) | MIT | the page bytes, optionally with the URL it came from | `eval/run.py` and `eval/phreshphish.py`, both in this repository | kit corpus: 10 of 29 detected bare, 20 of 29 with the URL; real login pages on the same pinned snapshot: 13 of 36 flagged bare, 11 of 36 with the URL (`eval/results.json`). PhreshPhish: 1 of 40 detected bare, 4 of 40 benign flagged | yes - the form action, whether it is cross-origin, and the method, recorded as a harvest target | yes - hash-chained ledger, sealed manifest, anchor outside the pack, re-verifiable with `chainfish verify` |
| [phishkit-analyzer](https://github.com/B0bTheSkull/phishkit-analyzer) (B0bTheSkull) | see its `LICENSE` | the page bytes | cloned at HEAD and run here: on `samples/office365-demo.html`, and over the 29 kit pages restored by sha256 from the public release, re-run on the pinned snapshot by `eval/baselines_remeasure.py` -> `eval/baselines.json`, both halves | kit corpus: 12 of 29 kits flagged; 13 of 36 real login pages flagged. On the sample page: score 55, severity medium, two risk factors (a Telegram exfil pattern, a password form) | it lists the URL among its IOCs, next to the page's own logo URL, so the answer is there and not separated from ordinary links | no - a report, with no record that can be re-verified after the fact |
| password-input grep | not a tool, a one-line detector | the page bytes | `eval/run.py`'s own `run_password_grep` over every page of the pinned snapshot (`eval/baselines.json`) | kit corpus: 29 of 29 kits flagged, 36 of 36 real login pages flagged - a detector with no information in it | no | no |
| [Kit Hunter](https://github.com/SteveD3/kit_hunter) (SteveD3, v2.6.5) | GPL-3.0 | a directory of files, against tag files of phishing markers | cloned at HEAD and run here in its native directory mode over the 29 kit pages of the pinned snapshot, re-measured on 2027-01-02 from the release asset with the same numbers as the 2026-12-29 run (`eval/kit_hunter_remeasure.py` -> `eval/kit-hunter-live.json`), and over both sample pages after setting the `/path/to/tag_files/` placeholder it raises `FileNotFoundError` on | 24 of 29 kits flagged, by 14 of its tag files, in 4.3s. On the sample pages: `office365-demo.html` flagged on two tags, `legit-login-demo.html` not flagged. On the 36 real login pages of the same pinned snapshot, re-measured on 2027-01-02 (`eval/kit-hunter-live.json` -> `legit_flagged`): **23 of 36 flagged**, so 24 of 29 on kits is not a separation - it flags most real login pages too. The number is unchanged from the 2026-12-29 refetch; what changed is that it is now measured on the same bytes as every other cell in this table | no - it reports the lines that matched a marker. Across the corpus the only form-action lines it printed are a biglobe search form (twice) and a `paypal.com` login form, so a harvest URL appears only if a marker happens to sit on its line | no - it writes a text log of matches; nothing is hashed or kept |
| [Icewater YARA rules](https://github.com/SupportIntelligence/Icewater) (SupportIntelligence) | see its `LICENSE` | the page bytes, matched against its whole ruleset | cloned at HEAD and run here, re-measured on 2027-01-02 over the pinned snapshot: every one of its 16,432 rule files compiled to 16,431 rules in 4.4s, then matched against the 29 kit pages, both sample pages, and the 36 login pages of the snapshot (`eval/icewater_remeasure.py` -> `eval/icewater-live.json`) | 1 of 29 kits flagged (rule `k3f7_19931cc1c8000b12` on the OWA kit's `index.php`); 0 hits on either sample page, including the phishing one; **3 of 36 real login pages flagged** (both Amazon pages and cnn.com) | no - a rule match names a rule, not the harvest target | no |

## Detection against false positives, side by side

The table above gives each tool's detection and its false positives in separate cells, which
makes them easy to read as two unrelated facts. They are one fact. Measured on the same runs,
bare files, no page URL:

| Tool | Kits flagged | Real login pages flagged |
|---|---|---|
| chainfish | 10 of 29 (20 of 29 with a page URL) | 13 of 36 |
| phishkit-analyzer | 12 of 29 | 13 of 36 |
| Kit Hunter | 24 of 29 | 23 of 36 |
| Icewater YARA rules | 1 of 29 | 3 of 36 |
| password-input grep | 29 of 29 | 36 of 36 |

Read down the second column: phishkit-analyzer flags more real login pages than kits, and
Icewater does too. A tool in that state has no separation on this corpus - its flag is not
evidence of a kit - and reading only its detection number would hide that. Kit Hunter is the
opposite case: it finds 24 of 29 kits and also flags 23 of 36 real login pages, so its
detection is real and its false-positive rate is nearly as high. This tool's 13 of 36 against
20 of 29 with a URL is the only row here where the two columns differ by more than a few
pages, and 13 of 36 is still more than a third of real login pages.

The kit column and the login column are different sets, so the two numbers are not a rate
comparison; what they show is the shape of each tool's answer. Files:
`eval/results.json`, `eval/baselines.json`, `eval/kit-hunter-live.json`,
`eval/icewater-live.json`, `eval/legit-live.json`.

## Not compared, and why

A tool that cannot be run here is not a row in the table, because a row nobody tested is a
claim, not a measurement. Every tool named in this file is linked to its own page where it is
first named, so a reader can check the tool instead of taking the row's word for it.

- **[phishing-detector](https://pypi.org/project/phishing-detector/) (PyPI 0.1.1)**: `Detector(api_key=...)` is required before it will
  answer, so it is a client for a hosted service rather than a tool that runs on your
  machine. Comparing it would mean an account, a quota and a network call per page, which
  is a different kind of measurement from the rows above.
- **Crawlers and feeds** (URL blocklists, kit-hunting crawlers that scan the web for new
  kits): they answer "what is out there", not "what does this page do", so they are a
  different category and are not compared here.
- **The false-positive half is a different set of bytes.** The 41 login pages in the corpus were
  fetched once, on 2026-12-24, and cannot be restored. The counts below come from refetching the
  same 41 hosts on 2026-12-29 and keeping the 36 that served a page with a password field
  (`eval/legit_refetch.py` -> `eval/legit-live.json`). It is a dated set, not the corpus set: a tool
  measured on it can be compared with another tool measured on it, not with the 2026-12-24 column.
  On those 36 pages: Kit Hunter flags 23, phishkit-analyzer 14, this tool 10, password-grep 36, and
  Icewater's ruleset 3.
  Kit Hunter's 24 of 29 on kits therefore sits next to 23 of 36 on real login pages - it detects a
  saved kit and it also flags most real login pages, which is the shape of a detector with a wide
  net rather than a separation. This tool's 20 of 29 with a URL sits next to 13 of 36.
- **Icewater's full ruleset was run**: the earlier version of this file compiled only its
  first 200 rule files, on the assumption that all 16,432 would be a longer measurement.
  They compile in about a second, so the row now states what the whole set does - 1 of 29
  kits flagged, nothing on either sample page - rather than what a sample of it did.

## What the README sentence is allowed to say

Given the table: of the five tools compared here, chainfish is the only one that produces a
verifiable pack - a ledger, a sealed manifest and an anchor that a second party can check
without trusting the first. phishkit-analyzer does byte-level kit analysis and does surface
the collection URL, so the honest difference is not that it cannot analyse a kit; it is that
its answer is a report you have to trust, and it does not separate the harvest target from
the page's ordinary links.

## Reproducing a row

    python3 eval/run.py                 # the kit corpus rows, needs /workspace/corpus
    python3 eval/phreshphish.py --shard test-000.parquet --per-label 40   # the open corpus
    git clone https://github.com/SteveD3/kit_hunter && \
      sed -i "s|/path/to/tag_files/|$PWD/kit_hunter/tag_files/|g" kit_hunter/kit_hunter_2.py && \
      pip install rarfile && python3 kit_hunter/kit_hunter_2.py -d samples/   # writes a .log beside it
    git clone --depth 1 https://github.com/btcodes101/PhishingKitAnalysis /tmp/kitrepo
    CHAINFISH_CORPUS=/path/to/snapshot python3 eval/kit_hunter_remeasure.py --kit-hunter /tmp/kit_hunter
    git clone --depth 1 https://github.com/SupportIntelligence/Icewater /tmp/icewater
    CHAINFISH_CORPUS=/path/to/snapshot python3 eval/icewater_remeasure.py --rules /tmp/icewater \
      --legit-dir /path/to/snapshot/legit
    CHAINFISH_CORPUS=/path/to/snapshot python3 eval/baselines_remeasure.py
    git clone https://github.com/B0bTheSkull/phishkit-analyzer && \
      PYTHONPATH=phishkit-analyzer python3 -c \
      "from phishkit.analyzer import analyze_html; print(analyze_html(open('samples/office365-demo.html').read()))"

Both halves of each row are repeatable today. The snapshot is a release asset
(`corpus-2027-01-01`), every page in it is named and hashed in `eval/corpus-manifest.json`, and
each row's numbers are re-run over exactly those bytes: 29 of 29 kit pages and 36 of 36 login
pages. The login half was 41 pages when it was fetched on 24 December 2026; five no longer hash
to the snapshot and are not measured over, which is the decay `eval/corpus-drift.json` records.

The corpus rows cannot be rebuilt from this repository alone: the kit corpus is a release
whose licence does not allow redistributing the pages, which is why `eval/corpus-manifest.json`
pins every file by sha256 instead.
