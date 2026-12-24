# Wayslate Website Navigation Plan (Humans and AI)

Canonical English plan for Wayslate's static documentation site (`site/`), based on the 2026-12-21 accessibility, usability, and AI-crawlability audit across desktop (1440 px), mobile (390-500 px), and non-browser AI readers.

## Summary

The site had no broken links, yet several structural issues hindered both human readers and AI assistants:

- **Humans:** conflicting license/version metadata between the site and older PyPI releases (resolved on PyPI starting in `0.17.0` under Apache-2.0), floating `main` URLs in the setup prompt, missing `wayslate.pyz` download link, undisclosed `mailto:` enterprise link, stale legacy heading slugs in `#section/slug` anchors, mixed heading casing, internal jargon in navigation titles, and non-scrolling desktop sidebar without version indicator.
- **AI readers without a browser:** `docs.html` returned almost no documentation text without JavaScript; there were no standalone `.md` alternates, `/llms.txt`, `/llms-full.txt`, or `sitemap.xml`.

Moving the documentation to **one pre-rendered HTML page per section** (`site/docs/<slug>.html`) with a sibling **clean Markdown file** (`site/docs/<slug>.md`), a pre-rendered general index (`site/docs.html`) with full legacy hash redirects, and a single deterministic build script (`tools/site/build.py`) fixes both human and AI navigation from one source of truth.

## Standards Referenced

| Standard / Reference | Applied Principle |
|---|---|
| [WCAG 2.2 (AA)](https://www.w3.org/TR/WCAG22/) | Clear link purpose (`2.4.4`), consistent identification (`3.2.4`), focus order (`2.4.3`), visible focus (`2.4.7`), contrast (`1.4.3`). |
| [WAI-ARIA APG](https://w3.org/WAI/ARIA/apg/patterns/disclosure/examples/disclosure-navigation) | Disclosure navigation, drawer isolation (`inert`), and `aria-current="page"` state. |
| [WHATWG HTML](https://html.spec.whatwg.org/multipage/sections.html) | Pre-rendered semantic structure: one `<h1>` per page, valid heading hierarchy, `<nav>` landmarks. |
| [Nielsen Norman Group](https://www.nngroup.com/articles/ten-usability-heuristics/) | Heuristic 1 (visibility of system status), 2 (match user language), 4 (consistency), 6 (recognition), 8 (minimalism), 9 (clear error/not-found recovery). |
| [GOV.UK Design System](https://design-system.service.gov.uk/styles/headings) | Sentence case headings and plain language. |
| [llms.txt](https://llmstxt.org/) | Concise Markdown index (`llms.txt`), per-page `.md` alternates (`<link rel="alternate" type="text/markdown">`), and compact overview (`llms-full.txt`). |
| [sitemaps.org](https://www.sitemaps.org/protocol.html) | Valid XML sitemap with canonical URLs. |

## Human Navigation Findings and Status

| # | Finding | Rule | Status / Resolution |
|---|---|---|---|
| 1 | License mismatch between site (Apache-2.0) and old PyPI metadata | NN/g 4 | **Resolved on PyPI (`0.17.0`+):** PyPI classifiers and license metadata now report Apache-2.0. |
| 2 | `pipx install wayslate` installed `0.11.0` while docs described newer releases | NN/g 4 | **Resolved on PyPI (from `0.17.0`):** published releases stay aligned with docs. |
| 3 | Setup prompt links pointed to floating `main` instead of the published release tag | NN/g 4 | **Resolved (`0.18.0`):** raw URLs are pinned to the release tag, and `tools/dev/release_audit.py` fails on a mismatch. |
| 4 | `pyz` tab showed `python3 wayslate.pyz` without a download link | NN/g 6 | **Resolved (`0.18.0`):** the home page links the release download, and releases attach `wayslate.pyz`. |
| 5 | "Contact for enterprise inquiries" opened `mailto:` without warning | WCAG 2.4.4 | **Resolved (`0.18.0`):** the link says that it opens your mail app. The address stays out of `llms*`. |
| 6 | "On this page" links exposed stale legacy heading slugs | WCAG 2.4.4, NN/g 4 | **Resolved (`0.18.0`):** one pre-rendered page per section; legacy anchors redirect. |
| 7 | Compound `#section/subsection` anchors and silent fallback on unknown hashes | NN/g 9 | **Resolved (`0.18.0`):** standard `#sec-<slug>` anchors per page and a "Section not found" notice on `docs.html`. |
| 8 | Ambiguous "Privacy" naming (site privacy vs. user data privacy) | WCAG 3.2.4 | **Resolved (`0.18.0`):** distinct labels for website privacy and personal/data privacy. |
| 9 | Multiple labels for one destination ("CLI Command Reference", "Open the manual" -> About) | WCAG 3.2.4, NN/g 4 | **Resolved (`0.18.0`):** "Open the manual" points to the manual index (`docs.html`). |
| 10 | Hand-typed command/skill counts drifted across pages and tables | NN/g 4 | **Resolved (`0.18.0`):** CLI, skill and catalog counts are computed at build time. |
| 11 | Internal jargon in sidebar titles (`Gen11`, `BYO-Storage`, `Inactive MIT Catalog (99)`, `Deterministic Routing`) | NN/g 2, GOV.UK | **Resolved (`0.18.0`):** plain-language titles in navigation; technical IDs remain only in URLs. |
| 12 | Mixed capitalization and inconsistent `WAYSLATE` / `Wayslate` casing | GOV.UK, NN/g 4 | **Partly resolved:** navigation and page titles use sentence case. Some section headings on reference pages still use title case. |
| 13 | Desktop sidebar did not scroll to active section and hid release version | APG, NN/g 1 | **Resolved (`0.18.0`):** the active sidebar link scrolls into view and the sidebar shows the version. |
| 14 | Footer mixed donation links with site navigation; footer logo linked to brand page | NN/g 4, WCAG 2.4.4 | **Resolved (`0.18.0`):** "Support" links are separate from "Site" links; the footer logo links to Home. |
| 15 | Mobile "Docs index" drawer lacked dimmed backdrop; verify keyboard focus isolation | APG, WCAG 2.4.3 | **Resolved (`0.18.0`):** dimmed backdrop, and the closed drawer is `inert`. |

## AI Navigation Architecture

1. **One pre-rendered HTML page per section (`site/docs/<slug>.html`):** full readable HTML with `<h1>`, server-rendered sidebar, `<nav>`, and `<link rel="alternate" type="text/markdown" href="<slug>.md">`. `site/docs.html` becomes the pre-rendered general index with a 3-form legacy hash redirect map (`#page`, `#page/slug`, and bare `#sec-<heading>`) using `location.replace(...)`.
2. **Sibling Markdown per page (`site/docs/<slug>.md`):** clean, noise-free Markdown generated from the same structured source (`site/src/`).
3. **Concise AI index (`site/llms.txt`):** hard budget `<= 8,000` characters (~2K tokens), listing version, Apache-2.0 license, and links to `START_WITH_AI` plus all `.md` sections.
4. **27B-friendly manual overview (`site/llms-full.txt`):** hard budget `<= 50,000` characters (~12K tokens), containing page leads, section headings, one-line active skill summaries, and links to per-page `.md` files for deep details (no full catalog dump).
5. **Sitemap (`site/sitemap.xml`):** canonical `https://raveneibu.github.io/wayslate/...` URLs, sorted, LF-only, without volatile `lastmod` timestamps so CI freshness checks stay deterministic. *(Note: `robots.txt` is intentionally omitted on the GitHub Pages project subpath `/wayslate/` because crawlers only honor `robots.txt` at the host root; add `robots.txt` only if a custom domain is configured.)*
6. **Version-pinned links:** raw URLs carry the release tag. The release audit rejects any page that names a different version.

## Build and CI Contract

- Canonical structured page sources live under `site/src/` (`nav.json` + `pages/<id>.html`).
- `python3 tools/site/build.py` (Python 3.11+ stdlib only, excluded from wheel, sdist, and `wayslate.pyz`) deterministically builds all generated outputs in `site/` (LF-only, sorted, zero timestamps, zero em-dashes).
- The builder also stamps the version into `site/index.html` and `site/js/app.js`, takes the setup prompt from `START_WITH_AI.md`, and compares the header, footer and search box of the two hand-written pages.
- CI enforces `python3 tools/site/build.py --check`, version/license parity, link & 3-form legacy redirect validity, zero root-absolute `/...` links, `llms.txt` / `llms-full.txt` byte budgets, CLI parser checks, MCP schema parity, and packaging exclusion.

## Owner Decisions (2026-12-21)

- **License:** Apache-2.0 across repository, site, and PyPI.
- **Enterprise contact:** personal Gmail retained for now, with explicit email-client disclosure.
- **Documentation layout:** one pre-rendered HTML page per section with sibling `.md`, `docs.html` as general index, `llms.txt` + compact `llms-full.txt`, and layered beginner-to-expert onboarding (`new-to-wayslate` -> everyday chat -> CLI/MCP/teams).
