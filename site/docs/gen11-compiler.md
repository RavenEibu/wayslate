# Context slicing for long files

> Read exact sections of long files with one command. Plus two Python libraries for people who build their own AI client.

HTML page: `gen11-compiler.html`

**Which part of this page do you need?**

**Working with long files?** Go to [`wayslate slice`](gen11-compiler.md#2-deterministic-markdown-slicing-wayslate-slice). It is a command you can run today.

**Building your own AI client in Python?** The context compiler and context epochs are **library modules**. No `wayslate` command, MCP tool or profile runs them. They follow fixed rules and never call a model.

## 1. Context compiler, a Python library (`tools/context_compiler.py`)

Specified in `core/CONTEXT_COMPILER.md`, the Adaptive Context Compiler is a deterministic Python module: a pure, side-effect-free context planner over host-bound snapshots (zero filesystem I/O, network calls, or subprocesses). It takes logical source handles (`scope`, `key`, `revision`, `sha256`) and compiles an immutable `ContextPlan`:

- **Mandatory closure:** Closes `registry.kernel`, `intent.required`, and `explicit` modules in deterministic topological order. Any missing, stale, digest-mismatched, or out-of-scope required source fails closed with `status="BLOCKED"`.
- **Atomic optional selection:** Optional dependency groups are evaluated atomically; if a group exceeds the budget or fails scope checks, the entire group is deferred with a diagnostic reason.
- **Budget envelope:** Supports exact UTF-8 framed byte mode (`utf8-framed-v1`) or host-supplied token counters, bounded by local safety caps (`MAX_BYTES = 2,000,000`, `MAX_CONTEXT_BYTES = 8,000,000`).
- **Contextual Rule Cards & Rules-Only Recovery:** Declarative `RuleCard` constraints are filtered by intent and ordered by `(priority, id)`. If mandatory context overflows the budget, the compiler still returns `BLOCKED` (`BUDGET_INSUFFICIENT`) and can render `recovery_rule_cards` via `materialize_recovery()` to guide narrowing without ever advancing a blocked operation.

## 2. Deterministic Markdown Slicing (`wayslate slice`)

When working with long specs or on a 27B local model with a tight context window, never dump an entire file into the prompt. `wayslate slice` gives you a read-only outline first, then extracts exact literal sections or line ranges with SHA-256 digests. If `--max-bytes` is exceeded, it fails closed (exit code `3`) with a sub-outline instead of silently truncating:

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

`tools/context_epoch.py` stamps active `WorkContext` snapshots with a monotonic `uint64` semantic epoch. Subagent outputs or stale chat summaries generated against an earlier epoch are flagged before they can overwrite newer decisions.
