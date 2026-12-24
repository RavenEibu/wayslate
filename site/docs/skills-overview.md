# How skills work

> A skill is a saved recipe for a task you repeat. Any AI assistant can follow it.

- **For:** Anyone who repeats a task and is tired of explaining it.
- **You get:** How to ask for a skill, add one, change one or retire one.

HTML page: `skills-overview.html`

**In plain words: what is a skill?**

Think of a **skill** as a saved recipe or checklist for a job you repeat (reconciling monthly statements, scaling a recipe, reviewing a draft). **Rules** apply to every conversation. A skill stays out of the way until its job comes up. To make one, tell your assistant, “We do this every month. Turn this into a skill.” New here? See [New to AI? Start here](new-to-wayslate.md).

## Skills you can ask for today

You do not need to know their names. Ask for the result, or name the skill if you prefer:

| You say | Skill | What you get |
| --- | --- | --- |
| “Audit this before we ship.” | [audit](skills-active.md#audit) | Each promise tested, with evidence. Works for software, documents, finances and agent instructions. Changes nothing. |
| “Plan this change before touching anything.” | [plan-change](skills-active.md#plan-change) | Checked facts, a preview and a way back. |
| “Go through these with me one at a time.” | [one-by-one-triage](skills-active.md#one-by-one-triage) | One clear decision per message, with a recommendation. |
| “Explain that simply.” | [explain-simply](skills-active.md#explain-simply) | The same answer without jargon. |
| “Prepare this for someone else to continue.” | [handoff](skills-active.md#handoff) | A short document another person or AI can pick up. |
| “Turn this into a skill.” | [skill-forge](skills-active.md#skill-forge) | A new recipe, drafted for your approval. |

Twelve skills also [start on their own](proactive-loop.md#choose-what-runs-on-its-own) when their moment comes, such as `diagnose` for a bug. You can turn off each one.

## What is a Wayslate skill?

A skill is a folder with a file named `SKILL.md`, plus scripts or checklists if it needs them. A prompt gets buried in a chat. A skill stays in your files, has a history, works with any AI and is read only when its task comes up.

Wayslate ships with two tiers:

- **Active Skills (36):** Core portable skills under `modules/skills-learning/skills/` and `modules/team/skills/`. Linked into your AI providers via `wayslate sync`. See the [Active Skills Guide (36)](skills-active.md).
- **Inactive Catalog (102):** Optional skills under `modules/skills-learning/catalog/` (first-party Apache-2.0 `wayslate/` plus vendored third-party MIT packs `mattpocock/` and `pstack/`). They consume **zero context tokens** until you explicitly activate one, because their list is kept out of the first read of a chat. See the [Inactive Catalog (102)](skills-catalog.md).

## How skills load across environments

| Mode | How skills are discovered & loaded |
| --- | --- |
| **CLI (`pipx` / `uv`)** | `wayslate init-home` seeds skills into `$WAYSLATE_HOME/skills/`. `wayslate sync` links them into every AI client installed on your computer (Antigravity, Claude, Codex, Copilot, Cursor, Gemini CLI, OpenCode, Windsurf) or listed in [providers.toml](configuration.md). |
| **MCP Server (`wayslate mcp`)** | Any MCP client calls `wayslate_skills_list` to discover skills and `wayslate_skill_read` to load the exact `SKILL.md` on demand. |
| **Portable Zipapp (`wayslate.pyz`)** | Initialize a home with `python3 wayslate.pyz init-home`, then run `python3 wayslate.pyz skills list`. |
| **Web Chat (No CLI)** | Paste the setup prompt (which includes `SKILLS_INDEX.md`). When a task needs a specific skill, paste its direct `raw.githubusercontent.com` URL from `SKILLS_INDEX.md`. For an optional one, open it in [the catalog](skills-catalog.md) and paste its text. |

## Managing skills from the CLI

```text
# List all active skills (add --catalog to include the 102 inactive skills)
wayslate skills list
wayslate skills list --catalog

# Estimate recent use from session logs (names the active clients it cannot measure)
wayslate skills usage --days 30

# Propose activating a catalog skill (writes a reviewable patch to learning/proposals/)
wayslate skills activate mattpocock/engineering/code-review --name review-checklist
```

Find `Apply with:` in the output. Review the file in `learning/proposals/` first, including scripts it adds. The command printed there uses your actual patch filename. Run it in an interactive terminal. Answering “no” leaves the proposal pending.

Applying needs a clean Git worktree rooted at the Wayslate home. It commits the change, archives the proposal and refreshes provider links. Check `wayslate skills list` for `review-checklist`, then ask your assistant to read it. `skills usage` reads recent session logs. It counts skill calls, slash commands and reads of a `SKILL.md`, and lists mere mentions apart. The numbers are estimates and can miss use, so a zero is not a reason to retire a skill.

## Import, disconnect or retire?

- `wayslate skills install ./my-checks --name project-checks` proposes importing a local folder containing `SKILL.md`. Review third-party code before use. Links and suspected secrets in text are rejected.
- `wayslate sync --only codex --dry-run` previews links. If symlinks are unavailable, sync can install managed copies. Preview removal with `wayslate sync --only codex --unsync --dry-run`. Drop the dry-run flag to disconnect that provider while keeping the home skill.
- `wayslate skills retire review-checklist` proposes moving the active skill to `catalog/retired/`. Apply the reviewed patch to finish. To bring it back, propose `wayslate skills activate retired/review-checklist` and review again.

## Creating your own skills (`skill-forge` & auto-skills)

You do not have to write skills from scratch. Under the [Proactive Loop](proactive-loop.md), whenever your AI notices a repeatable workflow (such as reconciling monthly invoices, auditing CAD layers, or running a release checklist), it proposes forging a new skill using `skill-forge`:

- **Solo mode:** Approve the proposed procedure and verify its contents in `SKILLS`. Save the text yourself if the chat lacks write access.
- **Team mode:** Ask the AI to stage the skill in `PROPOSALS` / `learning/proposals/` for human review before promotion.
