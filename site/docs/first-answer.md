# Verify your first answer

> Save a decision, cite it in an answer, then change the source and watch the old citation fail. You can run this exercise without an AI account.

HTML page: `first-answer.html`

## 1. Create an isolated workspace

Use a fresh Bash or Zsh terminal with [Wayslate installed](quickstart.md), Python 3.11+ and Git. Run all steps in that terminal. This example uses temporary files, leaves client directories alone and disables optional embedding requests for this shell.

```text
demo=$(mktemp -d) && printf '%s\n' "$demo"
```

Continue only if you see a new directory path. Keep it for cleanup. The next command puts your personal settings in `home` and the project files in `atlas`.

```text
export WAYSLATE_HOME="$demo/home"
unset WAYSLATE_EMBED_URL
wayslate start "$demo/atlas" --name Atlas --owner Sam --yes --no-sync --minimal
```

Look for `WAYSLATE_CHECK=PASS` and a project entry point ending in `atlas/AI_BOOTSTRAP.md`. The minimal layout skips deployment metadata and templates. In solo mode the wizard registers Atlas as a private search root owned by your computer login. Answers you ask for yourself can use it. Exports made with `--shared` leave it out. Use only the sample data here.

## 2. Find one decision

```text
printf '%s\n' 'The lanternfish rehearsal is on Friday.' > "$demo/atlas/schedule.md"
wayslate index update
wayslate ask lanternfish --json
```

Look inside `chunks` for `schedule.md`, status `CURRENT` and the sentence about Friday. `ask` returns source passages. You or your assistant write the answer. The file is outside Git, so its citation identifies the file bytes.

## 3. Check the answer

Each claim ends with a bracketed citation before the period. The example uses the unique `short_ref` for the exact line above, including its final newline. If yours differs, use the full `citation` from your result. Keep `answer.md` outside the indexed folder so it cannot become its own evidence.

```text
printf '%s\n' 'The rehearsal is on Friday [atlas:schedule.md:L1-L1@wt-c8acaf31].' > "$demo/answer.md"
wayslate ask --check "$demo/answer.md"
```

Expect `"citations_valid": true` and `"semantic_support": "NOT_EVALUATED"`. Try substituting “Sunday” in the answer while keeping the reference. The check can still pass. Compare every claim with the actual passage before relying on it.

## 4. Invalidate the evidence

```text
printf '%s\n' 'The lanternfish rehearsal is on Monday.' > "$demo/atlas/schedule.md"
wayslate ask --check "$demo/answer.md"
```

Expect `citations_valid` to be false and exit code 1. The checker reads the source again even before an index update. Refresh, then ask again.

```text
wayslate index update
wayslate ask lanternfish --json
```

Replace Friday with Monday and replace the bracketed value with the new citation. Run `wayslate ask --check "$demo/answer.md"` again. Both the new date and a passing check matter.

## Finish the exercise

Close this terminal to restore your usual environment. The demo files remain in the temporary directory you printed. Remove just that directory when you finish. Next, [register your own sources](knowledge.md) or [diagnose missing results](troubleshooting.md).
