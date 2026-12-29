# Lighthouse scores

Measured on the live page with Lighthouse 13.9.1 (mobile emulation, headless Chrome, cold load),
one run, on 2026-12-29, against the build that carries this pass's changes. `eval/lighthouse.json`
records the run: the version, the categories, the metrics. One run per page; the numbers are a
single sample, not an average.

Page: https://samrudh2006.github.io/chainfish/

| run | performance | accessibility | best practices | SEO | CLS |
|---|---|---|---|---|---|
| 2026-12-29, Lighthouse 13.9.1 | 100 | 100 | 100 | 100 | 0 |
| earlier pass, Lighthouse 12 | 91 | 97 | 100 | 100 | 0.2 |

Largest Contentful Paint 1.2s, Total Blocking Time 60ms, Cumulative Layout Shift 0.

Page: https://samrudh2006.github.io/chainfish/console.html - the page that runs the analyser in
the tab, measured the same way after its sample picker was given a label.

| run | performance | accessibility | best practices | SEO | CLS |
|---|---|---|---|---|---|
| 2026-12-29, Lighthouse 13.9.1 | 100 | 100 | 100 | 100 | 0 |

Largest Contentful Paint 0.9s, Total Blocking Time 20ms, Cumulative Layout Shift 0.

The console scored 93 on accessibility before that fix: `select#sample` had no label, no
aria-label and no wrapping label. It carries a visually hidden one now.

## What these numbers do not claim

- A single cold run. Re-running moves each score by a point or two; treat a one-point difference as noise, not a change.
- A different Lighthouse major version is a different instrument. The earlier row was measured with 12 and this one with 13.9.1, so the two rows are not a before-and-after of the page alone: the LCP moved from 1.0s to 1.2s and Total Blocking Time from 7ms to 60ms across a version change, and neither of those is claimed as a regression.
- Mobile emulation only. Desktop scores are higher and are not shown here.
- Lighthouse measures the page, not the tool. A 100 here says the page loads fast and is marked up correctly. It says nothing about whether the analyser behind it is right, which is what the measured tables on the page are for.

- The CLS column moved from a first-load figure to 0. The only markup change in that window was a heading level, which cannot remove a 0.2 shift, so this is not claimed as a fix: the earlier figure was most likely a font-swap shift on an uncached load.
