---
name: deep-research
description: Answer a question with verified research from several sources, on the web, in a codebase or both, with primary citations, counter-evidence and explicit gaps. Use to compare options, check recent facts, markets, specs or names, or investigate a large codebase, not for a quick lookup.
---

# Deep research

Never answer a deep-research question from one search, one file read, or training memory alone. Every report separates primary-verified facts, contradicting sources, and what could NOT be checked.

## 1. Frame before searching

State in 4 lines before calling tools:
1. **Core question & decision** the research must settle.
2. **Surface:** `web`, `repo` (codebase / git history / multi-repo), or `hybrid`.
3. **Sub-questions (3 to 6)** covering every facet that could change the verdict.
4. **Falsification criteria:** what evidence would invert the recommendation.

## 2. Multi-channel primary retrieval

Use whatever real tools the active provider offers (web search, HTTP fetch, shell/git/grep, PDF/image readers, or parallel read-only subagents for broad fan-out). With no search or fetch tool, say so first, answer only from the files and links the user gave you, and list the exact URLs or queries they can open or paste:

1. **2+ independent channels & primary sources first:**
   - **Web:** never rely only on one search engine summary. Cross-check search with direct primary sources (official docs, RFCs/specs, upstream code, release tags, live APIs: GitHub, arXiv, HN, RDAP, package registries). If a fetch returns an empty JS shell or 403/paywall, escalate to rendered/PDF reading or mark `UNCHECKED (JS/paywall)`: never guess.
   - **Repo:** trace real code (`file:line`), tests, schemas, CI/config wiring, and `git log`/`blame` ("why"); never trust comments/README over executed code. Write findings to a scratch file on large sweeps to prevent context rot, and include a **Coverage Manifest** (audited vs sampled vs skipped).
2. **Minimum 3 independent passes:**
   - **Pass 1 (Direct):** primary definitions, entrypoints, exact versions/dates, end-to-end flows.
   - **Pass 2 (Adversarial steel-man):** actively search for criticisms, failure modes, edge cases, open issues, stale docs vs code, and write the **strongest counter-argument** against your emerging conclusion using real citations.
   - **Pass 3 (Triangulation & math):** confirm material claims across 2+ independent sources (or executed code/tests). Verify any numbers, pricing, TCO, or ratios with a short script (never mental arithmetic).
3. **Domain playbooks:** load `references/playbooks.md` when the task matches a domain playbook (repo deep dive, tech comparison, post-cutoff specs, market analysis, scientific/legal synthesis, or naming/namespace audits via optional `scripts/check_name.py`).

## 3. Epistemic grading & freshness

Tag every material finding conservatively:
- `CONFIRMED`: directly verified in primary source/code (`URL` or `file:line` + command/date `YYYY-MM-DD`).
- `CORROBORATED`: supported by 2+ credible secondary sources; primary source not directly inspected.
- `CONFLICTING_SOURCE`: primary sources (or docs vs code) disagree: quote both; never silently harmonize.
- `STALE_RISK`: fast-moving technical source >12 months old not yet checked against the latest release/changelog.
- `UNCHECKED`: paywall, rate limit (HTTP 403/429), JS-blocked, offline, or unqueried registry/repo. **Never** treat `UNCHECKED` as proof of absence.

## 4. Persistence, independent audit & output

- **Persist large research (>5 sources or >10 files):** save a reusable **Research Dossier** in Markdown (date, queries/commands run, coverage manifest, cited findings, explicit gaps) so future sessions or other providers do not restart from zero.
- **High-stakes second look:** for irreversible decisions (architecture, security, licensing, product naming), run a short read-only audit with a second agent/model checking only: *"Does every `CONFIRMED` claim match its cited source? Which obvious angle is missing?"*
- **Deliver in the human's language:** (1) Executive verdict (2–4 lines), (2) Findings by sub-question with primary citations/dates/tags, (3) Strongest counter-evidence & trade-offs, (4) Coverage Manifest + Explicit Gaps (`UNCHECKED`), (5) Actionable recommendation.

## Do not

- Never settle deep research with one search, one file, or unverified recall.
- Never fabricate URLs, `file:line` refs, numbers, commits, dates, or quotes.
- Never turn rate limits, empty JS shells, or unread directories into negative proof.
