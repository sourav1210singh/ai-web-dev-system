---
description: Measure a page at six widths, for performance, accessibility, SEO, security and exposure
argument-hint: <url>
---

Measure this page and report what was measured: $ARGUMENTS

Run them together rather than one at a time:

- `responsive-qa` for the six widths, the screenshots, performance and axe
- `seo-complete` for the raw HTML and the rendered DOM
- `security-pass` for the headers, the cookies and what a request with no
  login can read

Then open the phone screenshot and look at it before writing a word about how
the page looks. A page can pass every technical check and still be visibly
broken, and a DOM read is not looking.

Report the numbers, the findings by severity, and the checks that did not run.
