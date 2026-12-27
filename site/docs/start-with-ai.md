# Get started in a chat

> Give your AI a folder for project rules, decisions and next steps. You can pick up the work in a different chat without copying the conversation.

- **For:** People who use AI in a chat and do not want a terminal.
- **You get:** A folder with five items that any AI can continue from.
- **You need:** A chat that can open links, and a place to save files.

HTML page: `start-with-ai.html`

New to AI tools? Read [New to AI? Start here](new-to-wayslate.md) first. It explains what to expect and how rules and skills work. Already have a workspace? [Verify an answer](first-answer.md), [find a skill](skills-active.md), [connect an editor](mcp-integration.md) or [troubleshoot a problem](troubleshooting.md).

**What to expect on Day 1**

Setup gives you structure and safety rules. The assistant does not know your habits yet, so correct it as you would in any chat. Each correction you approve is saved as a rule, and the next chat starts with it.

## 1. Paste the setup prompt

This is Wayslate **without commands**, with nothing to install. Copy the **Full Web prompt** into a chat that can open its three public links. They point to Wayslate’s instructions, rules and list of skills, at most 32,000 bytes (about 8,000 tokens) in total. The guides for storage and for the per-turn loop open later, only if your request needs them.

```text
Read these Wayslate files and set up my workspace (ask me for the topic and where I want to store it if I did not specify them):
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.27.0/START_WITH_AI.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.27.0/core/CORE_RULES.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.27.0/SKILLS_INDEX.md
```

**If your assistant cannot open a link,** download the files in the prompt and attach them. Ask it to list which ones it read before it proposes changes. A chat with file uploads alone can draft edits, and you save them in your folder.

**Small context window or no links at all?** Copy the [Lite Web prompt](https://github.com/RavenEibu/wayslate/blob/main/START_WITH_AI.md#lite-web-prompt) instead. It is one short text of at most 2,500 bytes, with the same nine rules and the same automatic skills. It needs no other file.

## 2. Choose where to save your work

Tell the assistant your project’s name and where to keep the files. Give it access to that folder or share the files manually. If it can’t write to the folder, save the suggested changes yourself.

## 3. Check your workspace

Look for these five items in your folder. Depending on your storage, they may be files, pages or folders.

- `AI_BOOTSTRAP` tells the next assistant where to begin.
- `CONTEXT` is where we left off: decisions, open questions and the next step.
- `RULES` is how you always want the assistant to work.
- `SKILLS` is how to repeat a task step by step.
- `PROPOSALS` holds drafts waiting for your yes or no.

Open `RULES` and `CONTEXT` yourself. They should talk about *your* topic in your language. If you see empty headings or placeholders, say: “Fill these in for my project and show me the result.”

## Teach it your first rule

Work as usual until something is not how you like it. Then turn the correction into a rule:

```text
Save this as a rule in RULES: keep answers under ten lines unless I ask for more. Show me the exact line you saved.
```

Open a new chat, use the resume prompt below and ask a question. The answer should be short without you asking again.

## 4. Resume in a new chat

Share the same workspace with the assistant you choose. Try asking it to pick up the project.

```text
Read AI_BOOTSTRAP in my project folder and follow its instructions. What did we decide last time, and what should we do next?
```

If your app has project or custom instructions, save the first sentence there once. Then every new chat reads the file without being asked.

**Can your chat stop in the middle,** for example on a free plan? Add the [`[LOG]` rule](https://github.com/RavenEibu/wayslate/blob/main/START_WITH_AI.md#log-line) to your `RULES`. A chat that is cut off then leaves one line that says what was under way, and you can paste it into the next one.

## Test a handoff without sharing your chat

Try this with an empty rehearsal folder. The first assistant should put the date and open task in `CONTEXT`. They belong to this project only.

```text
We chose Friday for the lanternfish rehearsal. We still need a room. Record both facts in CONTEXT. Show me the saved text or give me the exact edit to save.
```

Open the saved item yourself. Then start a fresh chat with access to the folder and use the resume prompt above. Expect “Friday” and “choose a room”. If it invents a venue, ask it to quote the supporting line. If it cannot find Friday, check the folder and revision before copying more conversation.

For a reproducible test with local files, try [the same handoff with citations](first-answer.md). To choose a procedure, browse the [skill examples](skills-active.md).

## Growing to multiple tasks and teammates

- Keep separate notes for each task and link the active ones from `CONTEXT`.
- Keep personal notes separate from shared files. Ask your team to review changes to shared rules before adopting them. See the [team guide](team-mode.md).

## Optional tools

You can stay without commands forever. If you want offline search and automatic checks, continue **with commands**: add the [command-line tools](quickstart.md), the portable `wayslate.pyz` file or an [MCP client](mcp-integration.md) to the **same folder**. `wayslate start` keeps your `CONTEXT.md` as the only state file and does not rewrite your rules or skills. The tools read Markdown files, so export Google Docs or Notion pages first.

- **Level 2 (the command line, in Lite or Full size):** Add offline search with citations that keeps itself up to date (`wayslate ask`), rules from the terminal (`wayslate rules add`), secret checks on what you save, and 36 active skills + 102 catalog skills.
- **Level 3 (Teams and operators):** Add one branch per person, review before shared rules change, privacy checks on exports and automatic safety tests.
