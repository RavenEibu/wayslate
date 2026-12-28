# Discovery and routing contract

Provider-neutral rules for finding the **smallest sufficient source** in a context repository and its external sources without recursively scanning the workspace.

This document governs navigation, not project-specific facts. Authoritative behavior still comes from the active project, its canonical source, and live runtime evidence when needed.

## 1. Core rule

```text
ROUTE BEFORE SEARCH
KNOWN ROUTE BEFORE DISCOVERY
NARROW DISCOVERY BEFORE BROAD DISCOVERY
RUNTIME DISCOVERY LAST, UNLESS RUNTIME IS THE QUESTION
```

The goal is not maximum context; it is the right authority for the current question with the fewest justified reads.

Large-context ingestion is not exact-retrieval assurance: fitting many documents into a model's context window does not guarantee faithful exact-identifier or value recall (for example, an operator field observation with `granite4:7b-a1b-h` over ~103k ingested tokens missed a mid-context exact-ID lookup despite normal ingestion). For task IDs, exact symbolic identifiers, revisions, and technical states, prefer deterministic retrieval (`CONTEXT.toml` routes, `wayslate ask`, `wayslate slice`, bounded search) over dumping broad context.

## 2. Project resolution

Resolve the active project before loading project content:

```text
1. explicit project id/name from the user
2. exact task already bound to a known project
3. exact repository/source name
4. project label or alias declared in CONTEXT.toml
5. deterministic routing helper (when available)
6. ask/clarify only if multiple materially plausible projects remain
```

Do **not** resolve a project by recursively scanning `projects/`.

`CONTEXT.toml` owns machine-readable routing metadata. Aliases are routing hints only and create no cross-project authority. If a query matches multiple projects with equal specificity, return `AMBIGUOUS` rather than guessing.

## 3. Question decomposition

Before searching, classify what kind of fact is needed:

```text
requirement / requested behavior
source implementation
repository / branch identity
static configuration
runtime disk state
authorized active process / in-memory state
runtime data / observed behavior
stakeholder / human acceptance
history / provenance
```

Do not query a more invasive layer merely because it is accessible:

```text
"what does this rule/module do?"       -> source first
"is it deployed?"                      -> deployment/runtime identity
"is it currently processing work?"     -> runtime evidence
"was this requested?"                  -> requirement / issue tracker / specification
```

Similarly named objects across layers are not interchangeable.

## 4. Route selection inside a project

After resolving the project:

```text
startup capsule
  -> exact registered route
  -> exact task (when applicable)
  -> exact source/doc/index
  -> bounded search inside the owning surface
  -> runtime/source discovery only to fill a real gap
```

Use `projects.<id>.routes` from `CONTEXT.toml` before repository-wide search. Common route names include `sources`, `architecture`, `commands`, `docs`, `tasks`, `data`, `audit`, `router`, and `quickref`.

A `quickref` is an operational front door (known paths, stable tools, safe first commands). It does not replace deeper runbooks or runtime verification.

## 5. Discovery ladder

When the answer is not already routed, escalate one level at a time:

```text
LEVEL 0 — fact already grounded in current context
LEVEL 1 — exact registered document, file, or index
LEVEL 2 — exact-key search inside the owning project/source surface
LEVEL 3 — narrow structural discovery (directory, include chain, config relation)
LEVEL 4 — bounded read-only runtime/source corroboration
LEVEL 5 — broad discovery only when levels 0–4 cannot resolve the question
```

At every level check:
- Did this resolve the identity I need?
- Did I reach the right authority layer?
- Would another read materially change the answer or next gate?

If not, stop loading.

## 6. Known-tool rule

Do not repeatedly rediscover stable executable paths, configuration roots, or operational entry points already documented in a project quickref or runbook.

Preferred pattern:

```text
known documented path
  -> cheap existence/identity check when current host accuracy matters
  -> execute bounded read-only validation
```

Fallback only when the documented path is absent, stale, or contradicted:

```text
which / command -v -> exact package directories -> bounded find -> --help / docs
```

Never start with `find /` or recursive filesystem crawls for a known component.

## 7. Exact-key search rule

Search using the narrowest stable key available:

```text
task or issue id
exact service, module, or process name
exact table or schema name
exact field name
exact host or alias
exact file or include path
exact commit SHA
exact record identifier
```

Prefer one targeted search over loading a whole directory. Never crawl vendor trees, archives, or history folders merely because one reference points into them.

## 8. Evidence escalation and authority

Routing optimizes navigation; it does not collapse evidence domains:

```text
repo source != runtime disk
runtime disk != active memory
active memory != observed functional effect
observed effect != required behavior
required behavior != human acceptance
```

Use runtime evidence only when answering a runtime question, corroborating deployment, or filling a fact unavailable from static sources. When current identity matters, verify freshness at the exact source/ref required; never silently promote a mirror or dated artifact to current authority.

## 9. Sensitive sources

Some routes point to sensitive connection or security material.

- Allowed: know where authoritative material lives; read the exact source only when the active task requires it; use values transiently for an authorized bounded operation.
- Forbidden: persisting credentials, tokens, private keys, or extracted secrets into context files, reports, task artifacts, or prompts.

The durable routing fact is **where to obtain the value**, not the value itself.

## 10. Discovery budget and stop conditions

Stop expanding scope when any of these holds:

- exact authority or target object is identified;
- the question is answerable with current evidence;
- the next step is a human or authorization gate;
- missing evidence lies outside authorized scope;
- further reads would add only cosmetic confidence.

Escalate or mark `PENDING_VALIDATION` when authorities conflict, project resolution stays ambiguous, runtime identity cannot be safely verified, a required source is unavailable/stale, or behavior-changing intent is missing. Never compensate for missing evidence by searching unrelated systems.

## 11. Durable learning rule

When an investigation uncovers a reusable stable fact, record it at the smallest correct owner (as a human-reviewed update/candidate where required):

```text
stable project path/tool/front door -> project quickref/router
project structure/meaning            -> project architecture/source map
reusable safe command                -> project commands/runbook
cross-project routing mechanic       -> CONTEXT.toml / this contract / tools/
task-only fact                       -> exact task file/artifact
fast-drifting runtime state          -> dated evidence or current task state, not registry
```

Never turn a single task's accidental path, PID, hash, or transient runtime state into a global invariant.

## 12. Deterministic helper

When a local checkout is available, prefer the repository routing helper (for example `route_context.py`) over ad-hoc search. The helper reads only `CONTEXT.toml` plus the matched project's declared task pattern when a task ID is supplied; it does not crawl the repository or touch external runtime. Its output is navigation, not factual authority.
