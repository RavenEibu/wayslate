# Plan: say clearly who can run Wayslate commands

**Status:** applied on 2026-12-24, with the changes below. **Baseline:** `main` at `17c2dc3` (`0.24.0`), checked on the same day. The line numbers are from that commit.

## What changed on the way

The rest of this file is the plan as it was approved. Five things ended up different:

1. **Two names for the ways to run it.** The owner chose *without commands* for the chat and *with commands* for a machine. The plan said "in a chat, portable or installed". So the size table keeps its four columns, but its headings carry the new names, and a test checks them in the README, the guides and the site.
2. **One limit, not an approximate size.** The guides say "at most 2,500 bytes" and the release audit enforces the same number. The plan said "about 2,300 bytes" and left the audit at 10,000.
3. **The cloud steps have another order.** `start` is still the first command, but the context and the home go in place before it. In the order of C3, `start` creates an empty `<project>-context` and the clone of the real one then fails.
4. **More places lost the old names:** the release audit, the feature matrix, the example page, and the sentences that named products without a source.
5. **Not done:** the section of C6 for `client-hooks.html`. Nobody has tried it in a real cloud session yet.

## The problem in short

A reader of the current pages can reasonably conclude that there are four variants, Lite and Full, each one "portable" (cloud only, no commands) or not (a disk or a repository). That is not how Wayslate works, and the pages cause the confusion:

1. "Portable" has three meanings.
2. The pages say that a chat has no commands, and never describe a cloud agent that has the repository and a terminal.
3. Nothing says what a new cloud machine lacks, so the first `ask` there fails.
4. The same prompt has two different sizes.

## The model to document

Two questions decide everything. Where the *model* runs is not one of them.

| | The AI cannot run commands | The AI can run commands where the files are (Python 3.11+) |
|---|---|---|
| **Lite** | Lite Web prompt | `start DIR --profile lite` |
| **Full** | Full Web prompt | `start DIR` |

- *Portable* (`wayslate.pyz`) and *installed* (`wayslate`) are two ways to get the same commands.
- The machine can be your computer or a cloud machine. Both work, and a cloud machine starts empty.
- A copy of the repository is not enough: some chats import one only to read it. What counts is a machine that runs commands on it.
- To find out, ask the AI to run `python3 --version` and show the output, or to say that it cannot. This question does not depend on the provider. A model can invent the output, so the real proof is `start` ending in `WAYSLATE_CHECK=PASS` and the files being there.

## Findings

### F1. "Portable" has three meanings

| Meaning | Where |
|---|---|
| The file `wayslate.pyz` | `README.md:84`, `docs/README.md:15`, `docs/cli.md:34`, the `--portable PATH` option, `wayslate doctor`, `tests/_matrix.py:18` |
| A prompt pasted into a chat | `START_WITH_AI.md:17` and `:28`, `wayslate help portable` (`tools/wayslate/help_cmd.py:111`), `core/STORAGE_CONNECTORS.md:5`, `site/src/pages/storage-overview.html:6`, `site/src/pages/start-with-ai.html:7` |
| Either of them | `tools/site/build.py:914` (published in `llms.txt`) |

`README.md:95` blames "older pages", but the second row is current text, including the help of the program itself.

### F2. "A chat has no commands" is not always true

`README.md:84`, `site/src/pages/quickstart.html:10` and `site/src/pages/choose-your-setup.html:21` state it as a fact, and `README.md:91` and `site/src/pages/quickstart.html:28` build on it. `docs/cli.md:97` says the opposite: it offers the single file for "chat code interpreters". The official pages below confirm that some chats run Python.

### F3. The cloud agent is missing

No page has a row for an agent that works on a cloud machine with a copy of the repository. `core/EXECUTION_TOPOLOGY.md:32` limits `CLI_AND_IDE` to "local checkouts", and `CLOUD_ONLY` describes the model, not the tools.

### F4. A new cloud machine lacks things that no page mentions

Tested, see [Evidence](#evidence). It has no Wayslate home, no companion folder and no personal rules.

### F5. Two sizes for one prompt

The Lite Web prompt is 2,269 bytes. `README.md:172` says "under 2,500 bytes". `README.md:88`, `docs/README.md:17`, `site/src/pages/quickstart.html:17` and `site/src/pages/start-with-ai.html:12` say "10,000 bytes", which is the limit that `tools/dev/release_audit.py:49` enforces. Neither is false, but a reader sees a contradiction.

## Decision for the owner

**What should "portable" mean?** Recommended: only the file `wayslate.pyz`. The option `--portable`, `wayslate doctor` and the tests already use it that way, so only prose changes. The two prompts become **Full Web prompt** and **Lite Web prompt** (the second name is already in use).

The alternative, "portable" for the chat, means renaming an option and the output of `doctor`. That breaks a contract and needs the notice period in [`releasing.md`](../releasing.md).

The changes below assume the recommended answer.

## Changes

### C1. `START_WITH_AI.md`

- Rename the two headings and keep the old anchors, because other pages and sites link to them:

  ```md
  <a id="portable-recommended"></a>

  ### Full Web prompt (recommended)

  <a id="lite-portable"></a>

  ### Lite Web prompt
  ```

- Line 30: start with "For small context windows, free plans, or a chat that cannot open links."
- Line 74: "with the Full Web prompt".
- **Do not edit the text inside the two prompts.** A test holds a digest of it, and three other files hold copies.

### C2. `README.md`

- Line 84, replace the bullet:

  ```md
  - **How to run it: in a chat, portable or installed.** Can your AI run commands where your files are? If not, paste a prompt **in a chat**, and the AI works from the rules and the files. If it can, use the **portable** file `wayslate.pyz`, with nothing to install, or the **installed** `wayslate` command. Both have the same commands and need Python 3.11 or newer, on your computer or on a cloud machine.
  ```

- After the table, add:

  ```md
  **Is your AI in the cloud?** That alone does not decide it. A coding agent with a cloud machine and a copy of your repository can run the commands, in either size. A chat that only reads your files cannot, even if you import the repository. To find out, ask it to run `python3 --version` and show the output, or to say that it cannot. With 3.11 or newer, follow [On a cloud machine or a fresh clone](docs/cli.md#on-a-cloud-machine-or-a-fresh-clone).
  ```

- Line 91, last sentence: "A chat prompt gives the AI rules to follow and nothing to run, so hooks, guards and receipts need the archive or the installed command."
- Line 95: delete the sentence about older pages. Keep "What you get with each one:".
- Lines 88 and 172: "about 2,300 bytes". Line 293: "way to run: in a chat, portable or installed".

### C3. `docs/cli.md` and `docs/README.md`

- `docs/cli.md:42`: delete the sentence that translates the old prompt names.
- `docs/README.md:17`: "about 2,300 bytes".
- `docs/cli.md`, new section after "Run from a single portable file":

  > ### On a cloud machine or a fresh clone
  >
  > A coding agent with a cloud machine and a copy of your repository can run the commands in this guide, if the machine has Python 3.11 or newer. The machine starts without your Wayslate home, so:
  >
  > 1. **Run `start` first on every new machine:** `python3 wayslate.pyz start . --yes --no-sync`. Until then `ask` stops with an error. `init-home` alone is not enough, because `ask` would then search Wayslate's own skills and not your project.
  > 2. **Bring the context, not only the code.** A code project keeps its context in a separate `<project>-context` folder by default. Clone both side by side, or set the project up with `--layout inline`. With the code alone, `start` creates a second, empty context.
  > 3. **Your personal rules stay on your computer,** in `~/.wayslate/rules/user.md`. To use them elsewhere, keep your Wayslate home in a private repository and point `WAYSLATE_HOME` to its clone.
  > 4. **Some steps are only yours.** Inside an agent session Wayslate refuses `hooks install`, `hooks remove` and `gate approve`. Run them in your own terminal.
  >
  > Commit and push the changes to `CONTEXT` and `RULES` before the machine goes away.

### C4. `tools/wayslate/help_cmd.py`

- Keep the topic name `portable`. Removing a topic breaks the command line contract. Replace its text:

  ```text
  Use Wayslate with nothing to install

  If your AI can run commands where your files are, on your computer or on a cloud machine:
    Portable is one file with every command. It needs Python 3.11 or newer.
    python3 wayslate.pyz start ~/my-project
    https://github.com/RavenEibu/wayslate/releases/latest/download/wayslate.pyz

  If it cannot, copy one prompt from START_WITH_AI.md and paste it into your chat:
    https://github.com/RavenEibu/wayslate/blob/main/START_WITH_AI.md
    Full Web prompt   for a chat that can open links (about 8,000 tokens)
    Lite Web prompt   one self-contained text for small context windows (about 600 tokens)
  ```

  Keep the last two sentences about saving the text and running `wayslate start` later.
- In `GUIDE`, describe the topic as "one prompt to paste, or one file to run". Keep the words "web chat", which a test expects.

### C5. `core/`

- `STORAGE_CONNECTORS.md:5`: "In **Wayslate Portable** the assistant" becomes "When you start **in a chat**, the assistant".
- `EXECUTION_TOPOLOGY.md:32`, `CLI_AND_IDE`: "running on a checkout, on your computer or on a cloud machine".
- `EXECUTION_TOPOLOGY.md:31`, `CLOUD_ONLY`: add "It says where the model runs, not whether it can run commands."

### C6. The site

Edit `site/src/pages/`, `site/src/nav.json`, `site/index.html` and `tools/site/build.py`, then rebuild. Never edit `site/docs/` by hand.

- `quickstart.html:10`, `:17`, `:26`, `:28`; `start-with-ai.html:7`, `:12`; `storage-overview.html:6`; `about.html:55`: the same wording as C1 to C5.
- `choose-your-setup.html:21`: "The chat gets rules to follow and nothing to run, so no check runs by itself."
- `choose-your-setup.html`: add the row and a section with the four points of C3:

  | How you use AI | Good for | Parts of Wayslate | First step |
  |---|---|---|---|
  | **A cloud agent with your repository** | Tasks that go on while your computer is off. | Lite or Full with every command, if the machine has Python 3.11 or newer. | Run `start` on the new machine |

- That makes seven ways, not six: `README.md:77`, `nav.json:76`, the caption in `choose-your-setup.html:6` and the docstring in `build.py:804`. If you also add it to `setups` in `nav.json`, it appears on the start page and in `llms.txt`, which has 431 characters left of 8,000.
- `execution-modes.html`: the same two changes as `EXECUTION_TOPOLOGY.md`.
- `build.py:914`: "Way to run: a prompt in a chat that cannot run commands, or, on your computer or a cloud machine, portable (`python3 wayslate.pyz`) or installed (`wayslate`)."
- `client-hooks.html`, new short section. `hooks install` writes to your own settings, which a cloud machine does not have. Claude Code in the cloud reads the repository's `.claude/settings.json` when the session has one repository. From your own terminal: `python3 wayslate.pyz hooks install --client claude --config .claude/settings.json --portable ./wayslate.pyz --dry-run`, then without `--dry-run`, and commit both files. **Try it in a real cloud session before you publish this section.**

### C7. `CHANGELOG.md`

Text and help only, with no new command or option, so it fits a `PARCHE` release in [`releasing.md`](../releasing.md). The owner decides the version and the date.

## Rules for the work

- One writer, one branch, one pull request. The owner merges.
- Keep the table with four columns and its headings. `tests/test_site_markdown.py:171` checks them.
- Name a product only with its official page and the date you read it.

## Checks

```sh
python3 tools/site/build.py && python3 tools/site/build.py --check
python3 -m unittest tests.test_site_guides tests.test_site_markdown tests.test_site_accessibility
python3 -m unittest tests.test_021_profiles_and_help tests.test_021_release_workspace
python3 -m unittest tests.test_proactive_loop_docs tests.test_examples_and_release_audit
python3 tools/manifest_check.py
# Expect only the error message in tools/dev/release_audit.py
git grep -n -i -E 'lite portable|wayslate portable|portable way to|under 2,500 bytes|at most 10,000 bytes|never over 10,000|older pages|it has no commands|a chat has no commands' -- ':!CHANGELOG.md' ':!docs/variants-clarity-plan.md'
```

Then give only the new `README.md` to someone who has not seen this plan and ask: What does "portable" mean? Can an AI in the cloud use Full? What do I run first on a new cloud machine? All three answers must be right.

Delete this file in the same pull request, or move it to `docs/history/`.

## Evidence

### Runs

Published `wayslate.pyz` `0.24.0` (SHA-256 `c89d5440...1de4`), synthetic data, an isolated Linux machine with an empty home, Python 3.12.3, Git, no network, and the variables of an agent session.

| Case | Result |
|---|---|
| `start`, `ask`, `check` and `selfcheck` in Full; `start` and `check` in Lite | Pass |
| Fresh clone, `ask` before `start` | Exit 1: `[Errno 2] No such file or directory: '.../.wayslate'` |
| Fresh clone with the context inside, `start . --yes --no-sync`, then `ask` | Cites the project. `git status` shows no new files |
| Fresh clone, `init-home`, then `ask` | Exit 0, but all six passages come from Wayslate's own skills and none from the project |
| Only the code repository cloned, then `start` | Creates a new, empty `<project>-context` |
| Both repositories cloned side by side, then `start` and `ask` | Finds and cites the existing context |
| A personal rule saved on the first machine | Missing on the new one. Present with `WAYSLATE_HOME` set to a copy of the home |
| `hooks install`, `hooks remove` and `gate approve` in an agent session | Refused |
| `hooks install --config .claude/settings.json --portable ./wayslate.pyz --dry-run` | Writes relative commands. `hooks run reload-start` prints the core rules with no home |

While the plan was applied, every case ran again with the same file and the same result. These cases are new:

| Case | Result |
|---|---|
| Only the code repository cloned, `start`, and then a clone of the real `<project>-context` | The clone fails: `start` already created that folder |
| A clone of the home on a machine without the folders of the first one, then `start` and `ask` | Pass. `start` names each missing folder in a warning, and the personal rule is there |
| The same, with `ask` before `start` | Exit 0, `Index: STALE`, and no passage from the project |
| Another login (`root`) in a container with no network and no Git, from shallow clones | `start` and `ask` pass, with and without the cloned home |

### Providers

Read in the official pages on 2026-12-24. **Nothing was run inside these products.**

| Product | Machine and repository | Python |
|---|---|---|
| [Claude Code in the cloud](https://code.claude.com/docs/en/cloud-environments) | A new virtual machine with the repository cloned. Your `~/.claude` files do not travel | 3.x, with pip and uv |
| [Codex Cloud](https://learn.chatgpt.com/docs/environments/cloud-environments) | A virtual machine per task, with the chosen repositories | Version not stated |
| [Jules](https://jules.google/docs/environment/) | A new virtual machine per task, with the repository cloned | 3.12.11 |
| [Copilot cloud agent](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/cloud-agent/customize-the-agent-environment) | A temporary environment with the repository checked out | Version not stated |
| [Claude chat](https://support.claude.com/en/articles/12111783-create-and-edit-files-with-claude) | An isolated container on every plan. No repository mentioned | Runs Python, version not stated |
| [ChatGPT data analysis](https://help.openai.com/en/articles/8437071-data-analysis-with-chatgpt) | A notebook that uses the session's files and cannot make web requests | Runs Python, version not stated |
| [Gemini app](https://support.google.com/gemini/answer/16176929) | Imports a repository to read. It cannot write to it | The page does not say that it runs code |

So providers differ. A cloud coding agent has a machine with the repository. A chat may have a sandbox without it, or none.

## Outside this plan

Program behavior found on the way. Each one needs its own issue and the owner's decision:

1. `ask` without a home prints a raw system error. It could say "Run `wayslate start .` first".
2. `check` reports `PASS (1 checks)` in a code repository that has no Wayslate context.
3. `start --yes` in a lone code clone creates an empty context without warning that another one may exist.
4. Nobody has recorded a run inside a real cloud agent or a chat sandbox. `tools/build_zipapp.py:6` names ChatGPT Code Interpreter as an example.

**Update for `0.25.0`:** items 1 to 3 are done. `ask` and `index` stop with the next step and create no empty home, `check` answers `NO_CONTEXT`, and `start` warns before it creates an empty context. Item 4 is still open: the header of `tools/build_zipapp.py` now names no product and says that nobody tried one, and the section about hooks in the cloud (C6) still waits for a real session.
