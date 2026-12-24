# Optional skill catalog (102)

> Find an optional procedure by the job you need to do. All 102 optional catalog skills (first-party Apache-2.0 and third-party MIT) stay inactive until you activate one.

- **For:** People who need a procedure that the active skills do not cover.
- **You get:** A list you can search, and the steps to turn a skill on.

HTML page: `skills-catalog.html`

## How the catalog works

Wayslate has two shelves. The 36 [active skills](skills-active.md) are ready in every AI client you sync. The 102 skills on this page wait on the other shelf, and no AI reads them until you turn one on.

`wayslate sync` publishes active skills to providers. Catalog procedures stay out of those directories until you apply an activation patch. You can inspect them first with `wayslate skills list --catalog`.

The catalog also has its own file in the repository, [`modules/skills-learning/catalog/README.md`](https://github.com/RavenEibu/wayslate/tree/main/modules/skills-learning/catalog), apart from `SKILLS_INDEX.md`. A web chat reads `SKILLS_INDEX.md` in its first turn, so the optional skills cost it nothing. That first read is 28,728 bytes, under a limit of 32,000.

## Catalog sources

| Source pack | Count | License | Focus areas |
| --- | --- | --- | --- |
| `wayslate/` | 3 skills | Apache-2.0 (Wayslate first-party) | Optional procedures maintained directly in Wayslate: Linux and storage safety, several AI chats at the same time, and private documents with a cloud AI. |
| `mattpocock/` | 39 skills | MIT (`mattpocock/LICENSE`) | Engineering workflows (20), productivity & interviewing (7), in-progress writing & architecture experiments (9), misc guardrails & scaffolding (3). |
| `pstack/` | 60 skills | MIT (`pstack/LICENSE`) | 24 atomic engineering principles (`principle-*`), architecture & statecharts, formal & E2E verification, technical writing, TypeScript best practices, and interactive modes. |

## How to activate or retire a catalog skill

**In a web chat,** open the skill below and paste its text. **With the command line,** activate it, so that every client you sync can use it.

Each name links to the procedure on the main branch. Check your installed copy if you use a different version. Read its prerequisites, scripts and requested permissions before using it. Some assume other skills, specific tools or access to a tracker. Activation only installs the procedure.

Join the group prefix and the skill name. For example, `mattpocock/engineering/tdd` and `pstack/tdd` are separate procedures. Use a new name to keep the built-in [tdd](skills-active.md#tdd) intact.

```text
wayslate skills list --catalog
wayslate skills activate pstack/tdd --name pstack-tdd
```

Inspect the printed patch, then follow [review, apply and retirement](skills-overview.md). Search for a name or task with Ctrl+K. The prefix tells you which package supplies each result.

## Wayslate (first-party Apache-2.0)

Catalog path prefix `wayslate/`

| Skill and source | When to use it |
| --- | --- |
| [`linux-ops-safety`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/wayslate/linux-ops-safety/SKILL.md) | Operational safety checklist for Linux, zsh/bash shells, POSIX ACLs, btrfs/ZFS storage, Ansible check mode, SSH/systemd revert guards, rsync mirrors, and GitHub Pages deploys. |
| [`peer-threads`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/wayslate/peer-threads/SKILL.md) | Coordinate AI chats that work at the same time: one writer per file, short messages, corrections, and approvals that stay with you. |
| [`scrub-rehydrate`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/wayslate/scrub-rehydrate/SKILL.md) | Ask a cloud AI about a private document: replace the identities on your device, check the copy, send it after your yes, and restore the values locally. |

## Matt Pocock

### Engineering

Catalog path prefix `mattpocock/engineering/`

| Skill and source | When to use it |
| --- | --- |
| [`ask-matt`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/ask-matt/SKILL.md) | Choose a starting procedure from this pack for a task you cannot classify. |
| [`code-review`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/code-review/SKILL.md) | Review changes since a known commit against the spec and repository conventions. |
| [`codebase-design`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/codebase-design/SKILL.md) | Design a smaller public interface that hides complex implementation details. |
| [`diagnosing-bugs`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/diagnosing-bugs/SKILL.md) | Build a repeatable failing case for an intermittent bug or slowdown. |
| [`domain-modeling`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/domain-modeling/SKILL.md) | Resolve conflicting business terms and record them in a glossary. |
| [`grill-with-docs`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/grill-with-docs/SKILL.md) | Interview stakeholders while recording decisions and vocabulary in project docs. |
| [`implement`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/implement/SKILL.md) | Work from an existing spec or ticket set with defined completion criteria. |
| [`implement-spec`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/implement-spec/SKILL.md) | Carry a spec and its derived tickets through implementation. |
| [`improve-codebase-architecture`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/improve-codebase-architecture/SKILL.md) | Find modules worth simplifying and compare candidates in a visual report. |
| [`pr`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/pr/SKILL.md) | Draft a pull request body from the changes and their motivation. |
| [`prototype`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/prototype/SKILL.md) | Build a disposable experiment to settle one design question. |
| [`research`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/research/SKILL.md) | Investigate a question using primary sources and save a Markdown report. |
| [`retro`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/retro/SKILL.md) | Review a coding session for decisions worth repeating or changing. |
| [`setup-matt-pocock-skills`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/setup-matt-pocock-skills/SKILL.md) | Configure the pack’s issue tracker, triage labels and documentation layout. |
| [`tdd`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/tdd/SKILL.md) | Implement one observable behavior at a time through failing and passing tests. |
| [`to-spec`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/to-spec/SKILL.md) | Synthesize an agreed conversation into a spec for the issue tracker. |
| [`to-tickets`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/to-tickets/SKILL.md) | Split a spec into independently testable tickets with explicit dependencies. |
| [`triage`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/triage/SKILL.md) | Classify incoming issues and pull requests and prepare actionable briefs. |
| [`wayfinder`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/wayfinder/SKILL.md) | Map a multi-session effort as linked decisions in an issue tracker. |
| [`wizard`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/wizard/SKILL.md) | Generate a Bash wizard for setup steps that require a human operator. |

### In progress

Catalog path prefix `mattpocock/in-progress/`

| Skill and source | When to use it |
| --- | --- |
| [`claude-handoff`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/in-progress/claude-handoff/SKILL.md) | Transfer the current session to a fresh background Claude agent. |
| [`ea`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/in-progress/ea/SKILL.md) | Organize recurring assistant work using a persistent record of preferences. |
| [`loop-me`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/in-progress/loop-me/SKILL.md) | Interview the owner about a workflow before automating it. |
| [`perfect-docs`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/in-progress/perfect-docs/SKILL.md) | Audit a library site for missing tutorials, guides and reference material. |
| [`setup-ts-deep-modules`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/in-progress/setup-ts-deep-modules/SKILL.md) | Introduce TypeScript package boundaries enforced by dependency-cruiser. |
| [`software-factory`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/in-progress/software-factory/SKILL.md) | Define the tasks and service integrations for an automated development workflow. |
| [`writing-beats`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/in-progress/writing-beats/SKILL.md) | Order ideas so each new term appears before the reader needs it. |
| [`writing-fragments`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/in-progress/writing-fragments/SKILL.md) | Collect observations and quotations before choosing an outline. |
| [`writing-shape`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/in-progress/writing-shape/SKILL.md) | Turn collected material into a paragraph-by-paragraph article plan. |

### Misc

Catalog path prefix `mattpocock/misc/`

| Skill and source | When to use it |
| --- | --- |
| [`git-guardrails-claude-code`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/misc/git-guardrails-claude-code/SKILL.md) | Configure Claude Code hooks to guard selected Git operations. |
| [`migrate-to-shoehorn`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/misc/migrate-to-shoehorn/SKILL.md) | Replace TypeScript assertions in tests with typed shoehorn fixtures. |
| [`scaffold-exercises`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/misc/scaffold-exercises/SKILL.md) | Generate a course directory with exercises, solutions and explanations. |

### Productivity

Catalog path prefix `mattpocock/productivity/`

| Skill and source | When to use it |
| --- | --- |
| [`grill-me`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/productivity/grill-me/SKILL.md) | Pressure-test a proposal through an interview before committing to a design. |
| [`grilling`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/productivity/grilling/SKILL.md) | Explore a decision tree with follow-up questions about unresolved branches. |
| [`handoff`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/productivity/handoff/SKILL.md) | Prepare a compact document for the next session or another assistant. |
| [`teach`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/productivity/teach/SKILL.md) | Learn a concept through exercises grounded in the current workspace. |
| [`to-questionnaire`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/productivity/to-questionnaire/SKILL.md) | Turn open decisions into a questionnaire for an outside expert. |
| [`wait-what`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/productivity/wait-what/SKILL.md) | Ask for a clearer explanation of the last confusing response. |
| [`writing-for-agents`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/productivity/writing-for-agents/SKILL.md) | Write instructions that another agent can follow in a fresh session. |

## Pstack

Catalog path prefix `pstack/`

| Skill and source | When to use it |
| --- | --- |
| [`architect`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/architect/SKILL.md) | Sketch types, interfaces and module ownership before implementation. |
| [`arena`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/arena/SKILL.md) | Compare competing implementations and combine their strongest parts. |
| [`automate-me`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/automate-me/SKILL.md) | Capture preferred working habits in a reusable personal mode. |
| [`benchmark-checklist`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/benchmark-checklist/SKILL.md) | Check whether a performance comparison measured equivalent work. |
| [`blast-radius`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/blast-radius/SKILL.md) | Find indirect consumers of a change and test the assumption protecting them. |
| [`bro`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/bro/SKILL.md) | Translate the previous response into everyday language. |
| [`correct`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/correct/SKILL.md) | Prevent a repeated agent error with a structural change or automated check. |
| [`create-formal-verification-skill`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/create-formal-verification-skill/SKILL.md) | Design a local proof or model-checking workflow for a critical invariant. |
| [`create-verification-skill`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/create-verification-skill/SKILL.md) | Create a repeatable test that exercises the application like a user. |
| [`figure-it-out`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/figure-it-out/SKILL.md) | Design a reviewable plan for a complex migration without an existing procedure. |
| [`how`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/how/SKILL.md) | Trace a feature through the code and identify which layer owns it. |
| [`in-your-own-words`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/in-your-own-words/SKILL.md) | Check that the assistant understood the goal before it starts work. |
| [`interrogate`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/interrogate/SKILL.md) | Challenge a proposal with independent reviewers and verify their objections. |
| [`ketchup`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/ketchup/SKILL.md) | Summarize changes since your last message and list decisions awaiting you. |
| [`ketchup-video`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/ketchup-video/SKILL.md) | Produce a subtitled visual recap with outstanding decisions listed separately. |
| [`maintain-formal-verification-skill`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/maintain-formal-verification-skill/SKILL.md) | Update proofs or models after changes to the code they cover. |
| [`maintain-verification-skill`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/maintain-verification-skill/SKILL.md) | Compare a verification procedure with current features and live behavior. |
| [`make-bot-ui`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/make-bot-ui/SKILL.md) | Build a local interface for submitting requests to a webhook-driven bot. |
| [`no-comments`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/no-comments/SKILL.md) | Review code comments for claims that belong in executable checks. |
| [`no-prose`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/no-prose/SKILL.md) | Replace repeated written constraints with types, tests or lint rules. |
| [`poteto-help`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/poteto-help/SKILL.md) | Find the right pstack playbook and learn its setup requirements. |
| [`poteto-mode`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/poteto-mode/SKILL.md) | Adopt the pack’s conventions for communication, verification and delegation. |
| [`principle-attack-the-premise`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-attack-the-premise/SKILL.md) | Test the shared assumption behind several failed fixes. |
| [`principle-boundary-discipline`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-boundary-discipline/SKILL.md) | Place validation where data enters the system and simplify internal handling. |
| [`principle-build-the-lever`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-build-the-lever/SKILL.md) | Build a reusable tool for performing or verifying repetitive work. |
| [`principle-encode-lessons-in-structure`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-encode-lessons-in-structure/SKILL.md) | Turn a recurring correction into a guard that runs automatically. |
| [`principle-exhaust-the-design-space`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-exhaust-the-design-space/SKILL.md) | Compare several prototypes for a new interaction or architecture. |
| [`principle-experience-first`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-experience-first/SKILL.md) | Choose a smaller polished workflow when feature scope competes with usability. |
| [`principle-explain-the-number`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-explain-the-number/SKILL.md) | Identify the limiting factor behind a measured performance difference. |
| [`principle-fix-root-causes`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-fix-root-causes/SKILL.md) | Trace a visible symptom back to the first incorrect state. |
| [`principle-foundational-thinking`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-foundational-thinking/SKILL.md) | Choose core types and data structures before adding feature logic. |
| [`principle-guard-the-context-window`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-guard-the-context-window/SKILL.md) | Keep bulk material out of a limited session and retain useful summaries. |
| [`principle-laziness-protocol`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-laziness-protocol/SKILL.md) | Look for code to remove before introducing another abstraction. |
| [`principle-make-operations-idempotent`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-make-operations-idempotent/SKILL.md) | Make retries converge on the same state after an interruption. |
| [`principle-migrate-callers-then-delete-legacy-apis`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-migrate-callers-then-delete-legacy-apis/SKILL.md) | Move remaining callers to a replacement API and remove obsolete paths. |
| [`principle-minimize-reader-load`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-minimize-reader-load/SKILL.md) | Reduce indirection and hidden state in hard-to-follow code. |
| [`principle-model-the-domain`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-model-the-domain/SKILL.md) | Represent the domain explicitly when logic repeatedly checks object shapes. |
| [`principle-never-block-on-the-human`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-never-block-on-the-human/SKILL.md) | Continue independent reversible work while an open decision awaits input. |
| [`principle-outcome-oriented-execution`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-outcome-oriented-execution/SKILL.md) | Check each migration phase against the intended final architecture. |
| [`principle-prove-it-works`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-prove-it-works/SKILL.md) | Verify the actual result with a real observation before reporting success. |
| [`principle-redesign-from-first-principles`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-redesign-from-first-principles/SKILL.md) | Rethink the design with a new requirement included from the start. |
| [`principle-separate-before-serializing-shared-state`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-separate-before-serializing-shared-state/SKILL.md) | Isolate concurrent writers and coordinate access only where sharing remains. |
| [`principle-sequence-verifiable-units`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-sequence-verifiable-units/SKILL.md) | Break a migration into small steps with independently checkable outcomes. |
| [`principle-subtract-before-you-add`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-subtract-before-you-add/SKILL.md) | Remove unused paths before layering new behavior onto old code. |
| [`principle-test-behavior-not-implementation`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-test-behavior-not-implementation/SKILL.md) | Test externally visible outcomes so internal refactors can preserve the tests. |
| [`principle-type-system-discipline`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-type-system-discipline/SKILL.md) | Design type signatures that exclude invalid combinations of values. |
| [`recall`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/recall/SKILL.md) | Recover recent work from authorized history and the current project state. |
| [`reflect`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/reflect/SKILL.md) | Turn lessons from this session into specific edits to existing skills. |
| [`reframe`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/reframe/SKILL.md) | Find specialist terms and comparable solutions from related disciplines. |
| [`setup-pstack`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/setup-pstack/SKILL.md) | Set model choices and reasoning budgets for pstack roles. |
| [`sharpen`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/sharpen/SKILL.md) | Refine a vague task into a precise prompt at the same scope. |
| [`show-me-your-work`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/show-me-your-work/SKILL.md) | Record important decisions, evidence and rationale during unattended work. |
| [`statechart`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/statechart/SKILL.md) | Check a TLA+ model or Lean proof and illustrate it with Mermaid. |
| [`swarm`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/swarm/SKILL.md) | Divide broad coverage across parallel workers and consolidate the results. |
| [`tdd`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/tdd/SKILL.md) | Start with a failing regression test for a reproducible behavior. |
| [`teach`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/teach/SKILL.md) | Explain a change by combining implementation details with historical rationale. |
| [`technical-writing`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/technical-writing/SKILL.md) | Structure technical material around reader tasks and consistent terminology. |
| [`typescript-best-practices`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/typescript-best-practices/SKILL.md) | Review TypeScript types, signatures and conventions in TS or TSX files. |
| [`unslop`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/unslop/SKILL.md) | Edit generic prose into specific statements without changing the facts. |
| [`why`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/why/SKILL.md) | Trace a design decision through history and supporting measurements. |
