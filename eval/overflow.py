"""Does any page push past the viewport, or hide its own content in a scroll box?

Two different defects, and measuring one hides the other. A .tscroll box that scrolls
horizontally keeps the document exactly viewport-wide, so a document-width check sees
nothing while a column sits off-screen. A long token that cannot wrap widens the document
itself, so a container check sees nothing while the whole page is draggable. Both were
live on this site on 2026-12-30: the landing page hid 278px inside two table boxes, and
sample-report.html scrolled sideways by 827px.

    python3 eval/overflow.py            # measures the served pages
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "overflow.json")
SERVED = "https://samrudh2006.github.io/chainfish/"
PAGES = ("", "facts.html", "console.html", "sample-report.html", "privacy.html", "terms.html", "404.html")
WIDTHS = (1440, 1100, 390, 360, 320)

# A table is data: if its box scrolls horizontally, a column is off-screen and the reader
# never sees the value. A <pre> is code: a line that does not fit is scrolled on purpose and
# wrapping it would change what the code says, so the two are counted apart.
PROBE = """() => {
  const doc = document.documentElement;
  const over = b => Math.max(0, b.scrollWidth - b.clientWidth);
  const tableBoxes = [...document.querySelectorAll('.tscroll, .panel')].filter(b => b.querySelector('table'));
  const pres = [...document.querySelectorAll('pre')];
  return {
    docOverflow: doc.scrollWidth - doc.clientWidth,
    tableHidden: tableBoxes.reduce((n, b) => n + over(b), 0),
    preHidden: pres.reduce((n, b) => n + over(b), 0),
    // A stacked table hides its header row with clip and a 1px box so a screen reader still
    // reads the column names. That box has a layout position, and counting it as an element past
    // the edge reports a defect nobody can see - measured 2026-01-01 on index.html at 320px,
    // where the only "offending" element was the clipped header of a stacked table.
    pastEdge: [...document.querySelectorAll('body *')]
      .filter(el => el.getBoundingClientRect().right > doc.clientWidth + 0.5
                    && !el.closest('pre')
                    && !(function (e) {
                      for (let node = e; node && node !== document.body; node = node.parentElement) {
                        const cs = getComputedStyle(node);
                        if ((cs.clip && cs.clip !== 'auto') || cs.visibility === 'hidden' || cs.display === 'none') return true;
                      }
                      return false;
                    })(el)).length
  };
}"""


def main() -> int:
    from playwright.sync_api import sync_playwright

    rows = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME_PATH", "/usr/bin/google-chrome"))
        for page in PAGES:
            for width in WIDTHS:
                pg = browser.new_page(viewport={"width": width, "height": 900})
                pg.goto(SERVED + page, wait_until="load")
                pg.wait_for_timeout(500)
                got = pg.evaluate(PROBE)
                rows.append({"page": page or "index.html", "width": width, **got})
                pg.close()
        browser.close()
    json.dump({"source": SERVED, "widths": list(WIDTHS), "rows": rows},
              open(OUT, "w", encoding="utf-8"), indent=2, sort_keys=True)
    bad = [r for r in rows if r["docOverflow"] or r["tableHidden"] or r["pastEdge"]]
    for r in rows:
        print("%-20s %5d  doc %4d  table hidden %4d  pre hidden %4d  past edge %2d"
              % (r["page"], r["width"], r["docOverflow"], r["tableHidden"], r["preHidden"], r["pastEdge"]))
    print("%d of %d page/width pairs are clean" % (len(rows) - len(bad), len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
