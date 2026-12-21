# Self-Learning & Promotion

> Proactive self-learning and auto-skills are on by default for easy everyday use, with opt-in promotion gates for advanced users and teams.

HTML page: `learning.html`

**In plain words: how Wayslate learns without feeling tedious

Day 1 gives you structure, not personal habits. As you work, every correction or repeated task becomes a short draft right in chat so you can reply *save*, *tweak*, or *skip*. Minor observations are bundled at the end of a session instead of interrupting you mid-task (batching delays only the draft, never your approval). **Chat-only users** never need CLI commands; **CLI and team users** can add reviewable patches and approval gates below.

## Easy default vs. advanced promotion

| Mode | How learning applies | Who uses it |
| --- | --- | --- |
| **Default (Easy / Solo)** | Proactive in natural conversation (`SHADOW != HIDDEN`). The agent spots a lesson, preference, or repeated task and asks in plain language; saying “yes” saves it to `RULES` or `SKILLS`. | Everyday users, chat-only setups, solo workspaces. |
| **Advanced / Team (Promotion)** | `wayslate learn` writes to `learning/inbox/`, `wayslate review` triages inbox lessons into `learning/decisions/`, distilled patches enter `learning/proposals/*.patch`, humans apply via `wayslate apply` or PR merge, and steward review promotes reusable findings upward. | Power users, multi-user teams, shared repositories. |

## The CLI promotion lifecycle (Advanced)

```text
Work → wayslate learn → learning/inbox/
     → review / distill → learning/proposals/*.patch
     → human approval → wayslate apply → rules/user.md or skills/
     → optional promotion → shared team repo or upstream framework
     → wayslate skills usage → retire unused skills to catalog/retired/
```

## Capture and review a lesson (CLI / Team mode)

A schedule change belongs in the project. A repeatable check for stale schedules may deserve a lesson. Run this in an initialized home. It saves the note and attempts a local Git commit. For a short non-sensitive one-liner you can also pass `wayslate learn schedule-check -m "Refresh the index and verify citations after schedule edits."` (use stdin or a heredoc for multi-line or sensitive prose so it stays out of shell history), and run `wayslate review list --inbox` to see both nominated candidates and pending inbox lessons.

```text
printf '%s\n' 'After a schedule edit, refresh the index and verify the new citation.' | wayslate learn schedule-check
```

Copy just the filename from the printed inbox path, including `.md`. Identical content returns `NOOP`. The inbox holds raw lessons, while `review list` shows nominated candidates.

```text
lesson="REPLACE_WITH_INBOX_FILENAME.md"
wayslate review nominate "$lesson" --origin HUMAN_NOMINATED --ownership-level PROJECT --severity LOW
wayslate review list
```

Use the returned `candidate_id` with `wayslate review history ID`. Nomination and decisions leave the lesson in place. A maintainer prepares a patch separately. To bind a promotion decision to its bytes, use `wayslate review decide ID APPROVE_FOR_PROMOTION --patch PATCH --reason "Verified against both schedules"`, then `wayslate apply PATCH --candidate ID` after review. Replace ID and PATCH with the actual values. An edited patch needs fresh approval.

For a worked example of proposing and applying a skill, see [skill management](skills-overview.md).

## Secret scanning on lesson capture

`wayslate learn` scans stdin before writing to `learning/inbox/`. Suspected tokens, API keys, or private keys fail closed with exit code `3` and line numbers.
