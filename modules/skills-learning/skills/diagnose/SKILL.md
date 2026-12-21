---
name: diagnose
description: Diagnose bugs or performance regressions by first building a reproducible command that fails with the exact symptom, before theorizing or editing code. Use for "it doesn't work", intermittent failures or after two failed fixes.
---

# Diagnose

Do not theorize or propose patches without a reproducible loop that has already failed with the exact symptom. If that loop does not exist, building it is the first job.

## Steps

1. **Exact symptom.** Error message, observed vs. expected value, host, environment and current version or commit.
2. **Reproducible loop.** A deterministic, fast, hands-off command (minimal test, script with a fixture, or a query) that reproduces **this** symptom and not a nearby one.
3. **Same class of environment.** If the failure happens somewhere different from the loop (another machine, runtime version, GPU or permissions), write down the differences before concluding.
4. **Minimize.** Remove inputs, flags or steps one at a time and rerun the loop until every remaining element is needed to reproduce the failure.
5. **Hypotheses and tests.** State 2 to 4 concrete hypotheses ("if it is X, changing Y removes the symptom") and test one variable at a time.
6. **Attack the premise.** If two fixes sharing the same premise fail the same gate, write the premise in one sentence and test it directly before trying a third patch.
7. **Close.** Turn the minimal repro into a regression test that fails before the fix and passes after. Confirm with a real run that the symptom is gone and remove temporary instrumentation.

## Known traps

- An identity or auth error in a guard (pre-push, CI) can come from the CLI tool the guard queries: check that tool first. For example, a forge CLI may ignore its config file unless permissions are `600`, while the guard only reports a missing identity; the CLI's auth-status command shows the real cause.
- A CI pipeline stuck in `pending` or failed with `stuck_pending_no_matching_runners` is a runner problem, not code: inspect the job's `failure_reason` and runner availability first.
- A tool that hides remote stderr (returning only a generic exit code) can mean an account or resource does not exist rather than a wrong credential: verify names read-only (never printing secrets) and check credential equality/length without echoing values.
- One failed access route is not proof that none exists: before telling the user you cannot read or verify something (or asking for screenshots or new access), search the workspace documentation and capability map for documented alternatives and try each once, without retry loops.

Adapted from `diagnosing-bugs` (mattpocock/skills, MIT) and `principle-attack-the-premise` / `principle-fix-root-causes` (cursor/plugins, pstack, MIT).
