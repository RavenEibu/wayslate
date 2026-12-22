---
name: learn
description: Record reusable lessons from daily work so every configured AI assistant improves. Use when closing a task, after fixing your own mistake, when the user corrects the agent, or when you find something non-obvious about a tool, model, or workflow. Also check past lessons before delegating or splitting work.
---

# Learn

This skill captures reusable lessons with minimal friction. In **solo/chat mode**, draft the exact one-line rule or short skill right in chat (`save / tweak / skip`) and bundle multiple minor items at task close instead of interrupting mid-task. In **CLI/team mode**, your Wayslate home lives in `$WAYSLATE_HOME`, `wayslate learn` captures to `learning/inbox/`, `wayslate review list --inbox` shows pending items, and `/improve` distills proposals into `rules/user.md`, `skills/`, or `library.md`.

Before closing with `/learn`, re-read the workspace's action-time rules card first. Before proposing a new rule, search existing rules and bootstrap files: if the rule already exists and was missed, fix discoverability (rules card) or add a mechanical check instead of duplicating prose.

## When to record

Record only if all three hold:

1. **Reusable**: it would help another task or another assistant, not just this case.
2. **Verified**: there is evidence (command and output, `file:line`, a reproduced error), not a hunch.
3. **Not trivial**: it is not already in a skill or in `$WAYSLATE_HOME/library.md`.

Typical triggers: your own mistake and its cause; the user corrected the approach; a command, flag, or path that did not behave as expected; which model or provider did better (or worse) at a kind of task; a skill that was missing or fired wrongly. For human corrections that invalidate active premises or plans, run `epistemic-reconcile` before calling `wayslate learn`.

## When NOT to record

- Interesting != learning. Discard what is anecdotal to this case.
- Repeating an existing observation is a no-op (`wayslate learn` detects exact duplicates; for the rest, search first with `grep -ril <word> "$WAYSLATE_HOME/learning"`).
- A command that failed once is not a lesson: you need the cause.
- Never include credentials, tokens, passwords, or private data. `wayslate learn` rejects text that looks like a secret value; if it rejects yours, follow the line it prints and rephrase instead of retrying the same text.
- A **preference or working rule of the human** is a rule, not a generic lesson. Show the exact line and, after a yes, save it with `wayslate rules add "<rule>" --global --yes` (`rules/user.md`, every project) or `wayslate rules add "<rule>" --workspace . --yes` (this project's `RULES.md`). In a team workspace the second command writes a proposal.
- **Sensitive personal facts** (health, family, finances, contact details) go only to the human's private context, if they have one. Never write them to rules, lessons or shared files. Domain-specific work matters belong in the project's own repository.

## How

Write the lesson in English, whatever language you use with the human. Pass your active client/provider name (or `local`) to `--provider`.

For a short one-line CLI capture (avoid `-m` if the text contains shell metacharacters or sensitive prose):

```bash
wayslate learn <short-slug> --provider <provider-id> --task <type> -m "One concise actionable finding with evidence."
```

For multi-line lessons (preferred for structured evidence):

```bash
wayslate learn <short-slug> --provider <provider-id> --task <type> <<'EOF'
**What happened:** one line.
**Cause or finding:** one line.
**Next time:** one actionable line.
**Evidence:** command and output, or file:line.
EOF
```

It prints the file path and commits on its own. Then tell the user in one line, in their language (for example `Lesson recorded: <slug>`). If the command fails (`$WAYSLATE_HOME` missing, exit 3 for a secret-looking value), say so in one line and carry on: learning never blocks the work.

## When delegating

Before splitting work, read `$WAYSLATE_HOME/library.md` (your recorded provider strengths) and search lessons of the same task type: `grep -ril "task: <type>" "$WAYSLATE_HOME/learning"`. Adjust who gets the work based on what was learned.
