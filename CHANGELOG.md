# Changelog

## 1.0.0 - 2026-12-24

First release.

- `chainfish analyze` reads a saved `.eml` or `.html` (or a URL with `--fetch`) and writes a case directory:
  content-addressed artefacts, a hash-chained ledger, and a JSON, Markdown and HTML report.
- 45 kit and technique rules, each with a source and a stated reason.
- Harvest-target extraction: form actions, script POSTs, mailto, Telegram and Discord channels,
  with cross-origin detection against the page's own host.
- EML analysis: sender infrastructure, Received chain, quoted authentication verdicts, attachments.
- `chainfish verify` re-checks every hash, walks the ledger and re-derives every evidence excerpt.
- Measured on real material: 29 real phishing kit pages and 41 real login pages from the Tranco top 800.
  The detection table and the custody numbers are in `eval/` and in the README.
