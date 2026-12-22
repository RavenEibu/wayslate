# Wayslate Skills & Core Index (Raw URL Directory)

Generated index of Wayslate's active skills and on-demand core specs with direct `raw.githubusercontent.com` URLs.

- **In CLI (`pipx install wayslate`) or MCP (`wayslate mcp`):** all active skills and tools load automatically (`wayslate skills list`, `wayslate_skill_read`).
- **In single-file Python sandboxes (`wayslate.pyz`):** run `python3 wayslate.pyz skills list` or `python3 wayslate.pyz mcp` with zero install.
- **In pure web chats (no CLI, no MCP):** paste the raw URL of any skill below when a task needs it (many web chats block crawling secondary links automatically, so ask the user to paste the exact raw URL if you cannot fetch it directly).

## Active Skills (36 portable `SKILL.md` modules)

| Skill | Purpose | Direct raw URL |
|---|---|---|
| `agent-retro` | Audit agent instructions (AGENTS.md, CLAUDE.md, GEMINI.md, skills and briefs) to remove duplicates, rules with no effect and ru... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/agent-retro/SKILL.md` |
| `audit` | Run a strictly read-only (MODE = READ_ONLY) adversarial audit of any system, codebase, document set, budget/financial record, c... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/audit/SKILL.md` |
| `benchmark-checklist` | Review a performance measurement or a model comparison before reporting it or acting on it (bottleneck, tuning, limits, errors,... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/benchmark-checklist/SKILL.md` |
| `blast-radius` | Assess what a change can break outside its diff (beyond grep) and prove with executed code the key fact that makes it safe. Use... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/blast-radius/SKILL.md` |
| `claim-calibrate` | Audit technical drafts, design docs, summaries, and knowledge candidates so every material claim stays at or below its supporti... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/claim-calibrate/SKILL.md` |
| `client-questionnaire` | Turn unresolved project questions that only a client, partner, or external stakeholder can answer into a concise, prioritized,... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/client-questionnaire/SKILL.md` |
| `compact-capsule` | Compact overgrown task or project state capsules under semantic compactness laws without losing decision atoms, provenance, or... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/compact-capsule/SKILL.md` |
| `cooperative-sync` | Run read-only peer drift checks across user branches with wayslate team-status, verify unified wayslate-user-receipt/v1 receipt... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/team/skills/cooperative-sync/SKILL.md` |
| `create-verification` | Generate a local E2E verification skill for a project or service that has no automated real-behavior tests (startup, health che... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/create-verification/SKILL.md` |
| `deep-research` | Run rigorous, multi-source deep research on any topic: across the web, inside a repository or multi-repo codebase, or combining... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/deep-research/SKILL.md` |
| `diagnose` | Diagnose bugs or performance regressions by first building a reproducible command that fails with the exact symptom, before the... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/diagnose/SKILL.md` |
| `epistemic-reconcile` | Classify human corrections, propagate invalidated premises across plans and claims, replay the next action, and detect recurren... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/epistemic-reconcile/SKILL.md` |
| `explain-simply` | Default communication baseline: explain plans, findings, and changes in plain everyday language without programming or tooling... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/explain-simply/SKILL.md` |
| `grill` | Interview the user relentlessly about a plan, decision, or idea until there is shared understanding, working open design branch... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/grill/SKILL.md` |
| `handoff` | Compact the current thread into a handoff document stored in a clear out-of-repo location so another agent or a new session can... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/handoff/SKILL.md` |
| `how` | Explain how a subsystem or flow works by reading the real implementation (architecture, data flow, boundaries and the recommend... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/how/SKILL.md` |
| `improve` | Distill the lessons in $WAYSLATE_HOME/learning/inbox into reviewable proposals for rules/user.md, skills, and library.md withou... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/improve/SKILL.md` |
| `learn` | Record reusable lessons from daily work so every configured AI assistant improves. Use when closing a task, after fixing your o... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/learn/SKILL.md` |
| `local-model-run` | Execute coding and reasoning tasks on small local models (<=27B) using compact P0 prompts, deterministic early exit, 1-retry an... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/local-model-run/SKILL.md` |
| `objective` | Work toward a verifiable objective without stopping before it holds, across any AI client, using `wayslate goal` as the shared... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/objective/SKILL.md` |
| `one-by-one-triage` | Resolve everything deterministic first, then triage remaining ambiguous items strictly one per turn using human-readable refere... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/one-by-one-triage/SKILL.md` |
| `plan-change` | Plan, dry-run, and review a non-trivial change before executing it. Use before modifying multiple files, configs, permissions,... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/plan-change/SKILL.md` |
| `principles` | A compact catalog of engineering principles (prove it works, subtract before adding, fix root causes, encode lessons in structu... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/principles/SKILL.md` |
| `privacy-gate` | Run pre-persistence privacy checks with wayslate privacy-check: typed privacy projection preserving provenance, multi-source pr... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/privacy-gate/SKILL.md` |
| `promotion-review` | Triage reusable learning and knowledge candidates with separate proposer and maintainer/steward views, check novelty and scope... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/promotion-review/SKILL.md` |
| `providers` | Provider-neutral delegation and model-tier triage using your own measured setup in $WAYSLATE_HOME/library.md and wayslate route... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/providers/SKILL.md` |
| `review-change` | Review a diff, PR or branch read-only along two separate axes (Specification and Standards), reporting only verified findings w... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/review-change/SKILL.md` |
| `rollout-upgrade` | Roll out a new Wayslate release across registered consumer repositories using an adoption registry. Enforces allowlist plus sco... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/rollout-upgrade/SKILL.md` |
| `skill-forge` | Proactively learn, forge, improve, and manage reusable skills across any domain (finance, personal life, architecture, writing,... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/skill-forge/SKILL.md` |
| `tdd` | Test-driven development (red-green-refactor) in vertical slices against public interfaces. Use when implementing features, fixi... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/tdd/SKILL.md` |
| `to-spec` | Turn the current conversation and what you know of the codebase into a written spec (problem, solution, user stories, implement... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/to-spec/SKILL.md` |
| `tune-prompt` | Deepen and sharpen a request or prompt before executing it (real technical terms, the right raw material, a professional method... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/tune-prompt/SKILL.md` |
| `unblock-handoff` | Treat BLOCKED as an active investigation state: exhaust cheap authorized routes, separate query-shape timeouts from capability... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/unblock-handoff/SKILL.md` |
| `unslop` | Clean up technical prose, READMEs, notes and PR descriptions by removing typical AI filler and tics, preserving code, paths, nu... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/unslop/SKILL.md` |
| `why` | Explain why a piece of code, configuration or threshold is the way it is, reconstructing the decision from commit history, PRs... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/why/SKILL.md` |
| `workspace-hygiene` | Classify dirty checkouts and temporary scratch before cleanup, promote durable outputs with readback, inspect and apply exact-f... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/workspace-hygiene/SKILL.md` |

## Inactive Skill Catalog (100 optional skills)

Wayslate also bundles **100 optional catalog skills** under `modules/skills-learning/catalog/` (zero context cost until activated via `wayslate skills activate <id>`):

| Pack | Skills | License |
|---|---|---|
| `wayslate/` | 1 | Apache-2.0 (Wayslate first-party) |
| `mattpocock/` | 39 | MIT (third-party; `mattpocock/LICENSE`) |
| `pstack/` | 60 | MIT (third-party; `pstack/LICENSE`) |

### First-Party Optional Catalog Skills (Apache-2.0)

| Catalog ID | Purpose | Direct raw URL |
|---|---|---|
| `wayslate/linux-ops-safety` | Operational safety checklist for Linux, zsh/bash shells, POSIX ACLs (setfacl), btrfs/ZFS storage, Ansible check mode, SSH/syste... | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/catalog/wayslate/linux-ops-safety/SKILL.md` |

## On-Demand Core Specifications

| Spec | Direct raw URL |
|---|---|
| `core/AI_BOOTSTRAP.template.md` | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/AI_BOOTSTRAP.template.md` |
| `core/AUTHORITY.md` | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/AUTHORITY.md` |
| `core/BENCHMARK_INTEGRITY.md` | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/BENCHMARK_INTEGRITY.md` |
| `core/CONTEXT_COMPILER.md` | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/CONTEXT_COMPILER.md` |
| `core/CONVENTIONS.md` | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/CONVENTIONS.md` |
| `core/DISCOVERY_ROUTING.md` | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/DISCOVERY_ROUTING.md` |
| `core/EVIDENCE.md` | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/EVIDENCE.md` |
| `core/EVOLUTION.md` | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/EVOLUTION.md` |
| `core/EXECUTION_TOPOLOGY.md` | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/EXECUTION_TOPOLOGY.md` |
| `core/FRAMEWORK.md` | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/FRAMEWORK.md` |
| `core/FRESHNESS.md` | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/FRESHNESS.md` |
| `core/PRIVACY_PROJECTION.md` | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/PRIVACY_PROJECTION.md` |
| `core/RESPONSE_CHECKPOINT.md` | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/RESPONSE_CHECKPOINT.md` |
| `core/SAFE_WRITE.md` | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/SAFE_WRITE.md` |
| `core/SOURCE_COHERENCE.md` | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/SOURCE_COHERENCE.md` |
| `core/TOOLING_BASELINE.md` | `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/TOOLING_BASELINE.md` |
