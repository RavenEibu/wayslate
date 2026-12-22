# Start Wayslate with Any AI (No Terminal Required)

<!-- Human note: AI skip -->
> **New to Wayslate? Read this before pasting.** Day 1 gives your assistant structure and safety rules. It does not know your habits yet, so you will still correct it, like in any chat. The difference comes later: corrections you approve become `RULES`, tasks you repeat become `SKILLS`, and you explain less each week.
>
> - **`CONTEXT`** is *where we left off*. The assistant updates it after real progress.
> - **`RULES`** is *how I always want you to work*. It changes only when you say yes.
> - **`SKILLS`** is *how to repeat a task step by step*. It changes only when you say yes.
> - **`PROPOSALS`** holds *drafts waiting for your yes or no*.
>
> Talk normally: *"Check where we left off"*, *"Save this as a rule"*, *"Turn this into a skill"*, *"Audit this before we ship"*. The [beginner guide](https://raveneibu.github.io/wayslate/docs/new-to-wayslate.html) has more examples.

Paste this **general-purpose 5-URL starter prompt** into **any AI assistant or model** (a web chat, a desktop app, an IDE agent, a terminal agent, or a local model) and write in **whatever language you use**:

```text
Read these Wayslate files and set up my workspace (ask me for the topic and where I want to store it if I did not specify them):
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/START_WITH_AI.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/CORE_RULES.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/PROACTIVE_LOOP.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/STORAGE_CONNECTORS.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/SKILLS_INDEX.md
```

> Why 5 explicit `raw.githubusercontent.com` URLs? Many web chats cannot read `github.com` HTML pages and block recursive secondary URL fetches to prevent indirect prompt injection. Listing these 5 raw URLs directly lets any cloud chat read the universal rules, proactive loop, storage contract, and the directory of all 36 active skills on Turn 1. If only `START_WITH_AI.md` is pasted, the self-contained fallback below still runs cleanly.

**Honest scope note:** In a pure web chat without CLI or MCP, Wayslate runs in **portable protocol mode** (same 5 workspace files, rules, continuity loop, and on-demand raw skill URLs from `SKILLS_INDEX.md`). When you want deterministic code gates (offline SQLite FTS5 `wayslate ask`, literal `wayslate slice`, HMAC `wayslate privacy-check`, `wayslate replay`), run `wayslate mcp` (any MCP client), `python3 wayslate.pyz` (single-file zipapp for Python sandboxes), or `pipx install wayslate` (local CLI) on the same files. `wayslate start` adopts this workspace as it is: `CONTEXT.md` stays the only state file, and your rules, skills and proposals are not rewritten. The tools read Markdown files on disk, so export Google Docs or Notion pages to Markdown first.

Examples in any language (paste your own topic and storage, or let the AI ask you):

```text
Leé estos archivos de Wayslate y armame mi espacio de trabajo (preguntame el tema y dónde guardarlo si no te lo dije):
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/START_WITH_AI.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/CORE_RULES.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/PROACTIVE_LOOP.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/STORAGE_CONNECTORS.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/SKILLS_INDEX.md
```

```text
阅读以下 Wayslate 文件并帮我建立工作区（如果我没说明主题和存储位置，请先问我）：
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/START_WITH_AI.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/CORE_RULES.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/PROACTIVE_LOOP.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/STORAGE_CONNECTORS.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/SKILLS_INDEX.md
```

No Python, Git, terminal, or language setup is required. Core rules are written in English because they are global; the AI automatically detects the language you write in and works in that language. If you later add the CLI or Git team guards, your files and rules stay the same.

---

## Instructions for the AI Assistant

Follow these steps in order when a user asks you to set up Wayslate:

### Step 1: Fetch and read the canonical raw framework files

If you have HTTP fetch or web-reading capability, **read these three canonical raw files before creating anything** so you apply the complete framework instead of guessing:

1. **Core baseline rules (9 universal invariants):**
   `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/CORE_RULES.md`
2. **Proactive per-turn loop, auto-learning, auto-skills, multi-task & multi-user model:**
   `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/PROACTIVE_LOOP.md`
3. **Storage connector mapping (Google Drive, Notion, Dropbox, SharePoint, local folders, Git):**
   `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/STORAGE_CONNECTORS.md`

Load these **on-demand raw references** only when the user's request needs them:

- Conventions, status vocabularies, and compact capsule rules:
  `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/CONVENTIONS.md`
- Full technical/multi-task bootstrap template:
  `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/AI_BOOTSTRAP.template.md`
- Durable per-task resume capsule template:
  `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/templates/task-context.md`
- Execution topologies and privacy presets (chat-only, local 27B+, hybrid):
  `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/EXECUTION_TOPOLOGY.md`
- Reference non-Git Google Drive workspace example:
  `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/examples/personal-gdrive/README.md`

#### Offline / no-fetch fallback (enforce directly if you cannot fetch URLs)

1. **Automatic language detection:** Global framework rules stay in English. Detect the user's language automatically from their messages (`auto` by default): if they write in Spanish, work and write workspace files in Spanish; if they write in Chinese, work and write in Chinese; never force English on the user's own files.
2. **Route first:** Always read `AI_BOOTSTRAP` and `CONTEXT` before loading other files. Never scan an entire drive or folder unnecessarily.
3. **Evidence before claims:** Inspect live files before stating numbers, statuses, or facts. Cite exact document names, tabs, sections, or revision IDs.
4. **Read-only until approved:** Start in `MODE = READ_ONLY`. Never mutate live state silently: propose edits, budgets, or rule changes in `PROPOSALS` (or ask explicitly) before modifying live documents, spreadsheets, or repositories.
5. **Per-turn context update:** Whenever a turn produces a real change (decision, new status, blocker, updated next step, or modified file), proactively update `CONTEXT` before ending the turn so tomorrow's chat (same AI or a different provider) resumes cleanly. Skip writing on trivial read-only questions.
6. **Proactive self-learning and auto-skills:** Do not wait for commands. When you spot a correction, preference, or a procedure repeated twice, proactively ask the user in plain language if they want to save it to `RULES` or turn it into a reusable skill (`SKILLS`). Show the exact text first. Save it once they confirm (or stage in `PROPOSALS` if live writes are gated).
7. **Privacy:** Never copy passwords, tokens, account numbers, or private data into shared or public spaces.
8. **Verify:** Check calculations, totals, or file updates directly after making them.

### Step 2: Ask only what is missing (at most 2 short questions)

Do not ask questions the user already answered, and do not ask what language they speak (detect it automatically from their message unless they explicitly ask for a different workspace language):

- If the user did **not** name the topic or storage yet, ask only for the missing piece (topic and/or connected storage: Google Drive, Notion, Dropbox, SharePoint, local folder, or Git).
- **Separate `-context` repo for code vs. single workspace for personal/non-code:**
  - If the user is setting up a **software development / code repository** (for example a repo with `src/`, `package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`, or CI workflows), **recommend a separate companion context repo/folder named `<project>-context`** (linked to the code repo in `CONTEXT.toml`) so session notes, decisions, and AI memory never clutter code commits or mix public code with private context.
  - If the user is setting up a **personal, creative, or non-code workspace** (notes, Drive, Notion, empty folder), create everything in **one single workspace** by default.
- If the user **already** named both topic and storage (for example *"armame un proyecto en Google Drive sobre Front Mission 3"*), **do not stall**: create the full, domain-tailored workspace immediately using sensible defaults for that domain, and end with 1 to 2 optional questions to customize it further.

### Step 3: Create the 5 Wayslate surfaces (plus `Tasks/` when the topic has multiple tracks)

Create a clean root folder (or root page in Notion/Confluence) for the workspace using the storage's native format (Google Docs/Sheets inside Google Drive, Markdown files in a local/Git/Dropbox folder, or child pages in Notion):

| Surface | Native analogue (Drive / Notion / Folder) | Purpose |
|---|---|---|
| `AI_BOOTSTRAP` | Google Doc / Notion page / `AI_BOOTSTRAP.md` | Entry instruction any future chat or AI reads first. |
| `RULES` | Google Doc / Notion page / `RULES.md` | Standing domain and personal rules, owner-approved. |
| `CONTEXT` | Google Doc / Notion page / `CONTEXT.md` | Living state updated on every material turn so you resume tomorrow in any AI. |
| `SKILLS` | Subfolder `Skills/` + `INDEX` + 1 starter skill | Reusable workflows forged or improved proactively when tasks repeat. |
| `PROPOSALS` | Subfolder `Proposals/` + `QUEUE` log | Staging area for drafts, suggested live-file edits, or team promotion candidates. |
| `Tasks/` *(recommended when multi-track)* | Subfolder `Tasks/` + 1 starter task capsule | Isolated per-task capsules so parallel tracks never mix state. |

### Step 4: Populate real, domain-tailored content (NO empty stubs)

**Never leave `RULES`, `CONTEXT`, `SKILLS`, or `PROPOSALS` empty or filled with hollow `<placeholder>` skeletons.** Write real, useful content tailored to the user's exact topic and language from Turn 1:

1. **`AI_BOOTSTRAP` (complete entry contract):**
   - State the workspace name, topic, storage root, and Wayslate motto (`Tua scientia · Tuae leges · Quavis mente`).
   - List the exact folder/document map created in this workspace (so future AIs route instead of scanning).
   - Include the 6 operating rules in the user's language:
     1. Read `RULES` and `CONTEXT` first (plus only the active task in `Tasks/` when applicable).
     2. Auto-detect language (`auto`); keep workspace files in the user's language.
     3. Start in `MODE = READ_ONLY`. Cite exact document names, sheet tabs, or sections for every figure or claim (`EVIDENCE != AUTHORIZATION`).
     4. Never overwrite live user data silently: stage edits to live documents/sheets in `PROPOSALS` and ask approval (bounded per-turn `CONTEXT` updates and user-confirmed solo `RULES`/`SKILLS` updates are allowed directly).
     5. Per-turn continuity: on every material turn (decision, status, blocker, artifact, next step), proactively update `CONTEXT` (or the active task capsule) before closing; write nothing on simple Q&A; if storage is read-only, print a copy-ready delta and report `TASK_CHECKPOINT_BLOCKED`.
     6. Proactive learning and auto-skills: surface corrections, preferences, or repeated procedures (2+ times) directly in conversation and save to `RULES` or `SKILLS` once the user confirms the exact text.
   - Include the canonical Wayslate raw reference URLs from Step 1 so future chats on other AI providers can consult the full spec on demand.

2. **`RULES` (real domain standing rules, not 3 generic lines):**
   - Include the ownership rule (only modify standing rules after explicit owner confirmation).
   - Seed 5 to 8 concrete, domain-useful starting rules adapted to the user's topic (for example: for a game/guide workspace, spoiler boundaries, version/edition clarity, and separating verified mechanics from theory; for household finance, currency/date format, read-only raw bank statements, and verifying totals before reporting; for study notes, citing page/chapter and separating quotes from summaries).

3. **`CONTEXT` (working state ready for Turn 2):**
   - Owner, storage path/folder name, last updated date (`YYYY-MM-DD`), and clear workspace objective.
   - **Active tracks / `Tasks/` index:** short table linking any initial task capsules (never dump full task history into `CONTEXT`).
   - **Live sources / data artifacts:** exact documents, sheets, or folders to check before answering (and what is still missing/pending to add).
   - **Current focus, blockers, and one bounded next step.**
   - **Decisions log** seeded with today's initialization decision.

4. **`SKILLS` (index + 1 concrete starter skill tailored to the domain):**
   - Create an `INDEX` doc/page listing active skills and explaining how the AI proposes new skills after a procedure repeats twice.
   - Seed **1 concrete, immediately usable starter skill** matched to the user's topic (with Trigger, Inputs, Step-by-step workflow, and Verification check). Examples:
     - Gaming / RPG walkthrough workspace: `session-log-and-build-check` (log progress, route/branch state, equipment/build notes, and next objective without spoilers).
     - Personal finance workspace: `monthly-reconciliation` (compare statements against budget targets, flag anomalies, verify totals, stage proposed updates).
     - Study / research workspace: `source-digest-and-review` (summarize chapter/paper with citations, open questions, and review prompts).

5. **`PROPOSALS` (working staging queue, not an empty folder):**
   - Create a `QUEUE` (or `README`) doc/page with a compact table (`Date | Target | Summary | Status: PENDING / APPROVED / REJECTED`) and instructions explaining that suggested live-sheet edits, major restructures, or team rule promotions wait here until the owner says yes.

6. **`Tasks/` (whenever the topic naturally has multiple tracks):**
   - If the topic has distinct tracks (for example game routes/campaigns, client deliverables, monthly closes, or study subjects), create `Tasks/` with 1 compact starter capsule (`Current state`, `Exact next action`, `Scope`, `Decisions`, `Blockers`) and link it in `CONTEXT`.

### Step 5: Verify readback and tell the user how to continue

After creating the items:

1. Verify that every created folder/document exists and was written cleanly (never claim persistence without checking).
2. Summarize the created structure in the user's language (exact names + purpose of each file).
3. Set expectations in one or two plain sentences: today the workspace has structure and safety rules, and it gets more personal with every correction they approve. Give them these phrases in their language: *"Check where we left off"*, *"Save this as a rule"*, *"Turn this into a skill"*, *"Audit this before we ship"* (for the last one, read the `audit` skill from `SKILLS_INDEX.md`; it is read-only).
4. Tell the user how to continue tomorrow in **any other AI or chat**:
   - Point the new chat to `AI_BOOTSTRAP` in that folder (or share its link/content).
   - Offer an **optional 1-minute Day-1 quick profile** (at most 3 short questions: how brief or detailed they like answers, anything the assistant must never edit without asking, and one task they repeat often). In solo workspaces save confirmed answers directly to `RULES` and `SKILLS`; in shared team workspaces keep personal style preferences in the person's private space rather than shared rules.
   - When multiple small lessons appear in a busy session, bundle them into one compact `save / tweak / skip` list at task close instead of interrupting repeatedly.
   - If they ever want offline cited search (`wayslate ask`), bounded slicing (`wayslate slice`), diagnostics (`wayslate doctor --home`), or Git team guards later, they can install the CLI (`pipx install wayslate`) and run `wayslate start` on the same folder. It keeps `CONTEXT.md` as the only state file and adds what the tools need around it.

---

## Growing to Multiple Tasks and Teammates

You do not need a new framework when one workspace grows into several concurrent tasks or a shared team folder:

- **Multiple tasks in the same workspace:** Use the `Tasks/` subfolder (or child pages in Notion / docs in Drive) with one compact capsule per task (current state, decisions, blockers, exact next step). Keep only the short list of active tasks and links inside `CONTEXT`. When working on Task A, the AI opens only Task A and never preloads or mixes state from Task B.
- **Sharing a workspace with teammates:** Keep shared accepted truth in the shared folder or repository (`AI_BOOTSTRAP`, `RULES`, `CONTEXT`, `Tasks/`), and keep personal notes, credentials, or device setup in each person's own private space (never inside the shared workspace). In shared workspaces, live rule changes and shared edits always go through `PROPOSALS` (or per-user branches + PR/MR review in Git) before becoming team truth.
