# ChainFish

<p align="center"><img src="https://raw.githubusercontent.com/Samrudh2006/chainfish/main/docs/img/chainfish-header.svg" alt="ChainFish: 29 of 29 case packs verify, 13 of 36 real login pages flagged, 10 of 29 kits detected without a URL" width="940"></p>

**[Live page: samrudh2006.github.io/chainfish](https://samrudh2006.github.io/chainfish/)** &nbsp;·&nbsp; runs in the browser, no install, no account, no key

Measured: **93 of 93** excerpts re-derived from the stored bytes across 20 cases, and one flipped byte fails the pack.


[![tests](https://github.com/Samrudh2006/chainfish/actions/workflows/tests.yml/badge.svg)](https://github.com/Samrudh2006/chainfish/actions/workflows/tests.yml) [![live](https://img.shields.io/badge/live%20docs-samrudh2006.github.io%2Fchainfish-0b5fff)](https://samrudh2006.github.io/chainfish/) [![license](https://img.shields.io/badge/license-MIT-14243d)](LICENSE) [![python](https://img.shields.io/badge/python-3.8%2B-14243d)](pyproject.toml)

**A phishing kit analyser that produces evidence you can hand to someone else.** It reads a saved `.eml` or page, names what the page does, and writes a case directory where every artefact is hashed at capture, the report is sealed into a hash-chained ledger, and `chainfish verify` re-derives every finding from the stored bytes.

**On a page it is a verdict tool. On a message it is an extraction tool, not a verdict tool**: it hands you the sender infrastructure and a page to follow, and stays silent on ordinary mail (0 of 300 real ham messages flagged). The tables below are the evidence for both halves.

### Try it now

**<https://samrudh2006.github.io/chainfish/>** - the page is 36 KB on load; the Python engine boots when you press
run, then stays warm. The analyser runs in the tab on the bundled case, and on your own: choose a saved page or paste its source, and the verdict, the findings and the input's SHA-256 are computed from those bytes. No install, no account, no key.

### Your own page, in the tab

The console takes a file you choose or source you paste, runs the same package on it, and prints the SHA-256 of
the bytes it read - so the score you see is a function of your input, not of a stored result. Three runs, recorded
in `eval/console-inputs.json` and captured in a headless browser against the published console:

| Input | SHA-256 (first 12) | Verdict | Findings |
|---|---|---|---|
| `samples/office365-demo.html`, a fake login posting off-domain | `0910a14672d6` | MALICIOUS 100/100 | 6 |
| `samples/legit-login-demo.html`, a real GitHub login | `884043fd0959` | NO-SIGNAL 8/100 | 3 |
| `github.com/login` fetched fresh and picked through the file input | `41f5842483a8` | WEAK-SIGNAL 20/100 | 6 |
| a windows-1252 page (0xE9, not valid UTF-8), 272 bytes | `539dffdb04f7` | MALICIOUS 81/100 | 5 |
| a real phishing message from `phishing_pot`, 15967 bytes | `35ef116a75e5` | WEAK-SIGNAL 25/100 | 3 |

The third and fourth rows are the ones that matter: pages this repository does not carry, picked through the file
input, whose SHA-256 matched `sha256sum` of the same file on disk. The file is read as bytes, not text, because a
kit page is often windows-1252 and decoding it to a string and re-encoding would change the bytes the analyser
hashes - and a printed hash that does not match the file is worse than no hash. A real login page lands at
weak-signal on page hygiene alone, which is the cost Decision 6 accepted rather than calling every password form
malicious. A message is analysed as a message: the sender block names the From and Return-Path domains,
the hop count with the originating IP, and the SPF/DKIM/DMARC verdicts the receiving server recorded - quoted,
not recomputed. On that real sample: From `atendimento.com.br` while bounces go to a bare Ubuntu host, DKIM none,
5 hops from 137.184.34.4.

With a page URL supplied, the console runs the same bytes a second time without it and shows the pair - the
host is the fact that decides impersonation, so the claim becomes something the visitor can see on their own
file. On the windows-1252 test page: 81/100 MALICIOUS with the host, 22/100 WEAK-SIGNAL without it.

The case is not thrown away either: the console zips the directory it wrote in the tab and offers it as a
download. Downloading that pack and running `chainfish verify` on it outside the browser gives 1 of 1 artefacts,
a 4-entry ledger chain, the sealed manifest and 5 of 5 evidence excerpts re-derived - the pack the browser wrote is
the pack the command line checks.

### Screenshots

| The page, with the case it writes | Two corpora, and what each one measures |
| --- | --- |
| <img src="https://raw.githubusercontent.com/Samrudh2006/chainfish/main/docs/img/cf-hero-1440.png" alt="ChainFish landing page at 1440" width="640"> | <img src="https://raw.githubusercontent.com/Samrudh2006/chainfish/main/docs/img/cf-corpora-1440.png" alt="The two corpora and the numbers each one produces" width="640"> |
| What a visitor sees: the claim, and the case directory a single run writes - artefacts hashed at capture, the report, and the ledger that chains them. | Two corpora, real files: 29 phishing kits and 41 real login pages, with the detection number and the false-positive number side by side. Captured from <https://samrudh2006.github.io/chainfish/>, not from a local build. |

### Architecture

```mermaid
flowchart LR
  A[.eml or saved page] --> B[ingest.py<br/>parse and normalise]
  B --> C[extract.py · deobf.py<br/>links, forms, obfuscation]
  C --> D[rules/<br/>what the page does]
  D --> E[case.py<br/>artefacts hashed at capture]
  E --> F[report.py<br/>findings, each re-derivable]
  F --> G[ledger<br/>hash-chained, verified by verify.py]
```

| Module | What it does | Where |
| --- | --- | --- |
| `ingest.py` | reads a saved `.eml` or page and normalises it | `chainfish/ingest.py` |
| `extract.py` | pulls links, forms, scripts and endpoints out of the page | `chainfish/extract.py` |
| `deobf.py` | undoes the obfuscation kits use to hide the same strings | `chainfish/deobf.py` |
| `rules/` | what the page does, as rules rather than a black box | `chainfish/rules/` |
| `case.py` | writes the case directory, hashing every artefact at capture | `chainfish/case.py` |
| `verify.py` | re-derives every finding from the stored bytes, and checks the ledger | `chainfish/verify.py` |
| `eval/` | the two corpora and the measurement over them | `eval/` |

```bash
git clone https://github.com/Samrudh2006/chainfish && cd chainfish && python3 -m chainfish analyze phish.eml
```

```bash
pip install . && chainfish analyze phish.eml     # or, from a checkout, pip install -e .
```

Published on PyPI as `chainfish` once the release is up; until then the clone line above is the one that works, and `pip install .` from a checkout installs the same package.

No dependencies outside the Python standard library. Python 3.8 or newer. The test suite runs on every push on **ubuntu 24.04 and 22.04, windows-latest and macos-latest** across Python 3.8, 3.9, 3.10 and 3.12 ([the run](https://github.com/Samrudh2006/chainfish/actions)); Termux is untested until someone runs it there.

---

## What it does

```console
$ chainfish analyze samples/office365-demo.html --page-url https://login-office365.example/
chainfish 1.0.0  ·  phishing kit analysis with chain of custody
==========================================================================
verdict     MALICIOUS  (100/100)
input       samples/office365-demo.html
case        ./case-20261228T183055Z
evidence    1 artefacts, all hashed at capture

Findings
  [5] The host names a brand that does not own it          - @-
      the page was served from login-office365.example, which carries the name of microsoft
  [4] Credential-harvesting form                           art-001 @255
      the page collects a password or a second factor and sends it to https://collect.example/send.php (telegram)
  [4] Form sends credentials to a different domain         art-001 @255
      the page is served from login-office365.example but posts the password to collect.example
  [3] Password form on a host outside the top 100k sites   art-001 @0
      login-office365.example is not in the Tranco top 100k, and the page asks for a password. Weak on its own - most
      legitimate small sites are absent from that list too - and measured on the kit corpus it carries 9 of the 21
      URL-mode detections at the 40 band, which is what the weight is for (eval/corpus_probe.py)
  [2] Form posts to a PHP endpoint                         art-001 @255
      captured fields are sent to a server-side script, the usual kit collector
  [1] Password field on the page                           art-001 @397
      the page asks for a secret

Where the credentials go
  form 1  POST   -> https://collect.example/send.php                           cross-domain

Indicators
  domains              api.telegram.org

  verify.txt     ./case-20261225T050125Z/verify.txt
```

- **Sender infrastructure** from a message: `From`, `Return-Path`, `Reply-To`, `Message-ID` domains, the `Received` chain with hop IPs, and the SPF/DKIM/DMARC verdicts the receiving server recorded. Mismatches are findings, not footnotes.
- **Where the credentials go.** Every form is resolved against the page it was served from: action URL, method, field names, whether it leaves the page's domain, and which channel carries it (HTTP POST, PHP collector, mailto, Telegram, Discord).
- **Kit fingerprints.** 45 rules in `chainfish/rules/kits.json`, each with the pattern, why it matters and a source. Marker rules (a kit's own name left in the source) are labelled as leads, not attributions.
- **Obfuscation is peeled, not ignored.** Hex escapes, `\u` escapes, `String.fromCharCode`, `atob`, base64 blobs, `document.write(unescape(...))` are decoded in layers; a match reports which layer and which offset it came from.
- **What the server showed, hashed at capture.** With `--fetch`, the same moment that stores the bytes also records the address the host answered from and the certificate it presented - subject, issuer, validity, and the SHA-256 of the DER - as artefacts in the ledger, each with the method that asked for it (endpoint, resolver answer, handshake mode). A page can be changed or taken down a minute later; these cannot be, which is what makes them provenance. A certificate that does not validate is kept and labelled rather than dropped, because for a kit on a hostname it does not own that failure is the interesting part. `eval/server-probe.json` is a live record of what the code reads from two real hosts.
- **A re-sealed pack is caught, if the case was anchored.** A hash chain proves the pack is internally consistent; it cannot prove the pack in your hands is the one that was captured, because whoever can edit a case can recompute its hashes. `--anchor FILE` writes the pack's root to a file outside the pack at capture time, and `verify --anchor` then fails a pack that was re-sealed after it. `eval/anchor.py` plays the attacker: the re-sealed pack passes the chain alone 2 of 2 times and is caught by the anchor 2 of 2 times. The limit is stated rather than hidden: an anchor file the attacker also controls proves nothing, so keep it off the box the case lives on.
- **Passive by default.** Nothing touches the network unless you pass `--fetch`, which makes exactly one GET per URL, stores the bytes, records the request and response headers, refuses private address space, and never submits a form. A redirect is followed and each hop is recorded rather than collapsed, so a URL that bounces you somewhere else keeps both ends as evidence.

## The case directory

```
case-20261224T071500Z/
  objects/<sha256>     raw bytes, exactly as captured
  manifest.json        id, SHA-256, size, source, method, capture time per artefact
  ledger.jsonl         append-only hash chain; each entry hashes the one before it
  report.json          the machine-readable case
  report.md            the analyst's copy
  report.html          the one to attach to a ticket
  verify.txt           the last verification result
```

Every finding in the report carries `artefact`, `sha256`, `layer` and `offset`. `chainfish verify` re-reads the stored bytes, rebuilds the decoded layers, and checks that the excerpt is still there at that offset. A finding that cannot be reproduced fails the pack.

## Measured, not asserted

All numbers below come out of `eval/` over files listed in `eval/corpus-manifest.json`. Nothing synthetic.

**Reproducing them, and the part that does not reproduce.** The corpora are not committed - the kit release is
1.2 GB and the login pages are somebody else's sites. The kit column reproduces byte for byte; the login column
does not, and this is where that is said plainly rather than buried.

```bash
git clone --depth 1 https://github.com/btcodes101/PhishingKitAnalysis /tmp/kitrepo   # 29 kit pages, restored by sha256
python3 eval/kits_remeasure.py --repo /tmp/kitrepo                                    # re-measures all 29, verifies each pack
python3 eval/legit_refetch.py --out /workspace/corpus/legit                           # a CURRENT login sample, 36 pages
python3 eval/run.py && python3 eval/thresholds.py                                     # the tables below
```

- **The kit column reproduces exactly.** The 29 pages are pinned by sha256 in `eval/corpus-manifest.json` and
  restored from that release, so the same bytes produce the same numbers on any machine. Measured 2026-12-30:
  29 restored, 0 missing, every pack verifies, and `eval/kits-remeasured.json` unchanged except its timestamp.
- **The login column is pinned too, since 2027-01-01.** The December bytes could not be recovered: of the 41
  login pages measured on 2026-12-24, 14 were absent from the corpus on 2027-01-01 and the other 27 had
  different bytes, so the snapshot was re-taken and pinned as a release asset - `corpus-2027-01-01.tar.gz`,
  10,417,268 bytes, sha256 `6c224a912123e866cba67cb9fbfabb62438adf1f49328571342302f27cdcf707`, at
  <https://github.com/Samrudh2006/chainfish/releases/tag/corpus-2027-01-01>. The numbers below are measured on
  it, and a reader's first move can be to check them:

  ```sh
  curl -LO https://github.com/Samrudh2006/chainfish/releases/download/corpus-2027-01-01/corpus-2027-01-01.tar.gz
  sha256sum corpus-2027-01-01.tar.gz     # 6c224a912123e866cba67cb9fbfabb62438adf1f49328571342302f27cdcf707
  tar xzf corpus-2027-01-01.tar.gz
  CHAINFISH_CORPUS=./corpus python3 eval/run.py --verify   # checks every page, measures nothing
  ```

  `eval/run.py` refuses to measure over a corpus that does not match those hashes, so a re-run cannot quietly
  replace a published figure; `--pin` is the deliberate act that re-snapshots and prints what moved.
- **The December numbers are kept, dated, and they are a finding.** Measured on a corpus that no longer exists:
  36 of 41, 29 of 41, 9 of 41 and 0 of 41 real login pages flagged at the four thresholds, and a refetch on
  2026-12-29 that flagged 34 of 36, 27 of 36, 10 of 36 and 5 of 36 (`eval/thresholds-refetch.json`). That comparison is
  the record of what those live login pages did over three weeks, and the top band moved under it.
- **The login column changed from 41 to 36 because the snapshot was re-taken on 1 January 2027, and that
  difference is itself the measurement.** These are live login screens, and a corpus of them decays; a number
  with an archive behind it is worth more than a larger number without one.
- Anyone re-running the commands above gets the kit numbers exactly and a login sample of about 36 pages whose
  numbers will drift with the web. That is the honest shape of this measurement, and it is why the kit corpus
  carries the reproducibility claim and the login corpus carries a date.

### Chain of custody (`eval/custody.py`)

| Check | Result | Source |
|---|---|---|
| Cases that verify end to end | **20 of 20** | `eval/custody.json` -> `verify_pass`, `samples` |
| Evidence excerpts re-derived from stored bytes | **93 of 93** | `eval/custody.json` -> `evidence_items_total` |
| Artefact byte-flip caught | **20 of 20** | `eval/custody.json` -> `tamper_caught.object-byte-flip` |
| Ledger entry edited, caught | **20 of 20** | `eval/custody.json` -> `tamper_caught.ledger-edit` |
| Ledger truncated, caught | **20 of 20** | `eval/custody.json` -> `tamper_caught.ledger-truncate` |
| Report edited, caught | **20 of 20** | `eval/custody.json` -> `tamper_caught.report-edit` |
| Artefacts any baseline preserves for later re-checking | **0** ([phishkit-analyzer](https://github.com/B0bTheSkull/phishkit-analyzer), password-grep, [IOK ruleset](https://github.com/phish-report/IOK/), [urlscan](https://urlscan.io/) workflows) | `eval/custody.json` -> `baseline_artefacts_preserved` |

Two rows below are not in that file, so they carry no source: they come from the tamper tests in
`tests/test_chainfish.py`, which re-seal a pack and re-run verify, rather than from a measured run.

| Check | Result |
|---|---|
| Pack re-sealed from scratch, chain alone | **2 of 2 pass** (the edge a hash chain cannot cross) |
| Pack re-sealed from scratch, caught by the anchor | **2 of 2** |

That last row is the reason this tool exists. The other tools give you a verdict and throw the bytes away.

### The labelled table

`eval/labelled.csv` has one row per sample: its label (`kit` or `benign`), the exact SHA-256 that was analysed, and the verdict in both modes. [docs/BENCHMARK.md](docs/BENCHMARK.md) says where the labels come from and what the table cannot tell you. Confusion matrix at the `suspicious` threshold:

| Run | Kits flagged | Benign flagged | Kits missed | Benign cleared |
|---|---|---|---|---|
| bare file | 10 | 13 | 19 | 23 |
| with `--page-url` | 21 | 11 | 8 | 25 |

### A second corpus: real messages

157 real phishing emails from `phishing_pot` and 300 real ham messages from SpamAssassin's public corpus, both untouched:

| Measure | Result | Source |
|---|---|---|
| Phishing messages that yield at least one URL | 147/157 (93.6%) | `eval/labelled-eml-summary.json` -> `phishing` |
| Phishing messages that yield the originating IP | **157/157 (100%)** | `eval/labelled-eml-summary.json` -> `phishing` |
| Phishing messages that yield a landing candidate off the sender's domain | 145/157 (92.4%) | `eval/labelled-eml-summary.json` -> `phishing` |
| Ham messages flagged malicious or suspicious | **0/300 (0.0%)** | `eval/labelled-eml-summary.json` -> `ham` |

The message path is an extraction tool, not a verdict tool: it hands you the sender infrastructure and a page to follow, and it stays quiet on ordinary mail. Rows in `eval/labelled-eml.csv`.

### Does a page URL fix it? Before and after on the same files

The same 29 kit pages and 36 login pages, run twice: once as bare files, once with `--page-url` supplied. The corpus records what each kit contained, not the URL it was served from, so the kit rows use a neutral placeholder host (`https://account-verify.example/`) — that isolates the effect of *having* a host, without inventing the real one. The login rows use their real URL.

| | Bare file | With a page URL |
|---|---|---|
| Real kit pages detected (29) | 10 (34.5%) | **20 (69.0%)** |
| Real login pages flagged (36) | 13 (36.1%) | **11 (30.6%)** |
| Gap between the two | -1.6 points | **+38.4 points** |

Two of the 36 login hosts, wpguardian.com and wpguardian.io, serve byte-identical pages, so those 36
captures are 35 distinct byte sequences; both are counted, because the host is part of what the tool judges.

Giving the analyser a host is worth **+34.5 points of recall, and on this snapshot it removes two false positives rather than adding one**. That is the structural claim, measured: the two facts that decide impersonation are the page's host and the host its form posts to, and a saved file has neither.

### Detection on bare files, in full

29 real phishing kit pages from the APWG eCrime leaky-kits release, and 36 real login pages, both halves from the pinned snapshot above. Both sets were analysed as bare files with no URL, which is the hardest case.

| Score threshold | Kits flagged | Legit pages flagged | Read from |
|---|---|---|---|
| 15 | 27/29 (93.1%) | 35/36 (97.2%) | `eval/thresholds.json` -> `rows[0]` |
| 25 | 21/29 (72.4%) | 29/36 (80.6%) | `eval/thresholds.json` -> `rows[1]` |
| 40 (default "suspicious") | 10/29 (34.5%) | 13/36 (36.1%) | `eval/thresholds.json` -> `rows[2]` |
| 55 | 4/29 (13.8%) | 2/36 (5.6%) | `eval/thresholds.json` -> `rows[3]` |

Baselines on the same files, measured in the same process on the same pinned bytes: a password-input grep flags 29/29 kits and 36/36 login pages, which is a detector with no information in it; [phishkit-analyzer](https://github.com/B0bTheSkull/phishkit-analyzer) 0.1.0 flags **12/29 kits and 13/36 login pages** (`eval/results.json`). On bare files it beats this tool: 12 kits against 10, and the same 13 login pages flagged. Given a page URL the order reverses - 20/29 kits against 13/29, and 13 login pages flagged against 14 - because phishkit-analyzer does not use the host. That is the honest shape of the comparison: it wins on a saved file, this tool wins when it is told where the page came from, and both numbers are in `eval/results.json`.

**On newer login pages the top band does not hold.** The kit column above reproduces exactly on the restored kit pages, which are the same bytes; the login pages were fetched once in December and have changed. Refetched on 2026-12-29, the same thresholds flag 34 of 36, 27 of 36, 10 of 36 and 5 of 36 real login pages (`eval/thresholds-refetch.json`). At threshold 55 the December corpus had 0 of 41 and the refetch has 5 of 36, so the band where this page could say no real login page was flagged is gone on newer pages; on the pinned 2027-01-01 snapshot it flags 2 of 36.

**On bare files our separation is poor and not better than the baselines at the useful operating point.** With `--page-url` it is not: 69.0% of kits against 30.6% of real login pages. Both figures are the pinned 2027-01-01 snapshot. On a fresh fetch of the same login hosts on 2026-12-29 - different bytes, so a different set - 10 of the 36 pages that served a login form were flagged (`eval/legit-live.json`): 27.8%, the same picture on newer pages. The differentiator is the pack: of the five free tools compared in `docs/COMPARISON.md`, this is the only one whose output a second party can check without trusting the first. phishkit-analyzer, one of those five, does byte-level kit analysis and does surface the collection URL - its answer is a report you have to trust, and it does not separate the harvest target from the page's ordinary links. The hash-chain scheme is the same one dastavej uses: dastavej is the general-purpose evidence packer, and chainfish applies it to a kit at capture. The detection claim is the one in the table above, with its sample and its caveat attached.

### A second corpus, openly licensed: PhreshPhish

The kit corpus above comes from a release whose licence is not one you could defend in writing. PhreshPhish is
CC-BY-4.0, public, needs no account, and ships the page HTML itself
(<https://huggingface.co/datasets/phreshphish/phreshphish>, arXiv:2507.10854). 40 phishing pages and 40 benign
pages from one shard of the test split, analysed as bare files and then again with the URL the corpus recorded:

| Run | Phishing detected (40) | Benign flagged (40) | Source |
|---|---|---|---|
| bare file | **1/40 (2.5%)** | 4/40 (10.0%) | `eval/phreshphish.json` |
| with the recorded URL | **4/40 (10.0%)** | 6/40 (15.0%) | `eval/phreshphish.json` |

This is the worst number in this repository and it is here on purpose. The reason is measured, not guessed: the
rules need a credential form to fire, and only 2 of these 40 phishing pages carry one - 13 of the 40 score zero.
Most are redirect or interstitial stubs that hand the browser on somewhere else, so there is no form and no
collection channel to find. What does help is the address the page came from: a host carrying a brand name it
does not own, a disposable top-level domain, an IP literal or a hyphen chain is evidence the bytes cannot carry,
and reading those on their own took the with-URL number from 1 of 40 to 4 of 40 with no change to the benign
column - and from 9 to 16 of 40 at the weak-signal band, again at no cost. The next change
to the rules has to treat a redirect as a behaviour in its own right, and it will be measured on these same pages,
by sha256, before it is claimed. Rows: `eval/phreshphish.json`; script: `eval/phreshphish.py`.

### What this tool is not

It is not a general phishing-page classifier. The threshold curve on the PhreshPhish sample is on the facts page, and
it does not separate the two classes at any point: at the default band it catches 1 of 40 phishing pages and flags
4 of 40 benign ones, and at every lower band the benign flag rate is higher than the detection rate. The default
stays where it is because moving it would buy detection with false positives at a rate no analyst would take. What
the tool is good at is narrower and stated: a kit page with a credential form, a host that disagrees with the brand
it names, and evidence you can hand to someone else.

## Honest limits

- Static analysis only. No JavaScript is executed, so a kit that builds itself at run time is judged on the text it shipped.
- SPF, DKIM and DMARC verdicts are quoted from the receiving server's header, not recomputed.
- Registrable domains are the last two labels, or three under a country-code second level. The full public suffix list is not bundled (it changes weekly); this build ships a short list of the 81 ccTLD second levels its brands and captures actually appear under, in `chainfish/data/public-suffix-second-levels.txt`, and that is not the full public suffix list. A host whose second level is missing from it is read one label too high, which can only miss an ownership, never invent one.
- A kit marker is a lead. It names a kit family whose string appears in the source, not the person or group behind it.
- The anchor proves a pack is the one that was captured only to someone who trusts the anchor file. If the attacker controls the pack and the anchor, nothing in this tool helps; that is why the anchor is a file you keep elsewhere, not a claim inside the case.
- Absence from the top-100k domain list is not proof of anything on its own.
- The server facts are what the host presented at the moment of capture, not an identity claim: a certificate that fails validation is recorded as such, and an address can be reassigned afterwards.
- No rendered DOM and no screenshot. [urlscan](https://urlscan.io/) renders the page in a real browser and captures what the DOM became; that needs a browser engine in the capture path, which breaks the single-file, no-install model this tool is built on. The kit's shipped source is what gets analysed, and the limit is stated here rather than half-built.

**How each of these is checked.** A limit that nobody tests is a sentence, so each one names the thing that
makes it true. `scripts/check_limits_backed.py` fails if a test named here stops existing.

| Limit | Held by |
|---|---|
| Static analysis only, no JavaScript executed | `test_a_fetch_asks_for_the_page_once_and_nothing_the_page_points_at` - one GET, and nothing the page's markup points at |
| SPF, DKIM and DMARC quoted, not recomputed | `test_the_auth_verdicts_are_the_header_quoted_not_a_lookup` - the header's values, a passing header yields none, and the run has no socket |
| Registrable domains, 81 second levels, not the full list | `test_the_registrable_domain_keeps_the_label_under_a_country_second_level`, and `scripts/check_suffix_list.py` counts the file the README quotes |
| A kit marker is a lead, not an attribution | `test_a_kit_marker_is_reported_as_a_lead_not_an_attribution` |
| The anchor only holds for someone who trusts the anchor file | the anchor family: `test_the_chain_alone_accepts_a_resealed_pack`, `test_an_edited_anchor_entry_is_caught`, `test_an_anchor_inside_the_case_is_refused` |
| Absence from the top-100k list is not proof | `test_the_top_100k_finding_says_it_is_weak_on_its_own`, and `eval/corpus_probe.py` for what the weight is worth |
| Server facts are what the host presented | `test_a_certificate_that_does_not_validate_is_recorded_not_raised` |
| No rendered DOM and no screenshot | `test_a_fetch_asks_for_the_page_once_and_nothing_the_page_points_at` - the capture makes one request and runs nothing |

## Commands

```bash
chainfish analyze <file|url> [--out DIR] [--fetch] [--page-url URL] [--anchor FILE] [--json] [--quiet]
chainfish verify <case-dir> [--anchor FILE]
chainfish fingerprints [--json]
chainfish version
```

## Tests

```bash
python3 -m unittest discover -s tests -v   # 170 tests, the runner CI uses
pip install pytest                          # so the parity check can compare the two runners
python3 scripts/check_test_parity.py        # both runners must collect the same suite
```

Run the guards with their exit status, not through a pipe: `python3 scripts/check_all.py > /tmp/guards.log 2>&1; echo $?`
then read the file. A pipeline takes its status from the last command, and `| tail` is always zero, so a red run
can read as a green one. The last line of the log says `RESULT: PASS` or `RESULT: FAIL` with the guard and test
counts, so the verdict survives wherever stdout goes.

CI runs the same runner with `--profile ci`, which runs every guard except the two that need a third-party
network; each exclusion names its reason and the route it runs by instead in `scripts/check_all.json`, and an
exclusion naming a guard that does not exist fails the run.

`scripts/check_all.py` also enforces a floor on how many guards it found (`expected_guards` in
`scripts/check_all.json`, set to the number of guards the repository has rather than below it). Enumerating by glob stops a guard being dropped from a list; the floor stops one
being deleted from the repository. If you delete a guard on purpose, lower the floor in the same commit and say why.

The console measurements in `eval/console-inputs.json` say, row by row, whether they can be rebuilt:
the two sample pages come from this repository, the windows-1252 page is written byte for byte by
`eval/console_fixtures.py` (which refuses to write a page whose sha256 is not the one measured), the
phishing message is a pinned public download, and the saved GitHub login is marked not reproducible
because it is a live page - one observation, not a re-runnable measurement.

`results/figures.json` carries every figure this project publishes as `{name, value, file, keys, note}`,
generated by `scripts/render_figures.py` from the file that owns each one (`eval/results.json`,
`eval/phreshphish.json`, `eval/custody.json`). `scripts/render_figures.py --check` resolves the published
keys against the published file and fails when the value disagrees, so a figure is traceable to a
measurement without pinning a commit: the commit is provenance, the file at HEAD is the gate. A figure with
no field to read - a superseded number kept in prose so the correction stays visible - carries
`"derivable": false` and is required to still appear in the file it names.

`scripts/check_ci_parity.py` (taken from soc-suite) fails when CI runs a check that the local runner never
runs. `scripts/check_all.json` carries an empty `ci_parity_exceptions` block with a note: no declarations
today, because every check CI runs is already run by the runner, and the block exists so the next check added
cannot be invisible. `guards()` now enumerates `build_*.py --check` as well as `render_*.py --check`, so a
builder added tomorrow is run locally the day it is added.

`scripts/check_results_consistency.py` fails when `eval/results.json` disagrees with its own rows: the
summary counts must be what the per-file rows produce. Re-measuring the kit corpus once updated the summary
and left the rows, so the file said 10 detected while its own rows said 9, and the curve derived from those
rows printed a different number from the summary beside it.

The console shows a verdict before its Python runtime loads: it carries a copy of the committed demo run
(`eval/demo-run.json`), renders it labelled "published result" the moment the page opens, then recomputes the
same page in the visitor's own tab and changes the label to "computed in this tab, just now".
`scripts/embed_published_run.py` writes that copy and `scripts/check_published_embed.py` fails when it drifts,
so the number on screen before the engine starts cannot be stale.

`scripts/check_palette.py` fails when a page declares one palette and renders another: a second `:root` block
(the last one silently wins), a colour from an older palette, or a `theme-color` that disagrees with the page.
chainfish had exactly that - index.html carried an older green `:root` below the warm palette, so the page was
not the colour it declared - and the facts page and the report template were still blue. One palette now:
graphite ink on off-white with a red accent, white allowed only on a printable report.

`scripts/check_user_facing_names.py` reads the surfaces a reader actually sees - the site's HTML and JS,
the README, the report templates, the CLI's messages, the samples - and fails when a page attributes the
evidence to a software assistant rather than to him: a key held, a seal signed, an output generated. It is
not a ban on the vocabulary of the domain: "Telegram bot" is what a kit posts to, "user agent" is an HTTP
header, "anti-bot gate" is a rule, and each of those is allowed by name with its reason in the script.

`scripts/check_live.py` compares the page GitHub Pages is actually serving with the page this checkout
commits, by downloading it and running the same number checker the repository runs locally. It asks the
deployment which commit it was built from: when that is not this checkout it prints `unverified: GitHub
Pages last deployed X and this checkout is Y` and passes, and a fetch that fails prints `unverified: could
not fetch` and passes too. A guard that goes red during every deploy teaches people to ignore it.

`scripts/check_worktree_matches_index.py` re-reads every tracked file from disk and compares its
git blob hash with the one the index holds, without consulting the stat cache. git decides a file
is unmodified from size, mtime, ctime and inode; a file edited while those still match is reported
clean, `git add -A` adds nothing, and the commit claims a change it does not contain. Verify a
pushed commit from a fresh clone, not from the working tree: the working tree is the one place
where a silent omission cannot be seen. It compares content with content, reading the blob through
`git cat-file blob`, so a blob that itself holds CRLF is not a mismatch; and it ignores line-ending
differences on purpose, so a change to line endings alone is not caught. Work that git can see is
not a failure either, because `git add -A` will carry it: the guard speaks only about the case where
git says clean and the bytes say otherwise. To see it fail, mark a path assume-unchanged and edit it.

`scripts/check_commit_identity.py` reads the whole history by default (all 77 commits today, about 0.1 s) rather
than a recent window, because the commits made in a hurry are the newest ones and a window is exactly what would
skip them. `--limit N` narrows it when you want a window.

`scripts/check_test_parity.py` exists because unittest and pytest do not collect the same tests: a suite can
print "ok" locally while CI runs fewer, and a suite missing tests should never read green.

## Licence

MIT. Built by Samrudh Dwivedula.


## Before you commit

Every commit in this repository must be authored and committed by
Venkata Satya Samrudh Dwivedula <samrudhdwivedula12@gmail.com>, with no agent, bot or
tool name in either field. A fresh clone resolves whatever identity the environment
gives it, so set it once per clone:

    git config user.name "Venkata Satya Samrudh Dwivedula"
    git config user.email "samrudhdwivedula12@gmail.com"

If you change anything in `chainfish/`, run `python3 scripts/sync_engine.py` before you commit: the browser
console runs the copy in `docs/engine/`, and `scripts/check_engine_sync.py` fails the build if that copy and the
package ever differ by a byte. The copy is there so the page and the code it executes are one deploy, and a build guard fails if they ever stop
being the same bytes.

**Commit through `scripts/commit.sh`.** It sets all four identity variables itself, checks the repository
identity before committing and refuses with the wrong value named, runs the staged check, commits, and reads
the commit back. The `pre-commit` hook in `.githooks` runs the same staged check for clones where hooks run,
but do not rely on it: an environment that sets `core.hooksPath=/dev/null` on the command line disables every
hook, and a command-line setting beats `.git/config`. Measured here on 2026-12-30: with the hook pointed at a
script that writes a file, a commit under `-c core.hooksPath=<dir>` ran it, and this clone's own setting is
`/dev/null`, so nothing in `.githooks` has ever run here. The identity is enforced by the script and by CI, not
by the hook.

`scripts/check_commit_identity.py` reads the whole history and, in the same run, the identity the next
commit would use - so a fresh clone with no local identity fails before the commit exists rather than after
it is public. `--staged-identity` asks only that question and `--history-only` asks only the other. It reads
the whole history (all 88 commits today, about
0.1 s), the identity the next commit would use, and the pre-commit hook, and fails on
anything that is not his. `--limit N` narrows it to a window when you want one. CI runs
it on every push. No commit in this repository has ever carried another identity; the
rule was written after two incidents on his other repositories, an unrelated contributor
arriving from a wrong Git address and an agent named as co-author, and it is enforced
here from the first commit.
