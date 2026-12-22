# Get started in a chat

> Give your AI a folder for project rules, decisions and next steps. You can pick up the work in a different chat without copying the conversation.

HTML page: `start-with-ai.html`

New to AI tools? Read [New to AI? Start here](new-to-wayslate.md) first to see what to expect from Day 1 to Month 1 and how Rules and Skills work. Already have a workspace? [Verify an answer](first-answer.md), [find a skill](skills-active.md), [connect an editor](mcp-integration.md) or [troubleshoot a problem](troubleshooting.md).

**What to expect on Day 1**

Your first setup creates the structure and universal safety guardrails, not your personal habits yet. Correct the assistant normally during your first sessions; every confirmed preference or repeated routine makes the next chat more tailored and automatic.

## 1. Paste the setup prompt

Choose a chat that can open the five public links below. They point to Wayslate’s instructions and list of skills. You can start without installing anything.

If your assistant cannot open a link, download the files in the prompt and attach them. Ask it to list which ones it actually read before it proposes changes. A chat with file uploads alone can draft edits. You still need to save them in your folder.

## 2. Choose where to save your work

Tell the assistant your project’s name and where to keep the files. Give it access to that folder or share the files manually. If it can’t write to the folder, save the suggested changes yourself.

## 3. Check your workspace

Look for these five items in your folder. Depending on your storage, they may be files, pages or folders.

- `AI_BOOTSTRAP` tells the next assistant where to begin.
- `RULES` holds the preferences you’ve approved.
- `CONTEXT` records decisions, open questions and next steps.
- `SKILLS` describes how to repeat a task.
- `PROPOSALS` keeps suggested changes for your review.

## 4. Resume in a new chat

Share the same workspace with the assistant you choose. Try asking it to pick up the project.

```text
Read AI_BOOTSTRAP in my project folder and follow its instructions. What did we decide last time, and what should we do next?
```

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

For offline search and checks, use the [command-line tools](quickstart.md), the portable `wayslate.pyz` file or an MCP client with the same workspace.

- **Level 2 (CLI):** Run `wayslate start` to add local offline search (`wayslate ask`), secret scanning on lessons (`wayslate learn`), and 36 active skills + 100 catalog skills.
- **Level 3 (Power & Teams):** Enable deterministic `CONTEXT.toml` routing, cooperative Git branches, privacy projection, and 8 replay invariants.
