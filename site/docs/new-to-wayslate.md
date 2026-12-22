# New to AI? How Wayslate grows with you

> Plain-language guide for beginners: why Day 1 is just the starting slate, how Context, Rules, and Skills differ, what runs automatically vs. what always asks you, and everyday phrases to guide any AI.

HTML page: `new-to-wayslate.html`

**Pick your starting point**

- **Never used AI workflows before?** Read this page first (5 minutes, zero technical jargon).
- **Ready to try in a web chat (no installs)?** Jump to [Get started in a chat](start-with-ai.md).
- **Using a terminal, code editor, or shared team repo?** Jump to [CLI quickstart](quickstart.md) or [Team cooperative mode](team-mode.md).

## What to expect: Day 1 is the foundation, not the finished assistant

Wayslate is **not** a magic app that already knows how you work on Day 1. On your first day, it gives any AI assistant a clean folder with safety guardrails and a place to remember where you left off. It does not yet know your style, your shortcuts, or your recurring routines.

That is by design. Every time you correct the assistant, state a preference, or repeat a task twice, Wayslate turns that moment into a saved rule or reusable checklist (only after you say yes). The more you use it, the less you have to explain and the more runs smoothly on its own.

| Stage | What it feels like | What is happening under the hood |
| --- | --- | --- |
| **Day 1** | You still explain what you want and correct mistakes, just like in any normal chat. | Your workspace starts with universal safety rules and records today’s decisions in `CONTEXT`. Optionally, answer 3 quick profile questions for a fast head start. |
| **Week 1** | New chats pick up right where you left off without pasting old conversations. | Your first confirmed preferences live in `RULES`. When you switch chats or try a different AI provider, it already follows your boundaries. |
| **Month 1** | You ask for an outcome (“close March expenses”, “review this draft”) and the assistant follows your exact checklist. | Repeated tasks have become `SKILLS` you approved. You spend attention on decisions, not re-explaining steps. |

## The four building blocks in plain language

Whether you use Google Drive, Notion, a local folder, or Git, Wayslate organizes your project into four simple ideas:

| Surface | Plain meaning | When it changes | Everyday examples |
| --- | --- | --- | --- |
| **Context** (`CONTEXT`) | *“Where we left off”*: current goal, decisions made, open questions, and exact next step. | Updated automatically after real progress; untouched on quick Q&A. | “Hall booked for Friday; still choosing a caterer.” |
| **Rules** (`RULES`) | *“How I always want you to work”*: permanent preferences and limits checked in every chat. | Only when you explicitly approve a new or updated rule. | “Always give me a hint before the answer.” “Use metric units.” “Never edit the original spreadsheet.” |
| **Skills** (`SKILLS`) | *“How to do a recurring job step by step”*: saved recipes or checklists pulled out only when that job comes up. | Proposed when you do a multi-step task twice, or when you ask to save a routine. | “Monthly budget reconciliation”, “Scale a baking recipe”, “Review a client brief”. |
| **Proposals** (`PROPOSALS`) | *“Waiting room for your OK”*: suggested edits to live files or shared team rules waiting for approval. | Whenever a draft needs your review before becoming official. | Suggested budget adjustments, draft changes to a shared team guide. |

**Rule of thumb:** if an instruction should apply to *every* conversation (“keep replies short”, “never invent citations”), it belongs in **Rules**. If it is a step-by-step recipe for *one kind of job* (“check a monthly statement”), it belongs in **Skills**.

## What runs on its own vs. what always waits for you

Wayslate makes your assistant proactive **during your chats**. It is not a hidden background program running while your computer is closed, and it never changes your standing rules silently.

| Automatic during your session | Always waits for your explicit “yes” |
| --- | --- |
| Reads your bootstrap, rules, and current context when a new chat starts. | Adding, changing, or deleting any standing rule in `RULES`. |
| Matches the language you write in and explains things in plain everyday words. | Creating, editing, activating, or retiring any saved `SKILL`. |
| Updates `CONTEXT` after real decisions or completed steps (writes nothing on simple Q&A). | Editing important live files, spreadsheets, or source code. |
| Notices corrections or tasks you repeated twice and prepares a short draft proposal. | Sharing or promoting changes in a multi-person team workspace. |

If your chat cannot save files directly (for example, a web chat without folder write access), the assistant prints the exact text ready for you to copy and save yourself.

## How to talk to your assistant (everyday phrases)

In everyday chat mode, you never need special slash commands or terminal tools. Just talk normally:

```text
Save this as a rule in RULES: always give me one short hint before showing the full answer, and show me the exact line you saved.
```

```text
We do this monthly check the same way every time. Draft a short reusable skill for SKILLS with the steps and checks, and let me approve it before saving.
```

```text
That is wrong because we only use metric measurements here. Fix this answer and propose one short rule so it does not happen again.
```

```text
Summarize the active rules in RULES, the saved skills in SKILLS, and the current next step in CONTEXT in plain language.
```

```text
Run our monthly budget check skill on the March statement and list anything that needs my decision one item at a time.
```

```text
Explain that in plain everyday words without technical jargon.
```

```text
Read AI_BOOTSTRAP in my project folder and follow its instructions. Tell me where we left off and the next step.
```

```text
Update CONTEXT with what we decided today. If we hit any preference or repeated routine worth saving, show them in one short list so I can say save, tweak, or skip.
```

## Fast learning without tedium

Teaching your workspace should take seconds, not paperwork:

- **Optional 1-minute Day-1 head start:** right after setup, tell your assistant three things: how short or detailed you like answers, anything it must never edit without asking, and one task you repeat often. (In shared team workspaces, personal style preferences stay in your private space rather than shared rules.)
- **One-tap decisions:** when the assistant spots a useful rule or skill, it writes the exact short draft right in chat so you only reply *save*, *tweak*, or *skip*.
- **Session-end batching:** if several small preferences come up during a busy task, the assistant groups them into one short list at the end instead of interrupting you mid-task. Batching only delays the draft, never your approval.

**Two separate ways to grow:** in **chat-only mode** (Drive, Notion, or a folder), everything happens through plain conversation and those five files. If you later install the optional **local CLI or MCP tools**, you unlock offline cited search, secret checks, and team review gates on top of the same core ideas (see [Self-learning and promotion](learning.md)).
