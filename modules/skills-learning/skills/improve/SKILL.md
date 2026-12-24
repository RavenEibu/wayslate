---
name: improve
description: Turn the pending lessons in the Wayslate learning inbox into draft proposals for rules, skills and library.md. Fire automatically at task close when 5 or more lessons are pending or 2 or more share a topic, and on /improve. It only writes drafts, so it is safe to start unasked.
---

# Improve

Turns inbox lessons into concrete, reviewable proposals that the human approves via `wayslate review` and applies atomically via `wayslate apply`. Writes only inside `$WAYSLATE_HOME/learning/proposals/`.

Start it without being asked when a trigger in the description holds, after the current task is finished. Starting it never approves anything: each proposal still needs a human yes. Do not start it on your own if `disabled_triggers` in `$WAYSLATE_HOME/config/autonomy.toml` or the workspace `CONTEXT.toml` lists `improve`.

**No tools in this chat?** Then you cannot save anything, not even in memory. Print the text as one copy-ready block, and end with one line that says it is not saved and where the user should paste it.

## Steps

1. **Inspect pending lessons** with `wayslate review list --inbox` (if there are more than ~40 unreviewed lessons in `$WAYSLATE_HOME/learning/inbox/`, process the 40 oldest and say so). If there are none, say so and stop.
2. **Group** by topic (tool, provider, task type). Merge duplicates and drop what `rules/`, `skills/`, or `library.md` already covers (check by reading, do not assume).
3. **Pick a destination** for each group:
   - Fixes or extends a skill -> propose a patch to `skills/<name>/SKILL.md`.
   - Changes who should get a task type -> propose a patch to `library.md` (strengths table). One lesson does not change a strength: require repetition or strong evidence, or mark it as a hypothesis.
   - A short, durable personal cross-project rule -> propose a patch appending to `rules/user.md` (or, for an explicit solo rule addition confirmed directly by the user, suggest `wayslate rules add "<rule>" --global`). Check existing rules first so `rules/user.md` stays short and non-redundant; never edit `rules/core.md`.
   - A new general workflow -> patch the closest existing skill; create a new skill only if there is nowhere to put it (use `skill-forge`).
   - Specific to one case or already solved -> after the human agrees, run `wayslate review nominate` and then `wayslate review decide` with `DOMAIN_SPECIFIC`, `ALREADY_SOLVED_UPSTREAM`, or `REJECT` (full commands in `promotion-review`; `decide` fails on a lesson that was not nominated). Do not delete or move inbox files.
   - Also run `wayslate skills usage --days 60`: propose `wayslate skills retire` only for active skills with verified session-log coverage showing zero use and no lesson pointing at them, and `wayslate skills activate` for catalog skills a lesson asked for (see `skill-forge`).
   - Also run `wayslate route-log summary --days 30`: if a type x model pair has 5+ tasks and most were `oversized` or `undersized`, propose an update to `$WAYSLATE_HOME/library.md` or `skills/providers/SKILL.md`, quoting the numbers.
4. **Build one patch per topic** in a clone, so the live files stay untouched:
   ```bash
   WAYSLATE_HOME="${WAYSLATE_HOME:-$HOME/.wayslate}"   # the default when it is not set
   git clone -q "$WAYSLATE_HOME" <temporary-folder>/clone
   # edit the files inside <temporary-folder>/clone, then:
   git --no-pager -C <temporary-folder>/clone diff --output="$WAYSLATE_HOME/learning/proposals/<slug>.patch"
   ```
   - Let `git diff` write the patch. One written by hand is usually rejected as corrupt.
   - Add this as the first line, with each `lesson` and `sha256` that `wayslate review list --inbox` printed. `wayslate apply` checks them and archives those lessons:
     ```text
     X-Wayslate-Lessons: <lesson-1.md>:<sha256>, <lesson-2.md>:<sha256>
     ```
   - Check it with `git -C "$WAYSLATE_HOME" apply --check "$WAYSLATE_HOME/learning/proposals/<slug>.patch"`, then remove the temporary folder.
5. **Report** in a few lines, in the user's language: lessons read, proposals generated (path, linked lessons, and one-line summary each), lessons left unpromoted and why, and the exact next command, `wayslate apply <patch>`. With steward gates, give the full `nominate`, `decide --patch` and `apply --candidate` commands from `promotion-review`.

## Rules

- Never edit `rules/core.md`, `rules/user.md`, `skills/`, or `library.md` directly: proposals only.
- Never move or delete `learning/inbox/*.md` before `wayslate apply` succeeds.
- Do not invent evidence or change things for style: every proposed change cites the lesson filename(s) behind it.
- Minimal changes, in the style of the target skill, in English; no filler.
