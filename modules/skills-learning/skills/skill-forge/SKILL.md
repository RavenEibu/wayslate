---
name: skill-forge
description: Create, improve, activate and retire reusable skills in any domain, from finance to software. Fire automatically when a multi-step procedure repeats, a skill misses a step or causes a correction, a catalog skill fits, or unused skills pile up. Also for "turn this into a skill".
---

# Skill forge

A skill is a procedure the agent loads only when it applies. Your Wayslate home (`$WAYSLATE_HOME`) keeps a small set of **active** skills (`skills/`, linked into every provider) and a large **catalog** of inactive ones (`catalog/<source>/`, vendored from the sources the user chose). Skills earn their place by use: learn from lessons, pull from the catalog when a need appears, forge new ones when nothing fits, and retire what nobody uses.

**No tools in this chat?** Then you cannot save anything, not even in memory. Print the text as one copy-ready block, and end with one line that says it is not saved and where the user should paste it.

## Proactive mode by default

Do not wait for the user to remember skill commands. Watch during normal work and propose the smallest helpful action in the user's detected language:

- **Default (Easy / Solo):** Show a compact draft directly in chat and ask for a one-tap decision (*"We have done this twice. Want me to save this short skill? (save / tweak / skip)"*). When multiple small skill tweaks appear in one session, bundle them into one compact summary at task close instead of interrupting mid-task (batching delays only the draft, never approval). Once the user says yes, save it right away with the commands in [Save an approved skill](#save-an-approved-skill).
- **Count across chats:** The first time you see a multi-step procedure, add `Seen once: <name>` to the workspace `CONTEXT`. Check those lines before calling a procedure new. When one returns, offer the skill, and remove the line once the user decides.
- **Opt-out:** Do not start on your own if `disabled_triggers` in `$WAYSLATE_HOME/config/autonomy.toml` or the workspace `CONTEXT.toml` lists `skill-forge`. Still run when the user asks.
- **Advanced / Team:** Stage every activation, edit, creation, or retirement as a proposal in `learning/proposals/` (or branch/PR); apply only after explicit human approval (`wayslate apply` + `wayslate sync`).

## The cycle

1. **Measure**: check usage (`wayslate skills usage --days 60` when CLI is present, or observe which workspace skills actually fire).
2. **Pull**: a case needs something the active set lacks -> look in the catalog first (`wayslate skills list --catalog`), read the candidate, and propose activating/adapting it (`wayslate skills activate <source>/<path> [--name <english-name>]`).
3. **Forge**: nothing in the catalog fits -> proactively offer to create a new skill (below).
4. **Improve**: a skill missed a step or needed a user correction -> proactively offer to patch that skill right after finishing the task.
5. **Retire**: an active skill sits unused for 60+ days with no recent lesson pointing at it -> offer to move it to `catalog/retired/` (`wayslate skills retire <skill>`, never deletes). Ask before retiring manual skills (`disable-model-invocation: true`).

## When to forge a new one

- `/improve` grouped 2+ lessons that no existing skill can absorb.
- The user explained the same procedure twice, or asks for a skill.
- A new domain shows up (a project, a trade, a recurring personal task) with its own steps, vocabulary or checks.

Before forging, check `$WAYSLATE_HOME/skills/` and the project's own skills (`rg -l <keyword>`): extending an existing skill beats creating a new one.

## Where it lives

- **Generic** (useful for any person or project): `$WAYSLATE_HOME/skills/<name>/`. Never edit these files in place: they are tracked, and uncommitted edits make every later `wayslate apply` stop with exit 4. In Default (Easy / Solo) mode, save after the user confirms in conversation; in Advanced / Team mode, leave the proposal for review.
- **Project or workspace specific**: the workspace's own `SKILLS` surface (`Skills/` folder in Drive/Notion/local or `skills/` in a Git repo). In Default (Easy / Solo) mode, write after user confirmation; in Advanced / Team Git repos, use the project's normal branch and PR/MR flow.
- **About one person**: not a skill; it goes to that person's `RULES` or personal context.

## Save an approved skill

Both paths create a proposal, commit it, and refresh the links in every client. Pass `--yes` only after the user has approved that exact text.

**New skill:** write the draft outside `$WAYSLATE_HOME/skills/`, for example in a temporary folder.

```bash
wayslate skills install <draft-folder> --name <name>   # prints the proposal path
wayslate apply <proposal>.patch --yes
```

**Edit to an existing skill:** change a clone and turn the difference into a proposal.

```bash
WAYSLATE_HOME="${WAYSLATE_HOME:-$HOME/.wayslate}"   # the default when it is not set
git clone -q "$WAYSLATE_HOME" <temporary-folder>/clone
# edit <temporary-folder>/clone/skills/<name>/SKILL.md
git --no-pager -C <temporary-folder>/clone diff --output="$WAYSLATE_HOME/learning/proposals/<slug>.patch"
wayslate apply <slug>.patch --yes
```

Without the CLI (chat-only, Drive, Notion), edit the workspace's `SKILLS` surface after the user says yes.

## How

1. **Name**: short, kebab-case, verb or noun (`review-change`, `monthly-reconcile`). Keep generic `$WAYSLATE_HOME` skill names in English and check they do not clash with built-in commands of the user's AI client.
2. **Description** (one or two sentences): what it does and exact triggers ("Use for ..., when ..."). The description is what makes it fire; test it against two real phrasings the user has used.
3. **Body**: steps in imperative, each one checkable; known traps with the evidence that taught them; what not to do. Under ~60 lines; long reference material goes in a sibling file the skill points to.
4. **Language**: write generic `$WAYSLATE_HOME` skills in English so they stay portable; write workspace-local skills in the workspace's declared language. Output toward the human follows automatic language detection (`auto`, or `wayslate lang` when configured).
5. **Prove it**: run the skill once on the real case that motivated it and keep the evidence. An untested skill is a draft.
6. **Wire it**: in CLI setups, `wayslate apply` already links generic skills into all configured clients. Mention new generic skills in `library.md` through the same kind of proposal. In chat-only/Drive/Notion setups, reference the new skill from `SKILLS` or `AI_BOOTSTRAP`.

## Do not

- Copy a skill from elsewhere without reading it and adapting it to how this user works; credit the source and its license at the end.
- Put secrets, private data or work data in a generic skill.
- Create a skill for a single case or a hunch: lessons first (`learn`), skills when they repeat.
