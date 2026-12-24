---
name: epistemic-reconcile
description: Classify human corrections, propagate invalidated premises across plans and claims, replay the next action, and detect recurrence. Use when the user corrects a fact, scope, convention, or prior success claim, or for "that's wrong", "actually it's X", "still failing", or "leave X out".
---

# Epistemic reconcile

Treat a human correction as a belief update, not a reflex apology or an automatic regression. Reconcile dependent state before acting again.

Core invariants: `USER_CORRECTION != MODEL_REGRESSION`; `ACKNOWLEDGED != RECONCILED`; `SCOPE_CORRECTION != EXECUTION_APPROVAL`; `RUNTIME_COUNTEREVIDENCE > PRIOR_SUCCESS`.

**Fast path (most corrections):** one fact, name, date or preference was wrong. Say the corrected fact in one line, name what you had built on it, fix that, and redo the next step. Use the steps below only when a plan, a deliverable or an earlier "it works" rested on the old premise. The class names are for you: tell the user in plain words.

## Steps

1. **Extract the proposition** that changed, not just the wording ("component A does not own flow B", "exclude X", "indentation is structural").
2. **Classify the correction** against prior available evidence:
   - `NEW_FACT` — legitimate unknown absent from prior evidence: update the working model; do not flag a regression.
   - `SUPERSESSION` — an earlier premise, report, or interpretation is obsolete: mark it superseded and invalidate dependents.
   - `SCOPE_REFINEMENT` — work boundary added or removed: revise the plan only; keep existing write/execution approval gates intact.
   - `COUNTEREVIDENCE` — runtime output, logs, or observation contradicts a prior success claim: downgrade the old claim to historical and reopen diagnosis.
   - `WORKING_CONVENTION` — repository style or process rule: inspect a representative existing file for the deeper structural invariant before bulk edits.
   - `LOCAL_HEURISTIC` — operator shortcut (naming pattern, marker): use as a classification signal, then verify dependencies and counterexamples before scaling.
   - `MODEL_REGRESSION` — use only when an already available contract, evidence boundary, or previously acknowledged correction was violated.
3. **Compute the propagation set** by dependency direction (not transcript recency): review active diagnosis, architecture model, plan, pending mutations, summaries, risk level, and task state; revise or strike every conclusion built on the invalidated premise.
4. **Replay the next action** against the corrected model (`corrected_model + next_action -> still valid?`). If not, stop and replan instead of merely acknowledging the correction.
5. **Check recurrence**: if the same superseded premise reappears later without new evidence, classify it as a `MODEL_REGRESSION` (propagation failure).
6. **Persist or no-op**: record only reusable, verified, non-trivial lessons via `wayslate learn` (never the whole chat); otherwise keep local or no-op. Report to the human in the user's language.

## Known traps

- **Surface fix hides structural invariant**: replacing spaces with tabs mechanically after a formatting correction breaks lexical nesting unless you inspect a representative file and test on a small sample first.
- **Scope edit mistaken for approval**: removing one item from a proposed plan ("leave X out") yields a revised plan, not permission to execute it.
- **Over-flagging vs under-propagating**: calling a legitimate unknown a regression makes reasoning timid; merely saying "understood" leaves obsolete premises in later summaries.

## Do not

- Defend an earlier assistant success claim against newer direct runtime counterevidence.
- Promote a local user heuristic into a universal destructive rule without blast-radius and counterexample checks.
- Persist raw chat transcripts or one-off case corrections into `$WAYSLATE_HOME/learning/inbox/`.
