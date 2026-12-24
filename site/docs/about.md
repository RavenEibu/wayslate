# About Wayslate

> What local-first, federated and learning mean here, why Wayslate exists, and what is new in this version.

HTML page: `about.html`

**MOTTO // TUA SCIENTIA · TUAE LEGES · QUAVIS MENTE**

**Your knowledge · Your laws · With any mind.** The value accumulates in your durable system, never inside a single model session.

## What local-first, federated and learning mean

Wayslate keeps your notes, rules and skills in files you own, so any AI can pick up where the last one left off. In technical terms, it is a **local-first, federated context and learning environment**:

- **Local-first:** Your workspace is plain files in storage you choose. Search, checks and the command line run on your computer.
- **Federated:** Each AI client and each teammate works on their own and reads the same context, approved rules and skills. Private notes stay in your own space, and `--shared` exports leave them out.
- **Learning:** A correction you approve becomes a rule. A task you repeat becomes a skill. Both are text you can read, edit and delete.

**What it is not:** this is not *federated learning* in the machine-learning sense. Wayslate trains no model and changes no neural weights, and it does not send your data to its developers. If you use a cloud assistant, that provider still receives what you share in the chat.

## The original problem Wayslate solved

Wayslate started from a problem that kept coming back: chat history is a poor project memory. It breaks as soon as you switch chats, models or devices. New chats forgot where things stood, reopened settled decisions, read whole repositories blindly and mixed guesses with facts.

The first solution was simple context compression: one compact index and a handful of structured files per project with an explicit source priority (`LIVE_SOURCE > NOTES > SUMMARY > CHAT_HISTORY`). Over real pressure-testing across engineering operations, non-developer analysis, creative projects, personal organization, and local 27B models, those simple files grew into a set of principles. Read `!=` as “is not the same as”:

```text
MODEL_MEMORY != PROJECT_MEMORY
CHAT_HISTORY != CURRENT_WORK_STATE
EVIDENCE != AUTHORIZATION
CAPABILITY != AUTHORITY
STATED_BY_OWNER != INFERRED
SHADOW != HIDDEN
AUTOLEARNING != ACCUMULATE_DATA
```

## No favorite AI, no favorite storage

Antigravity, Claude, Codex, Copilot, Cursor, Gemini CLI, OpenCode, Windsurf, Zed, local models and web chats read the same files. No client gets special treatment. If you leave one, your rules, context and skills come with you.

## One framework across every domain

- **Personal & everyday life:** Budgets, study notes, and life projects where owner statements become `CURRENT` and AI inferences stay `CANDIDATE` until confirmed in natural conversation.
- **Analysis & business work:** Data, reconciliation, and stakeholder requirements where source records outrank chat memory and learning stays transparent (`INTERESTING != LEARNING`).
- **Creative & authorial projects:** Writing, music, and design where authorial decisions outrank AI drafts (`EXPERIMENT != ACCEPTED_CANON`).
- **Software, infrastructure & teams:** Deterministic routing, cooperative branches, privacy projection, local executors, and verified readback.

## Team safeguards

Wayslate is the primary generic framework. Work deployments may import reviewed releases internally. Only a rewritten, domain-free mechanism may be proposed back, by explicit human submission. No work content, data, examples, tasks or lessons return.

Use [wayslate rules explain](cli-reference.md) to check private methods such as report order. The project must permit each choice. The catalog covers report tone, length, detail level, step order, clarifying questions and language, and a project may declare its own closed-list methods. Project rules always win. Keep warnings private and require human review before promoting a method.

For read-only products, use `wayslate gate` through a trusted broker. Confirm branch and operation separately. Each approval expires in five minutes and covers one scoped action. Keep direct write access away from the agent. `wayslate gate guard` is an optional pre-tool hook that denies agent edits to approval state, Git hooks and workspace settings, and `gate approve` refuses to run inside an agent session. Commit footers such as "Generated with" are blocked even after an emoji or link. [Hook setup](https://github.com/RavenEibu/wayslate/tree/main/modules/product-guard)

## Status and licensing

The current version is **`0.23.0`**, with 37 CLI commands, 36 active skills and 100 optional ones. What it brings:

- **Two choices, one file format.** [Lite or Full](quickstart.md#choose-a-size-and-a-way-to-run-it) follows the project and the model; installed or portable (no install, no network, no local AI) is how you run it. Every combination shares the same files, and moving up keeps them.
- **Portable client hooks and guards.** `wayslate hooks install` wires tool guards, prompt rule cards, start/compaction reload, and draft review into client files using either the installed CLI or `wayslate.pyz`, while `doctor` reports copied kits and connected hooks separately.
- **Search that updates itself.** [`ask`](knowledge.md) reads your latest edits before it answers. You can turn that off, and `--read-only` writes nothing.
- **On by default, with an off switch.** [Each automatic skill](proactive-loop.md#choose-what-runs-on-its-own) can be turned off. Core rules and your approval cannot.
- **Help in plain words.** `wayslate help` explains common tasks without jargon.
- **One workspace for chat and tools.** A folder started in a chat [moves to the command line](quickstart.md) without a second state file.
- **From a correction to a live rule.** [`rules list`, `rules add`, `learn -m` and `apply`](learning.md), plus `sync --rules`, which `start` offers for installed clients.
- **Read-only first.** Workspaces start in `MODE = READ_ONLY`, and the new [audit](skills-active.md#audit) skill tests promises without changing anything.
- **Clean code repositories.** Context lives in a [companion `<project>-context` folder](storage-git.md) that the main checks find on their own.
- **Every client treated the same.** Installed clients are detected, and [the MCP server](mcp-integration.md) can run `--read-only` or `--shared-only`.
- **Names in any script.** [`WAYSLATE_HUMAN`](i18n.md) accepts any alphabet.

The [changelog](https://github.com/RavenEibu/wayslate/blob/main/CHANGELOG.md) has the full list and upgrade notes. Wayslate is published under the **Apache License 2.0** (`LICENSE` / `NOTICE.md`). Commercial team/enterprise support and curated domain skill packs are offered separately.

## Support and enterprise contact

- **Support development:** [Ko-fi (USD / International)](https://ko-fi.com/raveneibu) and [Cafecito (ARS / Argentina)](https://cafecito.app/raveneibu).
- **Enterprise and team licensing:** For commercial licensing, custom storage connectors, team rollout, or domain skill packs, email [arcemartinez.agustin@gmail.com](mailto:arcemartinez.agustin@gmail.com?subject=Wayslate%20Enterprise%20Inquiry).
