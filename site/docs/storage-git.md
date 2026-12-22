# Git repositories

> Git storage with commit provenance, companion vs. inline layouts, patch proposals, cooperative user branches, and human PR merges.

HTML page: `storage-git.html`

## When to use Git

Use the `git` backend for software repositories, infrastructure-as-code, technical specs, and multi-user team documentation where line-by-line diffs, branches, hooks, and pull requests fit naturally.

## Companion vs. Inline layout

When you run `wayslate start ~/my-repo` on a code repository (detected via `src/`, `package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`, etc.), Wayslate offers two layouts:

| Layout | Structure | Best for |
| --- | --- | --- |
| **Companion (default for code)** | Separate `<project>-context` repository linked via `[[sources]]` in `CONTEXT.toml`. | Keeping application Git history clean while evolving decisions, tasks, and notes freely. |
| **Inline (default for non-code)** | `AI_BOOTSTRAP.md`, thin adapters (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`), `RULES.md`, `CONTEXT.toml`, and `context.md` inside the same repo. | Personal repos, docs-only repos, or teams that want context versioned atomically with code. |

With the companion layout your code repository gets no new files. The link between the two is stored privately in your Wayslate home, so `check`, `doctor`, `route` and `ask` work from the code repository, its subfolders and its linked worktrees. Two things to know:

- An AI client that opens only the code folder will not see the companion by itself. Run `wayslate start ~/my-repo --link-code-pointer` to add a local `AGENTS.md` that Git ignores.
- `wayslate rules` needs the folder by name: `wayslate rules list --workspace ../my-repo-context`. Without it, a new rule goes into the code repository.

## Example connector manifest

```text
{
  "schema_version": "wayslate-storage-connector/v1",
  "connector_id": "core-git",
  "backend_type": "git",
  "domain": "software",
  "root_locator": "git@example.org:team/project.git",
  "approval_mode": "git_pr",
  "write_policy": "propose_only",
  "freshness_token_kind": "git_commit_sha",
  "capabilities": {
    "versioning": true,
    "atomic_cas": true,
    "offline_cache": true,
    "branch_review": true,
    "binary_attachments": false
  },
  "auth": { "mode": "ssh_agent" }
}
```

## Git safety & team workflow

- **Thin provider adapters:** `AGENTS.md`, `CLAUDE.md`, and `GEMINI.md` each contain one line pointing to `AI_BOOTSTRAP.md` so rules never duplicate or drift across providers.
- **Revision-bound citations:** Committed files cite `repo:path:L4-L6@<commit>`; dirty or untracked files cite `@worktree-<sha256>` so stale reads fail closed.
- **Cooperative branches:** In team mode, each contributor works on `user/<login>` guarded by `modules/team/tools/cooperative_branch_guard.py` and clone-local hooks. See [Team Cooperative Mode](team-mode.md).
