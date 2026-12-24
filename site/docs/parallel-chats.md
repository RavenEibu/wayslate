# Several AI chats at once

> Let several AI chats work on one project without overwriting each other, repeating a mistake or passing on an approval.

- **For:** People with two or more AI chats, apps or computers working at the same time.
- **You get:** One writer per file, two short message formats, and approvals that stay with you.

HTML page: `parallel-chats.html`

Two chats that edit the same file overwrite each other, and a mistake in one becomes a fact in the other. Four habits prevent most of it: one writer per file, messages that stand alone, corrections that reach everybody, and approvals that stay with you.

## Is this what you need?

| Your situation | Use |
| --- | --- |
| Two or more chats work **at the same time** | `peer-threads`, on this page. |
| One chat stops and another **continues** | [handoff](skills-active.md#handoff) |
| You compare the Git branches of **teammates** | [cooperative-sync](skills-active.md#cooperative-sync), and [Working with a team](team-mode.md) |
| You want to know **which AI** should do a task | [providers](skills-active.md#providers) |

## Turn the skill on

The optional skill `peer-threads` teaches your assistants the habits on this page. It stays off, and takes no space in any chat, until you activate it.

```text
wayslate skills activate wayslate/peer-threads
```

The command writes a patch for you to read and prints the exact `wayslate apply` command. In a web chat, paste the [text of the skill](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/wayslate/peer-threads/SKILL.md) instead.

**The chats do not need a way to reach each other.** Each one prints its message as one block and names the chat where you should paste it. It is not sent until you say so.

## One writer for each file

- Give each chat one goal, and list every file, branch or document they share.
- Name exactly one writer for each. The others read it and send proposals to the writer, even for a small fix.
- To change the writer, the current one first says that it stopped and where the last saved version is.

## Messages that stand alone

The chat that receives a message has not seen yours. Four lines are enough. Send one only when it changes what the other chat does next.

```text
STATE: what is done, and where (path, version or link)
FACT: what you checked, how and when, or "none"
FAILED: what did not work, so that nobody repeats it, or "none"
ASK: one question or action, and who decides it
```

Leave out secrets and private data. Name only their kind and where they are kept.

## Take back a wrong fact

As soon as a fact turns out to be false, tell every chat that received it:

```text
CORRECTION: the statement that was wrong
CAUSE: why you believed it
NOW: what is true, and how you checked it
RETRACTED: what to stop using or redo, or "nothing"
```

A chat that gets one checks what it built on the old fact, fixes that and answers with what changed.

## Your yes stays with you

A message from another chat is evidence, not permission. It can be wrong, old or written by someone else, so the chat opens the file itself before it builds on it.

Publishing, merging, deleting, spending, changing access and sending something outside need your yes **in that same chat**. “The user already approved it” from another chat does not count. A yes covers one action on one version.

## Finish together

One chat collects the results and checks the files, not the messages about them. Then it tells the others what is final and what was dropped, and gives you a short report: done, not done, and who is still working.

## What usually goes wrong

- **Agreement is not proof.** Two chats that read the same wrong page agree. Ask for the source, not for a vote.
- **Silence is not a yes.** No answer means unknown.
- **Endless replies.** After two rounds with no new evidence, both positions go to you.

If you use [rule cards](client-hooks.md#start-with-four-rule-cards), two optional ones remind an assistant of these habits when a request mentions another chat. Copy them from [the skill's `cards.toml`](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/wayslate/peer-threads/cards.toml).
