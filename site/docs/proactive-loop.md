# Context updates and auto-skills

> What the assistant does by itself, how to turn parts of it off, what waits for your yes, and how you continue tomorrow in any AI.

- **For:** Anyone who wants to know what happens without being asked.
- **You get:** The line between automatic and approved, and an off switch for each automatic skill.

HTML page: `proactive-loop.html`

**Proactive inside your chats, never a hidden daemon**

Wayslate guides your assistant during active sessions. It does not run a background recorder while your computer is closed, and it never changes standing rules without your explicit “yes”. After a decision, ask the assistant to read back the changed lines in `CONTEXT` (or save the proposed edit yourself if the chat is read-only).

## Automatic vs. always-ask boundary

The rule is simple: the assistant keeps *where we left off* up to date by itself. Anything that changes *how it works* or *your real files* needs your yes.

| Runs automatically in your session | Always waits for your explicit approval |
| --- | --- |
| Reads `AI_BOOTSTRAP`, `RULES`, and active `CONTEXT` on startup. | Adding, editing, or removing standing `RULES`. |
| Detects your language (`auto`) and explains in plain everyday words. | Creating, updating, activating, or retiring `SKILLS`. |
| Updates `CONTEXT` on material turns (no-op on simple Q&A). | Modifying live work files, spreadsheets, or source code. |
| Spots corrections and repeated routines (2+ times) and drafts one-tap proposals (batched at task close). | Merging branches or promoting lessons into shared team rules. |

You do not have to say “read AI_BOOTSTRAP” each time. An adapter such as `CLAUDE.md`, a [hook](client-hooks.md) or one line in the client's global rules tells the assistant. In a web chat, save that sentence in the project or custom instructions of the app.

## Choose what runs on its own

Twelve skills start without being asked when their moment comes. They draft and check. They never change a rule, a skill or a shared file without your yes.

| When | Skill |
| --- | --- |
| You correct something | [epistemic-reconcile](skills-active.md#epistemic-reconcile), [learn](skills-active.md#learn) |
| A task repeats, or a skill misses a step | [skill-forge](skills-active.md#skill-forge) |
| Five or more lessons are waiting | [improve](skills-active.md#improve) |
| The same mistake comes back | [agent-retro](skills-active.md#agent-retro) |
| Before a risky edit | [plan-change](skills-active.md#plan-change) |
| A person or an agent finishes a piece of work, or a commit is next | [review-change](skills-active.md#review-change) |
| Before sharing | [privacy-gate](skills-active.md#privacy-gate) |
| Something is broken | [diagnose](skills-active.md#diagnose) |
| Work is blocked | [unblock-handoff](skills-active.md#unblock-handoff) |
| The chat is compacted, or another AI takes over | [handoff](skills-active.md#handoff) |
| You ask whether something is ready | [audit](skills-active.md#audit) |

**In a chat,** tell your assistant which one to stop using and ask it to update `AI_BOOTSTRAP`. **With the command line,** list the names in `config/autonomy.toml` in your Wayslate home, or in one workspace’s `CONTEXT.toml`:

```text
[autonomy]
disabled_triggers = ["agent-retro", "audit"]
```

- `wayslate rules list` shows what is on and what is off.
- To turn off the five learning skills together, write `auto_triggers = false` under `[learning]`. They are the first five skills in the table.
- Refresh the copies afterward: `wayslate sync --rules` for your AI clients, or `wayslate start DIR` for a Lite workspace.
- You can still ask for a skill by name. Core rules, your own rules and your approval always apply.

A [Lite workspace](quickstart.md#lite-the-smallest-workspace) starts only six: `epistemic-reconcile`, `learn`, `skill-forge`, `plan-change`, `diagnose` and `handoff`.

## How every turn works

This is the instruction assistants follow. You do not need to learn it:

```text
1. ENTRY       Read AI_BOOTSTRAP + RULES + CONTEXT (only the active scope)
2. LANGUAGE    Detect your language automatically (default: auto); global rules stay in English
3. WORK        Answer or execute using live storage with citations.
               Recheck the short rules card before a write, a message, a handoff or a closing step.
4. TURN DELTA  Check CONTEXT freshness and update status/blockers/next-step in place.
               If storage is read-only (CHAT_ONLY), emit a copy-ready delta (TASK_CHECKPOINT_BLOCKED).
               If trivial read-only Q&A -> write nothing (NO-OP).
5. PROACTIVE   Notice a correction, preference, or repeated workflow (2+ times)?
   IMPROVE     Offer in plain language to save it to RULES or forge/update a SKILL.
```

If your assistant says `TASK_CHECKPOINT_BLOCKED`, it could not save. Copy the update it printed into `CONTEXT` yourself.

## Real user cases

| Case | Setup | How Wayslate behaves |
| --- | --- | --- |
| **Single provider** | One web chat, one IDE assistant, or one local Ollama model | When a thread hits its limit or you return tomorrow, a new chat reads yesterday’s last turn delta from `CONTEXT` and continues immediately. |
| **Multiple providers** | For example, a web chat, a code editor and a local 27B model | Switch providers between morning and afternoon or switch models per task. Give each assistant access to the same `AI_BOOTSTRAP`, `CONTEXT`, `RULES`, and `SKILLS`. |
| **Any language** | English, Spanish, Chinese, Japanese, French, or multilingual teams | Global core rules stay in English. Write in Spanish and the agent works in Spanish; write in Chinese and it works in Chinese, with zero manual setup. |
| **Easy solo default** | Everyday personal or solo work | Self-learning and auto-skills run proactively in plain conversation. After approval, verify the saved file or copy the proposed text into it. |
| **Advanced & teams** | Power users, shared repos, or regulated teams | Turn on promotion gates: candidates enter `learning/inbox/`, pass steward review or PR (`wayslate review` / `wayslate apply`), and can promote into shared or upstream repositories. |

## When lessons pile up

With the command line, the [improve](skills-active.md#improve) skill starts from `wayslate reflect`: the pending lessons by topic, recent work of the project and the rules that exist, in one packet that only reads. It drafts the change on copies, and `wayslate reflect --make-patch` saves it as a proposal. You run `wayslate apply`, or say no. [The steps](learning.md#several-lessons-one-proposal-wayslate-reflect).

An MCP client has the same packet as `wayslate_reflect`. With the [work journal](client-hooks.md#pick-up-work-that-was-cut-off) on, `wayslate_journal` shows what was under way, and `wayslate ask --include-journal` adds matching notes below an answer. A note is a hint: `JOURNAL != CONTEXT`, and no citation check accepts one. `keep_days` in `config/journal.toml` says how long notes stay.

## Proactive auto-skills

- **Detect repetition:** When a multi-step task repeats twice (monthly reconciliation, release checks, report formatting), the agent offers to activate a catalog skill or forge a new one.
- **Improve on friction:** Right after a skill misses a step or needs a correction, the agent offers to patch that skill so the fix sticks.
- **Retire bloat:** Unused skills are proposed for retirement to `catalog/retired/` so context stays lean.
