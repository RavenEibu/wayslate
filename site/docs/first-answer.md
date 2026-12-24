# Verify your first answer

> Save a decision, cite it in an answer, then change the source and watch the old citation fail. You can run this exercise without an AI account.

- **For:** Anyone who wants proof before trusting an AI's answer about their files.
- **You get:** An answer tied to an exact line, and a check that fails when the line changes.
- **You need:** Wayslate installed, Python 3.11 or newer, Git, and five minutes in a terminal.

HTML page: `first-answer.html`

**What this exercise proves**

An assistant can sound sure and be wrong. Here you save one fact, get an answer that points to the exact line, and then change the fact. The old answer stops passing the check. It takes about five minutes in a terminal and touches none of your own files.

Prefer a chat? Try the [handoff test without a terminal](start-with-ai.md).

## 1. Create an isolated workspace

Use a fresh Bash or Zsh terminal with [Wayslate installed](quickstart.md), Python 3.11+ and Git. Run all steps in that terminal. This example uses temporary files, leaves your AI clients alone and turns off optional requests to outside search models in this terminal.

```text
demo=$(mktemp -d) && printf '%s\n' "$demo"
```

Continue only if you see a new directory path. Keep it for cleanup. The next command puts your personal settings in `home` and the project files in `atlas`.

```text
export WAYSLATE_HOME="$demo/home"
unset WAYSLATE_EMBED_URL
wayslate start "$demo/atlas" --name Atlas --owner Sam --yes --no-sync --minimal
```

Look for `WAYSLATE_CHECK=PASS` and a project entry point ending in `atlas/AI_BOOTSTRAP.md`. Solo projects are private to your computer login: your own questions can use Atlas, and exports made with `--shared` leave it out. Use only the sample data here.

## 2. Find one decision

```text
printf '%s\n' 'The lanternfish rehearsal is on Friday.' > "$demo/atlas/schedule.md"
wayslate ask lanternfish --json
```

There is no index to rebuild: `ask` notices the new file by itself. Look inside `chunks` for `schedule.md`, status `CURRENT` and the sentence about Friday. `ask` returns source passages. You or your assistant write the answer. A citation names the file, the lines and a fingerprint of the content, so a later edit cannot go unnoticed.

## 3. Check the answer

Each claim ends with a bracketed citation before the period. The example uses the unique `short_ref` for the exact line above, including its final newline. If yours differs, use the full `citation` from your result. Keep `answer.md` outside the indexed folder so it cannot become its own evidence.

```text
printf '%s\n' 'The rehearsal is on Friday [atlas:schedule.md:L1-L1@wt-c8acaf31].' > "$demo/answer.md"
wayslate ask --check "$demo/answer.md"
```

Expect `"citations_valid": true` and `"semantic_support": "NOT_EVALUATED"`. The check proves that the source exists and has not changed. It does not judge the meaning: write “Sunday” in the answer, keep the reference, and it still passes. Compare each claim with the passage before you rely on it.

## 4. Invalidate the evidence

```text
printf '%s\n' 'The lanternfish rehearsal is on Monday.' > "$demo/atlas/schedule.md"
wayslate ask --check "$demo/answer.md"
```

Expect `citations_valid` to be false and exit code 1. The checker reads the source again, so the old answer fails right away. Ask again to get the new passage.

```text
wayslate ask lanternfish --json
```

Replace Friday with Monday and replace the bracketed value with the new citation. Run `wayslate ask --check "$demo/answer.md"` again. Both the new date and a passing check matter.

## Finish the exercise

Close this terminal to restore your usual environment. The demo files remain in the temporary directory you printed. Remove just that directory when you finish. Next, [register your own sources](knowledge.md) or [diagnose missing results](troubleshooting.md).
