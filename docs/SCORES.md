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
| terms.html | 100 | 100 | 100 | 100 | 0 |
| privacy.html | 100 | 100 | 100 | 100 | 0 |

Largest Contentful Paint 1.2s, Total Blocking Time 60ms, Cumulative Layout Shift 0.

## What was wrong, and what it cost to fix

**privacy.html shifted by 0.212 on load and terms.html by 0.06; both are 0 now.** Lighthouse named
`body > div.wrap > p` as the element that moved, with no cause attached. Measuring it directly in a
390px viewport: the `h1` is 123 px tall at 250 ms and 82 px at 1.2 s, and the three paragraphs under
it jump up 41 px with it. 123 px is three lines of headline, 82 px is two.

The cause was the webfont, not the script. `docs/fonts/fonts.css` served Archivo with
`font-display: swap`, so the page painted in the fallback face, wrapped the headline one line longer,
and reflowed when Archivo arrived. Blocking `system.js` had already ruled the deferred script out.

`font-display: optional` is the fix: the browser keeps the face it painted with for that view instead
of swapping mid-read, so nothing moves under the reader. Re-measured on the live build with the same
instrument: privacy 90 -> 100 with CLS 0.212 -> 0, terms 100 with 0.06 -> 0, the other four unchanged
at 0.

The cost, stated rather than hidden: on a cold first load over a slow connection the page now stays in
the fallback face for that view instead of swapping in Archivo partway down. A visitor with the font
already cached, which is every visit after the first, sees Archivo as before.

## What these numbers do not claim

- A single cold run. Re-running moves each score by a point or two; treat a one-point difference as noise, not a change.
- A different Lighthouse major version is a different instrument. An earlier pass measured with 12 and scored 91 / 97 / 100 / 100 with CLS 0.2 on the landing page; the LCP moved from 1.0s to 1.2s and Total Blocking Time from 7ms to 60ms across that version change, and neither is claimed as a regression.
- Mobile emulation only. Desktop scores are higher and are not shown here.
- Lighthouse measures the page, not the tool. A 100 here says the page loads fast and is marked up correctly. It says nothing about whether the analyser behind it is right, which is what the measured tables on the page are for.
