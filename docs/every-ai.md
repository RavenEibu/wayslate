# How your rules reach every AI

You approve a rule once. It then reaches each AI by one of four ways, and every AI that takes text has at least one of them.

| Way | For | What you run | When a rule changes or goes |
|---|---|---|---|
| **1. The file that it already reads** | Coding agents, editors and terminals | `wayslate sync --rules`, or `wayslate connect --all` | `rules add`, `rules remove` and `apply` update the file |
| **2. Any other file** | A program that Wayslate does not know | `wayslate sync --rules --to FILE` | The same |
| **3. The MCP server** | A client that connects to MCP servers | `wayslate connect`, or `wayslate mcp --install CLIENT` | The AI asks for the rules, so it gets the current ones |
| **4. A text that you paste or attach** | Web and phone chats, local models, a system prompt | `wayslate rules export` | Wayslate says that the copy is old, and you paste it again |

An AI reads its rules when a chat starts. After a change, open a new chat.

## 1 and 2. In a file

Wayslate writes one marked block and keeps the rest of the file as it was. It never creates files for a client that it does not find.

| Client | Your rules, in every project | How it was checked |
|---|---|---|
| Claude Code | `~/.claude/CLAUDE.md` | In the program, 2.1.358 |
| Codex | `~/.codex/AGENTS.md` | In the program, 0.180.0 |
| Gemini CLI | `~/.gemini/GEMINI.md` | In the program, 0.74.1 |
| GitHub Copilot CLI | `~/.copilot/copilot-instructions.md` | In the program, 1.0.129 |
| OpenCode | `~/.config/opencode/AGENTS.md` | In the program, 1.19.6 |
| Kilo Code (CLI) | `~/.config/kilo/AGENTS.md` | In the program, 7.11.3 |
| Crush | `~/.config/crush/CRUSH.md` | In the program, 1.2.1 |
| Qwen Code | `~/.qwen/QWEN.md` | In the program, 0.35.0 |
| pi | `~/.pi/agent/AGENTS.md` | In the program, 1.12.0 |
| Continue (CLI) | `~/.continue/rules/wayslate.md` | In the program, 1.5.47 |
| Cline (CLI) | `~/.agents/AGENTS.md` | In the program, 3.0.77 |
| Aider | The file that you name with `--to` and in `read:` of `~/.aider.conf.yml` | In the program, 0.86.2 |
| Antigravity | `~/.gemini/GEMINI.md` | Documentation |
| Amp | `~/.config/amp/AGENTS.md` | Documentation |
| Devin (Desktop and CLI) | `~/.devin/global_rules.md` | Documentation |
| Windsurf, before it became Devin Desktop | `~/.codeium/windsurf/memories/global_rules.md` | Documentation of that time |
| Factory Droid | `~/.factory/AGENTS.md` | Documentation |
| goose | `~/.config/goose/AGENTS.md`, or `%APPDATA%\Block\goose\config\AGENTS.md` on Windows | Documentation of the folder and of the file name |
| Junie | `~/.junie/AGENTS.md` | Documentation |
| Kiro | `~/.kiro/steering/AGENTS.md` | Documentation |
| Roo Code | `~/.roo/rules/wayslate.md` | Documentation |
| Warp | `~/.agents/AGENTS.md` | Documentation |
| Zed | `~/.config/zed/AGENTS.md`, or `%APPDATA%\Zed\AGENTS.md` on Windows | Documentation |

- **In the program** means that the real program ran on Linux on 30 December 2026 with a scripted model. The rule was in the text that the program sent. After `wayslate rules remove`, it was gone from the next request. [`tests/test_live_rules.py`](../tests/test_live_rules.py) repeats it.
- **Documentation** means that the maker's pages name this file, read in December 2026, and nobody ran the program for this table.
- Neither one says that a model obeys the rule. It says that the text arrives.

**In one project,** `AGENTS.md`, `CLAUDE.md` and `GEMINI.md` point to `AI_BOOTSTRAP.md`, and most of these clients read one of the three. `wayslate init --adapters all` adds files for Copilot, Cursor and Windsurf.

**Your client is not here?** If it reads a file, name that file:

```sh
wayslate sync --rules --to ~/my-agent/instructions.md            # and it stays up to date from now on
wayslate sync --rules --unsync --to ~/my-agent/instructions.md   # take it out again
```

It has to be a text file. Wayslate refuses a file inside its own home and a settings file such as `.json`, `.toml` or `.yml`.

Aider needs one line of yours, because its configuration says what it reads:

```sh
wayslate sync --rules --to ~/.aider.rules.md
echo 'read: [~/.aider.rules.md]' >> ~/.aider.conf.yml            # if you have no `read:` there yet
```

## 3. Through the MCP server

A client with the [Wayslate server](cli.md#run-wayslate-as-an-mcp-server-wayslate-mcp) calls `wayslate_rules_list` and gets the core rules, yours and the project's as they are at that moment. This is also the way for Claude Desktop, which has no rules file.

## 4. As a text

`wayslate rules export` prints one text: the core rules and then yours. Paste it into the custom instructions of a chat, the instructions of a project or a custom assistant, or the system prompt of a local model. You can also attach it as a file.

```sh
wayslate rules export                                       # the whole text
wayslate rules export --limit 1500 --for "ChatGPT"          # what fits there, and remember that you pasted it
wayslate rules export --workspace . --output rules.txt      # with the rules of this project, as a file to attach
```

Look up the limit of the place, because it changes with the product and the plan. When your rules do not fit, the newest ones stay, and both the text and the command say so. No text is sent anywhere: you paste it, and that chat's company then has it.

A script needs no copy at all. It can ask for the text each time, so it is always current: `some-program --system "$(wayslate rules export)"`.

## Is a copy old?

Each copy has a stamp, such as `rules-1a2b3c4d`, which changes when a rule does.

- **`wayslate rules copies`** lists the copies in files and in chats, and says which are old. `--json` is for scripts, and the exit code is 1 when one is old.
- **`wayslate doctor --home`** says it too, and the session-start hook does for the files, for instance after you edited `rules/user.md` by hand.
- **A copy that somebody edited** inside the marked block is never replaced, so it can keep a retired rule. The message says what to do: delete the block, with its first and last line, and run `wayslate sync --rules`.
- **Ask any AI:** "Which Wayslate rules stamp do you have?" Compare it with `wayslate rules copies`.
- **A chat with a pasted text and the MCP server** compares the two stamps, follows the server and is told to say that its text is old.

`wayslate rules remove "RULE" --global` retires a rule. It asks first, shows the whole rule, updates the files and names the places where you have to paste again. To bring it back, use `rules add`.

## Known limits

- **A pasted text cannot update itself.** No chat product that we found lets another program write its instructions. Wayslate tells you what to paste again.
- **Cursor has no documented file for the rules of every project.** Its help mentions `~/.cursor/rules` and does not say that it loads them. Use the MCP server, a project's `.cursor/rules/wayslate.mdc`, or paste the text in Cursor's settings.
- **ChatGPT and other web chats cannot call your Wayslate server yet.** They ask for a public address with OAuth, no sign-in, or a tunnel of their own. The server has a token instead, and should not be public without one.
- **Skills go to fewer clients than rules.** The clients with a skills folder are in the [table of providers](cli.md#attach-wayslate-to-a-project-repository). The others get skills through the MCP server or as text.
- **A model can still miss a rule,** above all a small one or in a long chat. For what must never happen, use the [hooks and guards](cli.md#team-safeguards).
