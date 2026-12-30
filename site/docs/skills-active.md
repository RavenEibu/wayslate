# Active skills (36)

> Choose a task, try the example with your own material and check what comes back. Use Ctrl+K to jump directly to a skill.

- **For:** People who want a ready procedure, from planning a change to checking a release.
- **You get:** For each skill, a prompt to copy and a result to check.

HTML page: `skills-active.html`

**How to start any skill**

In any synced AI client after `wayslate sync`, invoke a skill by name or ask your assistant to follow it (for example: "use `plan-change` before editing"). In MCP clients, call `wayslate_skill_read`. In web chats, paste its raw URL from `SKILLS_INDEX.md`.

## Which skill should I try first?

- Before you ship, sign or publish anything, use [audit](skills-active.md#audit). It tests software, documents, finances or agent instructions and changes nothing.
- For unfamiliar code, use [how](skills-active.md#how) to trace behavior or [why](skills-active.md#why) to recover the decision behind it.
- For a bug, [reproduce it](skills-active.md#diagnose), [write a regression test](skills-active.md#tdd), then [review the fix](skills-active.md#review-change).
- When work pauses, [prepare a handoff](skills-active.md#handoff). When a missing capability prevents progress, use [unblock-handoff](skills-active.md#unblock-handoff).
- For repeated work, [capture a lesson](skills-active.md#learn). [Improve an existing procedure](skills-active.md#improve) or [draft a new one](skills-active.md#skill-forge).

## 1. Planning, design & requirements (6 skills)

### plan-change

Builds a written implementation plan with verified facts, dry-run steps, and a second-look check before modifying files, configs, permissions, or services. Use it before any non-trivial edit, migration, or configuration change.

```text
Use plan-change. Plan moving our decision files into docs/. Show what would break before editing.
```

**Check the result.** A preview lists affected links, a rollback step and a check that resolves each new path. [Read the plan-change procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/plan-change/SKILL.md).

### to-spec

Converts a conversation and codebase findings into a structured written specification (problem statement, solution, user stories, acceptance criteria, implementation plan). Use it before building a new feature or handing work to another engineer or agent.

```text
Use to-spec. Turn our rehearsal notes into a room booking spec. Preserve unresolved questions.
```

**Check the result.** Two overlapping bookings for one room have a testable expected outcome. [Read the to-spec procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/to-spec/SKILL.md).

### grill

Interviews you about a plan, decision, or idea, working open design branches in batched frontier rounds until there is shared understanding. Use it when requirements feel vague or you want your design stress-tested before coding.

```text
Use grill. Challenge our booking policy one decision at a time. Start with cancellations.
```

**Check the result.** Each answer narrows the next decision. The assistant flags conflicting requirements. [Read the grill procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/grill/SKILL.md).

### tune-prompt

Deepens and sharpens a rough request using precise technical terminology, the right raw material, and a clear execution method. Use it before sending a complex prompt to an expensive model or subagent.

```text
Use tune-prompt. Rewrite “make search better” using this empty-result example and our latency target.
```

**Check the result.** The prompt specifies the query, expected passage, timing method and acceptance threshold. [Read the tune-prompt procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/tune-prompt/SKILL.md).

### client-questionnaire

Turns unresolved project questions that only a client, partner, or external stakeholder can answer into a concise, prioritized questionnaire. Use it when technical work is blocked on external business or stakeholder decisions.

```text
Use client-questionnaire. Use the contract and issue list to draft the few questions our venue must answer.
```

**Check the result.** Questions already answered by the contract are gone. Each remaining answer unlocks a decision. [Read the client-questionnaire procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/client-questionnaire/SKILL.md).

### one-by-one-triage

Resolves everything deterministic first, then triages remaining ambiguous items strictly one per turn with human-readable references. Use it when clearing a backlog of mixed issues, alerts, or ambiguous review items.

```text
Use one-by-one-triage. Sort these ten reports. Resolve exact duplicates first, then bring me one ambiguous pair.
```

**Check the result.** The first question names the reports and the consequence of combining them. [Read the one-by-one-triage procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/one-by-one-triage/SKILL.md).

## 2. Engineering, debugging & verification (9 skills)

### audit

Tries to prove that something does *not* keep its promises, and reports what survives. It works on software, documents, contracts, financial records, processes and AI instructions. It is strictly read-only (`MODE = READ_ONLY`) and tests on isolated copies, starting from scratch like a new user would. Use it before a release or a sign-off. For a single diff use [review-change](skills-active.md#review-change). For a known bug use [diagnose](skills-active.md#diagnose).

```text
Use audit. Test every promise in this onboarding guide from a fresh folder and grade each one with evidence.
```

**Check the result.** Every promise receives a calibrated verdict (KEPT, PARTIAL, BROKEN, CONTRADICTED, or UNTESTED) backed by file lines or reproduced command output. [Read the audit procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/audit/SKILL.md).

### tdd

Enforces red-green-refactor test-driven development in vertical slices against public interfaces. Use it when implementing features or fixing bugs where behavioral regression matters.

```text
Use tdd. Make a regression test for booking the same room twice. Show the failure before the fix.
```

**Check the result.** The same public booking call fails for the expected reason and passes after the change. [Read the tdd procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/tdd/SKILL.md).

### diagnose

Diagnoses bugs or performance regressions by first constructing a reproducible command that fails with the exact symptom before proposing fixes. Use it whenever a bug, flaky test, or latency spike is reported.

```text
Use diagnose. Reproduce why this shared query returns no chunks. Keep the source unchanged.
```

**Check the result.** A minimal failing query, a control and a single changed variable isolate the cause. [Read the diagnose procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/diagnose/SKILL.md).

### blast-radius

Assesses what a change can break outside its diff (beyond simple grep) and proves with executed code the key invariant that makes it safe. Use it before refactoring shared libraries, schemas, APIs, or core configs.

```text
Use blast-radius. Trace who reads the old room ID before we rename it. Test one saved booking.
```

**Check the result.** The review covers stored records and exports as well as direct callers. [Read the blast-radius procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/blast-radius/SKILL.md).

### review-change

Reviews a change read-only, whether a person or an agent wrote it, against its intent and the project's standards. Whoever wrote the change does not validate it. It runs when a piece of work is finished and before a commit, and you can ask for a second opinion at any time. Proven bugs, suspicions and suggestions stay apart.

```text
Use review-change. Review this change against the double-booking requirement. Leave the branch untouched.
```

**Check the result.** Each bug comes with its proof, and each suspicion with the one that would prove it. One line on the pull request or the task names the commit, its author and who validated it. A missing validation is a warning and blocks nothing, unless your `RULES` or a team gate requires one. [Read the review-change procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/review-change/SKILL.md).

### create-verification

Generates a local end-to-end verification skill for a project or service that lacks automated real-behavior tests (startup, health checks, real requests). Use it when adopting a legacy service or building a new app without E2E coverage.

```text
Use create-verification. Design a repeatable check that creates a booking and reads it back after restart.
```

**Check the result.** A fresh session can run the check, observe persistence and clean up its test data. [Read the create-verification procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/create-verification/SKILL.md).

### benchmark-checklist

Audits a performance measurement or model comparison before reporting or acting on it (bottlenecks, tuning, limits, error bars, holdouts). Use it before publishing benchmark results or switching models/hardware based on speed.

```text
Use benchmark-checklist. Check the claim that search is twice as fast. Compare the two run logs.
```

**Check the result.** The report distinguishes cold and warm caches, sample variation and differences in results. [Read the benchmark-checklist procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/benchmark-checklist/SKILL.md).

### local-model-run

Runs coding and reasoning tasks on small local models (about 4B to 35B) using short prompts, deterministic early exit, and bounded retries. Use it when executing on local GPUs (Ollama, llama.cpp, vLLM) with tight context windows.

```text
Use local-model-run. Fit the routing question into a small local model run. Keep exact project IDs.
```

**Check the result.** The input has a size limit, a single task, a checkable output and a retry limit. [Read the local-model-run procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/local-model-run/SKILL.md).

### principles

Provides a compact catalog of core engineering principles (prove it works, subtract before adding, fix root causes, encode lessons in structure). Use it during architecture reviews, refactors, or design tie-breakers.

```text
Use principles. Review the two proposed booking abstractions. Which one could we remove?
```

**Check the result.** A named principle explains the tradeoff and the behavior that must survive. [Read the principles procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/principles/SKILL.md).

## 3. Research, explanation & prose quality (6 skills)

### deep-research

Runs rigorous, multi-source research across the web, inside a repository or multi-repo codebase, or both, with cited evidence. Use it when evaluating technologies, auditing unfamiliar codebases, or writing RFCs.

```text
Use deep-research. Compare the retention claims in these two manuals against their release notes.
```

**Check the result.** Each conclusion links to evidence, with conflicting versions and gaps called out. [Read the deep-research procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/deep-research/SKILL.md).

### how

Explains how a subsystem or flow works by reading the real implementation (architecture, data flow, boundaries, and entry points). Use it when onboarding to a new module or documenting existing behavior.

```text
Use how. Trace a search from the CLI argument to the citation printed on screen.
```

**Check the result.** The walkthrough names the entry point, visibility filter and formatter in execution order. [Read the how procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/how/SKILL.md).

### why

Reconstructs why a piece of code, configuration, or threshold exists using Git history, commit messages, PRs, and decision records. Use it before deleting or changing mysterious legacy logic or magic numbers.

```text
Use why. Find the origin of the search budget. Separate recorded reasons from guesses.
```

**Check the result.** A commit or decision supports the reason, or the assistant explicitly reports it as unknown. [Read the why procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/why/SKILL.md).

### explain-simply

Explains plans, findings and changes in everyday language. Use it when communicating with non-technical users or summarizing complex changes clearly.

```text
Use explain-simply. Explain the stale citation to the rehearsal organizer in two sentences.
```

**Check the result.** The organizer knows which detail changed and which source to check next. [Read the explain-simply procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/explain-simply/SKILL.md).

### unslop

Cleans up technical prose, READMEs, notes, and PR descriptions by removing AI filler, hedging, and tics while preserving code, paths, and facts. Use it before publishing documentation, READMEs, or pull request descriptions.

```text
Use unslop. Edit this announcement for clarity. Preserve every command and version number.
```

**Check the result.** Compare the before and after for changed facts, options and caveats. [Read the unslop procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/unslop/SKILL.md).

### claim-calibrate

Audits technical drafts, design docs, and summaries so every material claim stays at or below its supporting evidence layer. Use it before publishing incident reports, deployment claims, or architecture summaries.

```text
Use claim-calibrate. Check our release notes against the attached build log and deployment receipt.
```

**Check the result.** The rewrite distinguishes a passing build from evidence of a running service. [Read the claim-calibrate procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/claim-calibrate/SKILL.md).

## 4. Continuity, handoffs, privacy & teams (8 skills)

### handoff

Compacts the current thread into a structured handoff document so another AI provider or a new session can continue with the decisions and outstanding work in view. Use it when switching models (e.g., Claude to Codex), hitting context limits, or pausing for the day.

```text
Use handoff. Write a handoff for tomorrow’s session using the current branch and test output.
```

**Check the result.** A new assistant can identify the last verified step, blocker and next command. [Read the handoff procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/handoff/SKILL.md).

### compact-capsule

Shortens a project record while preserving decisions, sources and unresolved blockers. Use it when `context.md` or a task capsule grows past its byte budget.

```text
Use compact-capsule. Shorten this task record to 2 KB. Preserve the decision, owner and source revision.
```

**Check the result.** Measure the final bytes and compare all unresolved items with the original. [Read the compact-capsule procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/compact-capsule/SKILL.md).

### unblock-handoff

Tests permitted alternatives and records what another person or environment needs to continue a blocked task. Use it whenever an agent hits an environment, network, or permission blocker.

```text
Use unblock-handoff. The runner cannot access the test fixture. Check authorized alternatives and draft a handoff.
```

**Check the result.** The packet lists attempts, the missing capability, bounded inputs and the expected return. [Read the unblock-handoff procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/unblock-handoff/SKILL.md).

### objective

Works toward a verifiable objective using a bounded command check (`wayslate goal`) with optional client stop-hook integration across any AI client. Use it for long-running tasks with an automated pass/fail verification command.

```text
Use objective. Use the existing booking test as the completion check. Stop after three failed attempts.
```

**Check the result.** The report includes the actual command result and distinguishes exhaustion from success. [Read the objective procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/objective/SKILL.md).

### privacy-gate

Runs pre-persistence privacy checks: typed privacy projection preserving provenance, multi-source protected-registry union, and secret scanning. Use it before publishing summaries, exporting shared packs, or committing to public repos.

```text
Use privacy-gate. Review this draft for sharing outside the team. Keep evidence IDs intact.
```

**Check the result.** Protected paths are replaced, evidence remains traceable and uncertain fields are held back. [Read the privacy-gate procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/privacy-gate/SKILL.md).

### cooperative-sync

Runs read-only peer drift checks across user branches, verifies single-checkout and branch-ownership guards, and prepares exact-head handoffs. In multi-user Git team mode before branching, pushing, or requesting review.

```text
Use cooperative-sync. Check my branch for peer changes before review. Report conflicts without merging.
```

**Check the result.** The comparison identifies branch owners, base revision and any unresolved drift. [Read the cooperative-sync procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/team/skills/cooperative-sync/SKILL.md).

### workspace-hygiene

Classifies dirty checkouts and temporary scratch before cleanup, promotes durable outputs with readback verification, and removes ephemeral worktrees safely. Use it at the end of a sprint or before cleaning up scratch directories and worktrees.

```text
Use workspace-hygiene. Inventory these temporary outputs. Identify which ones must survive cleanup. Do not delete anything.
```

**Check the result.** Each proposed removal has an owner and a verified destination for any durable result. [Read the workspace-hygiene procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/workspace-hygiene/SKILL.md).

### rollout-upgrade

Rolls out a new Wayslate release across registered consumer repositories using an adoption registry with allowlist, conflict detection, and per-repo merge policies. Use it when maintaining multiple repositories that consume Wayslate.

```text
Use rollout-upgrade. Preview this release against our registry. Flag repositories with local changes.
```

**Check the result.** The report separates exclusions, conflicts and eligible updates without pushing branches. [Read the rollout-upgrade procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/rollout-upgrade/SKILL.md).

## 5. Self-learning, governance & orchestration (7 skills)

### learn

Records reusable lessons from daily work into the secret-scanned inbox so future reviewers can decide which procedures need updating. Use it when closing a task, after fixing your own mistake, or after a user correction.

```text
Use learn. Capture why we checked the current schedule after a stale citation. Remove private details.
```

**Check the result.** The inbox candidate records the observation, its cause and a reusable check. [Read the learn procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/learn/SKILL.md).

### improve

Distills lessons from `$WAYSLATE_HOME/learning/inbox/` into proposed patches for active skills and per-provider strength tables. Use it during a regular review to turn raw lessons into permanent skill upgrades.

```text
Use improve. Compare the last three schedule lessons and propose one change to the review skill.
```

**Check the result.** A reviewable patch addresses the repeated cause and explains how to test it. [Read the improve procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/improve/SKILL.md).

### skill-forge

Proactively learns, forges, improves, and manages reusable skills across any domain (software, finance, architecture, writing, personal workflows). Use it after the second successful run of a procedure and want to codify it.

```text
Use skill-forge. Turn these two successful monthly reconciliations into a reusable procedure.
```

**Check the result.** The draft defines inputs, stopping conditions and how to verify that totals match. [Read the skill-forge procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/skill-forge/SKILL.md).

### promotion-review

Triages reusable learning and knowledge candidates with separate proposer and maintainer/steward views, checking novelty and scope before promotion. Use it in team mode when reviewing candidates in `learning/proposals/`.

```text
Use promotion-review. Review whether this naming convention belongs to one project or every team.
```

**Check the result.** The recommendation names the intended scope, existing overlap and evidence for promotion. [Read the promotion-review procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/promotion-review/SKILL.md).

### epistemic-reconcile

Classifies human corrections, propagates invalidated premises across plans and claims, replays the next action, and detects recurring failure patterns. Use it when a user corrects a fundamental assumption mid-task.

```text
Use epistemic-reconcile. Correction: the client approved only the date. Revisit every task that assumed a venue.
```

**Check the result.** The revised plan withdraws the venue claim and updates dependent actions. [Read the epistemic-reconcile procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/epistemic-reconcile/SKILL.md).

### agent-retro

Audits agent instructions (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, skills, and briefs) to remove duplicates, dead rules, and contradictions. Use it periodically to keep instruction files lean and conflict-free.

```text
Use agent-retro. Compare the project bootstrap and provider adapters for contradictory instructions.
```

**Check the result.** The report identifies the conflicting lines, their owners and one place for each rule. [Read the agent-retro procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/agent-retro/SKILL.md).

### providers

Provides provider-neutral delegation and model-tier triage using your own measured setup in `$WAYSLATE_HOME/library.md` and `wayslate route-log` so tasks go to the right tier at the right cost. Use it before starting a non-trivial task or delegating work to another agent.

```text
Use providers. Choose a provider for a read-only review given these data restrictions and budget.
```

**Check the result.** The choice accounts for data access, task risk, available tools and cost. [Read the providers procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/providers/SKILL.md).
