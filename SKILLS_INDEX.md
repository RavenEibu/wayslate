# Wayslate Skills & Core Index

Generated index of Wayslate's active skills and on-demand core specs. Read a skill's purpose here, then load its full `SKILL.md` only when a task needs it.

- **In CLI (`pipx install wayslate`) or MCP (`wayslate mcp`):** all active skills and tools load automatically (`wayslate skills list`, `wayslate_skill_read`).
- **In single-file Python sandboxes (`wayslate.pyz`):** run `python3 wayslate.pyz skills list` or `python3 wayslate.pyz mcp` with zero install.
- **In pure web chats (no CLI, no MCP):** build the raw URL from the pattern in each section. Many web chats block links the user did not paste, so if you cannot fetch it, give the user the exact URL to paste.

## Active Skills (36 portable `SKILL.md` modules)

Raw URL pattern: `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/skills/<skill>/SKILL.md`

Exception: `cooperative-sync` is at `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/team/skills/cooperative-sync/SKILL.md`.

| Skill | Purpose and when to use it |
|---|---|
| `agent-retro` | Audit agent instructions (AGENTS.md, CLAUDE.md, GEMINI.md, skills and briefs) to remove duplicates, rules with no effect and rules a tool could enforce. Use after a thread where the agent repeated a mistake, when a rules file has grown, or for "review the agents' rules". |
| `audit` | Run a strictly read-only (MODE = READ_ONLY) adversarial audit of any system, codebase, document set, budget/financial record, contract, process, or AI workspace by testing explicit and implied promises against isolated cold-start evidence. Use for "audit this", "verify every promise", "cold-start audit", or release/readiness checks. |
| `benchmark-checklist` | Review a performance measurement or a model comparison before reporting it or acting on it (bottleneck, tuning, limits, errors, repeatability, relevance and whether the work actually happened). Use when measuring latency, CPU or memory, comparing local models, or claiming a measured improvement or regression. |
| `blast-radius` | Assess what a change can break outside its diff (beyond grep) and prove with executed code the key fact that makes it safe. Use before merging risky changes or for "what can this break". |
| `claim-calibrate` | Audit technical drafts, design docs, summaries, and knowledge candidates so every material claim stays at or below its supporting evidence. Use before publishing docs, finalizing specs, proposing reusable knowledge, or for "calibrate claims", "check overclaiming", or "verify evidence level". |
| `client-questionnaire` | Turn unresolved project questions that only a client, partner, or external stakeholder can answer into a concise, prioritized, ready-to-send questionnaire in the recipient's language, free of internal AI or tooling jargon. Use when missing client decisions, external approvals, or coordination inputs block progress. |
| `compact-capsule` | Compact overgrown task or project state capsules under semantic compactness laws without losing decision atoms, provenance, or authority boundaries, and validate independent re-entry. Use when a capsule or current-state doc grows bloated, exceeds context budgets, or for "compact this capsule", "trim task state", or "split oversized state file". |
| `cooperative-sync` | Run read-only peer drift checks across user branches with wayslate team-status, verify unified wayslate-user-receipt/v1 receipts and single-checkout guards, and prepare exact-head PRs/MRs with human merge-gate validation. Use before shared team edits, when checking teammate drift, opening a team PR/MR, or for "sync team status", "check peer branches", or "verify merge gate". |
| `create-verification` | Generate a local E2E verification skill for a project or service that has no automated real-behavior tests (startup, health check, driving it as a user, evidence and cleanup). Use for "create verification for this repo". |
| `deep-research` | Run rigorous, multi-source deep research on any topic: across the web, inside a repository or multi-repo codebase, or combining both (architecture, code flows, libraries, specs, science, market/competitors, post-cutoff facts, or naming/namespaces) with primary citations, adversarial steel-manning, quantitative checks, coverage manifests, and explicit gap reporting. Use whenever a question needs thorough verified investigation instead of a quick single-pass answer. |
| `diagnose` | Diagnose bugs or performance regressions by first building a reproducible command that fails with the exact symptom, before theorizing or editing code. Use for "it doesn't work", intermittent failures or after two failed fixes. |
| `epistemic-reconcile` | Classify human corrections, propagate invalidated premises across plans and claims, replay the next action, and detect recurrence. Use when the user corrects a fact, scope, convention, or prior success claim, or for "that's wrong", "actually it's X", "still failing", or "leave X out". |
| `explain-simply` | Default communication baseline: explain plans, findings, and changes in plain everyday language without programming or tooling jargon while respecting the user's own professional vocabulary, and expand into explicit technical detail only when the user asks for more explanation. Always active as the default style; also invoke explicitly when something got too technical or before confirming a large change. |
| `grill` | Interview the user relentlessly about a plan, decision, or idea until there is shared understanding, working open design branches as a tree in batched frontier rounds with a recommended answer per question. Use for "grill me", "stress-test this idea", before a big design, or before turning a conversation into a spec. |
| `handoff` | Compact the current thread into a handoff document stored in a clear out-of-repo location so another agent or a new session can continue. Use when context is being compacted, the agent changes, or work ends unfinished, and for "write the handoff". |
| `how` | Explain how a subsystem or flow works by reading the real implementation (architecture, data flow, boundaries and the recommended home for new changes). Use for "how does X work" or "where should Y live". |
| `improve` | Distill the lessons in $WAYSLATE_HOME/learning/inbox into reviewable proposals for rules/user.md, skills, and library.md without editing live files or prematurely archiving inbox lessons. Fire automatically at task close when the inbox holds 5 or more pending lessons or 2 or more share a topic. Also use for /improve. Safe to start unasked because it only writes draft proposals. |
| `learn` | Record reusable lessons from daily work so every configured AI assistant improves. Use when closing a task, after fixing your own mistake, when the user corrects the agent, or when you find something non-obvious about a tool, model, or workflow. Also check past lessons before delegating or splitting work. |
| `local-model-run` | Execute coding and reasoning tasks on small local models (<=27B) using compact P0 prompts, deterministic early exit, 1-retry anti-regression rollback, and inter-cycle context clearing. Use when running or orchestrating local or quantized models (profile-27b), sizing local context/VRAM, or for "run on local model", "local cascade", or "27B profile". |
| `objective` | Work toward a verifiable objective without stopping before it holds, across any AI client, using `wayslate goal` as the shared check. Use for "/goal", "keep going until...", "don't stop until X passes", or long tasks with a clear observable done condition. |
| `one-by-one-triage` | Resolve everything deterministic first, then triage remaining ambiguous items strictly one per turn using human-readable references, concrete A/B/C options (recommended first), and a batch shortcut to apply the recommended option to the rest. Use when reviewing visual markers, document conflicts, or batch decisions with minimal user friction. |
| `plan-change` | Plan, dry-run, and review a non-trivial change before executing it. Use before modifying multiple files, configs, permissions, owners, credentials, shared folders, services, storage/filesystems, or remote systems. |
| `principles` | A compact catalog of engineering principles (prove it works, subtract before adding, fix root causes, encode lessons in structure, idempotent operations, boundary discipline, and more), each with when it applies. Use when choosing between approaches, reviewing a plan or design, or when a task keeps going in circles. |
| `privacy-gate` | Run pre-persistence privacy checks with wayslate privacy-check: typed privacy projection preserving provenance, multi-source protected-registry union, secret-value scanning, diagnostic path masking, and public-prose sanitization. Use before committing, pushing, dispatching provider payloads, sharing diagnostics, or for 'check privacy', 'sanitize before publish', or 'privacy gate'. |
| `promotion-review` | Triage reusable learning and knowledge candidates with separate proposer and maintainer/steward views, check novelty and scope breadth, and emit terminal decision receipts via wayslate review. Use for "review promotion candidates", "triage shadow learning", "promote knowledge", or before accepting candidates into shared memory or upstream framework rules. |
| `providers` | Provider-neutral delegation and model-tier triage using your own measured setup in $WAYSLATE_HOME/library.md and wayslate route-log. Use when delegating, splitting work across models or agents, or deciding whether the current model tier fits a task. |
| `review-change` | Review a diff, PR or branch read-only along two separate axes (Specification and Standards), reporting only verified findings with file:line and a real run when it applies. Use for "review this", "code review" or before committing. |
| `rollout-upgrade` | Roll out a new Wayslate release across registered consumer repositories using an adoption registry. Enforces allowlist plus scope/pattern exclusions, collects intermediate CHANGELOG upgrade notes, updates only framework-owned surfaces without overwriting consumer memory or decisions, respects each repo's AI_BOOTSTRAP.md and merge policy, and produces a status report. Use whenever the user asks in natural language to update, propagate, or sync consumer repositories to a new Wayslate version (for example, "new Wayslate version is out, update my repos", "roll out Wayslate 0.15 to adopters", or "sync context repos to the latest framework"). |
| `skill-forge` | Proactively learn, forge, improve, and manage reusable skills across any domain (finance, personal life, architecture, writing, operations, software). Fire automatically whenever a procedure repeats twice, a skill causes a correction, a catalog skill fits an active need, unused skills accumulate, or the user asks to turn a workflow into a skill. |
| `tdd` | Test-driven development (red-green-refactor) in vertical slices against public interfaces. Use when implementing features, fixing bugs test-first or when the user asks for TDD. |
| `to-spec` | Turn the current conversation and what you know of the codebase into a written spec (problem, solution, user stories, implementation and testing decisions, out of scope), without interviewing the user again. Use for "write the spec", "turn this into an issue", or after a `grill` session. |
| `tune-prompt` | Deepen and sharpen a request or prompt before executing it (real technical terms, the right raw material, a professional method and an external verification criterion). Run manually with /tune-prompt. |
| `unblock-handoff` | Treat BLOCKED as an active investigation state: exhaust cheap authorized routes, separate query-shape timeouts from capability gaps, and build an executable handoff preflighted with wayslate handoff-check when another environment must run. Use when blocked on missing evidence or access, on broad-query timeouts, or for 'I am blocked', 'unblock this', or 'prepare an execution handoff'. |
| `unslop` | Clean up technical prose, READMEs, notes and PR descriptions by removing typical AI filler and tics, preserving code, paths, numbers and tone, in whatever language the text is written. Run manually for "clean up this text" or /unslop. |
| `why` | Explain why a piece of code, configuration or threshold is the way it is, reconstructing the decision from commit history, PRs and docs. Use for "why is it done like this" or when investigating past decisions. |
| `workspace-hygiene` | Classify dirty checkouts and temporary scratch before cleanup, promote durable outputs with readback, inspect and apply exact-file cleanup manifests via wayslate clean, remove ephemeral worktrees safely, and sync canonical local clones. Use when closing a task, cleaning temp or worktree directories, finishing delegated edits, or for "clean up workspace", "prune worktrees", or "sync local clones". |

## Inactive Skill Catalog (100 optional skills)

Wayslate also bundles **100 optional catalog skills** under `modules/skills-learning/catalog/` (zero context cost until activated via `wayslate skills activate <id>`):

| Pack | Skills | License |
|---|---|---|
| `wayslate/` | 1 | Apache-2.0 (Wayslate first-party) |
| `mattpocock/` | 39 | MIT (third-party; `mattpocock/LICENSE`) |
| `pstack/` | 60 | MIT (third-party; `pstack/LICENSE`) |

### First-Party Optional Catalog Skills (Apache-2.0)

Raw URL pattern: `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/modules/skills-learning/catalog/<catalog-id>/SKILL.md`

| Catalog ID | Purpose and when to use it |
|---|---|
| `wayslate/linux-ops-safety` | Operational safety checklist for Linux, zsh/bash shells, POSIX ACLs (setfacl), btrfs/ZFS storage, Ansible check mode, SSH/systemd revert guards, rsync mirrors, and GitHub Pages deploys. Activate when administering Linux hosts, storage, or automation infrastructure alongside plan-change. |

## On-Demand Core Specifications

Raw URL pattern: `https://raw.githubusercontent.com/RavenEibu/wayslate/v0.20.0/core/<spec>`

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
