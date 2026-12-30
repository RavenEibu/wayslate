---
name: review-change
description: Review a change by a person or an agent, read-only, against its intent and the project's standards, with proven bugs apart from suggestions. Use when either finishes a piece of work, before committing, or for "review this", "code review", "pair with me" or "second opinion".
---

# Review a change

**Read-only** review (no edits unless explicitly asked) along two axes that are kept apart.

**No tools in this chat?** Say so in one line, work from what the user pasted, and give the exact command for anything that must be run or looked up. Report a result only after you saw its output.

## Who reviews, and when

- `AUTHOR != REVIEWER`. A person or an agent can be on either side. A session that checks its own change did a self-check, not a validation.
- **When:** a person or an agent finishes a piece of work, you find finished work that nobody else has looked at, or a commit is next. Never on every edit, and not for a trivial one.
- **A person wrote it:** review it without being asked. Comment, and leave their files alone.
- **An agent wrote it:** use another provider (see `providers`). With only one, or with no other free now, use a fresh session and say so. Private work stays with the models that may see it. On high risk, recommend a person too, without requiring it.
- **A person reviews:** give them what changed, what you ran, and the one or two places that need their eyes. They can decline in their own words, and then another agent reviews.
- **A second opinion:** anyone can ask for one. Use a reviewer that neither wrote nor reviewed the change. It looks at the same change again, and reads the earlier verdict only after its own.

If nobody but the author has looked, say so in one line and go on. That warns and does not block a commit or a merge, unless the project's `RULES`, a team gate or `plan-change` requires a review.

## Scope

Pin the target diff (working tree, commit range or PR against its base branch) and the source of intent (issue, spec or the user's request). Except for a second opinion, look only at what changed since the last validated commit. Leave older history alone.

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
- When a finding claims a runtime failure or regression, verify it by running the relevant command or test. Drop only what the code already disproves.
- Give every finding one kind:
  - `BUG`: you reproduced it, or the code plainly contradicts or lacks what was asked. Give the command and its output, or the requirement and the line.
  - `SUSPECTED`: it looks wrong and you did not run it. Give the command that would prove it.
  - `SUGGESTION`: nothing is broken. Give at most three, and do not repeat one that the author declined.
- Close with the list per axis, bugs first, ordered by severity (`critical`, `medium`, `minor`). No findings is a valid result, so say it plainly.
- The author decides what to take. A review never authorizes a merge.
- Report to the human in their language; keep code identifiers as they are.
- When the diff may expose secrets, private paths, or public prose, run `privacy-gate` before approving.

## Record

Once the work is committed, add one line to the pull request, or else to the task or `CONTEXT`. Where you may not write, print it. Name roles and models, never private data:

`Validated: <commit> | author: human | reviewer: agent <provider:model> | bugs 1 fixed, suspected 0, suggestions 2 (declined: rename slot)`

- Name only a commit that the reviewer saw, with the fixes in it. A later commit or a second review needs its own line, but a commit that only adds this line needs none.
- Name whoever looked. When a person passes the review to an agent, that agent validated the change, not the person. When it was a fresh session of the author's provider, write `fresh session` after the model.
- Keep it out of the commit message: the validation comes after the commit, and adding it would change the commit.

Adapted from `code-review` (mattpocock/skills, MIT) and `interrogate` (cursor/plugins, pstack, MIT).
