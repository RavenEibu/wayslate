---
name: providers
description: Provider-neutral delegation and model-tier triage using your own measured setup in $WAYSLATE_HOME/library.md and wayslate route-log. Use when delegating, splitting work across models or agents, or deciding whether the current model tier fits a task.
---

# Providers and delegation

Every configured assistant shares the active skills in `$WAYSLATE_HOME/skills/`. Run `wayslate skills list` to see them.

Read your personal provider/model mapping and capabilities from `$WAYSLATE_HOME/library.md` before delegating — never assume specific vendors are installed or preferred.

## Rules of thumb

1. A 1-2 file change or a local design decision: do it in the current session.
2. Large reading, indexing, or file/log sweeps where only the conclusion matters: delegate to a fast, low-cost tier (or read-only subagent).
3. Scoped implementation with clear acceptance criteria, scripts, or structured data: delegate to a sandboxed implementation tier.
4. Independent read-only tasks: launch in parallel and synthesize the verified results, within the burst limits under *Quota-aware routing*.
5. Final review of another agent's output: run read-only (`review-change` or `audit`) in a different provider or an independent fresh session than the author.
6. Always request a bounded report (conclusion, exact files touched or read, and what was verified).
7. Verify every reviewer finding before fixing: independent read-only reviews catch real bugs and also produce occasional false positives.

## Triage: is this the right tier?

When starting a non-trivial task (more than a quick lookup or trivial edit), write one line before executing:

`Triage: debug · risk low · current local:qwen3.5-9b:none -> ok`

Give the type, the risk (`low` or `high`), the current `provider:model:level`, and a verdict: `ok`, `down to` a tier, `up to` a tier, or `split`.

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

When closing the task, log the measured outcome (seconds, never blocks). `--model` takes exactly three parts split by `:`, so write `ollama:qwen3.5-9b:none`, not `ollama:qwen3.5:9b`:

```bash
wayslate route-log log --model <provider:model:level> --type <type> --risk <low|high> \
  --first-try <yes|no> --verdict <ok|oversized|undersized> \
  [--instance <provider:label> --quota-5h <pct> --quota-7d <pct> --settle-quota] \
  [--escalation "..."] [--note "..."]
```

Judge `ok`, `oversized`, or `undersized` on evidence (attempts, rework), not impressions. `wayslate route-log summary [--by-instance]` reports hit rates per type and model; `/improve` uses it to propose updates to `$WAYSLATE_HOME/library.md`.

## Quota-aware routing (`wayslate quota`)

When coordinating multiple accounts or parallel agent waves under 5-hour session and 7-day weekly plan limits, check live/fused headroom and route by load + minimum effort instead of guessing (configured in `$WAYSLATE_HOME/config/quota.toml`; never touches credentials or undocumented endpoints):

```bash
wayslate quota status
wayslate quota pick --type impl-scoped --risk low [--files N] [--count N --reserve] [--exclude-provider <author>] --json
```

- **Protected 15% 5h reserve:** never touch an account once `effective_5h >= 85%` (or when projected burn crosses `85%`) unless the user explicitly authorizes `--allow-reserve`.
- **Maximize paid plans across 5h & 7d:** prefer accounts under weekly elapsed pace (`used_7d <= elapsed_week_pct`), capture unused 5h windows resetting soon, and equalize evenly by picking whichever account has the most remaining quota when all accounts are over weekly pace.
- **Minimum effort & calibrated sizing:** default to the lowest model/effort sufficient for `(type, risk)`, auto-sized across `xs|small|medium|large|xl` by type, `--files`, risk, effort multiplier, and optional model `cost_multiplier`. Pass override flags (`--size`, `--effort`, `--allow-reserve`, `--instance`, `--model`, `--escalate-ok`) only when the human explicitly requests them. To guarantee a human-approved escalated model over a higher-scoring `default` candidate, pass `--model <id>` alongside `--escalate-ok`.
- **Burst limits (`pick` weights are floors, not forecasts for multi-turn coding):** keep at most **one heavy coding delegate in flight per instance** (`large`/`xl` or multi-turn implementation); spread the rest across instances or queue them. Run `wayslate quota status` before **every** dispatch and require a fresh measured reading (`t3-live`, `usage-cli`, or a recent `wayslate quota set`): never dispatch on `ledger-only` or `-stale`, and if no measured reading returns, lower concurrency or ask the user. Start a `large` task only at `effective_5h <= 65%` and a `medium` one at `<= 75%`.
- **Source of truth:** if the capability table above differs from `$WAYSLATE_HOME/config/quota.toml`, `quota.toml` wins.
- **To pick a reviewer:** use `--type review` and exclude the author's provider, not only the account (`--exclude-instance`), because two accounts of one provider give the same look. For a second opinion, also exclude the first reviewer's. When a person wrote the change, exclude nobody. If `pick` finds no candidate, or nobody free now (`wait_for_reset`), do not wait: use a fresh session of the same provider or ask a person, and record which (`review-change`).
- Follow the returned `action`: `dispatch`, `reconfigure_thread` (move an active orchestrator thread in place), `throttle`, `escalate_needs_ok` (ask the human before escalating tier), or `wait_for_reset`.
- On any rate-limit failure, arm a cooldown immediately: `wayslate quota cooldown --instance <provider:label> --reset-at <ISO|+NhMm> [--task-id <id>] [--shared-checkout]`. In a shared checkout, inspect `git status` or cancel the original task before spawning a replacement so automatic limit-resume does not collide.
- Full schema, 3-tier fusion, pacing math, sizing rubric, MCP tool usage (`wayslate_quota`), and calibration recipes: `quota-routing.md` next to this skill.

## Launching and delegating agents

Launch and coordinate other agents through whatever orchestration your environment provides (native subagents, an IDE/workspace orchestrator, MCP, or isolated terminal sessions). Keep one writer per checkout or worktree, run exploratory and review tasks in read-only or sandboxed modes where available, and never approve trust prompts, hooks, or elevated permissions on the user's behalf — if a delegated agent blocks waiting for human approval, report it and stop.

- Before delegating or after a problem: search past lessons for the task type (`grep -ril "task: <type>" "${WAYSLATE_HOME:-$HOME/.wayslate}/learning"`) and check the `learn` skill.
- Write briefs to other agents in English; ask them to report to the human in the user's language.
