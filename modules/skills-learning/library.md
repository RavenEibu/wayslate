# Skill library and delegation criteria

This file lives in your Wayslate home (`$WAYSLATE_HOME/library.md`) and is yours to edit. Agents read it before delegating and `/improve` proposes changes to it from your lessons and routing logs.

Everything generic (rules, skills, lessons, tool messages) is written in **English**. Each person gets answers in their own language: `wayslate lang` prints it from `config/humans.toml` (`auto` = the language they write in). Project files follow each project's own language rules.

## 1. Active skills vs. catalog

- **Active** (`skills/`): linked into your configured providers by `wayslate sync`.
- **Catalog** (`catalog/<source>/<skill>/`): optional first-party Apache-2.0 skills (`catalog/wayslate/`) and vendored third-party MIT skills (`catalog/mattpocock/`, `catalog/pstack/`) kept with their license and pinned source (`catalog/<source>/SOURCE.md`). Not linked to any provider until activated, so they cost zero context.
- **Lifecycle** (`skill-forge`): measure with `wayslate skills usage`; `/improve` proposes `wayslate skills activate <catalog-skill>` when a case needs one and `wayslate skills retire <skill>` for skills with verified log coverage showing 60+ days of zero use (moved to `catalog/retired/`, never deleted). Both go through a proposal and `wayslate apply`.

## 2. Strengths per provider (user-fillable template)

Wayslate ships with zero pre-seeded vendor preferences. Fill this table with the providers, clients, or local models you actually use, and refine it from your own measured evidence (`wayslate route-log summary`):

| Provider / Model | Best for | Avoid for | Notes / Evidence |
|---|---|---|---|
| `<fast-or-cheap-model>` | Bulk reading, file sweeps, formatting, mechanical edits | High-risk architecture or ambiguous design | Fill from `route-log` |
| `<scoped-coder-model>` | Scoped implementation with clear criteria, scripts, data tasks | Open-ended multi-system design | Fill from `route-log` |
| `<frontier-reasoning-model>` | Hard multi-file design, risk analysis, complex debugging | Low-value bulk reading or repetitive sweeps | Fill from `route-log` |
| `<local-or-private-model>` | Private/offline data, zero-egress routine passes | Long open-ended design; keep prompts compact | Fill from `route-log` |

Rule of thumb: use your strongest available model for high-risk design and orchestration; send bulk reading and mechanical sweeps to a fast, low-cost model; send scoped implementation to a sandboxed runner; run final reviews with a different provider or fresh read-only session than the author.

## 3. Your setup

Record here what is specific to you (accounts, machines, installed clients, local model endpoints, where each agent runs, and pinned versions), so agents stop rediscovering it.
