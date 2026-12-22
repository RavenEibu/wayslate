---
name: promotion-review
description: Triage reusable learning and knowledge candidates with separate proposer and maintainer/steward views, check novelty and scope breadth, and emit terminal decision receipts via wayslate review. Use for "review promotion candidates", "triage shadow learning", "promote knowledge", or before accepting candidates into shared memory or upstream framework rules.
---

# Promotion review

A detected or nominated candidate is non-authoritative until an explicit human/steward gate accepts it. Separate proposal from acceptance and acceptance from mutation.

Core invariants: `CANDIDATE != ACCEPTED`; `HUMAN_NOMINATION != HUMAN_GATE`; `AI_RECOMMENDATION != APPROVAL`; `DECISION_RECEIPT != AUTO_MUTATION`.

## Steps

1. **Resolve role and load lazily**: determine whether the current session is acting as proposer/contributor or maintainer/steward, and inspect pending items on demand with `wayslate review list --inbox` (or `wayslate review list` for nominated candidates only). Never preload candidate inboxes during routine startup.
2. **Filter quality and nominate**: verify each lesson is durable, evidence-backed, and carries a valid SHA-256 digest (never a shared sequential counter). Nominate worthy inbox items with:
   ```bash
   wayslate review nominate <lesson.md> --origin <origin> --ownership-level <level> --severity <severity>
   ```
   Preserve origin (`AI_DETECTED`, `HUMAN_NOMINATED`, `JOINT_CONFIRMED`, `REAL_REGRESSION`); a failed command is not a regression unless an expected contract was violated.
3. **Classify novelty** using compact indexes or manifests first (and the upstream `framework-evolution` ref when checking framework novelty, never `main`):
   - `NEW_KNOWLEDGE`, `UPDATE_EXISTING` (prefer over overlapping files), `CONTRADICTS_EXISTING` (always surface — stale truth misroutes future work), `NEW_EXCEPTION`, `ALREADY_KNOWN` (drop), or `TASK_SPECIFIC` (keep local).
4. **Verify smallest owner and claim calibration**:
   - Route each item to its smallest owner: personal preferences to personal context, domain facts to the project repo, generic workflow lessons to `$WAYSLATE_HOME` (via `/improve` + `wayslate apply`), and sanitized generic mechanics upstream.
   - Run `claim-calibrate`: require `claim_breadth <= evidence_breadth` (or explicit scope-validation refs) and `claim_calibration = SUPPORTED` before surfacing for a steward decision.
5. **Surface and record a schema-valid decision receipt**: present candidate ID, claim, novelty, evidence level, and proposed target in the human's language (`wayslate lang`). Only the designated human/steward issues decisions from the exact `steward-decision.schema.json` enum:
   - `APPROVE_FOR_PROMOTION`
   - `KEEP_LOCAL`
   - `DOMAIN_SPECIFIC`
   - `ALREADY_SOLVED_UPSTREAM`
   - `NEEDS_MORE_EVIDENCE`
   - `REWORK_GENERALIZATION`
   - `REJECT`
   Record the decision with `wayslate review decide <candidate_id> <decision> --reason "<why>" [--patch <proposal.patch>] [--yes]` (pass `--yes` only after the human steward explicitly approves the exact decision text), and inspect full provenance with `wayslate review history <candidate_id>`.
6. **Apply as one logical change**: when applying an approved proposal (`APPROVE_FOR_PROMOTION` or `KEEP_LOCAL`), run `wayslate apply <proposal.patch> --candidate <candidate_id>` (or merge a reviewed PR), updating canonical content and its discovery index together and proving the change against a small sanitized replay of the motivating case.

## Known traps

- **Invisible shadow stores**: persisting a `HIGH` candidate without telling the human hides what the system thinks it learned; surfacing `LOW` case-local observations spams work.
- **Lateral copying**: copying generic rules directly between projects creates divergent forks — converge generic mechanics upstream after sanitization.

## Do not

- Auto-promote candidates into active skills, rules, or shared knowledge without human approval.
- Use off-schema decision labels or bypass `--patch` binding on promoted patches.
- Treat a decision receipt as proof that the target repository or skill has already been updated.
