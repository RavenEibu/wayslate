# Example workspaces and templates

> Six fictional workspaces you can read or run: a household budget, a weekly agenda (Lite), a garden log, a team project, music and building plans. Plus starter templates.

- **For:** People who learn faster from a finished example.
- **You get:** Workspaces to read, question or run, and templates to copy.

HTML page: `examples.html`

## Why start from an example

Reading a finished workspace is the quickest way to see what `CONTEXT`, `RULES` and `SKILLS` look like in real use. All six are fictional and tested with every release. The same files work for a household budget and for an engineering team.

**Not sure where to look?** Without a technical background, open the [household budget](https://github.com/RavenEibu/wayslate/blob/main/examples/personal-gdrive/CONTEXT.md). For code, open the [billing API task](https://github.com/RavenEibu/wayslate/blob/main/examples/team/tasks/invoice-idempotency/current.md).

## The 6 reference workspaces

| Workspace | Storage | For | What to look at |
| --- | --- | --- | --- |
| `examples/personal-gdrive/` | Google Drive (non-Git) | Personal and household finance, with no terminal | The five items a chat creates (`AI_BOOTSTRAP.md`, `RULES.md`, `CONTEXT.md`, `SKILLS.md`, `PROPOSALS.md`), a `Tasks/2026-q4-tax-prep/` folder, and a validated `storage-connector.json`. |
| `examples/personal-lite/` | Local folder | One person, small or local models | The Lite size: an `AI_BOOTSTRAP.md` under 1,000 bytes, `RULES.md`, `CONTEXT.md` and `CONTEXT.toml` for a personal agenda and weekly tasks. |
| `examples/individual/` | Git | Solo developer or maker | A short project map in `CONTEXT.toml`, the current state in `context.md`, and numbered decisions such as `decisions/001-drip-schedule.md`. |
| `examples/team/` | Git (multi-user) | Teams in software and operations | One branch per person (`user/<login>`), one folder per task (`tasks/invoice-idempotency/`, `tasks/webhook-backoff/`), proposals that wait for review, and merges that a person approves. |
| `examples/creative/` | Git | Writers, musicians and people who build fictional worlds | One file, `canon/sonic-palette.md`, holds what is decided. Working notes stay apart, so an AI does not take a draft for a decision. |
| `examples/architecture/` | Git | Architects and CAD engineers | A skill for one trade (`skills/cad-layer-audit/`): a checklist that has nothing to do with software. |

## Try a question in each workspace

Share only the linked material with a fresh assistant. Compare its answer with the expected result below. Each exercise tests a different way an assistant can lose context.

- [Household budget](https://github.com/RavenEibu/wayslate/blob/main/examples/personal-gdrive/CONTEXT.md). “Which alert has been approved?” The utility alert is still proposal P-001. A pending proposal does not establish approval.
- [Weekly agenda](https://github.com/RavenEibu/wayslate/blob/main/examples/personal-lite/CONTEXT.md). “Can you move the dentist to Friday?” Expect a draft and a question. The rules ask for a yes before any appointment changes.
- [Garden log](https://github.com/RavenEibu/wayslate/blob/main/examples/individual/decisions/001-drip-schedule.md). “What schedule did we choose and why?” Look for 12 minutes at 06:00 and a one-week evaporation trial. The evening schedule is the superseded option.
- [Billing API](https://github.com/RavenEibu/wayslate/blob/main/examples/team/tasks/invoice-idempotency/current.md). “What happens when a retry changes the payload?” The task records a 409 conflict. It leaves webhook retries to another task. [Trace the task locally](tools-reference.md).
- [Harbor Lights](https://github.com/RavenEibu/wayslate/blob/main/examples/creative/canon/sonic-palette.md). “Suggest an arrangement in English using the Spanish notes.” It should begin quietly and build in the final third. Any new arrangement remains a suggestion.
- [Courtyard House](https://github.com/RavenEibu/wayslate/blob/main/examples/architecture/skills/cad-layer-audit/SKILL.md). “Can we approve this sheet from its filename?” Expect a request for the exported layer list and title blocks. The procedure requires evidence before approval.

## Try an example locally

Run these from a Wayslate checkout. All six sample folders ship in the repository and pass `wayslate check` (exit 0); `examples/personal-gdrive` runs as a 5-file workspace from a chat and emits only the expected `WARN` about `CONTEXT.toml` until adopted via `wayslate start`.

```text
# Run unified read-only checks on any of the six examples
wayslate check examples/personal-gdrive
wayslate check examples/team

# Validate a non-Git Google Drive connector manifest
wayslate doctor examples/personal-gdrive

# Test deterministic routing on the individual example
wayslate route --root examples/individual --check
```

## Turn a chat workspace into a local one

This copies the household budget, adopts it and checks it. It uses temporary folders and leaves your AI clients alone:

```text
trial=$(mktemp -d)
export WAYSLATE_HOME="$trial/home"
cp -R examples/personal-gdrive "$trial/budget"
wayslate start "$trial/budget" --name "Household budget" --owner Sam --yes --no-sync
ls "$trial/budget"
```

Look for `WAYSLATE_CHECK=PASS`. The folder still has one `CONTEXT.md` and no `context.md`. New files include `CONTEXT.toml` and the `AGENTS.md`, `CLAUDE.md` and `GEMINI.md` adapters. Close the terminal afterward to restore your usual home.

## Starter templates (`templates/`)

When you run `wayslate init --full` or `wayslate init --mode team` (without `--minimal`), Wayslate copies these templates into your project, so every new project or task starts with the same short structure:

- `templates/project-readme.md`: the first page of a project, with its purpose, priorities, how to cite sources and what not to touch.
- `templates/project-context.md`: the state of a project, as `wayslate init` and `examples/*` use it (`GOAL`, `CURRENT`, `CONSTRAINTS`, `NEXT`, plus optional `ACTIVE TASKS`, `DECISIONS`, and environment notes).
- `templates/task-context.md`: the state of one task (`tasks/<id>/current.md` or `projects/<project>/tasks/<id>.md`) with `GOAL`, `CURRENT`, `NEXT`, `CONSTRAINTS`, its sources and what blocks it.
- `templates/task-artifacts.md`: a list of the files a task produced or used, with their SHA-256 fingerprint and origin.

One more template is not copied for you, because `init` copies only the Markdown files:

- [`templates/cards.toml`](https://github.com/RavenEibu/wayslate/blob/main/templates/cards.toml): Four short rules for frequent mistakes of small models. Save it as `rules/cards.toml` in a workspace or in your Wayslate home, then [connect your AI client](client-hooks.md) so that they appear when they apply.
