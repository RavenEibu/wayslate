# Start Wayslate with Any AI (No Terminal Required)

Your notes, rules and skills stay in files you own, and any AI can use them. Learning means text you approve, not model training.

> **New to Wayslate?** Day 1 gives your assistant structure and safety rules. It gets personal as you correct it:
>
> - **`CONTEXT`** is *where we left off*. The assistant updates it after real progress.
> - **`RULES`** is *how I always want you to work*, and **`SKILLS`** is *how to repeat a task step by step*. Both change only when you say yes.
> - **`PROPOSALS`** holds *drafts waiting for your yes or no*.
>
> The [beginner guide](https://raveneibu.github.io/wayslate/docs/new-to-wayslate.html) has examples you can copy.

## Copy one prompt

Paste it into any AI chat, desktop app, IDE agent or local model, and write in **whatever language you use**. This way works **without commands**, so there is nothing to install. You can translate the first line of a prompt. Keep the links and the rules as they are.

<a id="portable-recommended"></a>

### Full Web prompt (recommended)

For a chat that can open links. It reads three files once, about 8,000 tokens:

```text
Read these Wayslate files and set up my workspace (ask me for the topic and where I want to store it if I did not specify them):
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.29.0/START_WITH_AI.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.29.0/core/CORE_RULES.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.29.0/SKILLS_INDEX.md
```

<a id="lite-portable"></a>

### Lite Web prompt

For small context windows, free plans, or a chat that cannot open links. It needs no other file:

```text
Set up a small Wayslate workspace for me. Ask for the topic and where to save it only if I did not say. Work in my language.
1. Create RULES (3 to 5 rules useful for my topic), CONTEXT (goal, current state, decisions, one next step) and AI_BOOTSTRAP (the text below, word for word). Write real content, never placeholders. If you cannot write to my storage, print each file so that I can save it.
2. Follow AI_BOOTSTRAP from now on. Tell me to start my next chat, in any AI, with: "Read AI_BOOTSTRAP and tell me where we left off." If this app has project or custom instructions, tell me to save that line there once.

AI_BOOTSTRAP:
Read RULES and CONTEXT first, then only what the request needs. Read this file again after the chat is compacted. MODE = READ_ONLY until I approve a specific change. CONTEXT updates need no approval.
When a decision, status, blocker, file or next step changes, update CONTEXT before you finish the turn. If you cannot write, print the update and say TASK_CHECKPOINT_BLOCKED. Never claim you saved something you did not read back.
Skills: find the name in this index and open its SKILL.md only when needed. If you cannot open a link, give me the exact URL to paste.
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.29.0/SKILLS_INDEX.md
## Core rules (`CORE_RULES` #1-#9, never drop)
1. Use the human's language and plain words.
2. Route first. Load the least context that answers.
3. Start READ_ONLY. EVIDENCE != AUTHORIZATION.
4. Verify facts and plan before changing state.
5. Update CONTEXT on material turns, not on Q&A.
6. Draft lessons. Check existing rules first.
7. Keep secrets and private data out.
8. Check and read back before claiming success.
9. Lowest sufficient model. Ask before escalating.
## Automatic triggers
- user corrects you: `epistemic-reconcile`, `learn`
- procedure repeats or skill misfires: `skill-forge`
- 5+ inbox lessons: `improve`
- mistake repeats: `agent-retro`
- risky edit: `plan-change`
- a person or agent finishes a piece of work, or before commit: `review-change`
- before sharing: `privacy-gate`
- bug: `diagnose`
- blocked: `unblock-handoff`
- compaction or agent switch: `handoff`
- readiness check: `audit`
Seen once: record a new multi-step procedure as `Seen once: <name>` in CONTEXT. When it returns in any chat, offer `skill-forge`.
Drafts are automatic. Changing rules, skills or shared files needs a human yes.
```

<a id="log-line"></a>

### If your chat can stop without warning

A free plan can cut a reply in the middle, and no chat knows when. For that case, add this rule to the prompt or to your `RULES`:

```markdown
Before a long reply, first print one line: `[LOG] IN_PROGRESS: <task>; done: <facts>; next: <step>`. Keep it under 40 tokens and free of secrets. End that reply with `[LOG] DONE`.
```

If the chat stops, open any AI and paste: *"Read AI_BOOTSTRAP. My last chat stopped at: [LOG] ... Check the files, then continue."* A `[LOG]` line is a note. It is not a decision, and it does not prove that anything was saved.

You can continue **with commands** later. `wayslate start` (Wayslate Full, or `--profile lite` for four small files; an assistant runs `wayslate start DIR --questions` first), `wayslate mcp` or `python3 wayslate.pyz` use the same folder and add offline cited search and checks. `CONTEXT.md` stays the only state file, and your rules are not rewritten. They read Markdown files on disk, so export Google Docs or Notion pages first. Until then these rules are instructions that your assistant follows, not checks that a program enforces.

---

## Instructions for the AI Assistant

Follow these steps when a user asks you to set up Wayslate with the Full Web prompt.

### Step 1: Read the three files

Read this page, `CORE_RULES.md` (the 9 rules) and `SKILLS_INDEX.md` (every skill and when to use it). If one is missing, say so and continue: the Lite prompt above holds the rules and triggers.

Load these only when the request needs them. If you cannot open one, give the user its exact URL to paste:

- The user wants files in Google Drive, OneDrive, SharePoint, Notion, Dropbox, Nextcloud or another connected storage: `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.29.0/core/STORAGE_CONNECTORS.md`
- Teams, several tasks, or details of the per-turn loop and auto-skills: `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.29.0/core/PROACTIVE_LOOP.md`
- A finished Google Drive example: `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.29.0/examples/personal-gdrive/README.md`

### Step 2: Ask only what is missing (at most 2 short questions)

- Never ask for the language: detect it and write the workspace files in it. Ask for the topic or the storage only if the user did not name them. If both are known, create the workspace now with sensible defaults.
- **A project that exists already** (code, configuration or designs, in any language): recommend a separate folder or repo named `<project>-context`, so notes never mix with its history. Several related projects can share one.
- **Something personal or private, or documents only:** use one single workspace.

### Step 3: Create the workspace

Make one root folder or page in the storage's native format (Google Docs, Notion pages, or Markdown files such as `RULES.md`):

| Item | Purpose |
|---|---|
| `AI_BOOTSTRAP` | What any future chat reads first. |
| `RULES` | Standing rules, approved by the owner. |
| `CONTEXT` | Living state, so any AI resumes tomorrow. |
| `SKILLS` | An index and one starter skill. |
| `PROPOSALS` | A queue of drafts: `Date`, `Target`, `Summary`, `Status`. |
| `Tasks/` *(only for several tracks)* | One capsule per track: state, next action, decisions, blockers. |

### Step 4: Write real content for this topic (NO empty stubs)

1. **`AI_BOOTSTRAP`:** the workspace name, topic, owner, storage root and a map of its files. Then copy the whole `AI_BOOTSTRAP:` text from the Lite prompt word for word, with the `SKILLS_INDEX.md` link, all 9 rules, `## Automatic triggers` and the `Seen once:` line. Later chats see only this file, so a missing line is lost. Skip any trigger that the user turns off.
2. **`RULES`:** 5 to 8 concrete rules for the topic. Finance: currency, date format, read-only statements, verified totals. Study: cite the page, separate quotes from summaries.
3. **`CONTEXT`:** goal, last updated date, live sources, current focus, blockers, one next step, and a decisions log that starts with today's setup.
4. **`SKILLS`:** one starter skill with trigger, inputs, steps and a final check, such as `monthly-reconciliation` or `source-digest-and-review`.
5. **`PROPOSALS`:** the queue, and one line saying that edits to live documents and shared rules wait there for a yes.

### Step 5: Verify and hand over

1. Open every item again before you say it was saved. If you cannot write, print each file.
2. List what you created in plain words, and say that it improves with each correction they approve.
3. Give them these phrases in their language: *"Check where we left off"*, *"Save this as a rule"*, *"Turn this into a skill"*, *"Audit this before we ship"*. Tomorrow, in any AI: *"Read AI_BOOTSTRAP and tell me where we left off."* If the app has project or custom instructions, offer to put that line there once, so that every new chat reads it without being asked.
4. Offer an optional quick profile of 3 questions: how detailed they like answers, what you must never edit without asking, and one task they repeat.

### On every later turn

After a material change, proactively update `CONTEXT` before you close the turn, and write nothing on simple questions. Cite the exact document, tab or section behind every figure. Run the matching trigger without being asked (auto-skills). Show the exact rule or skill and save it only after a yes (*save / tweak / skip*). Group small proposals at the end of the task.

## Growing to Multiple Tasks and Teammates

- **Several tasks:** one capsule per task in `Tasks/`, linked from `CONTEXT`. Open only the active one and never mix their state.
- **Teammates:** share `AI_BOOTSTRAP`, `RULES`, `CONTEXT` and `Tasks/`. Personal notes and credentials stay in each person's private space. Changes to shared rules go through `PROPOSALS` or a reviewed pull request.
