# Lighthouse scores

Measured on the live pages with Lighthouse 13.9.1 (mobile emulation, headless Chrome, cold load),
one run per page, on 2026-12-29, against the build that carries this pass's changes.
`eval/lighthouse.json` records every run: the version, the categories, the metrics.

| page | performance | accessibility | best practices | SEO | CLS |
|---|---|---|---|---|---|
| index.html | 100 | 100 | 100 | 100 | 0 |
| console.html | 100 | 100 | 100 | 100 | 0 |
| facts.html | 100 | 100 | 100 | 100 | 0 |
| sample-report.html | 100 | 100 | 100 | 100 | 0 |
| terms.html | 100 | 100 | 100 | 100 | 0.06 |
| privacy.html | 90 | 100 | 100 | 100 | 0.212 |

Largest Contentful Paint 1.2s, Total Blocking Time 60ms, Cumulative Layout Shift 0.

## What is still wrong

**privacy.html shifts by 0.212 on load, and it is the only page that does.** Lighthouse names
`body > div.wrap > p` as the element that moves, with no cause attached, and a layout-shift
observer in a 390px viewport sees one shift at about 630 ms with three paragraph sources.

Measured, not assumed: blocking `system.js` entirely still leaves the shift (0.139 without it,
0.16 with it), so the deferred script is not the cause. What is left is the text reflowing when
the browser settles its font, on a page that has no webfont of its own. It is not fixed here,
and the performance score on that page is the price.

## What these numbers do not claim

- A single cold run. Re-running moves each score by a point or two; treat a one-point difference as noise, not a change.
- A different Lighthouse major version is a different instrument. An earlier pass measured with 12 and scored 91 / 97 / 100 / 100 with CLS 0.2 on the landing page; the LCP moved from 1.0s to 1.2s and Total Blocking Time from 7ms to 60ms across that version change, and neither is claimed as a regression.
- Mobile emulation only. Desktop scores are higher and are not shown here.
- Lighthouse measures the page, not the tool. A 100 here says the page loads fast and is marked up correctly. It says nothing about whether the analyser behind it is right, which is what the measured tables on the page are for.
