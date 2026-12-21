# About Wayslate

> Wayslate is a provider-neutral, storage-agnostic context and learning framework built so value accumulates in your system instead of disappearing when a chat ends.

HTML page: `about.html`

**MOTTO // TUA SCIENTIA · TUAE LEGES · QUAVIS MENTE

**Your knowledge · Your laws · With any mind.** The value accumulates in your durable system, never inside a single model session.

## The original problem Wayslate solved

Wayslate started from a concrete recurring failure in day-to-day AI work: using chat history as project memory breaks as soon as you switch threads, models, or devices. New chats forgot active state, reopened already-resolved decisions, scanned whole repositories blindly, and mixed unverified guesses with live facts.

The first solution was simple context compression: one compact index and a handful of structured files per project with an explicit source priority (`LIVE_SOURCE > NOTES > SUMMARY > CHAT_HISTORY`). Over real pressure-testing across engineering operations, non-developer analysis, creative projects, personal organization, and local 27B models, those simple files evolved into a full set of deterministic invariants:

```text
MODEL_MEMORY != PROJECT_MEMORY
CHAT_HISTORY != CURRENT_WORK_STATE
EVIDENCE != AUTHORIZATION
CAPABILITY != AUTHORITY
STATED_BY_OWNER != INFERRED
SHADOW != HIDDEN
AUTOLEARNING != ACCUMULATE_DATA
```

## One framework across every domain

- **Personal & everyday life:** Budgets, study notes, and life projects where owner statements become `CURRENT` and AI inferences stay `CANDIDATE` until confirmed in natural conversation.
- **Analysis & business work:** Data, reconciliation, and stakeholder requirements where source records outrank chat memory and learning stays transparent (`INTERESTING != LEARNING`).
- **Creative & authorial projects:** Writing, music, and design where authorial decisions outrank AI drafts (`EXPERIMENT != ACCEPTED_CANON`).
- **Software, infrastructure & teams:** Deterministic routing, cooperative branches, privacy projection, local executors, and verified readback.

## Team safeguards in 0.17.0

Wayslate is the primary generic framework. Its predecessor ai-context is historical. Work deployments may import reviewed releases internally. No work content, metadata or lessons flow back.

Use [wayslate rules explain](cli-reference.md) to check private methods such as report order. The project must permit each choice. The catalog covers report tone, length, detail level, step order, clarifying questions and language, and a project may declare its own closed-list methods. Project rules always win. Keep warnings private and require human review before promoting a method.

For read-only products, use `wayslate gate` through a trusted broker. Confirm branch and operation separately. Each approval expires in five minutes and covers one scoped action. Keep direct write access away from the agent. `wayslate gate guard` is an optional pre-tool hook that denies agent edits to approval state, Git hooks and workspace settings, and `gate approve` refuses to run inside an agent session. Commit footers such as "Generated with" are blocked even after an emoji or link. [Hook setup](https://github.com/RavenEibu/wayslate/tree/main/modules/product-guard)

## Status and licensing

Wayslate is at **`0.18.0` (35 CLI commands including `learn -m` and `review list --inbox`, pre-rendered docs site with Markdown alternates and `llms.txt`, Level-0 beginner onboarding, action-time rules card, companion `<project>-context` layout, passive update detection, hardened MCP `2025-03-26` server, executable storage drivers, and portable `wayslate.pyz`)**, published under the **Apache License 2.0** (`LICENSE` / `NOTICE.md`). Commercial team/enterprise support and curated domain skill packs are offered separately.

## Support and enterprise contact

- **Support development:** [Ko-fi (USD / International)](https://ko-fi.com/raveneibu) and [Cafecito (ARS / Argentina)](https://cafecito.app/raveneibu).
- **Enterprise and team licensing:** For commercial licensing, custom storage connectors, team rollout, or domain skill packs, email [arcemartinez.agustin@gmail.com](mailto:arcemartinez.agustin@gmail.com?subject=Wayslate%20Enterprise%20Inquiry).
