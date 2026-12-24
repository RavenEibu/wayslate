# Wayslate Skills & Core Index

Generated index of Wayslate's active skills and on-demand core specs. Read a skill's purpose here, then load its full `SKILL.md` only when a task needs it.

- **In CLI (`pipx install wayslate`) or MCP (`wayslate mcp`):** all active skills and tools load automatically (`wayslate skills list`, `wayslate_skill_read`).
- **In single-file Python sandboxes (`wayslate.pyz`):** run `python3 wayslate.pyz skills list` or `python3 wayslate.pyz mcp` with zero install.
- **In pure web chats (no CLI, no MCP):** build the raw URL from the pattern in each section. Many web chats block links the user did not paste, so if you cannot fetch it, give the user the exact URL to paste.

## Active Skills (36 portable `SKILL.md` modules)

Raw URL pattern: `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.23.1/modules/skills-learning/skills/<skill>/SKILL.md`

Exception: `cooperative-sync` is at `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.23.1/modules/team/skills/cooperative-sync/SKILL.md`.

| Skill | Purpose and when to use it |
|---|---|
| `agent-retro` | Audit agent instructions (AGENTS.md, CLAUDE.md, GEMINI.md, skills and briefs) to remove duplicates, rules with no effect and rules a tool could enforce. Use after a thread where the agent repeated a mistake, when a rules file has grown, or for "review the agents' rules". |
| `audit` | Check, strictly read-only, whether a whole system, codebase, document, budget, contract or AI workspace keeps its explicit and implied promises, starting from zero with evidence for each. Use for "audit this", "verify every promise", or release and readiness checks. |
| `benchmark-checklist` | Review a performance measurement or a model comparison before reporting it or acting on it (bottleneck, tuning, limits, errors, repeatability, relevance and whether the work actually happened). Use when measuring latency, CPU or memory, comparing local models, or claiming a measured improvement or regression. |
| `blast-radius` | Assess what a change can break outside its diff (beyond grep) and prove with executed code the key fact that makes it safe. Use before merging risky changes or for "what can this break". |
| `claim-calibrate` | Audit technical drafts, design docs, summaries, and knowledge candidates so every material claim stays at or below its supporting evidence. Use before publishing docs, finalizing specs, proposing reusable knowledge, or for "calibrate claims", "check overclaiming", or "verify evidence level". |
| `client-questionnaire` | Turn unresolved project questions that only a client, partner, or external stakeholder can answer into a concise, prioritized, ready-to-send questionnaire in the recipient's language, free of internal AI or tooling jargon. Use when missing client decisions, external approvals, or coordination inputs block progress. |
| `compact-capsule` | Shrink an overgrown task or project state file without losing decisions, sources or limits, and check that a new reader can resume from it. Use when CONTEXT or a task file gets too long, or for "trim task state", "compact this capsule" or "split this state file". |
| `cooperative-sync` | Coordinate a shared team repository. Compare the user branches of teammates read-only with wayslate team-status, check their receipts, and prepare pull or merge requests that a human merges. Use before shared team edits, or for "check peer branches" or "verify merge gate". |
| `create-verification` | Generate a local end-to-end verification skill for a project or service that has no automated real-behavior tests (startup, health check, driving it as a user, evidence and cleanup). Only when the user asks, for example "create verification for this repo". |
| `deep-research` | Answer a question with verified research from several sources, on the web, in a codebase or both, with primary citations, counter-evidence and explicit gaps. Use to compare options, check recent facts, markets, specs or names, or investigate a large codebase, not for a quick lookup. |
| `diagnose` | Diagnose bugs or performance regressions by first building a reproducible command that fails with the exact symptom, before theorizing or editing code. Use for "it doesn't work", intermittent failures or after two failed fixes. |
| `epistemic-reconcile` | Classify human corrections, propagate invalidated premises across plans and claims, replay the next action, and detect recurrence. Use when the user corrects a fact, scope, convention, or prior success claim, or for "that's wrong", "actually it's X", "still failing", or "leave X out". |
| `explain-simply` | Explain plans, findings and changes in plain everyday words, keep the user's own professional vocabulary, and give technical detail when they ask. This is the default style of every reply. Also use it when something got too technical or before confirming a large change. |
| `grill` | Interview the user relentlessly about one plan, design or idea, in rounds of numbered questions with a recommended answer each, until nothing is left open. Only when the user asks, for example "grill me", "stress-test this idea" or "interview me before the spec". |
| `handoff` | Write a handoff document for the current thread, in a clear place outside the repository, so another agent or a new session can continue. Use when context is being compacted, the agent changes, or work ends unfinished, and for "write the handoff". |
| `how` | Explain how a subsystem or flow works by reading the real implementation (architecture, data flow, boundaries and the recommended home for new changes). Use for "how does X work" or "where should Y live". |
| `improve` | Turn the pending lessons in the Wayslate learning inbox into draft proposals for rules, skills and library.md. Fire automatically at task close when 5 or more lessons are pending or 2 or more share a topic, and on /improve. It only writes drafts, so it is safe to start unasked. |
| `learn` | Record a reusable lesson so every AI assistant you use improves. Use when the user says to remember something for next time or corrects you, after your own mistake, when closing a task, or when a tool, model or workflow behaves in an unexpected way. Also check past lessons before delegating. |
| `local-model-run` | Run coding or reasoning tasks on small local models, about 4B to 35B, with short prompts, an early stop when tests pass, one repair attempt and a clean context per cycle. Use to size, set up or orchestrate local or quantized models, or for "run on local model". |
| `objective` | Work toward a verifiable objective without stopping before it holds, across any AI client, using `wayslate goal` as the shared check. Use for "/goal", "keep going until...", "don't stop until X passes", or long tasks with a clear observable done condition. |
| `one-by-one-triage` | Go through a list of unclear items with the user, one per turn, with 2 or 3 options, the recommended one first, and a shortcut to accept the rest. Settles first everything a rule already decides. Use for review markers, document conflicts, unmatched records or any batch of small decisions. |
| `plan-change` | Plan, dry-run, and review a non-trivial change before executing it. Use before modifying multiple files, configs, permissions, owners, credentials, shared folders, services, storage/filesystems, or remote systems. |
| `principles` | A compact catalog of engineering principles (prove it works, subtract before adding, fix root causes, encode lessons in structure, idempotent operations, boundary discipline, and more), each with when it applies. Use when choosing between approaches, reviewing a plan or design, or when a task keeps going in circles. |
| `privacy-gate` | Check for secrets and private data before anything leaves this machine. Scan diffs, commit messages and drafts, and project structured records without breaking their references. Use before committing, pushing, sharing or publishing, or for "check privacy" or "sanitize this". |
| `promotion-review` | Review lessons nominated for shared rules, skills or the upstream framework, as proposer or as steward, and record each human decision with wayslate review. Use for "review promotion candidates", "promote this lesson", or before shared memory accepts one. |
| `providers` | Provider-neutral delegation and model-tier triage using your own measured setup in $WAYSLATE_HOME/library.md and wayslate route-log. Use when delegating, splitting work across models or agents, or deciding whether the current model tier fits a task. |
| `review-change` | Review a diff, PR or branch read-only along two separate axes (Specification and Standards), reporting only verified findings with file:line and a real run when it applies. Use for "review this", "code review" or before committing. |
| `rollout-upgrade` | Roll out a new Wayslate release to the repositories listed in an adoption registry, changing only framework-owned files and respecting each repo's merge policy. Use when the user asks to update, propagate or sync their registered repositories to a new Wayslate version. |
| `skill-forge` | Create, improve, activate and retire reusable skills in any domain, from finance to software. Fire automatically when a multi-step procedure repeats, a skill misses a step or causes a correction, a catalog skill fits, or unused skills pile up. Also for "turn this into a skill". |
| `tdd` | Test-driven development (red-green-refactor) in vertical slices against public interfaces. Use when implementing features, fixing bugs test-first or when the user asks for TDD. |
| `to-spec` | Turn the current conversation into a written spec (problem, solution, user stories, implementation and testing decisions, out of scope) without interviewing the user again. Only when the user asks, for example "write the spec", "turn this into an issue", or after a grill session. |
| `tune-prompt` | Rewrite a prompt or request so that it is deeper and more precise before anyone runs it (real technical terms, raw material, method, outside check). Only when the user asks, for example "improve this prompt" or /tune-prompt. |
| `unblock-handoff` | Get past a blocker. Try the cheap authorized routes first, tell a too-broad query from missing access, and prepare a package that another environment can run. Use when blocked on missing evidence or access, after a query timeout, or for "I am blocked" or "unblock this". |
| `unslop` | Clean up technical prose, READMEs, notes and PR descriptions by removing typical AI filler and tics, preserving code, paths, numbers and tone, in the language of the text. Only when the user asks, for example "clean up this text" or /unslop. |
| `why` | Explain why a piece of code, configuration or threshold is the way it is, reconstructing the decision from commit history, PRs and docs. Use for "why is it done like this" or when investigating past decisions. |
| `workspace-hygiene` | Clean up after a task without losing work. Classify dirty checkouts, worktrees and scratch files, save what must survive, read it back, then remove only exact owned paths. Use when closing a task or for "clean up workspace", "prune worktrees" or "sync local clones". |

## Inactive Skill Catalog (100 optional skills)

Wayslate also bundles **100 optional catalog skills** under `modules/skills-learning/catalog/` (zero context cost until activated via `wayslate skills activate <id>`):

| Pack | Skills | License |
|---|---|---|
| `wayslate/` | 1 | Apache-2.0 (Wayslate first-party) |
| `mattpocock/` | 39 | MIT (third-party; `mattpocock/LICENSE`) |
| `pstack/` | 60 | MIT (third-party; `pstack/LICENSE`) |

### First-Party Optional Catalog Skills (Apache-2.0)

Raw URL pattern: `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.23.1/modules/skills-learning/catalog/<catalog-id>/SKILL.md`

| Catalog ID | Purpose and when to use it |
|---|---|
| `wayslate/linux-ops-safety` | Operational safety checklist for Linux, zsh/bash shells, POSIX ACLs (setfacl), btrfs/ZFS storage, Ansible check mode, SSH/systemd revert guards, rsync mirrors, and GitHub Pages deploys. Activate when administering Linux hosts, storage, or automation infrastructure alongside plan-change. |

## On-Demand Core Specifications

Raw URL pattern: `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.23.1/core/<spec>`

- `AI_BOOTSTRAP.template.md`
- `AUTHORITY.md`
- `BENCHMARK_INTEGRITY.md`
- `CONTEXT_COMPILER.md`
- `CONVENTIONS.md`
- `DISCOVERY_ROUTING.md`
- `EVIDENCE.md`
- `EVOLUTION.md`
- `EXECUTION_TOPOLOGY.md`
- `FRAMEWORK.md`
- `FRESHNESS.md`
- `PRIVACY_PROJECTION.md`
- `PROACTIVE_LOOP.md`
- `RESPONSE_CHECKPOINT.md`
- `SAFE_WRITE.md`
- `SOURCE_COHERENCE.md`
- `STORAGE_CONNECTORS.md`
- `TOOLING_BASELINE.md`
