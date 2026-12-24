# Evidence and safety checks

> What Wayslate can check, which checks stop a change, and which ones only report when you run them.

- **For:** Anyone who lets an AI edit files, commit or publish.
- **You get:** What each check stops, what it misses, and how to run it.

HTML page: `gates.html`

## Principles the checks are built on

Read `!=` as “is not the same as”. These lines are design rules, not a program that watches every action.

```text
MODEL_MEMORY != PROJECT_MEMORY
CHAT_HISTORY != CURRENT_WORK_STATE
CLAIM_STRENGTH <= EVIDENCE_STRENGTH
CANDIDATE != ACCEPTED
PUBLISHED != ADOPTED != REPLAY_VERIFIED
```

## What stops a change, and what only reports

| Check | When it runs | Can it stop something? |
| --- | --- | --- |
| `wayslate check`, `wayslate doctor` | When you or your AI run them | No. They report and return an exit code. |
| `wayslate learn`, `wayslate rules add` | Every time | Yes. Suspected secrets are refused. |
| Tool guard and draft review | After you [connect the hooks](client-hooks.md) | Yes, in that client. |
| `gate message`, `rules scan-output` | When you run them, or in every commit with the [Git hooks](https://github.com/RavenEibu/wayslate/tree/main/modules/product-guard) | Yes, as a Git hook. Someone can still bypass a local Git hook. |
| Freshness and evidence checkers | When a program calls them, and in `wayslate replay` | Not by themselves. The caller has to respect the answer. |

## Protected repositories

With the tool guard on, an agent needs your approval to edit, commit, push or open a merge request in the repositories you name. List them once in your [controls](configuration.md#4-model-controls-and-commit_format) (`protect_repos`), or pass `gate guard --protect-repo PATH`. You approve one exact action with `wayslate gate approve` in your own terminal. The approval works once and expires in five minutes.

Commands that rewrite history or the working tree, such as `git reset` or `git rebase`, stay with you. Reading is always allowed. This is a convenience layer, not a boundary: a program that the agent runs can still write, so keep the operating system's permissions as the real control. The [guard module](https://github.com/RavenEibu/wayslate/blob/main/modules/product-guard/README.md#protected-repositories-receipts-for-agents) has the details.

## Commit and branch formats

Describe the format in the project's [`CONTEXT.toml`](configuration.md#4-model-controls-and-commit_format) and check a message or a branch name against it. When the branch name gives enough information, the error suggests a corrected subject. `gate message` also refuses AI attribution footers such as “Generated with”.

```text
wayslate gate message .git/COMMIT_EDITMSG
wayslate gate branch feat/lighthouse-map
```

To check the commits and branches an agent creates, add `--policy CONTEXT.toml` to `gate guard`. The guard that `hooks install` writes does not include it.

## Before something leaves your computer

- **`wayslate rules review-draft --file draft.md`** looks for the terms you or an `--audience` must not see, and for card numbers and secrets. It gives line numbers and never prints what it found.
- **`wayslate rules scan-output --staged`** reads the file names and added lines of a commit. It looks for your terms, payment card numbers, private keys, well-known tokens and literal passwords such as `api_key: ...`, even if you have no terms set. It never shows the value it found. Use `--message FILE` for a commit message or `--range A..B` for several commits. With `scan_output = true` in your [controls](configuration.md#4-model-controls-and-commit_format), the [product guard's Git hooks](https://github.com/RavenEibu/wayslate/tree/main/modules/product-guard) run it for you, and a commit that adds a literal password stops, even one made up for a test.
- **`wayslate rules scan-output --identifiers --text letter.md`** also reports emails, IP addresses, numeric dates and long numbers. Use it for a text that must not identify anyone. It cannot find a name you did not list. For a whole document, follow [the five phases](private-documents.md).

Exit code 0 means clean and 1 means something was found. Exit code 2 means it could not check, for example because a file name was wrong, so it is not a clean result. In other words, these checks fail closed: nothing passes because nothing was read.

**`scan-output` is not a full secret scanner.** It knows a short list of token formats and finds a password only right after its name, with letters and digits. A password in the middle of a sentence passes. It also reports the published test card numbers that payment companies use in their documentation, because it cannot tell them from real ones.

## Freshness checker and freshness classes

[`work_context_freshness.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/work_context_freshness.py) compares the revision you expected (`git_commit_sha`, `drive_revision_id`, `http_etag`, `s3_version_id` or `content_sha256`) with the one a program observed, and answers `STALE_EXTERNAL_AUTHORITY` when they differ. It is a standalone checker: `wayslate replay` tests it, and no other command calls it before a write. The [reference storage drivers](storage-overview.md) make their own comparison and refuse a stale write.

Each fact belongs to one of four freshness classes:

| Class | Examples | Verification rule |
| --- | --- | --- |
| `STABLE` | Standing rules, architecture contracts, JSON schemas | Valid until explicitly superseded. |
| `REVISION_BOUND` | Code behavior, docs, index chunks | Bound to exact commit SHA or `@worktree-<sha256>`. |
| `RUNTIME_SNAPSHOT` | Process state, deployment version, service health | Valid only for the observed timestamp and host. |
| `VOLATILE` | Mutable queues, live balances, external APIs | Fails closed without a current identity-bound observation. |

## Evidence claim checker

[`evidence_claim_gate.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/evidence_claim_gate.py) keeps six kinds of facts apart: `REQUIREMENT != SOURCE != GIT_BRANCH != DEPLOYMENT != ACTIVE_RUNTIME != OBSERVED_EFFECT`. It rejects a strong claim (this runs in production) that rests on weaker evidence (a deployment report), and lists what is missing. It is also a standalone checker that `wayslate replay` tests. See [Threads, Handoffs & Replay](threads-handoffs.md) for all 8 replay invariants.

## Behavioral replay harness

`wayslate replay` executes 8 canonical adversarial cases: authority separation, stale external freshness, evidence claim gate, privacy boundary compaction, terminal safety stop handoff, silent expensive fallback block, optimistic reconcile conflict, and cross-user ACL isolation.

```text
wayslate replay --json
```
