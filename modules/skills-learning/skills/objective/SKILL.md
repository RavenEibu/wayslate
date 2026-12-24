---
name: objective
description: Work toward a verifiable objective without stopping before it holds, across any AI client, using `wayslate goal` as the shared check. Use for "/goal", "keep going until...", "don't stop until X passes", or long tasks with a clear observable done condition.
---

# Objective

An objective is **a condition plus a command that proves it**. The command decides, not the model's impression, so the bar is identical across any provider or client.

## 1. Set it

```bash
wayslate goal set "<condition in one sentence>" --check "<command that exits 0 only when it holds>" --max <N>
```

- The condition is observable: "`pytest -q tests/auth` passes", "`curl -sf host/health` answers", not "the code is tidy".
- The command checks the real state (tests, `grep` over output, a query), not that "the agent said it finished". Run it once before starting: it must fail.
- `--max` (default 8) is the budget of checks. For small tasks, 3-5.
- If the condition cannot become a command, say so and agree on an observable check with the user before setting it.

The objective applies to the project (git root or current folder). `wayslate goal status` shows it; `wayslate goal clear` removes it.

## 2. Optional client stop hooks

Automatic stop hooks are **not installed automatically by default** — they require configuring your AI client's own hook system (when your client supports stop hooks):

- Point your client's stop hook at `wayslate goal stop-hook --format <client-format>` (for example `--format generic` or the client-specific response format documented in `wayslate goal stop-hook --help`).
- If your client also has a native goal evaluator that reads conversation output, run `wayslate goal check` and keep its output visible in the turn.
- If your client has no stop hook configured, follow the explicit loop in step 3 manually — `wayslate goal check` runs the same command everywhere and prints the count (`attempt 3/8`). It does not stop at the limit: when both numbers match, you stop and go to step 4.

## 3. Loop

1. Work on the next concrete step.
2. Run `wayslate goal check` and read the output.
3. If it fails, the output says what is missing: attack that, do not repeat the same thing. Two attempts in a row with the same error -> use the `diagnose` skill.
4. Never declare it done without a `wayslate goal check` that exited 0 in this turn.

## 4. Blocked

Stop and say so, instead of burning quota, when:
- `--max` was reached;
- something only the user can give is missing (credentials, a decision, VPN, a machine powered on);
- meeting it would require leaving the requested scope or a high-level change under `plan-change` without the user's OK.

Report: **BLOCKED**, what is missing, what was tried, and the last `wayslate goal check` output. Then `wayslate goal clear` (or keep it if the user will unblock it).

## 5. Close

One line with the condition, the last `wayslate goal check` result, and the attempt in which it held. Log it with `wayslate route-log log` (full command in `providers`).
