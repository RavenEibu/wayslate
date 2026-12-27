# Context slicing for long files

> Read exact sections of long files with one command. Plus two Python libraries for people who build their own AI client.

- **For:** People with long files and a small window, and people who build AI clients.
- **You get:** The exact section you need, without sending the whole file.

HTML page: `context-slicing.html`

**Which part of this page do you need?**

**Working with long files?** Go to [`wayslate slice`](context-slicing.md#2-deterministic-markdown-slicing-wayslate-slice). It is a command you can run today.

**Building your own AI client in Python?** The context compiler and context epochs are **library modules**. No `wayslate` command, MCP tool or profile runs them. They follow fixed rules and never call a model.

## 1. Context compiler, a Python library (`tools/context_compiler.py`)

Your client has many possible texts to send to a model, and a limited window. The context compiler decides which ones fit. You give it a list of sources (`scope`, `key`, `revision`, `sha256`) and a budget, and it returns a fixed plan, a `ContextPlan`. The same input always gives the same plan. It reads no files, uses no network and starts no other program. The full rules are in `core/CONTEXT_COMPILER.md`.

- **What must be there:** it takes the modules in `registry.kernel`, `intent.required` and `explicit`, with everything they depend on, always in the same order. If a required source is missing, old, changed or out of scope, it stops with `status="BLOCKED"`.
- **What can wait:** optional modules come in groups. A group goes in whole or not at all, and the plan says why it was left out.
- **The budget:** counted in exact UTF-8 bytes (`utf8-framed-v1`) or with your own token counter, under two safety limits (`MAX_BYTES = 2,000,000`, `MAX_CONTEXT_BYTES = 8,000,000`).
- **Rules when nothing fits:** each `RuleCard` applies to certain intents, in the order `(priority, id)`. If the required text is larger than the budget, the answer is still `BLOCKED` (`BUDGET_INSUFFICIENT`). `materialize_recovery()` can then show the `recovery_rule_cards`, which help to narrow the request. They never let a blocked operation go on.

## 2. Deterministic Markdown slicing (`wayslate slice`)

A long document can fill the window of a local model, even one of 27B, and bury the part that matters. Do not paste the whole file. `wayslate slice` first shows its outline and then gives you the exact text of a section or a range of lines, with a SHA-256 fingerprint. It never changes the file. If the text is larger than `--max-bytes`, it stops with exit code `3` and an outline of that part. It never cuts the text without telling you.

```text
# 1. Inspect headings, line ranges, and byte sizes
wayslate slice START_WITH_AI.md --outline

# 2. Extract exact literal sections by title, slug, 'Parent > Child', or #index
wayslate slice examples/personal-gdrive/CONTEXT.md --section GOAL --section NEXT
wayslate slice START_WITH_AI.md --section "#3" --shallow --max-bytes 2000

# 3. Extract an exact 1-based line range or stop before child subheadings
wayslate slice examples/personal-gdrive/CONTEXT.md --lines 9:17
wayslate slice docs/cli.md --section "Installation" --shallow --json
```

## 3. Context epochs, a Python library (`tools/context_epoch.py`)

When several agents work on one task, one can come back with an answer that rests on an old decision. `tools/context_epoch.py` gives each version of the shared state (`WorkContext`) a number that only grows, a `uint64` epoch. A result made from an earlier number is marked, so it cannot overwrite a newer decision.
