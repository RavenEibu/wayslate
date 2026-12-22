---
name: improve
description: Distill the lessons in $WAYSLATE_HOME/learning/inbox into reviewable proposals for rules/user.md, skills, and library.md without editing live files or prematurely archiving inbox lessons. Fire automatically at task close when the inbox holds 5 or more pending lessons or 2 or more share a topic. Also use for /improve. Safe to start unasked because it only writes draft proposals.
---

# Improve

Turns inbox lessons into concrete, reviewable proposals that the human approves via `wayslate review` and applies atomically via `wayslate apply`. Writes only inside `$WAYSLATE_HOME/learning/proposals/`.

Start it without being asked when a trigger in the description holds, after the current task is finished. Starting it never approves anything: each proposal still needs a human yes. Do not start it on your own if `disabled_triggers` in `$WAYSLATE_HOME/config/autonomy.toml` or the workspace `CONTEXT.toml` lists `improve`.

## Steps

1. **Inspect pending lessons** with `wayslate review list --inbox` (if there are more than ~40 unreviewed lessons in `$WAYSLATE_HOME/learning/inbox/`, process the 40 oldest and say so). If there are none, say so and stop.
2. **Group** by topic (tool, provider, task type). Merge duplicates and drop what `rules/`, `skills/`, or `library.md` already covers (check by reading, do not assume).
3. **Pick a destination** for each group:
   - Fixes or extends a skill -> propose a patch to `skills/<name>/SKILL.md`.
   - Changes who should get a task type -> propose a patch to `library.md` (strengths table). One lesson does not change a strength: require repetition or strong evidence, or mark it as a hypothesis.
   - A short, durable personal cross-project rule -> propose a patch appending to `rules/user.md` (or, for an explicit solo rule addition confirmed directly by the user, suggest `wayslate rules add "<rule>" --global`). Check existing rules first so `rules/user.md` stays short and non-redundant; never edit `rules/core.md`.
   - A new general workflow -> patch the closest existing skill; create a new skill only if there is nowhere to put it (use `skill-forge`).
   - Specific to one case or already solved -> record a non-promoting review decision (`DOMAIN_SPECIFIC`, `ALREADY_SOLVED_UPSTREAM`, or `REJECT`) via `wayslate review decide` (ask the human first, then pass `--yes`); do not delete or move inbox files silently.
   - Also run `wayslate skills usage --days 60`: propose `wayslate skills retire` only for active skills with verified session-log coverage showing zero use and no lesson pointing at them, and `wayslate skills activate` for catalog skills a lesson asked for (see `skill-forge`).
   - Also run `wayslate route-log summary --days 30`: if a type x model pair has 5+ tasks and most were `oversized` or `undersized`, propose an update to `$WAYSLATE_HOME/library.md` or `skills/providers/SKILL.md`, quoting the numbers.
4. **Build portable patches without mutating `$WAYSLATE_HOME`**:
   - Create an isolated temporary copy of only the target files (`rules/user.md`, `skills/`, `library.md`) using a portable method (for example Python's `tempfile.TemporaryDirectory()` + `shutil.copytree`, avoiding Linux-only `mktemp`/`cp -r` flags or symlink-following traps).
   - Generate one unified diff per topic with paths relative to `$WAYSLATE_HOME` and write it to `$WAYSLATE_HOME/learning/proposals/YYYYMMDDTHHMMSSZ-<slug>.patch`.
   - Include a top metadata header listing the linked inbox lesson filenames and their SHA-256 digests (from `wayslate review list --inbox`) so `wayslate apply` verifies their digests and archives them atomically when the proposal is applied:
     ```text
     X-Wayslate-Lessons: <lesson-1.md>:<sha256>, <lesson-2.md>:<sha256>
     ```
   - Verify the patch is non-empty and applies cleanly with `git -C "$WAYSLATE_HOME" apply --check <patch>`, then remove the temporary directory.
   - **Never** move inbox lessons from `learning/inbox/` to `learning/applied/` during `/improve`: lessons stay in `learning/inbox/` until `wayslate apply` commits the approved patch and archives them atomically (or until explicitly closed through `wayslate review`).
5. **Report** in a few lines, in the human's language (`wayslate lang`): lessons read, proposals generated (path, linked lessons, and one-line summary each), lessons left unpromoted and why, and the exact next commands (`wayslate review nominate` / `wayslate review decide --patch ... --yes` after the human agrees, and `wayslate apply <patch> --candidate <id>` if using steward gates, or `wayslate apply <patch>`).

## Rules

- Never edit `rules/core.md`, `rules/user.md`, `skills/`, or `library.md` directly: proposals only.
- Never move or delete `learning/inbox/*.md` before `wayslate apply` succeeds.
- Do not invent evidence or change things for style: every proposed change cites the lesson filename(s) behind it.
- Minimal changes, in the style of the target skill, in English; no filler.
