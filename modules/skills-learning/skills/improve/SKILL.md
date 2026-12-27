---
name: improve
description: Turn the pending lessons in the Wayslate learning inbox into draft proposals for rules, skills and library.md. Fire automatically at task close when 5 or more lessons are pending or 2 or more share a topic, and on /improve. It only writes drafts, so it is safe to start unasked.
---

# Improve

Turns inbox lessons into concrete, reviewable proposals that the human approves via `wayslate review` and applies atomically via `wayslate apply`. Writes only inside `$WAYSLATE_HOME/learning/proposals/`.

Start it without being asked when a trigger in the description holds, after the current task is finished. Starting it never approves anything: each proposal still needs a human yes. Do not start it on your own if `disabled_triggers` in `$WAYSLATE_HOME/config/autonomy.toml` or the workspace `CONTEXT.toml` lists `improve`.

**No tools in this chat?** Then you cannot save anything, not even in memory. Print the text as one copy-ready block, and end with one line that says it is not saved and where the user should paste it.

## Steps

1. **Get the packet** with `wayslate reflect` (or the MCP tool `wayslate_reflect`). It only reads: pending lessons by topic, each as `<file>:<sha256>`, recent notes and handoffs of this project, model routing, skill use, and the first words of the rules that exist. When it says that lessons had no room, raise `--budget`, or finish the largest topics and say how many wait. `wayslate review list --inbox` lists every lesson. If there are none, say so and stop.
2. **Check the groups.** Read each lesson file in full before you use it, because the packet can shorten its text. Merge duplicates and drop what `rules/`, `skills/`, or `library.md` already covers (check by reading, do not assume).
3. **Pick a destination** for each group:
   - Fixes or extends a skill -> propose a patch to `skills/<name>/SKILL.md`.
   - Changes who should get a task type -> propose a patch to `library.md` (strengths table). One lesson does not change a strength: require repetition or strong evidence, or mark it as a hypothesis.
   - A short, durable personal cross-project rule -> propose a patch appending to `rules/user.md` (or, for an explicit solo rule addition confirmed directly by the user, suggest `wayslate rules add "<rule>" --global`). Check existing rules first so `rules/user.md` stays short and non-redundant; never edit `rules/core.md`.
   - A new general workflow -> patch the closest existing skill; create a new skill only if there is nowhere to put it (use `skill-forge`).
   - Specific to one case or already solved -> after the human agrees, run `wayslate review nominate` and then `wayslate review decide` with `DOMAIN_SPECIFIC`, `ALREADY_SOLVED_UPSTREAM`, or `REJECT` (full commands in `promotion-review`; `decide` fails on a lesson that was not nominated). Do not delete or move inbox files.
   - Skill use is in the packet, and `wayslate skills usage --days 60` has all of it: propose `wayslate skills retire` only for active skills with verified session-log coverage showing zero use and no lesson pointing at them, and `wayslate skills activate` for catalog skills a lesson asked for (see `skill-forge`).
   - Model routing is in the packet as well: if a type x model pair has 5+ tasks and most were `oversized` or `undersized`, propose an update to `$WAYSLATE_HOME/library.md` or `skills/providers/SKILL.md`, quoting the numbers.
4. **Build one patch per topic.** Copy only the files you change from `$WAYSLATE_HOME` into an empty temporary folder, at the same paths (such as `skills/learn/SKILL.md`), edit the copies, and run:
   ```bash
   wayslate reflect --make-patch --lessons <lesson-1.md>,<lesson-2.md> --from-dir <temporary-folder> --output <slug>.patch
   ```
   - It compares the copies with your last commit, links the lessons with their digests, refuses secrets, checks that the patch applies, and saves it in `learning/proposals/`. The live files stay untouched.
   - Pass a lesson as the packet shows it, `<file>:<sha256>`, and a lesson that changed since stops the command.
   - What the folder does not have stays as it is. Never write the patch or its header by hand.
   - Remove the temporary folder afterwards.
5. **Report** in a few lines, in the user's language: lessons read, proposals generated (path, linked lessons, and one-line summary each), lessons left unpromoted and why, and the exact next command that `--make-patch` printed: `wayslate apply <patch>`, or `nominate`, `decide --patch` and `apply --candidate` where a steward decides (see `promotion-review`).

## Rules

- Never edit `rules/core.md`, `rules/user.md`, `skills/`, or `library.md` directly: proposals only.
- Never move or delete `learning/inbox/*.md` before `wayslate apply` succeeds.
- Do not invent evidence or change things for style: every proposed change cites the lesson filename(s) behind it.
- Minimal changes, in the style of the target skill, in English; no filler.
