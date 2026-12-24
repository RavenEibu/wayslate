---
name: claim-calibrate
description: Audit technical drafts, design docs, summaries, and knowledge candidates so every material claim stays at or below its supporting evidence. Use before publishing docs, finalizing specs, proposing reusable knowledge, or for "calibrate claims", "check overclaiming", or "verify evidence level".
---

# Claim calibrate

Keep every material assertion at or below the strength, specificity, and scope proven by its evidence. Simplification may shorten wording; it must never strengthen certainty or breadth.

Core invariants: `CLAIM_STRENGTH <= EVIDENCE_STRENGTH`; `MECHANISM_EXISTS != ENFORCED`.

## Steps

1. **List material claims** in the draft: root causes, deployment or runtime statements, reusable rules, architecture behaviors, and contract-bound text.
2. **Map each claim to its strongest verified evidence layer and breadth**:
   - Evidence layer: `SOURCE_OR_ARTIFACT_PRESENT` < `DEPLOYMENT_REPORTED` < `DEPLOYED_IN_TARGET` < `ACTIVE_IN_TARGET_RUNTIME` < `RUNTIME_EFFECT_CONFIRMED`.
   - Observed breadth: `single_observation` < `task` < `flow` < `component` < `system` < `general`.
3. **Assign a calibration status** and act on it:
   - `SUPPORTED` — keep as written.
   - `OVERSTATED` — weaken wording to the proven layer (do not swap in a synonym that preserves the same certainty).
   - `OVERGENERALIZED` — narrow scope to the observed task, flow, or component unless explicit broader validation references exist.
   - `CONTRACT_DRIFT` — replace model phrasing with the exact active template or contract wording (`explicit stakeholder override > active contract > model preference`).
   - `UNSUPPORTED` — remove it, mark it pending, or label it explicitly as `proposal`, `assumption`, or `test hypothesis`.
4. **Check the four guards**:
   - **Semantic narrowing**: "field B derives from field A" supports only that derivation, not "field B means semantic value X".
   - **Source vs causality**: versioned code supports a `test hypothesis` or bounded mechanism, never runtime causal proof without verified deployed identity and bounded runtime observation.
   - **Scope inflation**: one sample or implementation path is not a system-wide rule.
   - **Frontdoor enforcement**: policy prose or an unwired helper file is not enforced behavior without frontdoor wiring and a removal-failing test.
5. **Stop** when every material claim is supported, explicitly qualified, or removed. Run extra discovery only if a stronger claim is materially required. Report findings in the user's language.

## Known traps

- **Cold-start promotion**: summaries routinely upgrade an administrative ticket, Git branch, or source file into a live production fact.
- **Synonym bypass**: rewording a blocked claim ("is deployed" -> "is live in production") keeps the same unsupported ceiling.
- **False acceptance**: `claim_calibration = SUPPORTED` means wording matches current evidence—it is not human acceptance or execution approval.

## Do not

- Reopen broad discovery just to polish a non-material sentence—weaken or scope it first.
- Emit internal claim-kind taxonomies into user-facing documents unless the distinction itself is material.
- Treat a calibrated claim as authorization to edit code, deploy, or promote shared knowledge.
