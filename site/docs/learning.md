# Self-learning and review

> How a correction becomes a rule every assistant follows, in a chat, in a terminal or with team review.

HTML page: `learning.html`

**In plain words: how Wayslate learns without feeling tedious**

You correct the assistant. It drafts one short rule. You reply *save*, *tweak* or *skip*. The next chat starts with what you saved, so you explain less each time. Small lessons wait and arrive in one list when the task is done.

**Using a chat?** That is all you need. The rest of this page is for people who use the command line or work in a team.

## A correction becomes a rule

| Step | In a chat | In a terminal |
| --- | --- | --- |
| **1. Something is off** | “That figure has no source.” | Same. |
| **2. Draft** | “Save as a rule: cite the source of every figure?” | You or the assistant write the same line. |
| **3. Your yes** | “Save.” | `wayslate rules add "Cite the source of every figure" --global` |
| **4. Proof** | “Show me the line you saved.” | `wayslate rules list` |
| **5. Every client** | Any assistant that reads your folder follows it. | Optional: `wayslate sync --rules` |

## Easy default vs. advanced promotion

| Mode | How learning applies | Who uses it |
| --- | --- | --- |
| **Default (Easy / Solo)** | Proactive in natural conversation (`SHADOW != HIDDEN`). The agent spots a lesson, preference, or repeated task and asks in plain language; saying “yes” saves it to `RULES` or `SKILLS`. | Everyday users, chat-only setups, solo workspaces. |
| **Advanced / Team (Promotion)** | `wayslate learn` saves a lesson in `learning/inbox/`. `wayslate review` records decisions. A patch in `learning/proposals/` waits for a person, who runs `wayslate apply` or merges a pull request. | Power users, multi-user teams, shared repositories. |

## Save an approved rule (`wayslate rules`)

Use this for one short rule you already agree with:

```text
# See the project, personal and core rules
wayslate rules list

# One project
wayslate rules add "Cite the source of every figure" --workspace .

# Every project
wayslate rules add "Cite the source of every figure" --global
```

- **A person confirms.** The command asks in the terminal. Without a terminal it stops unless `--yes` is present. An agent should pass `--yes` only after you approved that exact text.
- **Teams review.** In a team workspace, `--workspace` writes a proposal under `learning/proposals/` and leaves `RULES.md` alone.
- **Safe to repeat.** A rule that already exists changes nothing. A suspected password or token stops the command with exit code `3`.
- **Commits and search.** `--global` commits `rules/user.md` alone; `--workspace` leaves the commit to you. Both refresh an existing search index automatically.
- **Code projects.** When you run `rules list` or `rules add --workspace .` inside a code repository, Wayslate resolves its companion `<project>-context` folder automatically (including team proposal routing) so the code repo stays clean.

## Copy your rules into each AI client (optional)

Some clients cannot read files outside the open project. `wayslate sync --rules` copies your approved personal rules into the global rules file of each installed client. It never runs unless you ask for it. Preview it first:

```text
wayslate sync --rules --dry-run
wayslate sync --rules
wayslate sync --rules --unsync --only gemini-cli --dry-run
```

- The copy sits between two markers. Everything else in that file stays as it was. If you edited the block by hand, Wayslate leaves it alone and says so.
- Symbolic links are skipped with a warning, so a shared or linked file is never overwritten.
- `gemini-cli` and `antigravity` read the same `GEMINI.md`. Disconnecting one keeps the block while the other still uses it. Disconnecting also removes that client’s links to your skills.
- Later global rules refresh the copies you already opted into. See [which file each client uses](configuration.md).

## The CLI promotion lifecycle (Advanced)

Use this path for lessons that need thought, changes with several lines, or new skills. Nothing becomes a rule until a person approves it.

```text
Work → wayslate learn → learning/inbox/
     → review / distill → learning/proposals/*.patch
     → human approval → wayslate apply → rules/user.md or skills/
     → optional → wayslate sync --rules → each client's global rules file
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

`apply` commits the patch and its linked lessons together. If the commit fails, everything returns to where it was. Add `--no-sync` to leave client folders alone. Run `wayslate sync` when you are ready.

For a worked example of proposing and applying a skill, see [skill management](skills-overview.md).

## Secret scanning on lesson capture

`wayslate learn` checks the text before it writes anything. Suspected tokens, API keys or private keys stop it with exit code `3` and the line numbers.
