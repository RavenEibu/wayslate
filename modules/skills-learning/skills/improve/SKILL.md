---
name: improve
description: Distill the lessons in $WAYSLATE_HOME/learning/inbox into proposed changes to rules/user.md, skills, and the per-provider strengths table. Run manually with /improve. Never edits live rules or skills directly.
disable-model-invocation: true
---

# Improve

Turns inbox lessons into concrete proposals the user approves. Writes only inside `$WAYSLATE_HOME/learning/`.

## Steps

1. **Read** every lesson in `$WAYSLATE_HOME/learning/inbox/*.md` (`ls` first; if there are more than ~40, process the 40 oldest and say so). If there are none, say so and stop.
2. **Group** by topic (tool, provider, task type). Merge duplicates and drop what `skills/` or `library.md` already covers (check by reading, do not assume).
3. **Pick a destination** for each group:
   - Fixes or extends a skill -> patch `skills/<name>/SKILL.md`.
   - Changes who should get a task type -> patch `library.md` (strengths section). One lesson does not change a strength: require repetition or strong evidence, or mark it as a hypothesis.
   - A short, durable personal cross-project rule -> append to `rules/user.md` (check existing rules first so `rules/user.md` stays short and non-redundant; never edit `rules/core.md`).
   - A new general workflow -> patch the closest existing skill; create a new skill only if there is nowhere to put it (use `skill-forge`).
   - Specific to the case -> move to `applied/` without changes.
   - Also run `wayslate skills usage --days 60`: propose `wayslate skills retire` for active skills with zero use and no lesson pointing at them, and `wayslate skills activate` for catalog skills a lesson asked for (see `skill-forge`).
   - Also run `wayslate route-log summary --days 30`: if a type x model pair has 5+ tasks and most were `oversized` or `undersized`, propose the change to the triage table in `skills/providers/SKILL.md`, quoting the numbers.
4. **Build the patches** without touching `$WAYSLATE_HOME`: `tmp=$(mktemp -d) && mkdir "$tmp/h" && cp -r "$WAYSLATE_HOME/." "$tmp/h/" && [ ! -L "$tmp/h" ]` (avoid `git clone`, which fails with "dubious ownership" if another OS user owns `$WAYSLATE_HOME`; if `$WAYSLATE_HOME` is a symlink, omitting `/.` copies the link itself and edits the real directory). Edit only `rules/user.md`, `skills/`, or `library.md` there (never `rules/core.md`) and run `git -C "$tmp/h" diff -- rules/user.md skills library.md > "$WAYSLATE_HOME/learning/proposals/YYYYMMDDTHHMMSSZ-<slug>.patch"`, one per topic (paths relative to `$WAYSLATE_HOME`; limit the diff to the target paths, because the copy carries whatever `$WAYSLATE_HOME` has uncommitted, such as `learning/routing.jsonl`, and the patch then fails). `wayslate apply` refuses to run on a dirty repository: check `git status` and commit pending changes separately, noting their origin. Stop with `|| exit 1` after each step (`set -e` does not stop a chain under `zsh -c`), check the patch is not empty (`[ -s <patch> ]`), verify it with `git -C "$WAYSLATE_HOME" apply --check <patch>` and delete `$tmp`.
5. **Move** processed lessons to `learning/applied/` (`mv`; some may be uncommitted if a sandboxed agent could not write to `.git`) and commit everything with `git -C "$WAYSLATE_HOME" add -A learning && git -C "$WAYSLATE_HOME" commit -m "improve: <n> lessons"`.
6. **Report** in a few lines, in the user's language: lessons read, proposals generated (path and one line each), lessons dropped and why. Say how to apply: `wayslate apply <patch>`.

## Rules

- Never edit `rules/core.md`, `rules/user.md`, `skills/`, or `library.md` directly: proposals only. Keep `rules/user.md` append-only, short, and duplicate-free because every session loads it.
- Do not invent evidence or change things for style: every change cites the lesson behind it (file name).
- Minimal changes, in the style of the target skill, in English; no filler.
