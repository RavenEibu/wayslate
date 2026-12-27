# Wayslate Website Navigation Plan (Humans and AI)

Canonical English plan for Wayslate's static documentation site (`site/`), based on the 2026-12-21 accessibility, usability, and AI-crawlability audit across desktop (1440 px), mobile (390-500 px), and non-browser AI readers, and on the redesign for `0.24.0`.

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
| 11 | Internal jargon in sidebar titles (internal compiler slugs, `BYO-Storage`, `Inactive MIT Catalog (99)`, `Deterministic Routing`) | NN/g 2, GOV.UK | **Resolved (`0.18.0`):** plain-language titles in navigation; technical IDs cleaned up later. |
| 12 | Mixed capitalization and inconsistent `WAYSLATE` / `Wayslate` casing | GOV.UK, NN/g 4 | **Resolved (`0.24.0`):** headings, labels, notes and table headers use sentence case. Only the case changed, so no anchor moved. |
| 13 | Desktop sidebar did not scroll to active section and hid release version | APG, NN/g 1 | **Resolved (`0.18.0`):** the active sidebar link scrolls into view and the sidebar shows the version. |
| 14 | Footer mixed donation links with site navigation; footer logo linked to brand page | NN/g 4, WCAG 2.4.4 | **Resolved (`0.18.0`):** "Support" links are separate from "Site" links; the footer logo links to Home. |
| 15 | Mobile "Docs index" drawer lacked dimmed backdrop; verify keyboard focus isolation | APG, WCAG 2.4.3 | **Resolved (`0.18.0`):** dimmed backdrop, and the closed drawer is `inert`. |

## Redesign for `0.24.0`

What other documentation sites do well, and what this one took from them:

| Reference | What we took |
|---|---|
| [Diataxis](https://diataxis.fr/) | Tutorials, how-to guides, reference and explanation stay apart. No group has more than seven pages. |
| [Starlight](https://starlight.astro.build/) | Groups in the sidebar that open and close, a visible search field, and the contents list as a menu on small screens. |
| [Stripe](https://docs.stripe.com/) and [Tailwind](https://tailwindcss.com/docs) | Short lines, a page as Markdown, and a contents list that follows the reader. |
| [uv](https://docs.astral.sh/uv/) | One line that says what the page is about, and commands before theory. |
| [SQLite](https://sqlite.org/docs.html) | Everything readable without JavaScript, and bookmarks that last. |
| [WAI-ARIA APG](https://www.w3.org/WAI/ARIA/apg/) and [Roselli on tables](https://adrianroselli.com/2020/11/under-engineered-responsive-tables.html) | The search box, the menus, and tables that scroll with the keyboard and keep their meaning on phones. |

What a reader finds:

- **Three ways in** on `docs.html`: how you use AI (seven setups and a team), what you want to do, and all guides in seven groups by goal. The start page shows the same setups. Both come from `site/src/nav.json`.
- **Every guide starts the same way:** a breadcrumb, one plain sentence, who it is for, what you get and, when it matters, what you need.
- **Nothing depends on a script.** Without JavaScript, all text, the list of guides, the contents list and the setup prompt are on the page. Styles that hide something until a button opens it start with `.js`.
- **A missing address gets help.** `404.html` keeps the header, the search and the main ways in. GitHub Pages shows it at any depth, so its links start at `/wayslate/`. It is the only page with such links.
- **Search loads on demand.** `docs-data.js` holds the search text and the old links. A page loads it when someone opens the search, and `docs.html` when it gets an old link.
- **Sizes and colors:** text follows the reader's browser setting, no label is smaller than 12.8 px at the default size, prose lines stay near 70 characters, and both themes keep a contrast of 4.5 for text and 3 for controls.

Rules for later changes:

1. A page id, a heading slug, a `data-entry` and a Markdown anchor are public. `tests/fixtures/site_bookmarks.json` lists them. To rename a heading, keep its old slug in `data-slug` and its old Markdown anchor in `data-old-anchor`. Changing only its case is always safe. New ones need no entry until a release has them.
2. Every table has a `<caption>` and no empty header cell. The builder refuses the page otherwise, and adds the header scopes, the roles, the scrolling and the labels for phones.
3. A page in `nav.json` needs `for` and `get`. `need` is optional.
4. A color goes in a token of `style.css`, in the light block and in both dark blocks.

## AI Navigation Architecture

1. **One pre-rendered HTML page per section (`site/docs/<slug>.html`):** full readable HTML with `<h1>`, server-rendered sidebar, `<nav>`, and `<link rel="alternate" type="text/markdown" href="<slug>.md">`. `site/docs.html` becomes the pre-rendered general index with a 3-form legacy hash redirect map (`#page`, `#page/slug`, and bare `#sec-<heading>`) using `location.replace(...)`.
2. **Sibling Markdown per page (`site/docs/<slug>.md`):** clean, noise-free Markdown generated from the same structured source (`site/src/`).
3. **Concise AI index (`site/llms.txt`):** hard budget `<= 8,000` characters (~2K tokens), listing version, Apache-2.0 license, and links to `START_WITH_AI`, the guide for each setup, and all `.md` sections.
4. **27B-friendly manual overview (`site/llms-full.txt`):** hard budget `<= 50,000` characters (~12K tokens), containing page leads, section headings, one-line active skill summaries, and links to per-page `.md` files for deep details (no full catalog dump).
5. **Sitemap (`site/sitemap.xml`):** canonical `https://raveneibu.github.io/wayslate/...` URLs, sorted, LF-only, without volatile `lastmod` timestamps so CI freshness checks stay deterministic. *(Note: `robots.txt` is intentionally omitted on the GitHub Pages project subpath `/wayslate/` because crawlers only honor `robots.txt` at the host root; add `robots.txt` only if a custom domain is configured.)*
6. **Version-pinned links:** raw URLs carry the release tag. The release audit rejects any page that names a different version.

## Build and CI Contract

- Canonical structured page sources live under `site/src/` (`nav.json` + `pages/<id>.html`).
- `python3 tools/site/build.py` (Python 3.11+ stdlib only, excluded from wheel, sdist, and `wayslate.pyz`) deterministically builds all generated outputs in `site/` (LF-only, sorted, zero timestamps, zero em-dashes).
- The builder also writes the shared parts of the two hand-written pages (header, footer, search box, theme script, setups and setup prompt), stamps the version into `site/index.html` and `site/js/app.js`, and takes the setup prompt from `START_WITH_AI.md`. With `--check` it reports any part that differs.
- CI enforces `python3 tools/site/build.py --check`, version/license parity, link & 3-form legacy redirect validity, zero root-absolute `/...` links, `llms.txt` / `llms-full.txt` byte budgets, CLI parser checks, MCP schema parity, and packaging exclusion.

## Owner Decisions (2026-12-21)

- **License:** Apache-2.0 across repository, site, and PyPI.
- **Enterprise contact:** personal Gmail retained for now, with explicit email-client disclosure.
- **Documentation layout:** one pre-rendered HTML page per section with sibling `.md`, `docs.html` as general index, `llms.txt` + compact `llms-full.txt`, and layered beginner-to-expert onboarding (`new-to-wayslate` -> everyday chat -> CLI/MCP/teams).
