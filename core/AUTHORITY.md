# Authority-First Workspace and Capability-Driven Execution

## Goal and Ownership

The framework coordinates work so operators do not administer internal gates by hand. Every durable fact has exactly one owner:

- **WorkContext:** project/domain owner for requirements, results, evidence, technical blockers, decisions, and next technical action. In a Git-based cooperative deployment, the accepted protected main branch is shared truth; a contributor branch holds *proposals*, not a second truth.
- **Private State (optional adapter, `modules/private-state/`):** owner-private agenda, selected work pointers, preferred role-to-executor mappings, environment selection, and personal execution references. Never duplicates task summaries, technical chronologies, or shared evidence.
- **Product / Source Repositories:** independently governed implementation and code changes.
- **Program / Framework Governance:** framework-level adoption and policy, not a prerequisite for ordinary task reads.
- **Secrets and Runtime Grants:** authorized external stores and explicit operation-bound permissions, never inferred from model choice or Git access.

Another contributor resumes shared work from accepted `WorkContext` without reading anyone else's private state.

## Operation Routing

A trusted adapter classifies the actual operation *before* any state write. `tools/authority_workspace.py` is a reference for that, and only `wayslate replay` runs it. The live control is the tool guard (`modules/product-guard/README.md`). Agents may not disable a guard by self-declaring a marker.

| Operation | Minimum Reads | Persist Only on Change | Non-Bypassable Boundary |
| --- | --- | --- | --- |
| Read or analyze shared task | WorkContext | None | Read ACL, provenance when evidence matters |
| Propose task delta | WorkContext + own proposal branch | Shared branch, scoped delta | Authenticated identity, scoped write intent, concurrent `HEAD` |
| Select task / change personal preference | Private state (if enabled) | Private CAS | Owner binding and versioned readback |
| Collect evidence | Relevant task + required capability | Owning task evidence when material | Target access, privacy, source provenance |
| Accept shared knowledge or protected main | Accepted owner + proposal | Accepted owner | Explicit human acceptance on reviewed `HEAD` |
| Change product / QA / production | Applicable product / runtime | Applicable owner | Separate maintainer/grant; never delegated here |

Do not require an unrelated private repository checkout merely to read shared work, and do not require unrelated projects to be fresh when their content is unused.

## What stops whom, with one account per person

Every person runs their AI under their own GitHub or GitLab account, and there is no bot account. So the forge can tell two people apart, and it cannot tell a person from their own AI.

| Between | What stops them | How strong it is |
| --- | --- | --- |
| Alice and Bob | The forge: separate accounts, protected branches, required checks | A server boundary. It holds even if Bob's AI ignores every rule, as long as Bob is not an administrator and the rule has no bypass |
| You and your AI, with your full login | Written rules, hooks and the guard on your computer | It catches mistakes. The AI can press every button that you can |
| You and your AI, with a smaller token of your account | The forge refuses what the token lacks | A server boundary for those rights, as long as the AI cannot reach your full login: the browser session, a saved CLI login or an SSH key |

Say which of these you rely on, and never call one by the name of a stronger one. From weakest to strongest:

1. **Caution:** a sentence in the chat. It lasts as long as the model remembers it.
2. **Written rule:** a line in `RULES`. Every session reads it, and a model can still miss it.
3. **Deterministic guard:** a hook that gives the same answer every time. It runs only on this computer, and a command that it cannot read goes around it.
4. **Forge rule:** the server refuses. It covers every client and every computer.

A quota or a refusal of the AI service is none of these. You do not set it, and it does not protect your repository.

### Raise rights one step at a time

Think of `sudo`. Your normal shell cannot change the system, and raising your rights is a separate step that you see.

1. **Every day:** the AI works with a smaller token. It reads, pushes its branch and opens requests.
2. **An exception:** you approve one command, for one use within five minutes (`wayslate gate approve`), such as the merge of one reviewed commit. It is never a standing permission.
3. **The top:** approving, skipping a rule and changing the rules of the forge stay with you, in a session that the AI cannot reach.

### A smaller token from the same account

- **GitHub, fine-grained token:** give it Contents and Pull requests (read and write). Leave out Administration, Workflows, Deployments, Actions and Commit statuses. Contents also allows a merge, so the token alone does not stop one: `main` needs a ruleset with no bypass and a required check that waits for you. `wayslate pr-check --workflow github` prints one. If you work alone, do not require an approving review instead: your AI opens the pull request as you, and GitHub does not let an author approve their own.
- **GitLab 19.2 or later, fine-grained token:** let it push, and create and update merge requests. Leave out Merge Request: Merge, Merge Request: Approve and Job: Run.
- The team tools report the role of the account, not what a token leaves out. Try a merge with the token on a test repository before you rely on it.

## Conflicting Sources (`CONFLICTING_SOURCE`)

When two authoritative sources give different answers to the same question, mark the item `CONFLICTING_SOURCE` and keep the conflict visible. Never harmonize, average, or silently pick one.

Classify each competing statement before comparing them:

| Class | Meaning | How it may be used |
| --- | --- | --- |
| Source-confirmed fact | Read from the owning source, runtime, or test evidence, with a locator and revision | Current fact for what that source governs, at that revision |
| User-confirmed decision | Explicitly accepted by the accountable human | Binding intent or constraint; does not prove that an implementation matches it |
| Experimental note | Trial result, hypothesis, draft, or unreviewed observation | A lead to validate; never settles a conflict on its own |
| Superseded record | Explicitly replaced by a newer accepted record | Provenance only; not a party to a current conflict |

Rules:

- Report every competing version with its source, revision or date, and class.
- A newer timestamp, a longer document, or a preferred executor does not decide which version wins.
- A difference in class can explain a conflict (for example, a decision not yet implemented) but does not erase it: report both sides.
- Resolve only through the owner of the question: new source evidence or an explicit human decision. Record the resolution in the owning store and mark the losing record superseded.
- While unresolved, block only the operations that depend on the disputed answer.

## Persistence and Recovery

- Persist only on a material change to authoritative state — never on every message, tool call, or no-op check.
- For an authorized shared write: scope-check, compare expected remote `HEAD` (or `epoch`), apply only changed files, and verify readback. Never silently overwrite a stale base.
- For private preference/agenda writes: owner-check, CAS, and readback; never create a private checkpoint for a shared-only task delta.
- Multi-repository work units are **sagas**: record operation ID and committed per-owner steps only when multiple writes occur, retry idempotently, and report partial completion truthfully. No fictional cross-repository atomic transaction.
- Local uncommitted changes must be preserved and reported during handoff, never reset automatically.
- Resume by loading the smallest relevant authority without chat reconstruction.

## Execution Role Preferences

The framework reasons over *roles and required capabilities*, not vendor or model names. Operators may assign ordered preferred executors for roles in their private configuration. Eligibility requires independently verified capability, authorization, availability, and target constraints. Self-reported executor availability never grants access; when no executor is eligible, block only the affected operation.

## Domain Specialist Routing (`[[specialists]]`)

A project may optionally map task domains and intents to preferred specialist *roles* in `CONTEXT.toml`:

```toml
[[specialists]]
id = "data-review"                  # stable, unique within the registry
role = "data-reviewer"              # role name; not a vendor or model
domains = ["database", "analytics"]
intents = ["review", "diagnose"]
```

- The table is optional. Without it, or without a match, routing and authority are unchanged.
- It states a preference about *who is well suited to work on a question*, never *what is true*. A specialist's output does not outrank project sources, decisions, or evidence.
- It grants no capability, access, or approval, and relaxes no safety class.
- Entries never name a provider, product, or model. Bind roles to concrete executors in private configuration (see Execution Role Preferences).
- If several entries match and none is clearly more specific, report the candidates instead of guessing.

## Safety Classes

1. **Read:** authenticate only the resource actually accessed; no human approval, no write.
2. **Bounded reversible work:** trusted identity, scoped authorization, and optimistic concurrency in the owning store; no extra human confirmation within standing grants.
3. **Protected / external effect:** explicit applicable human approval or operation-bound runtime grant; product, client acceptance, and production protections remain unchanged.

## Optional personal methodology

Accepted project rules always prevail. Only the authenticated owner's adapter
may supply a private methods file. The accepted project explicitly permits
choices in its CONTEXT.toml. Omitted keys are unavailable. The resolver cannot
authorize operations, execute shortcuts, remove required report sections,
change customer policy or override any guard. If narrative requirements conflict
with a preference, discard the preference and notify its owner privately.
