---
name: review-change
description: Review a diff, PR or branch read-only along two separate axes (Specification and Standards), reporting only verified findings with file:line and a real run when it applies. Use for "review this", "code review" or before committing.
---

# Review a change

**Read-only** review (no edits unless explicitly asked) along two axes that are kept apart.

**No tools in this chat?** Say so in one line, work from what the user pasted, and give the exact command for anything that must be run or looked up. Report a result only after you saw its output.

## Scope

Pin the target diff (working tree, commit range or PR against its base branch) and the source of intent (issue, spec or the user's request).

## Axes

1. **Specification (fidelity to intent):**
   - Missing or incomplete requirements.
   - Added behavior nobody asked for that changes contracts or side effects.
   - Edge cases broken relative to what is expected.
2. **Standards (quality and design):**
   - Duplicated logic, bloated functions or needless coupling.
   - Silent error handling or missing validation at external boundaries.
   - Tests coupled to implementation, tautological, or missing for the new behavior.
   - Obvious design smells; skip formatting nitpicks a linter already handles.

## Evidence rule

- Always cite real `file:line` read in this session.
- When a finding claims a runtime failure or regression, verify it by running the relevant command or test. If you cannot run it, keep the finding, mark it `not run` and give the command that would prove it. Drop only what the code already disproves.
- Close with the list per axis ordered by severity (`critical`, `medium`, `minor`) or state explicitly that there were no verified findings.
- Report to the human in their language; keep code identifiers as they are.
- When the diff may expose secrets, private paths, or public prose, run `privacy-gate` before approving.

Adapted from `code-review` (mattpocock/skills, MIT) and `interrogate` (cursor/plugins, pstack, MIT).
