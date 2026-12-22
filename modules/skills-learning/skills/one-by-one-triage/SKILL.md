---
name: one-by-one-triage
description: Resolve everything deterministic first, then triage remaining ambiguous items strictly one per turn using human-readable references, concrete A/B/C options (recommended first), and a batch shortcut to apply the recommended option to the rest. Use when reviewing visual markers, document conflicts, or batch decisions with minimal user friction.
---

# One-by-One Triage (Minimal-Input Resolution)

Finish all safe, rule-covered work first so the human only spends attention on genuinely ambiguous items, presented one at a time with a one-phrase batch escape hatch.

## Question-style boundary

- **Use `one-by-one-triage` (strictly one item per turn)** when clearing a finite set of ambiguous items after deterministic work is complete (conflicts, review markers, unmatched records).
- **Use `grill` instead** when stress-testing an open design tree where independent decisions at the same frontier belong in one batched round.

## Steps

1. **Resolve everything deterministic first:** complete all clear, rule-covered work in one pass and collect every remaining ambiguous item before pausing to ask the user.
2. **Reference items in human terms:** identify each item by its human-readable name, section, room, label, or visual crop, never raw coordinates or opaque internal IDs unless the user asks for them.
3. **Present strictly one item per turn (`Item k of N`):**
   - Show the concise context (or visual preview if applicable).
   - Offer 2-3 concrete options:
     - **A (Recommended):** concrete choice + one-line reason.
     - **B:** concrete alternative.
     - **C:** leave flagged for manual review without changing.
   - Include the batch shortcut: *"or say 'apply recommended to the rest' to finish the remaining items automatically."*
4. **Close and classify what was learned:** apply the chosen decisions, verify the result, and classify any new rule as project-specific vs. reusable general guidance before saving.

## Do not

- Stop midway through deterministic work to ask questions one by one before finishing the full pass.
- Dump a giant multi-question form in a single turn when triaging ambiguous backlog items.
- Expose raw coordinates or internal machine IDs when a human-readable label exists.
