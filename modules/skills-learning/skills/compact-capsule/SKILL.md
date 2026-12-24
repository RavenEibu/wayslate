---
name: compact-capsule
description: Shrink an overgrown task or project state file without losing decisions, sources or limits, and check that a new reader can resume from it. Use when CONTEXT or a task file gets too long, or for "trim task state", "compact this capsule" or "split this state file".
---

# Compact capsule

Shrink overgrown task or project state for cold-start clarity without losing decision-bearing facts, caveats, or provenance.

Core invariants: `NO_SEMANTIC_LOSS_FOR_BYTE_SAVINGS`; `ONE_FACT_ONE_CANONICAL_OWNER`; `NO_SILENT_TRUNCATION`; `SHORT_CI_PASS != SEMANTIC_FIDELITY`.

## Steps

1. **Preserve recoverability first**: confirm the exact original blob/commit is reachable in destination Git history (or archived as a task-local historical artifact with provenance) before replacing any text.
2. **Remove duplication before substance**: delete repeated intros, transcript logs, and duplicated conclusions first; retain exact canonical tokens, IDs, thresholds, negative results, and exceptions.
3. **Cut without changing the meaning**:
   - **Atoms & ownership**: keep objective, phase, confirmed facts, material unknowns, active decisions, blocker, do-not-repeat lessons, permissions, and one bounded next action. Omit inapplicable fields instead of inventing placeholders, and point to canonical owners (`analysis/`, `evidence/`, `history/`, shared docs) instead of pasting paragraphs.
   - **Epistemic & provenance integrity**: never strengthen a claim while shortening (`claim-calibrate`). Keep `CONFIRMED`, `PROBABLE`, `PENDING`, `REFUTED`, and `SUPERSEDED` distinct; keep full 40-char SHAs (label historical ones explicitly); show one current state and keep genealogy in history.
   - **Actionability & clarity**: write one executable next action (or `NO_ACTIVE_NEXT_ACTION` if closed); expand uncommon abbreviations on first use; avoid "that fix" or ambiguous "done".
4. **Split oversized files by headings**: if a section exceeds budget, split along exact headings/line ranges into typed on-demand files (`plan` ordered by step number, never by status; `decisions` ordered by status then stable ID). Keep IDs stable and never auto-delete near-duplicates across different sources, dates, or environments.
5. **Run the 10-question re-entry challenge**: from the compacted capsule and its immutable referenced revisions alone (no chat history), verify an independent reader can answer:
   1. Objective and phase now? 2. What is closed / do-not-repeat? 3. Confirmed facts + evidence layer? 4. Unknowns, refuted, or probable items? 5. Active decisions/requirements? 6. Superseded state? 7. Current vs historical revisions/identities? 8. Current blocker (or none)? 9. Permissions/forbidden actions? 10. Exact next action + stop gate (or closed)?
6. **Report honestly** (`wayslate lang`): mark inapplicable questions `NOT_APPLICABLE`. Until a genuinely independent reader passes all applicable questions, label the result `STRUCTURALLY_VERIFIED / SEMANTIC_REENTRY_PENDING`.

## Known traps

- **Ephemeral branch pointers**: citing a commit on a branch that will be squashed or deleted is not a durable recovery route.
- **Mechanical false confidence**: lint checks and byte-count drops pass even after deleting a critical caveat or weakening an authorization boundary.

## Do not

- Silently truncate tail bytes to meet a size limit, or delete raw evidence to shrink a capsule.
- Treat compaction as knowledge promotion or write authorization, or count same-session self-review as an independent re-entry pass.
