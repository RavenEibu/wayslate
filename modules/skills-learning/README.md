# Skills and learning module

Human-governed skills and continuous learning for Wayslate. Agents capture verified lessons as cheap candidates and distill them into patches on their own. They never modify active skills directly: a human approves every change, and `wayslate apply` commits it.

## Layout

| Path | Contents |
|---|---|
| `skills/<name>/SKILL.md` | Active generic skills synced into every configured provider |
| `catalog/` | Inactive skills that can be activated on demand: first-party (`wayslate/`, Apache-2.0) and pinned third-party packs (MIT) |

In a user's Wayslate home (`$WAYSLATE_HOME`), the runtime layout adds:
- `skills/` — active skills linked into providers by `wayslate sync`
- `catalog/` — inactive and retired (`catalog/retired/`) skills
- `learning/inbox/` — newly captured lessons waiting for triage
- `learning/applied/` — processed lessons
- `learning/proposals/` — patch files awaiting human approval
- `config/humans.toml` — per-user settings, including preferred language
- `config/autonomy.toml` — automatic triggers you turned off (all are on by default)

## Learning lifecycle

1. **Capture (`learn` skill / `wayslate learn`):** When closing a task, fixing a mistake, or receiving a correction, an agent records a reusable, verified, non-trivial lesson into `$WAYSLATE_HOME/learning/inbox/`. Secret-looking values are rejected before writing; capture failures never block the task.
2. **Distill (`improve` skill):** Starts on its own at task close when 5 or more lessons are pending or 2 or more share a topic, and on request with `/improve`. Reads `$WAYSLATE_HOME/learning/inbox/*.md`, groups lessons by topic, checks existing skills and `$WAYSLATE_HOME/library.md`, inspects `wayslate skills usage` and `wayslate route-log summary`, and builds minimal git patches in `$WAYSLATE_HOME/learning/proposals/`. Lessons stay in the inbox until a patch is applied. Never edits `rules/`, `skills/` or `library.md` directly.
3. **Approve (`wayslate apply`):** The human reviews each proposal and applies accepted patches with `wayslate apply <patch>`. Applying commits the change, archives the linked lessons in `learning/applied/`, and refreshes the skill links in every client. In solo mode a plain-language yes in the chat is the review, and the agent then runs `wayslate apply <patch> --yes`.

```
agent work ──► learn (wayslate learn) ──► learning/inbox/
                                              │
                                           improve
                                              │
                                              ▼
                                  learning/proposals/*.patch
                                              │
                                    human: wayslate apply
                                              │
                                              ▼
               learning/applied/ ◄── rules/ + skills/ + library.md ──► client links
```

## Skill catalog and lifecycle

Skills earn their place by use:

- **Measure usage:** `wayslate skills usage --days 60` reports approximate skill usage from provider session logs.
- **Activate from catalog:** When a recurring need matches a vendored skill, inspect it with `wayslate skills list --catalog` and propose activation with `wayslate skills activate <source>/<path> [--name <name>]`.
- **Forge new skills (`skill-forge`):** When `improve` groups 2+ lessons that no existing skill or catalog entry covers, or when the same procedure appears twice, draft a new skill, test it on a real case, and save it with `wayslate skills install <draft>` + `wayslate apply`. A `Seen once: <name>` line in the workspace `CONTEXT` lets a new chat recognize the second time.
- **Retire unused skills:** Active skills with zero usage over 60+ days and no recent lesson referencing them are proposed for retirement with `wayslate skills retire <skill>`, which moves them to `catalog/retired/` (never deletes). Skills marked `disable-model-invocation: true` are invoked manually and require explicit user confirmation before retiring.

## Automatic triggers and opt-out

Agents start `epistemic-reconcile`, `learn`, `skill-forge`, `improve`, `agent-retro`, `plan-change`, `review-change`, `privacy-gate`, `diagnose`, `unblock-handoff`, `handoff` and `audit` without being asked when their situation appears. Turn off single triggers in `$WAYSLATE_HOME/config/autonomy.toml` or a workspace's `CONTEXT.toml`:

```toml
[autonomy]
disabled_triggers = ["agent-retro", "audit"]
```

The skill stays available on request. Core rules and your own rules cannot be turned off here.

## Language policy

- **Generic artifacts are in English:** all skills, lessons, proposals, and module docs are written in English so any person and any model can share them (see [`docs/i18n.md`](../../docs/i18n.md)).
- **Human interaction follows `wayslate lang`:** agents query `wayslate lang` (backed by `$WAYSLATE_HOME/config/humans.toml`) to respond in the human's preferred language (`auto` matches the language the user writes in).

## Active generic skills

| Skill | Invocation | Purpose |
|---|---|---|
| `agent-retro` | auto / manual | Audit agent rules files and skills for bloat, duplication, and lintable rules |
| `audit` | auto / manual | Read-only adversarial check of explicit and implied promises against cold-start evidence |
| `benchmark-checklist` | auto / manual | Seven-point checklist for performance measurements and model comparisons |
| `blast-radius` | auto / manual | Find non-grep impact of risky changes and prove key safety facts with code |
| `claim-calibrate` | auto / manual | Keep material claims at or below proven evidence layer, breadth, and contract wording |
| `client-questionnaire` | auto / manual | Turn questions only an outside stakeholder can answer into a short, ready-to-send questionnaire |
| `compact-capsule` | auto / manual | Shrink overgrown task or project state without losing decisions, then check that a new reader can resume |
| `create-verification` | manual | Generate and test a local E2E verification skill for a project |
| `deep-research` | auto / manual | Multi-source research with primary citations, counterarguments, and explicit gaps |
| `diagnose` | auto / manual | Reproducible-failure-first debugging and root-cause isolation |
| `epistemic-reconcile` | auto / manual | Classify human corrections, propagate invalidated premises, replay next step, catch recurrence |
| `explain-simply` | always on | Plain everyday language by default, technical detail on request |
| `grill` | manual | Decision-tree interview in rounds until shared understanding is reached |
| `handoff` | auto / manual | At compaction, agent change, or unfinished close, write a redacted handoff document outside Git |
| `how` | auto / manual | Read-only architectural explanation of a subsystem from real code |
| `improve` | auto / manual (`/improve`) | Distill inbox lessons into reviewable patches in `learning/proposals/` |
| `learn` | auto / manual | Record verified, reusable lessons into `learning/inbox/` via `wayslate learn` |
| `local-model-run` | auto / manual | Run small local models (about 4B to 35B) with short prompts, early exit, 1-retry rollback, and state clearing |
| `objective` | auto / manual | Work toward a command-verified done condition via `wayslate goal` |
| `one-by-one-triage` | auto / manual | Resolve what is certain first, then ask about the rest one item at a time |
| `plan-change` | auto / manual | Classify risk, verify facts, dry-run, and review before modifying state |
| `principles` | auto / manual | Compact catalog of engineering principles and when each applies |
| `privacy-gate` | auto / manual | Typed privacy projection, registry union, secret-value scan, path masking, and public-prose check |
| `promotion-review` | auto / manual | Dual-view candidate triage, novelty and breadth checks, and terminal decision receipts |
| `providers` | auto / manual | Provider strengths, model triage table, `wayslate route-log` loop, and delegation |
| `review-change` | auto / manual | Read-only review of a change by a person or an agent, with bugs, suspicions and suggestions apart, and a line that says who validated it |
| `rollout-upgrade` | auto / manual | Bring registered repositories to a new Wayslate release without touching their memory or decisions |
| `skill-forge` | auto / manual | Create, activate, improve, and retire skills driven by lessons and usage |
| `tdd` | auto / manual | Red-green-refactor in vertical slices against public seams |
| `to-spec` | manual | Synthesize a settled discussion into a structured specification |
| `tune-prompt` | manual (`/tune-prompt`) | Sharpen a request with domain terms, raw sources, method, and verification |
| `unblock-handoff` | auto / manual | Active `BLOCKED != STOP` ladder, query-shape vs capability triage, and preflighted execution handoff |
| `unslop` | manual (`/unslop`) | Strip AI prose filler and hedging while keeping facts, code, and tone |
| `why` | auto / manual | Reconstruct why code or config exists from Git history, PRs, and docs |
| `workspace-hygiene` | auto / manual | Classify scratch/dirty state, promote with readback, clean worktrees safely, and sync canonical clones |

Module-scoped skills live in their own module (for example `cooperative-sync` in [`modules/team/skills/cooperative-sync/`](../team/skills/cooperative-sync/SKILL.md)).
