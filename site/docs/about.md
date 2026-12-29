# About Wayslate

> What local-first, federated and learning mean here, why Wayslate exists, and what is new in this version.

- **For:** Anyone who wants the reasons behind the design, or the news of this version.
- **You get:** The background, the current status, and who to contact.

HTML page: `about.html`

**Tua scientia · Tuae leges · Quavis mente**

**Your knowledge · Your laws · With any mind.** That is the motto. What you teach an AI builds up in files you own, never inside a single chat.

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

Antigravity, Claude, Codex, Copilot, Cursor, Gemini CLI, OpenCode, Windsurf, Zed, local models and web chats read the same files. If you leave one, your rules, context and skills come with you.

What differs is how much each client can do by itself. [Hooks](client-hooks.md) are verified for Antigravity, Claude Code, Codex and Gemini CLI. pi has an extension that you copy by hand, checked on Linux. The others get your rules through `wayslate sync --rules`, [MCP](mcp-integration.md) or both.

## One framework across every domain

- **Personal & everyday life:** Budgets, study notes, and life projects where owner statements become `CURRENT` and AI inferences stay `CANDIDATE` until confirmed in natural conversation.
- **Analysis & business work:** Data, reconciliation, and stakeholder requirements where source records outrank chat memory and learning stays transparent (`INTERESTING != LEARNING`).
- **Creative & authorial projects:** Writing, music, and design where authorial decisions outrank AI drafts (`EXPERIMENT != ACCEPTED_CANON`).
- **Software, infrastructure & teams:** Deterministic routing, cooperative branches, privacy projection, local executors, and verified readback.

## How the parts fit

Four layers, from text to code. The **rules** are plain text in `core/`. The **commands**, the [hooks](client-hooks.md) and the [MCP server](mcp-integration.md) are three doors to the same Python code. That code reads and writes **files you own**. The [architecture guide](https://github.com/RavenEibu/wayslate/blob/main/docs/ARCHITECTURE.md) has the details for people who change Wayslate or build on it.

## Team safeguards

Wayslate is the primary generic framework. Work deployments may import reviewed releases internally. Only a rewritten, domain-free mechanism may be proposed back, by explicit human submission. No work content, data, examples, tasks or lessons return.

Use [wayslate rules explain](cli-reference.md) to check private methods such as report order. The project must permit each choice. The catalog covers report tone, length, detail level, step order, clarifying questions and language, and a project may declare its own closed-list methods. Project rules always win. Keep warnings private and require human review before promoting a method.

For read-only products, use `wayslate gate` through a trusted broker. Confirm branch and operation separately. Each approval expires in five minutes and covers one scoped action. Keep direct write access away from the agent. `wayslate gate guard` is an optional pre-tool hook that denies agent edits to approval state, Git hooks and workspace settings, and `gate approve` refuses to run inside an agent session. Commit footers such as "Generated with" are blocked even after an emoji or link. [Hook setup](https://github.com/RavenEibu/wayslate/tree/main/modules/product-guard)

## Status and licensing

The current version is **`0.29.0`**, with 41 CLI commands, 36 active skills and 102 optional ones. What it brings:

- **A setup that asks first.** [`wayslate start`](quickstart.md#2-run-the-guided-wizard) opens with a menu for one project, several, one folder or a context that you already have, in any language, and shows what it will write. [An assistant](quickstart.md#let-an-assistant-set-it-up) gets the same questions as data.
- **A check that sees an unfinished merge.** `wayslate check` fails on notes with [two versions in one file](troubleshooting.md#merge_conflict_marker) and on a `CONTEXT.toml` that lost its content.
- **Every AI app connected in one step.** [`wayslate connect`](quickstart.md#3-connect-your-ai-clients-in-one-step) shows every file that skills, rules, the MCP server and hooks would change, asks once, and can take it all out again.
- **Several clients on one server.** The [MCP server](mcp-integration.md#several-clients-at-once) answers them at the same time, each answer has its own `Pack-ID`, and `--profile lite` offers five tools to a small model.
- **From many lessons to one proposal.** [`wayslate reflect`](learning.md#several-lessons-one-proposal-wayslate-reflect) gathers what a proposal needs and only reads. You still say the last yes.
- **Search that follows your notes.** [`ask`](knowledge.md#links-aliases-and-tags-of-your-notes) understands `[[wikilinks]]`, aliases and tags, finds "commit" when you ask for "commits", and `--since 7d` limits it to recent files. [An Obsidian vault](storage-local.md#search-an-obsidian-vault) needs one command, and nothing is written into it.
- **Ranking by meaning, if you want it.** Name a model server in [`[embeddings]`](knowledge.md#optional-rank-by-meaning-too), and `wayslate index embed` prepares every passage. Without it, search stays on your computer.
- **Your files from another device.** The [MCP guide](mcp-integration.md#reach-your-files-from-other-devices) covers Tailscale, ZeroTier and a plain LAN, and `mcp --install --url` connects the other device.
- **One list of secrets.** Search, the scan of a commit, lessons and the journal look for the same tokens, cards and [addresses with a password](gates.md#before-something-leaves-your-computer).
- **A person approves rule changes.** [`wayslate pr-check`](gates.md#rule-changes-in-a-pull-request) lists the lines that change your rules, and a check on GitHub or GitLab waits for your yes before they merge.
- **A guard for the last steps too.** In a [protected repository](gates.md#protected-repositories), an agent needs your approval to merge or publish, a merge names the commit you reviewed, and approving stays with you.
- **Rules without asking.** The [hooks](client-hooks.md) tell each session what to read first, and bring your rules back after a long chat is compacted.
- **Work that was cut off.** An optional [journal on your computer](client-hooks.md#pick-up-work-that-was-cut-off) shows what was under way when a crash or a quota ended the session.
- **Private documents and a cloud AI.** The optional skill [`scrub-rehydrate`](private-documents.md) replaces the names on your device, checks the copy, waits for your yes and restores the names in the answer. It lowers exposure. It does not make a text anonymous or certify compliance.
- **Several AI chats at once.** The optional skill [`peer-threads`](parallel-chats.md) gives each file one writer and keeps approvals with you.
- **A smaller first read.** The 102 optional skills have [their own catalog page](skills-catalog.md), so a web chat starts without them.
- **Checks that do not pass by accident.** A check that read nothing, or could not find a file, now [ends with an error](gates.md#before-something-leaves-your-computer) instead of a clean result.
- **Guardrails for small models.** [Lite](quickstart.md#lite-the-smallest-workspace) now says what to read first and never to invent a missing value. `check` warns when a model duplicated part of `CONTEXT.md`, and a starter file has four [rule cards](examples.md) for frequent mistakes.
- **Checks before something leaves.** [`rules scan-output`](gates.md) finds payment card numbers, private keys, well-known tokens, addresses with a password and literal passwords in a commit without any setup, and never shows the value. It is not a full secret scanner.
- **Two choices, one file format.** [Lite or Full](quickstart.md#choose-a-size-and-a-way-to-run-it) follows the project and the model. You run it **without commands**, from a prompt in a chat, or **with commands**: installed, or portable (no install, no network, no local AI). Every combination shares the same files, and moving up keeps them.
- **Hooks for your AI client.** [`wayslate hooks install`](client-hooks.md) connects a tool guard, rule cards, a rules reload and a draft review, from the installed command or from `wayslate.pyz`.
- **Search that updates itself.** [`ask`](knowledge.md) reads your latest edits before it answers. You can turn that off, and `--read-only` writes nothing.
- **On by default, with an off switch.** [Each automatic skill](proactive-loop.md#choose-what-runs-on-its-own) can be turned off. Core rules and your approval cannot.
- **Help in plain words.** `wayslate help` explains common tasks without jargon.
- **One workspace for chat and tools.** A folder started in a chat [moves to the command line](quickstart.md) without a second state file.
- **From a correction to a live rule.** [`rules list`, `rules add`, `learn -m` and `apply`](learning.md), plus `sync --rules`, which `start` offers for installed clients.
- **Read-only first.** Workspaces start in `MODE = READ_ONLY`, and the [audit](skills-active.md#audit) skill tests promises without changing anything.
- **Clean code repositories.** Context lives in a [companion `<project>-context` folder](storage-git.md) that the main checks find on their own.
- **Clients found for you.** Wayslate detects the clients you have and links your skills into them. [The MCP server](mcp-integration.md) can run `--read-only` or `--shared-only`.
- **Names in any script.** [`WAYSLATE_HUMAN`](i18n.md) accepts any alphabet.

The [changelog](https://github.com/RavenEibu/wayslate/blob/main/CHANGELOG.md) has the full list and upgrade notes, and [the architecture guide](https://github.com/RavenEibu/wayslate/blob/main/docs/ARCHITECTURE.md#what-left-in-0270) names the old parts that left in `0.27.0`. Wayslate is published under the **Apache License 2.0** (`LICENSE` / `NOTICE.md`). Commercial team/enterprise support and curated domain skill packs are offered separately.

## Support and enterprise contact

- **Support development:** [Ko-fi (USD / International)](https://ko-fi.com/raveneibu) and [Cafecito (ARS / Argentina)](https://cafecito.app/raveneibu).
- **Enterprise and team licensing:** For commercial licensing, custom storage connectors, team rollout, or domain skill packs, email [arcemartinez.agustin@gmail.com](mailto:arcemartinez.agustin@gmail.com?subject=Wayslate%20Enterprise%20Inquiry).
