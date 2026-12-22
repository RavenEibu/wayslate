# Project and task routing

> Resolve projects, storage mounts, and task files offline before an AI starts searching.

HTML page: `routing.html`

## CONTEXT.toml as an offline router

Wayslate uses a declarative `CONTEXT.toml` registry validated by `tools/route_context.py` so agents load exact entry files instead of scanning entire trees.

```text
# From the root of the Wayslate checkout
wayslate route --root examples/team --check
wayslate route --root examples/team --project billing-api
wayslate route --root examples/team --query "invoice-idempotency"
```

## Fail-closed exit codes

**INVARIANT // NO GUESSING ON UNKNOWN OR AMBIGUOUS NAMES**

When a project ID is unknown or a query matches multiple entries, `wayslate route` exits with code `3` and lists the matching candidates.

## Multiple tasks inside one project

Each project can declare `task_glob` (for example `projects/ops/tasks/*.md` or self-contained `projects/ops/tasks/*/current.md`). `wayslate route` matches both numeric tickets (`#11208`) and alphanumeric task slugs (`dns-migration`) from frontmatter and loads only that task’s canonical capsule, never all tasks at once. For parallel, paused, forked, or merged tasks within one project, use `wayslate thread` (`start`, `pause`, `resume`, `fork`, `join`, `block`, `supersede`, `list`).

## Bounded discovery

`wayslate discover --root PATH --max-depth 3 --max-files 200` scans within explicit limits and emits enrollment candidates only. It never modifies `CONTEXT.toml` automatically.

## The 5-level discovery ladder

Specified in `core/DISCOVERY_ROUTING.md`, Wayslate follows `ROUTE BEFORE SEARCH → KNOWN ROUTE BEFORE DISCOVERY → NARROW BEFORE BROAD → RUNTIME LAST`:

| Level | Scope | Stop Condition |
| --- | --- | --- |
| **Level 0** | Fact already grounded in current context | Identity and authority are already proven. |
| **Level 1** | Exact registered document, route, or index | `CONTEXT.toml` route answers the question. |
| **Level 2** | Exact-key search inside the owning surface | Symbol, config key, or exact ID found. |
| **Level 3** | Narrow structural discovery | Directory, include chain, or config relation resolved. |
| **Level 4** | Bounded read-only runtime/source corroboration | Used only when static source cannot answer runtime state. |
| **Level 5** | Broad discovery | Last resort when Levels 0-4 cannot resolve the question. |
