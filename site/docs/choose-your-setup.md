# Choose your setup

> Six common ways to use AI, the parts of Wayslate that fit each one, and the first step to take.

- **For:** People who already use AI, or are about to, and want to know which parts they need.
- **You get:** One row that matches how you work, and where to begin.

HTML page: `choose-your-setup.html`

Every setup uses the same files. You can start with one, add another later and keep everything you saved.

## Find your row

| How you use AI | Good for | Parts of Wayslate | First step |
| --- | --- | --- | --- |
| **One AI in a web chat** | The quickest start, with nothing to install and no special computer. | The setup prompt and a folder. | [Paste one prompt](start-with-ai.md) |
| **One small local model**<br>About 4B to 9B | Notes, questions about your files and guided tasks, with nothing sent to a cloud. | The Lite size, rule cards, hooks, and checks that run outside the model. | `wayslate start DIR --profile lite` |
| **One larger local model**<br>About 27B to 35B | Everyday offline work on bigger projects. | The Full size, cited search, hooks and your own controls. | `wayslate start DIR` |
| **A local model and a cloud AI** | Private documents: legal, health, HR, finance. | The optional skill `scrub-rehydrate`, the outgoing checks and your own review. | [Read the five phases](private-documents.md) |
| **Several AI chats at the same time** | Two or more chats, apps or computers on one project. | The optional skill `peer-threads`. | [Name one writer per file](parallel-chats.md) |
| **Cheap first, stronger when needed** | Saving money, quota, memory or energy. | Core rule 9, and the skills `local-model-run` and `providers`. | [Sort your tasks](choose-your-setup.md#cheap-first-stronger-when-needed) |

The letter B stands for billions of parameters, the usual measure of a model's size. A team adds shared rules and a review step to any of these rows: see [a team or a company](choose-your-setup.md#a-team-or-a-company).

## One AI in a web chat

You paste a prompt, the assistant reads three public files and then creates five items in a folder you choose. A chat has no commands, so no check runs by itself. The rules guide the assistant, and you look at the result.

- **Start here:** [Get started in a chat](start-with-ai.md).
- **The chat cannot open links, or its window is small?** Use the [Lite Web prompt](https://github.com/RavenEibu/wayslate/blob/main/START_WITH_AI.md#lite-portable), one short text with the same nine rules.
- **You use a cloud AI from a terminal or an editor?** Then you can have the commands too. Take the Full size and [connect your client](client-hooks.md).

## One small local model

Small models lose track of long instructions and fill gaps with guesses. The Lite size keeps the first read to about 1,500 bytes. Then let code do the checking, because it does not depend on what the model remembers.

- **Start here:** [Local and small models](local-models.md). It has the results of our tests and seven ways to help.
- **The smallest size we recommend is about 4B.** A model of about 1B failed most of our cases.

## One larger local model

The larger models we tested followed the written rules without extra help. Use the Full size: it adds several projects, cited search with more evidence per question, and team files when you ask for them.

- **Start here:** [CLI quickstart](quickstart.md).
- **Check that it fits.** The first read of a new Full workspace needs a window of about 18,400 tokens or more. [Declare your window](configuration.md#4-model-controls-and-commit_format), and `wayslate doctor` tells you.
- **For long files,** [read one section at a time](gen11-compiler.md#2-deterministic-markdown-slicing-wayslate-slice).

## A local model and a cloud AI

The local model helps you list the names in a document. Plain code replaces them with labels such as `[PARTY_1]`, three checks look for what was left, and you say yes before anything leaves. The cloud AI works on the cleaned copy, and you put the real names back on your device.

This lowers exposure. It does not make a text anonymous, and it does not certify HIPAA, GDPR or any other requirement.

- **Start here:** [Private documents and a cloud AI](private-documents.md).

## Several AI chats at the same time

Two chats that edit the same file overwrite each other, and a mistake in one becomes a fact in the other. Give each file one writer, send short messages that stand alone, and keep approvals to yourself.

- **Start here:** [Several AI chats at once](parallel-chats.md).
- **One chat stops and another continues?** That is a handoff. Ask for the [handoff](skills-active.md#handoff) skill instead.

## Cheap first, stronger when needed

Core rule 9 says it in one line: use the lowest layer and model that can do the job, and ask before you move to a more expensive one.

1. **Let code do what code can do.** Counting, comparing, searching and checking formats need no model. `wayslate check`, `wayslate ask` and your own tests are free to repeat.
1. **Give a small model short, clear tasks.** Sorting, extracting and small edits with a test at the end work best.
1. **Move up when a check fails,** not when an answer only sounds weak. Allow one repair attempt, go back to the best version, and then use a stronger model.
1. **You decide about the cost.** The assistant asks before it uses a more expensive model.
1. **Write down what worked.** `wayslate route-log summary --days 14` compares the results you logged, so the next choice rests on them.

The skill [providers](skills-active.md#providers) matches kinds of task to model tiers, [local-model-run](skills-active.md#local-model-run) covers small models, and [the five layers of work](execution-modes.md#five-execution-layers) explain the idea. For scripts, [`wayslate plan`](cli-reference.md) picks the layer from files that describe your policy and your task.

## A team or a company

Everyone keeps the AI they like. The team shares one set of rules and one record per task, each person works on their own branch, and a person approves what changes for everybody.

- **Start here:** [Working with a team](team-mode.md).
- **Deciding for an organization?** [Wayslate for companies](../enterprise.html) covers data, licensing and what to check before a pilot.

## Two choices that fit any setup

Whatever your row, you also choose a **size** (Lite or Full) and a **way to run it** (in a chat, portable or installed). [One table compares them](quickstart.md#choose-a-size-and-a-way-to-run-it), and you can change your mind later.

**Still not sure?** Start with one AI in a web chat. It takes a few minutes, and the same folder works with everything else on this page.
