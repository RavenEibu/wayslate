# Self-learning and review

> How a correction becomes a rule every assistant follows, in a chat, in a terminal or with team review.

- **For:** Everyone. The first part is for chats, the rest for the command line and teams.
- **You get:** A rule you save once and every connected client follows.

HTML page: `learning.html`

**In plain words: how Wayslate learns without feeling tedious**

You correct the assistant. It drafts one short rule. You reply *save*, *tweak* or *skip*. The next chat starts with what you saved, so you explain less each time. Small lessons wait and arrive in one list when the task is done.

What it saves is text you can read, edit and delete. No AI model is trained.

**Using a chat?** That is all you need. The rest of this page is for people who use the command line or work in a team.

## A correction becomes a rule

| Step | In a chat | In a terminal |
| --- | --- | --- |
| **1. Something is off** | “That figure has no source.” | Same. |
| **2. Draft** | “Save as a rule: cite the source of every figure?” | You or the assistant write the same line. |
| **3. Your yes** | “Save.” | `wayslate rules add "Cite the source of every figure" --global` |
| **4. Proof** | “Show me the line you saved.” | `wayslate rules list` |
| **5. Every client** | Any assistant that reads your folder follows it. | `wayslate start` offers it, or run `wayslate sync --rules` |

## Easy default vs. advanced promotion

| Mode | How learning applies | Who uses it |
| --- | --- | --- |
| **Default (Easy / Solo)** | Proactive in natural conversation (`SHADOW != HIDDEN`). The agent spots a lesson, preference, or repeated task and asks in plain language; saying “yes” saves it to `RULES` or `SKILLS`. | Everyday users, chat-only setups, solo workspaces. |
| **Advanced / Team (Promotion)** | `wayslate learn` saves a lesson in `learning/inbox/`. `wayslate reflect` gathers them for a proposal, and `wayslate review` records decisions. A patch in `learning/proposals/` waits for a person, who runs `wayslate apply` or merges a pull request. | Power users, multi-user teams, shared repositories. |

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

## Copy your rules into each AI client

Some clients cannot read files outside the open project, and a long chat can lose the rules when it is compacted. A copy in each client’s global rules file fixes both. It holds the core rules, the automatic triggers and your approved personal rules.

`wayslate start` shows a preview and asks, with yes as the default. Say no, or pass `--no-sync-rules` (`--no-sync` leaves client folders alone entirely). You can also do it at any time:

```text
wayslate sync --rules --dry-run
wayslate sync --rules
wayslate sync --rules --unsync --only gemini-cli --dry-run
```

- The copy sits between two markers. Everything else in that file stays as it was. If you edited the block by hand, Wayslate leaves it alone and says so.
- If a client’s rules file is a symbolic link, Wayslate names the real file and skips it. To write into that file, answer `yes` in the terminal or add `--follow-links`. The link stays in place.
- The rules are capped at 16,000 bytes, or 5,000 for Windsurf, which reads less. The core rules always fit. When your own rules do not, the newest ones are kept whole and the copy says how many it shows.
- `gemini-cli` and `antigravity` read the same `GEMINI.md`. Disconnecting one keeps the block while the other still uses it. Disconnecting also removes that client’s links to your skills.
- **Another program:** `wayslate sync --rules --to FILE` keeps the same copy in any file that it reads.
- **A chat that reads no file:** `wayslate rules export --for "NAME"` prints your rules as one text to paste. `wayslate rules copies` says when that text is old. [Every way to reach an AI](https://github.com/RavenEibu/wayslate/blob/main/docs/every-ai.md).
- **A rule that goes:** `wayslate rules remove "RULE" --global` takes it out of the copies too.
- Later global rules refresh the copies you already have. See [which file each client uses](configuration.md).

## The CLI promotion lifecycle (advanced)

Use this path for lessons that need thought, changes with several lines, or new skills. Nothing becomes a rule until a person approves it.

```text
Work → wayslate learn → learning/inbox/
     → wayslate reflect → edit copies → wayslate reflect --make-patch → learning/proposals/*.patch
     → in a team: wayslate review → a recorded decision
     → human approval → wayslate apply → rules/user.md or skills/
     → optional → wayslate sync --rules → each client's global rules file
     → optional promotion → shared team repo or upstream framework
     → wayslate skills usage → retire unused skills to catalog/retired/
```

## Capture and review a lesson (CLI / team mode)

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

Use the returned `candidate_id` with `wayslate review history ID`. Nomination and decisions leave the lesson in place. A maintainer prepares a patch with [`wayslate reflect --make-patch`](learning.md#several-lessons-one-proposal-wayslate-reflect). To bind a promotion decision to its bytes, use `wayslate review decide ID APPROVE_FOR_PROMOTION --patch PATCH --reason "Verified against both schedules"`, then `wayslate apply PATCH --candidate ID` after review. Replace ID and PATCH with the actual values. An edited patch needs fresh approval.

`review decide` shows the decision and asks in the terminal. A script needs `--yes`, and should pass it only after a person agreed to that exact decision.

`apply` commits the patch and its linked lessons together. If the commit fails, everything returns to where it was. Add `--no-sync` to leave client folders alone. Run `wayslate sync` when you are ready.

For a worked example of proposing and applying a skill, see [skill management](skills-overview.md).

## Several lessons, one proposal (`wayslate reflect`)

Lessons pile up, and one rule often covers several of them. `wayslate reflect` gathers what you or a model need to write that rule, in at most 8192 bytes: the pending lessons by topic, recent notes and handoffs of this project, which models did which tasks, which skills you use, and the rules that exist. It only reads and asks no model. A text that could be private is left out and counted.

The automatic skill [improve](skills-active.md#improve) does these steps for you when five lessons wait. By hand, copy the files you want to change from your Wayslate home into an empty folder, at the same paths, edit the copies, and run:

```text
# Read the pending lessons, by topic
wayslate reflect --since 30d

# Save the edits in ~/draft as a proposal. No rule and no skill changes yet
wayslate reflect --make-patch --lessons LESSON.md,OTHER.md --from-dir ~/draft --output cite-sources.patch

# Shows the change and asks
wayslate apply cite-sources.patch
```

- **A draft cannot approve itself.** `--make-patch` writes one new file in `learning/proposals/` and nothing else. It refuses secrets, links, a name that is taken, and any change to lessons, proposals or decisions.
- **The lessons go along.** They are linked with their digests, and `apply` archives exactly those.
- **Over MCP,** `wayslate_reflect` gives the same packet, and `wayslate_journal` the notes of past work. Building the patch stays in the terminal.

## Notes of past work are no evidence

The optional [work journal](client-hooks.md#pick-up-work-that-was-cut-off) keeps a short note of each turn. `wayslate ask "QUESTION" --include-journal` adds up to 5 matching notes below the evidence, under the line `JOURNAL != CONTEXT`. They remind you where you were. They prove nothing, so `ask --check` accepts none as a source, and `--shared` refuses the flag. Notes stay 14 days, or as many as `keep_days` in [`config/journal.toml`](configuration.md) says, from 1 to 90.

## Secret scanning on lesson capture

`wayslate learn` checks the text before it writes anything. Suspected tokens, API keys, private keys, card numbers or addresses with a password stop it with exit code `3` and the line numbers. It uses the same list as [search](knowledge.md), the work journal and [the scan of a commit](gates.md#before-something-leaves-your-computer).
