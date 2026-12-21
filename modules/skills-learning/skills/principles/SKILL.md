---
name: principles
description: A compact catalog of engineering principles (prove it works, subtract before adding, fix root causes, encode lessons in structure, idempotent operations, boundary discipline, and more), each with when it applies. Use when choosing between approaches, reviewing a plan or design, or when a task keeps going in circles.
---

# Principles

Apply the one that matches the situation; cite it by name when it drives a decision.

| Principle | Applies when | Rule |
|---|---|---|
| Prove it works | Before declaring done, or before recording a claim | Check the real artifact (run it, read the value, inspect the diff); proxies, self-reports, chat memory and "it compiles" do not count. Before recording a claim about another repo or public page, read live source and cite file:line. After a manual deploy, read deployed files back and compare names, hashes and settings against the repo (comparing unordered generated lists sorted and without comments). |
| Attack the premise | Two fixes sharing a premise failed the same gate | Write the premise down and test it directly before a third fix. |
| Fix root causes | Debugging | Trace the symptom to the first place the system went wrong and fix it there; a guard is a fix only if the state it handles is legitimate. |
| Subtract before you add | Adding, refactoring or rewriting | Remove dead code and redundant checks first, then build on the simpler base. |
| Laziness protocol | Tempted to add layers or abstractions | Prefer deletion and the smallest change that solves the problem. |
| Encode lessons in structure | Writing the same instruction twice | Turn it into a lint, check, hook or script instead of more text. |
| Never block on the human | Tempted to ask "should I do X?" on reversible work | Proceed, then present; irreversible or outward actions still need confirmation. |
| Guard the context window | Context filling up | Cap scope per phase, send bulk reading to subagents, keep summaries, not raw payloads. |
| Sequence verifiable units | Multi-step work, migrations, stacked PRs | Small units that each end in a checked state, in an order that proves itself to a reviewer. |
| Make operations idempotent | Steps that run amid crashes and retries | Converge to the same end state regardless of partial prior runs. |
| Separate before serializing shared state | Several actors may write the same thing | Remove the sharing first; serialize only when one shared writer is a real invariant. |
| Boundary discipline | Wiring validation and error handling | Guard at system boundaries (CLI, config, network, external APIs); trust internal types. |
| Type system discipline | Designing types or signatures | Make illegal states unrepresentable; parse external data at the boundary; exhaust variants. |
| Model the domain | Stateful logic, heavy branching, repeated shape assumptions | Name the states and transitions explicitly instead of scattering conditionals. |
| Test behavior, not implementation | Writing or keeping a test | Assert what users of the code observe; the test survives internal changes. |
| Minimize reader load | Code that is hard to trace | Collapse one-caller wrappers, shrink mutable scope, cut layers between question and answer. |
| Explain the number | Before trusting or reporting a measurement | Name what limits it; see `benchmark-checklist`. |
| Exhaust the design space | A novel decision with no precedent | Build 2–3 competing prototypes and compare before committing. |
| Experience first | Product or scope trade-offs | Prefer fewer polished features over more rough ones. |
| Redesign from first principles | Integrating a new requirement | Redesign as if it had been known from the start instead of bolting it on. |
| Outcome-oriented execution | Planned rewrites and migrations | Converge on the target; do not preserve throwaway intermediate states. |
| Migrate callers, then delete | A new internal API while old callers remain | Migrate and delete the old API in the same wave; no compatibility layers. |
| Build the lever | Any non-trivial or repeated work | Build the tool, script or check that makes the work (and the next one) cheap. |
| Foundational thinking | Before writing logic | Get the data model and invariants right first; logic follows. |
| Report only what happened | Writing a status, note or deliverable | Use verified facts and tenses matching real state; when asked only to review or learn, do that and do not produce an unrequested deliverable. |
| Rules before acting | About to write, commit, push, open a PR, message a third party, or run a closing step such as `/learn` or `/improve` | Open the project's short rules card and check the relevant items first; rules recalled only from session-start memory decay in long contexts. |
| Autonomous helpers | A recurring task should run without being asked | Pair a timer with `auto`, `status` and `verify` commands; read targets from the environment's source of truth; keep state and allowlists outside repos; never let automatic mode force-override conflicts. |

Adapted from the `principle-*` skills (cursor/plugins, pstack, MIT).
