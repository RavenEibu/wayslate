# New to AI? How Wayslate grows with you

> What to expect on Day 1 and later, the three pieces to remember, what always waits for your yes, and everyday phrases for any AI.

- **For:** Anyone new to AI tools or new to Wayslate. No technical knowledge needed.
- **You get:** A clear picture of what Wayslate does, and phrases you can use today.
- **You need:** About five minutes.

HTML page: `new-to-wayslate.html`

**Pick your starting point**

- **Never used AI tools before?** Read this page first. It takes about five minutes and needs no technical knowledge.
- **Ready to try it in a chat, with nothing to install?** Go to [Get started in a chat](start-with-ai.md).
- **Using a terminal, a code editor or a shared team repository?** Go to [CLI quickstart](quickstart.md) or [Working with a team](team-mode.md).

## The idea in one minute

A new AI chat usually starts from zero. It does not know what you decided yesterday or how you like things done, and what one app remembers stays inside that app.

Wayslate keeps that knowledge in a few files in **your own folder**. Any assistant you give access to that folder can read them before it starts. You can change chats, apps or AI companies and carry on from the same place.

When we say that Wayslate **learns**, we mean that it saves short lines of text you approved. It does not train an AI model, and you can delete any line.

## What to expect: Day 1 is the foundation, not the finished assistant

Wayslate is **not** a magic app that already knows how you work. On Day 1 you get a tidy folder, safety rules and a place to record where you left off. The assistant does not know your style or your routines yet, so you will still correct it, like in any chat.

The difference is what happens to each correction:

| Moment | Ordinary chat | With Wayslate |
| --- | --- | --- |
| **You say** | “Give me a hint before the answer.” | “Give me a hint before the answer.” |
| **Right now** | It gives you a hint. | It gives you a hint, then asks: “Save this as a rule: always give one hint before the full answer? Save, tweak or skip?” |
| **Next week, in a new chat** | You explain it again. | It reads your rule and starts with a hint. |
| **In a different AI app** | You explain it again. | Same folder, same rule, same behavior. |

One saved correction is a small win. The payoff comes from adding them up:

| Stage | What it feels like | What changed in your folder |
| --- | --- | --- |
| **Day 1** | You explain what you want and correct mistakes, like in any chat. | Safety rules are in place and today’s decisions are in `CONTEXT`. You can answer three optional questions for a head start. |
| **Week 1** | New chats pick up where you left off. No pasting old conversations. | Your first approved preferences are in `RULES`, ready for any assistant. |
| **Month 1** | You ask for a result (“close March expenses”) and the assistant follows your checklist. | Tasks you repeat have become `SKILLS` you approved. You decide, it does the steps. |

## Three pieces and a waiting room

It works the same in Google Drive, Notion, a folder on your computer or a code repository. There are three pieces to remember, plus a place where drafts wait for you:

| Piece | In plain words | When it changes | Examples |
| --- | --- | --- | --- |
| **Context** (`CONTEXT`) | *“Where we left off”*: the goal, what was decided, what is open and the next step. | By itself after real progress. Simple questions leave it alone. | “Hall booked for Friday. Next: choose a caterer.” |
| **Rules** (`RULES`) | *“How I always want you to work”*: preferences and limits for every chat. | Only when you say yes. | “Use metric units.” “Never edit the original spreadsheet.” |
| **Skills** (`SKILLS`) | *“How to repeat a task step by step”*: recipes used only when that task comes up. | Only when you say yes. The assistant offers one when you repeat a task. | “Monthly budget check”, “Scale a baking recipe”. |
| **Proposals** (`PROPOSALS`) | *“Drafts waiting for your yes or no”*: suggested changes to files that matter. | Whenever something needs your decision. | “Move 40 from travel to food?” |

**Rule or skill?** If it applies to *every* conversation (“keep replies short”), it is a **rule**. If it is a recipe for *one kind of job* (“how we check the monthly statement”), it is a **skill**.

You will also see a file called `AI_BOOTSTRAP`. It is the front door: it tells any assistant what to read first. You rarely need to open it.

## What runs on its own vs. what always waits for you

The assistant takes the initiative **during your chats**. Nothing runs in the background after you close them.

| Automatic, during your chat | Always waits for your “yes” |
| --- | --- |
| Reading your rules and context when a chat starts. | Adding, changing or deleting a rule. |
| Replying in your language, in everyday words. | Creating, changing or retiring a skill. |
| Updating `CONTEXT` after a decision or a finished step. | Editing your live documents, spreadsheets or code. |
| Noticing a correction or a repeated task and drafting a short proposal. | Changing anything shared with other people. |

Some chats cannot write to your folder. In that case the assistant gives you the exact text to copy and save yourself.

## How to talk to your assistant (everyday phrases)

There are no commands to memorize. Short phrases in your own words are enough, in any language:

| You say | What should happen |
| --- | --- |
| “Check where we left off.” | It reads `CONTEXT` and tells you the last decision and the next step. |
| “Save this as a rule.” | It shows you one short line, saves it after your yes and shows you the result. |
| “Turn this into a skill.” | It drafts the steps and the final check for you to approve. |
| “Audit this before we ship.” | It looks for broken promises and shows the evidence. It changes nothing. |
| “Which rules and skills are active?” | It lists them in plain language. |

For a more complete result, copy one of these and change the details:

```text
Save this as a rule in RULES: always give me one short hint before showing the full answer, and show me the exact line you saved.
```

```text
We do this monthly check the same way every time. Draft a short reusable skill for SKILLS with the steps and checks, and let me approve it before saving.
```

```text
That is wrong because we only use metric measurements here. Fix this answer and propose one short rule so it does not happen again.
```

```text
Summarize the active rules in RULES, the saved skills in SKILLS, and the current next step in CONTEXT in plain language.
```

```text
Run our monthly budget check skill on the March statement and list anything that needs my decision one item at a time.
```

```text
Audit this event plan before we send it. Do not change anything. List each promise it makes, whether it holds, and the evidence.
```

```text
Read AI_BOOTSTRAP in my project folder and follow its instructions. Tell me where we left off and the next step.
```

```text
Update CONTEXT with what we decided today. If we hit any preference or repeated routine worth saving, show them in one short list so I can say save, tweak, or skip.
```

```text
Explain that in plain everyday words without technical jargon.
```

## When it forgets or gets it wrong

Rules guide an assistant. They do not control it, and long chats can lose track of them. Three habits help:

- Say *“Check RULES and try again.”*
- Ask it to *“show me the line you saved”*. If it cannot show it, assume it was not saved.
- Start a fresh chat when the current one gets long. Your folder carries the memory, so you lose nothing that was saved.

## Fast learning without tedium

Teaching your workspace should take seconds:

- **An optional one-minute head start:** after setup, tell the assistant how short or detailed you like answers, what it must never edit without asking, and one task you repeat often. In a shared team workspace, your personal style stays in your private space.
- **One-word decisions:** it writes the exact draft in the chat. You reply *save*, *tweak* or *skip*.
- **One list at the end:** small lessons wait until the task is done and arrive together. Waiting delays the draft. It never skips your approval.

## When you want more

What this page describes needs only a chat and a folder. If you want more later, there are two separate choices. All of them use the same files, so you can change your mind:

- **Size:** **Lite** is four short files for one person or a small model. **Full** is for several projects and teams.
- **How you run it:** **without commands**, in a chat, as on this page; or **with commands**, if your AI can run them where your files are. Then use the **portable** file `wayslate.pyz`, with nothing to install, or the **installed** command.

[Compare the options](quickstart.md#choose-a-size-and-a-way-to-run-it).

Chat and folder are enough for everyday use. If you later want offline search with citations or automatic checks, the optional command-line tools work on the **same folder**. Your `CONTEXT`, rules, skills and proposals stay where they are. See [CLI quickstart](quickstart.md), or [how lessons become rules](learning.md) for the full picture.
