# Proactive Turn Loop, Auto-Learning, and Auto-Skills

Wayslate agents do not wait passively for the user to remember special commands or manually copy summaries between chats. By default, every Wayslate-enabled agent runs a proactive continuity and improvement loop on every material turn, with the lowest possible friction for everyday users and opt-in promotion controls for advanced and team setups.

## 1. Per-Turn Context Loop (Continue Tomorrow, Any Provider)

Every turn follows the same five-step loop:

```text
1. ENTRY       Read AI_BOOTSTRAP + RULES + CONTEXT (and active task/topic only).
               If the workspace declares a Wayslate version (framework/upstream.lock.json
               or CONTEXT.toml [framework]) behind the latest release, emit a one-line
               non-blocking update notice in plain language (silent when offline).
2. LANGUAGE    Match the user's language automatically (default: auto); keep global rules in English
3. WORK        Answer, plan, or execute with cited evidence from live storage.
               Before any write, commit, external message, or closing step, re-check
               the short action-time rules card (in pure web chats without file access,
               verify active rules in context before replying). Search workspace docs
               or capability maps before declaring a route blocked.
4. TURN DELTA  If anything material changed (decision, status, blocker, file, next step),
               verify CONTEXT freshness and update status/blockers/next-step in place before
               closing. If storage is read-only or write tools are absent (CHAT_ONLY), emit a
               copy-ready CONTEXT delta block and report TASK_CHECKPOINT_BLOCKED (never claim
               persistence). If read-only Q&A, write nothing (NO-OP).
5. PROACTIVE   If a reusable lesson, preference, or recurring workflow appeared,
   IMPROVE     run the matching skill (epistemic-reconcile, learn, skill-forge, improve,
               agent-retro), draft the exact 1-line rule or short skill and propose saving
               it (save / tweak / skip) in plain natural language. Bundle multiple minor
               observations at task close instead of interrupting repeatedly.
               A new multi-step procedure gets a "Seen once: <name>" line in CONTEXT.
```

### What counts as a material turn vs. no-op

| Turn outcome | Update `CONTEXT`? | Why |
|---|---|---|
| Decision made, preference confirmed, status or next step changed, blocker opened/resolved, artifact created or modified | **Yes (bounded delta)** | Tomorrow's chat (same AI or a different one) resumes from the exact state without re-reading old transcripts. |
| First sighting of a multi-step procedure that could repeat | **Yes (one `Seen once: <name>` line)** | Chats do not share memory. The line lets a later chat recognize the second time and offer `skill-forge`. |
| Simple factual lookup, quick explanation, or unchanged state | **No (zero write)** | Keeps storage history clean and prevents noise. |

### When to read the bootstrap

Nobody has to ask for it, and nobody has to repeat it.

| Moment | What is read | Who makes it happen |
|---|---|---|
| Session start | `AI_BOOTSTRAP`, `RULES` and `CONTEXT`, before the first answer | An import of the client or a hook delivers them. Without either, one line in the client's global rules (`wayslate sync --rules`) or in the app's project instructions asks for it |
| After compaction | The same, again | The import, or the `reload-compact` hook |
| Before a write, a commit, a message or a closing step | Only the action-time card, or the rule card that matches | The assistant, or the `prompt-cards` hook |
| Every other turn | Nothing | Rereading a Full bootstrap costs about 1,300 tokens a turn. It fills a small window and hides the request |

An import and a hook put the text in front of the model. Nothing can guarantee that a model follows it.

### Work journal (optional)

A turn can end without warning: a quota, a crash, a restart. `CONTEXT` then misses that turn, because it is updated at the end. Two kinds of note make the turn recoverable, and neither is state:

```text
JOURNAL != CONTEXT
JOURNAL != ACCEPTED_DECISION
IN_PROGRESS without DONE = verify, never assume
```

- **With commands and hooks:** a person turns it on with `wayslate journal on`. From then on the prompt hook writes `IN_PROGRESS` on this computer before the model starts, and the stop hook writes `DONE`. The model spends no tokens on it. A text that could hold a secret is left out whole, and `--no-text` keeps only times and branches.
- **In a chat without commands:** the person adds the `[LOG]` rule from `START_WITH_AI.md`. The line comes before a long reply, so a cut in the middle keeps it.
- **To resume, in any AI:** read `CONTEXT` first, then the last unfinished line. Check `git status` and the real files. Redo only what is missing. An unfinished line can also belong to a session that is still working, so ask before you continue its work.
- **To promote:** write the checked result to `CONTEXT`. A decision goes to the decisions log, and a rule to `RULES`, only after the person says yes. Never copy journal lines into them.

## 2. Single-Provider and Multi-Provider Cases

The loop works identically whether the user relies on one AI or switches across many:

- **Single provider:** A user working only in one web chat, one IDE assistant, or one local Ollama model still hits context limits, starts fresh chats, or returns the next day. Because `CONTEXT` updates on every material turn, a fresh thread starts up to date in seconds.
- **Multiple providers:** A user can brainstorm in a web chat, implement in OpenCode or GitHub Copilot, switch models via OpenRouter, verify on a local 27B model, and resume tomorrow in a different app. Every AI reads the same `AI_BOOTSTRAP`, `RULES`, `CONTEXT`, and `SKILLS` from the user's storage.

## 3. Languages by Default

- **Global rules stay in English** (`core/CORE_RULES.md`, generic skills, schemas) so every user shares one portable upstream core.
- **Automatic language detection (`auto`) and plain language (`explain-simply`) are the default:** write in Spanish and the agent detects Spanish and works in Spanish; write in Chinese and it works in Chinese; explain outcomes without unnecessary programming jargon while respecting the user's professional vocabulary, and expand into explicit technical detail only when the user asks.
- **Minimal-input triage (`one-by-one-triage`):** resolve deterministic work first, then present any remaining ambiguities one at a time with human-readable references, concrete `A (Recommended) / B / C` options, and a batch shortcut (*"apply recommended to the rest"*).
- **Workspace files keep their own language:** Wayslate never forces translation of existing user documents, spreadsheets, or notes.

## 4. Self-Learning and Improvement by Default (Easy vs. Advanced Promotion)

Self-learning is **active by default** during your sessions (Wayslate does not run a hidden background daemon). Users never have to remember `/learn` or `/improve` for everyday work:

| What runs automatically (inside your session) | What always waits for your explicit "yes" |
|---|---|
| Reads `AI_BOOTSTRAP`, `RULES`, and `CONTEXT` at session start | Adding, editing, or deleting standing `RULES` |
| Matches your language and plain-language default (`auto`) | Creating, editing, activating, or retiring `SKILLS` |
| Updates `CONTEXT` after material decisions or progress (no-op on Q&A) | Modifying live work documents, spreadsheets, or code (`MODE = IMPLEMENT`) |
| Detects corrections, repeated workflows (2+ times), and unused skills; drafts concise proposals | Merging branches or promoting lessons into shared team rules |

| Governance level | Who it is for | How rules and lessons improve |
|---|---|---|
| **Default (Easy / Solo)** | Everyday users, chat-only, personal workspaces | The agent proactively notices corrections, preferences, and lessons during work, checks existing rules first to avoid duplicates, and drafts a one-tap proposal (*save / tweak / skip*). Multiple minor observations are bundled into one compact list at task close so learning never feels tedious. When you confirm, the agent updates `RULES` (or prints a copy-ready edit in read-only chats). |
| **Advanced / Team (Promotion Gates)** | Power users, shared repositories, regulated or multi-user teams | Candidates are captured into `learning/inbox/` (`wayslate learn`, from stdin or `-m`), inspected with `wayslate review list --inbox`, triaged into `learning/decisions/`, distilled into reviewable patches (`learning/proposals/*.patch` for `rules/user.md`, `skills/`, or `library.md`), applied only with explicit human approval (`wayslate apply` or PR merge), and optionally promoted from a project workspace into shared team or upstream frameworks, only through steward review. |

In both levels, **nothing modifies standing rules silently without human confirmation** (`CANDIDATE != ACCEPTED`, `SHADOW != HIDDEN`). Batching only delays presenting the draft until task close; it never skips approval.

### Optional Day-1 Quick Profile (Skip the Blank-Slate Lag)

On Day 1, a workspace has universal safety guardrails but does not yet know your habits. After initial setup, the assistant may offer an optional 3-question quick profile (*preferred answer detail, anything never to touch without asking, and one task you repeat often*). In solo workspaces the confirmed answers seed `RULES` and a starter skill immediately; in multi-user team workspaces personal presentation choices go into private state (`modules/private-state`), never into shared project rules.

## 5. Proactive Auto-Skills

Skills are reusable procedures loaded only when relevant. A Wayslate agent manages skills proactively instead of waiting for manual CLI commands:

1. **Spot recurring procedures:** The first time a multi-step workflow appears (for example reconciling monthly statements, reviewing PRs, formatting briefs, or triaging incidents), the agent adds `Seen once: <name>` to `CONTEXT`. When the workflow returns, in this chat or any other, the agent runs `skill-forge` and offers to activate a matching skill from the catalog or forge a new skill. It removes the `Seen once:` line after the person decides.
2. **Improve skills on real friction:** If an active skill misses a step or causes a user correction, the agent runs `epistemic-reconcile` and `learn` on the correction, then uses `skill-forge` to propose patching that skill right after fixing the task. When 5 or more lessons wait in `learning/inbox/`, `improve` drafts the proposals.
3. **Retire stale skills:** When active skills sit unused for long periods, the agent proposes moving them to `catalog/retired/` so context stays compact and fast.
4. **Same two-tier approval:** In Default (Easy) mode, a plain-language "yes" saves or updates the skill (`wayslate skills install <draft>` and `wayslate apply <proposal> --yes`, so the change is committed). In Advanced/Team mode, the agent creates a proposal patch (`wayslate skills activate/retire` + `wayslate apply` + `wayslate sync`).

### Turn off a trigger you do not want

Every trigger is on by default. List the ones to turn off in `$WAYSLATE_HOME/config/autonomy.toml` for all your work, or in a workspace's `CONTEXT.toml`:

```toml
[autonomy]
disabled_triggers = ["agent-retro", "audit"]
```

`[learning] auto_triggers = false` turns off the five learning triggers together (`epistemic-reconcile`, `learn`, `skill-forge`, `improve`, `agent-retro`), and a list keeps only the ones it names. You can still ask for any skill by name. These settings never turn off core rules, user rules, or the human approval step.

## 6. Multiple Tasks & Multi-User Workspaces

Wayslate scales from one chat to many concurrent tasks and multiple human contributors without changing core mechanics:

### Multiple tasks inside one project
- **Project level vs. task level:** `CONTEXT` (or `context.md`) holds project-wide truth and an index of active tasks. Each active task lives in its own isolated capsule (`Tasks/<slug>` in Drive/Notion/folders, `tasks/<slug>.md`, or a self-contained `tasks/<id>/` directory with `current.md`, `evidence/`, `history/`, and `candidates/`).
- **Strict isolation:** When working on Task A, the agent loads only project startup files plus Task A's capsule, never all tasks at once. Per-turn updates write only to Task A's capsule (and update project `CONTEXT` only when project-level state changes).
- **Deterministic routing and parallel threads:** `wayslate route` resolves both numeric ticket IDs (such as `#10042`) and alphanumeric task slugs (such as `dns-migration`) from frontmatter, failing closed on ambiguity. For parallel, paused, blocked, forked, or merged tasks within a project, `wayslate thread` tracks atomic `ACTIVE | PAUSED | BLOCKED | JOINED | SUPERSEDED` state with explicit dependencies and monotonic `WorkContext` epochs.

### Multi-user cooperative workspaces (shared engineering or operations teams)
When multiple people share one project repository or storage root, Wayslate separates four authority surfaces:

| Surface | Path / Analogue | Owner & Rule |
|---|---|---|
| **Shared accepted truth** | `system/` + `general/` (or shared `RULES` + `CONTEXT`) | Accepted reusable knowledge and team rules. Updated only through human review (`HUMAN_GATE` / PR or MR). |
| **Shared task continuity** | `tasks/<id>/` (self-contained `current.md`, `evidence/`, `history/`, `candidates/`) | One named task owner owns objective, next action, and evidence. Generated task indexes are navigation only, never authority. |
| **Bounded shared evidence** | `reference/` | Snapshots, catalogs, and backlogs. Never overrides live source or deployed runtime. |
| **Owner-private state** | Separate private repo/folder (`modules/private-state/`) | Personal agenda, device preferences, private receipts, and local pedagogy. Never required to read shared context and never a competing technical authority. |

Core multi-user invariants:

```text
TASK FINDING != GENERAL KNOWLEDGE
PRIVATE NOTE != SHARED TECHNICAL AUTHORITY
REFERENCE != CANONICAL TRUTH
GIT / STORAGE ACCESS != RUNTIME AUTHORIZATION
```

Operational rules for teams:
- **Cooperative branches without central seat servers:** Each human works from one primary checkout on one persistent `user/<login>` branch (checked by the tools in `modules/team/`, which need a source checkout). Their agents share that branch within that human's task scope. Draft PRs/MRs target the integration branch and are merged only by designated human reviewers after inspecting exact head/base SHAs.
- **Shared promotion flow:** Reusable lessons discovered inside a task land in `tasks/<id>/candidates/` (or `learning/inbox/`). A finding observed in one ticket does not become shared team policy until reconciled and approved through human review.
- **Verify real isolation with a second identity:** A protected branch or green CI alone does not prove cross-user isolation. Before relying on shared multi-user writes, verify provider ACLs and branch permissions using a second non-owner identity, and keep runtime/production access strictly independent of context storage permissions.
