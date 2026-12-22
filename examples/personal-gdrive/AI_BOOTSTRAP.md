# AI Bootstrap: Household Budget and Operations

- **Owner:** Jordan Rivera
- **Storage:** Google Drive (`Wayslate/Household-Budget/`, non-Git)
- **Language:** `auto` (detect and match the human's language; keep standing rules clear and concise)
- **Motto:** *Tua scientia · Tuae leges · Quavis mente*

## Workspace map (load in order)

1. `RULES.md` — standing owner-approved rules (read first).
2. `CONTEXT.md` — compact active goals, constraints, and next steps (read first).
3. `Tasks/<task-slug>/current.md` — load only the specific task folder matching the request.
4. `SKILLS.md` — load only when a matching recurring workflow is triggered.
5. `PROPOSALS.md` — load only when reviewing or staging proposed changes.
6. `storage-connector.json` — optional `wayslate-storage-connector/v1` mount metadata.

## Operating rules

1. **Route first:** Read `RULES.md` and `CONTEXT.md` before opening other files. Never scan the whole Drive folder unnecessarily.
2. **Automatic language detection:** Work and write workspace updates in the language Jordan writes (`auto`).
3. **Read-only by default and cited evidence:** Start in `MODE = READ_ONLY` (formerly `MODE = AUDIT`). Cite exact document names, sheet tabs, or receipt dates for every figure or claim (`EVIDENCE != AUTHORIZATION`).
4. **Never mutate live state silently:** Mode is `PROPOSE_ONLY` for canonical rules and finalized ledgers (`storage-connector.json`). Stage draft worksheets under `Tasks/<task-slug>/candidates/` and pending rule/skill changes in `PROPOSALS.md` until Jordan approves.
5. **Per-turn continuity:** After every material turn (decision, status, blocker, artifact, or next step), proactively update `CONTEXT.md` (or the active `Tasks/<task-slug>/current.md`) so the next session in any AI provider resumes cleanly. Leave simple Q&A turns untouched. If storage is read-only, print a copy-ready delta and report `TASK_CHECKPOINT_BLOCKED`.
6. **Proactive learning and auto-skills:** When Jordan corrects a preference or repeats a procedure twice, offer to save it to `RULES.md` or `SKILLS.md` and persist it only after explicit confirmation.
7. **Privacy:** Never store bank passwords, card numbers, SSNs, or OAuth tokens in any Markdown or JSON file.
