# The labelled table

Every number in the README comes from a file a reader can open. This page says where the labels come from, what a row means, and what the table cannot tell you.

## Where the labels come from

| Label | Source | Why that is the label |
|---|---|---|
| `kit` | APWG eCrime 2022 leaky-kits release (`github.com/btcodes101/PhishingKitAnalysis`), one page per kit, kept only if the page has a password field | every page in that corpus was collected as a live phishing kit; the label is the corpus's, not this tool's |
| `benign` | real login pages fetched once each from domains in the Tranco top 800, kept only if the page has a password field | the label is the domain's; a login page on `paypal.com` is not a phishing page by definition |

Nothing in either set was written, edited or generated for this measurement. The samples' SHA-256 hashes are in `eval/labelled.csv`, so a row can be traced to exact bytes.

## What a row means

`eval/labelled.csv` has one row per sample:

| Column | Meaning |
|---|---|
| `sample_id` | short hash of label + source, for citing a row |
| `label` | `kit` or `benign`, from the table above |
| `sha256`, `bytes` | the exact file that was analysed |
| `bare_score`, `bare_verdict` | run with no URL, as a saved file |
| `bare_harvest_form` | did it identify a credential-harvesting form |
| `bare_endpoint` | the endpoint it named, if any |
| `with_url_score`, `with_url_verdict`, `with_url_endpoint`, `with_url_transport` | the same file with a page URL supplied |
| `verify_ok` | did the evidence pack verify for both runs |

## The confusion matrix

Threshold 40 is the tool's `suspicious` band.

| Run | Kits flagged (TP) | Benign flagged (FP) | Kits missed (FN) | Benign cleared (TN) |
|---|---|---|---|---|
| bare file | 10 | 13 | 19 | 23 |
| with `--page-url` | 21 | 11 | 8 | 25 |

At threshold 55, with a page URL: 10 TP, 5 FP, 19 FN, 31 TN.

## What this cannot tell you

- **It is not a benchmark of phishing detection in general.** Both sets are small, both are English-language, and the kit set is a 2022 snapshot. A 2026 kit that loads its form from a script will look different.
- **The kit rows use a placeholder host.** The corpus records kit contents, not the URLs they were served from, so the "with a page URL" run for kits uses `https://account-verify.example/`. That measures the effect of *having* a host; it does not claim those were the real hosts.
- **Benign is one shape.** Real login pages are the hard negatives for a credential-form detector, and nothing else. A benign page that is not a login page is not represented.
- **No per-family claims.** Marker rules fire on kit names; this table does not measure whether the family named was right.

## Reproduce

```bash
python3 eval/labelled.py     # writes eval/labelled.csv and eval/labelled-summary.json
python3 eval/run.py          # the aggregate tables in the README
python3 eval/custody.py      # the tamper and re-derivation numbers
```

## A second corpus, from a different source: real messages

The page table's labels both come from sources chosen here. This one does not: 157 real phishing emails from `rf-peixoto/phishing_pot` (a public collection gathered by a different collector), and 300 real ham messages from Apache SpamAssassin's public `easy_ham` corpus, nothing written for the test.

| Measure | Result |
|---|---|
| Phishing messages that yield at least one URL | **147 of 157 (93.6%)** |
| Phishing messages that yield the originating IP from the Received chain | **157 of 157 (100%)** |
| Phishing messages that yield a landing candidate off the sender's own domain | **145 of 157 (92.4%)** |
| Phishing messages that name an exfiltration channel (Telegram, Discord, mailto) | 21 of 157 (13.4%) |
| Phishing messages with a harvest form in the message itself | 0 of 157 (0.0%) |
| **Ham messages flagged malicious or suspicious** | **0 of 300 (0.0%)** |
| Evidence packs that verify | 457 of 457 |

Rows: `eval/labelled-eml.csv`. Run: `python3 eval/labelled-eml.py`.

What it says: the message path is an extraction tool, not a verdict tool. It reliably hands an analyst the sender infrastructure and a page to follow, and it stays silent on ordinary mail. The 0% harvest-form row is expected (a kit's form lives on the page, not in the message) and it is stated rather than hidden.

### What this corpus cannot tell you

- The ham is from 2002-2003, so it does not represent modern marketing mail.
- The phishing set is a sample (every 90th message) of one collector's inbox, not a random sample of all phishing.
- "Landing candidate" means a link off the sender's domain, not a confirmed phishing page: none of those pages was fetched.
