---
name: providers
description: Provider-neutral delegation and model-tier triage using your own measured setup in $WAYSLATE_HOME/library.md and wayslate route-log. Use when delegating, splitting work across models or agents, or deciding whether the current model tier fits a task.
---

# Providers and delegation

Every configured assistant shares the generic Wayslate active skills (`$WAYSLATE_HOME/skills/`: `agent-retro`, `audit`, `benchmark-checklist`, `blast-radius`, `claim-calibrate`, `client-questionnaire`, `compact-capsule`, `create-verification`, `deep-research`, `diagnose`, `epistemic-reconcile`, `explain-simply`, `grill`, `handoff`, `how`, `improve`, `learn`, `local-model-run`, `objective`, `one-by-one-triage`, `plan-change`, `principles`, `privacy-gate`, `promotion-review`, `providers`, `review-change`, `rollout-upgrade`, `skill-forge`, `tdd`, `to-spec`, `tune-prompt`, `unblock-handoff`, `unslop`, `why`, `workspace-hygiene`; plus module skills such as `cooperative-sync` when enabled).

Read your personal provider/model mapping and capabilities from `$WAYSLATE_HOME/library.md` before delegating — never assume specific vendors are installed or preferred.

## Rules of thumb

1. A 1-2 file change or a local design decision: do it in the current session.
2. Large reading, indexing, or file/log sweeps where only the conclusion matters: delegate to a fast, low-cost tier (or read-only subagent).
3. Scoped implementation with clear acceptance criteria, scripts, or structured data: delegate to a sandboxed implementation tier.
4. Independent read-only tasks: launch in parallel and synthesize the verified results.
5. Final review of another agent's output: run read-only (`review-change` or `audit`) in a different provider or an independent fresh session than the author.
6. Always request a bounded report (conclusion, exact files touched or read, and what was verified).
7. Verify every reviewer finding before fixing: independent read-only reviews catch real bugs and also produce occasional false positives.

## Triage: is this the right tier?

When starting a non-trivial task (more than a quick lookup or trivial edit), write one line before executing:

`Triage: <type> · risk <low|high> · current <provider:model:level> -> <ok | down to <tier> | up to <tier> | split>`

Map each capability tier below to the concrete provider/model recorded in `$WAYSLATE_HOME/library.md`:

| Type | Default tier | Escalate only if... |
|---|---|---|
| `mechanical` (grep, renames, formatting, log summaries) | `fast / low-cost` | never |
| `explore` (file:line map, multi-repo search) | `fast / low-cost` | `balanced`: 10+ scattered files or long logs |
| `multimodal-web` (screenshots, PDFs, external docs) | `fast / multimodal` | `balanced`: high volume or cross-source synthesis |
| `impl-scoped` (clear acceptance criteria, scripts, data) | `scoped coder` | `frontier`: cross-module dependencies |
| `debug` | `scoped coder` | `frontier`: intermittent cause or 2 failed attempts |
| `impl-broad` (several files, implicit criteria) | `balanced` | `frontier`: open architecture or cross-cutting invariants |
| `design-risk` (architecture, permissions, storage, credentials, infra) | `frontier` | — |
| `review` | independent model != author | `frontier` if the change is high-risk |

High risk = touches permissions, durable data, production, other machines, privacy boundaries, or unclear acceptance criteria. For private or offline workloads, restrict selection to an authorized local model (`local-model-run`).

What to do per verdict:

- **ok**: execute.
- **down to `<tier>`**: if the mechanical slice can be separated and delegation is available in your environment, delegate it with a closed brief; otherwise note it in one line and continue.
- **up to `<tier>`**: do not escalate unilaterally (it spends scarce budget/quota). State it in one line and ask the user; stay read-only until approved.
- **split**: multi-stage task -> explore (`fast`) -> criteria (`balanced`/`frontier`) -> implement (`scoped coder`) -> independent review (`review-change`). Keep one writer per checkout.

When closing the task, log the measured outcome (seconds, never blocks):

```bash
wayslate route-log log --model <provider:model:level> --type <type> --risk <low|high> \
  --first-try <yes|no> --verdict <ok|oversized|undersized> [--escalation "..."] [--note "..."]
```

Judge `ok`, `oversized`, or `undersized` on evidence (attempts, rework), not impressions. `wayslate route-log summary` reports hit rates per type and model; `/improve` uses it to propose updates to `$WAYSLATE_HOME/library.md`.

## Launching and delegating agents

Launch and coordinate other agents through whatever orchestration your environment provides (native subagents, an IDE/workspace orchestrator, MCP, or isolated terminal sessions). Keep one writer per checkout or worktree, run exploratory and review tasks in read-only or sandboxed modes where available, and never approve trust prompts, hooks, or elevated permissions on the user's behalf — if a delegated agent blocks waiting for human approval, report it and stop.

- Before delegating or after a problem: search past lessons for the task type (`grep -ril "task: <type>" "$WAYSLATE_HOME/learning"`) and check the `learn` skill.
- Write briefs to other agents in English; ask them to report to the human in the human's language (`wayslate lang`).
