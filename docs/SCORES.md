# Lighthouse scores

Measured on the live page with Lighthouse 12 (mobile emulation, Moto G, 4x CPU throttle, simulated slow 4G), headless Chrome, cold load. One run per page; the numbers are a single sample, not an average.

Page: https://samrudh2006.github.io/chainfish/

| run | performance | accessibility | best practices | SEO | CLS |
|---|---|---|---|---|---|
| before the July fixes | 91 | 97 | 100 | 100 | 0.2 |
| current | 100 | 100 | 100 | 100 | 0 |

Largest Contentful Paint 1.00s, Total Blocking Time 7ms, Cumulative Layout Shift 0.000.

## What these numbers do not claim

- A single cold run. Re-running moves each score by a point or two; treat a one-point difference as noise, not a change.
- Mobile emulation only. Desktop scores are higher and are not shown here.
- Lighthouse measures the page, not the tool. A 100 here says the page loads fast and is marked up correctly. It says nothing about whether the analyser behind it is right, which is what the measured tables on the page are for.

- The CLS column moved from a first-load figure to 0. The only markup change in that window was a heading level, which cannot remove a 0.2 shift, so this is not claimed as a fix: the earlier figure was most likely a font-swap shift on an uncached load.
