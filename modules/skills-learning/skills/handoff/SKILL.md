---
name: handoff
description: Write a handoff document for the current thread, in a clear place outside the repository, so another agent or a new session can continue. Use when context is being compacted, the agent changes, or work ends unfinished, and for "write the handoff".
---

# Handoff

Write a compact continuation document that lets a fresh session or another agent continue without rereading the thread. (If the task is blocked waiting for execution in another environment, use `unblock-handoff` and verify its package with `wayslate handoff-check` instead.)

- **Storage path:** Write it to a durable file, not only in chat or `/tmp`. With no tool that writes files, print the whole document in one block, say it is not saved (`TASK_CHECKPOINT_BLOCKED`) and ask the user to save it. If you do not know today's date, write `date unknown`.
  - Default location: `$WAYSLATE_HOME/handoffs/<project>/YYYYMMDD-<topic>.md` (outside project Git repositories so private session state never leaks into version control by accident).
  - Project override: if the project explicitly declares a handoff or drafts directory in `CONTEXT.toml` or `AI_BOOTSTRAP.md`, write there and follow its visibility rules.
- **Content:** Goal and state in one line with an absolute date (`YYYY-MM-DD`); decisions taken and by whom (the user's decisions are not reopened); what is missing and what blocks, with the next concrete step; what is verified (`file:line` / command output) vs. what is still an assumption.
- **References, not copies:** Paths, commit hashes, issues, PRs/MRs, and existing documents. Do not repeat what another artifact already captures.
- **Suggested skills:** List the exact skills the next agent should invoke.
- **Cautions:** Uncommitted work, active branches, running processes, and anything that must not be touched.
- **Redaction (`privacy-gate`):** Remove keys, tokens, passwords, internal addresses, and personal data. Scan for **secret-like values and token prefixes** (such as key/value assignments, `BEGIN ... PRIVATE KEY`, `ghp_`, `glpat-`, `sk-`, `AKIA`, `eyJ`) and run `wayslate rules scan-output --text <file>` before sharing it. In your reply name only the kind and line of what you removed, never the value.
- **Language:** Write in the language the next reader needs: English for agents, the human's language (`wayslate lang`) if a person will read it.
- If the user states what the next session will focus on, aim the document at that.

Output: the exact path and size after reading the file back, and the lines the next agent should read first.

Adapted from `handoff` (mattpocock/skills, MIT).
