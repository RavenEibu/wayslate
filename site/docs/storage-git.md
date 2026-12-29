# Git repositories

> Keep context in Git, in a folder next to your code or inside the repository, with the commit behind every citation and a person who merges.

- **For:** People with a code repository, infrastructure files or technical documents.
- **You get:** AI notes that stay out of your code history, or inside it if you prefer.

HTML page: `storage-git.html`

## When to use Git

Use Git for software, infrastructure files, technical documents and team documentation: work where you want to see each changed line, use branches and review changes in a pull request. In a connector, this is the `git` backend.

## Companion vs. inline layout

When you run `wayslate start ~/my-repo` on a project, in any language, its menu offers two layouts. In short: keep the AI's notes next to your code, or inside the same repository. [Every case and what happens at the edges](https://github.com/RavenEibu/wayslate/blob/main/docs/cli.md#what-you-can-set-up).

| Layout | Structure | Best for |
| --- | --- | --- |
| **Companion (default for a project)**<br>`--case project` | Separate `<project>-context` repository linked via `[[sources]]` in `CONTEXT.toml`. | A clean code history, while decisions, tasks and notes change as often as they need. Several projects can share one with `--case several`. |
| **Inline (default for documents and new folders)**<br>`--case single` | `AI_BOOTSTRAP.md`, thin adapters (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`), `RULES.md`, `CONTEXT.toml`, and `context.md` inside the same repo. | Personal repositories, repositories with only documents, or teams that want notes and code in the same commit. In a public repository, your notes and rules are public too. |

With the companion layout your code repository gets no new files. The link between the two is stored privately in your Wayslate home, so `check`, `doctor`, `route`, `ask`, and `rules` work directly from the code repository, its subfolders, and its linked worktrees. One thing to know:

- An AI client that opens only the code folder will not see the companion by itself. Run `wayslate start ~/my-repo --link-code-pointer` to add a local `AGENTS.md` that Git ignores.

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

- **Thin provider adapters:** `AGENTS.md`, `CLAUDE.md`, and `GEMINI.md` each contain one line that points to `AI_BOOTSTRAP.md`. The rules exist once, so they cannot differ between AI clients.
- **Revision-bound citations:** a committed file is cited as `repo:path:L4-L6@<commit>`, and one with unsaved changes as `@worktree-<sha256>`. If the text changes, the old citation stops passing the check.
- **Cooperative branches:** in team mode, each contributor works on `user/<login>` guarded by `modules/team/tools/cooperative_branch_guard.py` and clone-local hooks. See [Team Cooperative Mode](team-mode.md).
