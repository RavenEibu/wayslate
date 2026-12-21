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
| 2 | `pipx install wayslate` installed `0.11.0` while docs described newer releases | NN/g 4 | **Resolved on PyPI (`0.17.0` -> `0.17.1` -> `0.18.0`):** published releases stay aligned with docs. |
| 3 | Setup prompt links pointed to floating `main` instead of the published release tag | NN/g 4 | **Planned (`0.18.0` release commit):** scripted release pin rewrites raw/site URLs to the published tag. |
| 4 | `pyz` tab showed `python3 wayslate.pyz` without a download link | NN/g 6 | **Planned (UX polish PR):** add direct GitHub Release download link beside the command; attach `wayslate.pyz` before publishing every release. |
| 5 | "Contact for enterprise inquiries" opened `mailto:` without warning | WCAG 2.4.4 | **Planned (UX polish PR):** keep maintainer Gmail per owner decision, and state explicitly in the link/caption that it opens an email client (do not duplicate the email into `llms*`). |
| 6 | "On this page" links exposed stale legacy heading slugs | WCAG 2.4.4, NN/g 4 | **Planned (generator PR):** one pre-rendered page per section with clean slugs; legacy anchors redirect cleanly. |
| 7 | Compound `#section/subsection` anchors and silent fallback on unknown hashes | NN/g 9 | **Planned (generator PR):** standard `#sec-<slug>` anchors per page and an explicit "Section not found" notice on `docs.html`. |
| 8 | Ambiguous "Privacy" naming (site privacy vs. user data privacy) | WCAG 3.2.4 | **Planned (UX polish PR):** distinct labels for website privacy and personal/data privacy. |
| 9 | Multiple labels for one destination ("CLI Command Reference", "Open the manual" -> About) | WCAG 3.2.4, NN/g 4 | **Planned (UX polish PR):** one consistent label per destination; "Open the manual" points to the real manual index (`docs.html`). |
| 10 | Hand-typed command/skill counts drifted across pages and tables | NN/g 4 | **Planned (generator PR):** compute all CLI, skill, catalog, and tool counts automatically at build time. |
| 11 | Internal jargon in sidebar titles (`Gen11`, `BYO-Storage`, `Inactive MIT Catalog (99)`, `Deterministic Routing`) | NN/g 2, GOV.UK | **Planned (UX polish PR):** plain-language titles in navigation; technical IDs remain only in URLs. |
| 12 | Mixed capitalization and inconsistent `WAYSLATE` / `Wayslate` casing | GOV.UK, NN/g 4 | **Planned (UX polish PR):** sentence case across all headings and consistent "Wayslate" casing. |
| 13 | Desktop sidebar did not scroll to active section and hid release version | APG, NN/g 1 | **Planned (UX polish PR):** auto-scroll active sidebar link into view (`aria-current="page"`) and show version on desktop. |
| 14 | Footer mixed donation links with site navigation; footer logo linked to brand page | NN/g 4, WCAG 2.4.4 | **Planned (UX polish PR):** separate "Support" (Ko-fi, Cafecito) from "Site" links; footer logo links to Home. |
| 15 | Mobile "Docs index" drawer lacked dimmed backdrop; verify keyboard focus isolation | APG, WCAG 2.4.3 | **Planned (UX polish PR):** add dimmed backdrop and verify `inert` keyboard isolation when closed. |

## AI Navigation Architecture

1. **One pre-rendered HTML page per section (`site/docs/<slug>.html`):** full readable HTML with `<h1>`, server-rendered sidebar, `<nav>`, and `<link rel="alternate" type="text/markdown" href="<slug>.md">`. `site/docs.html` becomes the pre-rendered general index with a 3-form legacy hash redirect map (`#page`, `#page/slug`, and bare `#sec-<heading>`) using `location.replace(...)`.
2. **Sibling Markdown per page (`site/docs/<slug>.md`):** clean, noise-free Markdown generated from the same structured source (`site/src/`).
3. **Concise AI index (`site/llms.txt`):** hard budget `<= 8,000` characters (~2K tokens), listing version, Apache-2.0 license, and links to `START_WITH_AI` plus all `.md` sections.
4. **27B-friendly manual overview (`site/llms-full.txt`):** hard budget `<= 50,000` characters (~12K tokens), containing page leads, section headings, one-line active skill summaries, and links to per-page `.md` files for deep details (no 99-skill catalog dump).
5. **Sitemap (`site/sitemap.xml`):** canonical `https://raveneibu.github.io/wayslate/...` URLs, sorted, LF-only, without volatile `lastmod` timestamps so CI freshness checks stay deterministic. *(Note: `robots.txt` is intentionally omitted on the GitHub Pages project subpath `/wayslate/` because crawlers only honor `robots.txt` at the host root; add `robots.txt` only if a custom domain is configured.)*
6. **Version-pinned links:** rewritten cleanly by a scripted release step when cutting `0.18.0` and subsequent releases.

## Build and CI Contract

- Canonical structured page sources live under `site/src/` (`nav.json` + `pages/<id>.html`).
- `python3 tools/site/build.py` (Python 3.11+ stdlib only, excluded from wheel, sdist, and `wayslate.pyz`) deterministically builds all generated outputs in `site/` (LF-only, sorted, zero timestamps, zero em-dashes).
- CI enforces `python3 tools/site/build.py --check`, version/license parity, link & 3-form legacy redirect validity, zero root-absolute `/...` links, `llms.txt` / `llms-full.txt` byte budgets, CLI parser checks, MCP schema parity, and packaging exclusion.

## Owner Decisions (2026-12-21)

- **License:** Apache-2.0 across repository, site, and PyPI.
- **Enterprise contact:** personal Gmail retained for now, with explicit email-client disclosure.
- **Documentation layout:** one pre-rendered HTML page per section with sibling `.md`, `docs.html` as general index, `llms.txt` + compact `llms-full.txt`, and layered beginner-to-expert onboarding (`new-to-wayslate` -> everyday chat -> CLI/MCP/teams).
