# Project and task routing

> Tell the AI which project and task you mean, so it opens the right files instead of searching everything. This works offline.

- **For:** People with several projects or tasks in one workspace.
- **You get:** A small file that maps names to projects, and a command that stops instead of guessing.

HTML page: `routing.html`

## CONTEXT.toml as an offline router

An AI that searches a whole folder is slow and can open the wrong file. `CONTEXT.toml` is a small map. It names your projects, the other names you use for them, and the files to read first. `wayslate route` reads the map and answers with the exact files. It runs on your computer, without a model (`tools/route_context.py`).

```text
# From the root of the Wayslate checkout
wayslate route --root examples/team --check
wayslate route --root examples/team --project billing-api
wayslate route --root examples/team --query "invoice-idempotency"
```

To write your own map, see [the example in Configuration files](configuration.md#1-contexttoml-project-routing).

## Fail-closed exit codes

**It never guesses an unknown or ambiguous name**

When no project has that name, or several match, `wayslate route` stops with exit code `3` and lists the matching candidates. You or the AI then choose one.

## Multiple tasks inside one project

A project can say where its task files are with `task_glob`: for example `projects/ops/tasks/*.md`, or one folder per task with `projects/ops/tasks/*/current.md`. Then you can ask for a ticket number (`#11208`) or a short name (`dns-migration`). Wayslate finds it in the header of each task file and loads that one file, never all the tasks at once.

To run several tasks of one project side by side, use `wayslate thread` (`start`, `pause`, `resume`, `fork`, `join`, `block`, `supersede`, `list`). See [task threads](threads-handoffs.md).

## Bounded discovery

Not sure which projects a folder holds? `wayslate discover --root PATH --max-depth 3 --max-files 200` looks inside that folder, within the limits you give, and suggests entries for the map. It never changes `CONTEXT.toml`.

## The 5-level discovery ladder

When the map is not enough, an assistant climbs a ladder. It starts from what is known, looks close before it looks far, and asks a running system last. The full rules are in `core/DISCOVERY_ROUTING.md`: `ROUTE BEFORE SEARCH → KNOWN ROUTE BEFORE DISCOVERY → NARROW BEFORE BROAD → RUNTIME LAST`.

| Level | Where it looks | When it stops |
| --- | --- | --- |
| **Level 0** | The fact is already in this chat, with its source. | It is clear what the thing is and who decides about it. |
| **Level 1** | The exact document, route or index that is registered. | The route in `CONTEXT.toml` answers the question. |
| **Level 2** | An exact word, inside the place that owns the answer. | The symbol, setting or ID is found. |
| **Level 3** | The structure around it: folders, includes and related settings. | The connection between the files is clear. |
| **Level 4** | A limited, read-only look at a running system or its source. | Only for questions that files cannot answer, such as what is running now. |
| **Level 5** | A broad search. | The last resort, when Levels 0-4 cannot answer. |
