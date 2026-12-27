# Private documents and a cloud AI

> Get a cloud AI's help with a private document without giving it the names. Five phases, three checks and a person who says yes.

- **For:** People who work with legal, health, HR or financial documents.
- **You get:** A cleaned copy that you checked and approved, and an answer with the real names restored on your device.
- **You need:** Permission to share even a cleaned copy, and a terminal.

HTML page: `private-documents.html`

**What this does, and what it does not do**

It lowers how much a cloud AI learns about the people in a document. It does not make the text anonymous. It is not legal advice, and it does not certify HIPAA, GDPR, professional secrecy or any other requirement. A clean check is not permission to send.

## Is it right for this document?

Answer these first. If an answer is no, or you do not know, stop and keep the whole task on your device.

- **May even a cleaned copy leave?** Look at the contract, your professional duty and the person's consent.
- **Do you accept how the provider stores and uses what you send?** Check its terms on retention and training.
- **Can you remove every detail that would let someone recognize the case?** A rare diagnosis, an exact date, a city and an amount can identify a person together.

## Turn the skill on

The procedure is an optional skill named `scrub-rehydrate`. It stays off, and takes no space in any chat, until you activate it.

```text
wayslate skills activate wayslate/scrub-rehydrate
```

The command writes a patch for you to read and prints the exact `wayslate apply` command. Nothing changes before you run that one. You can also follow this page by hand.

## The five phases

1. **Decide, and make a case folder.** Create it on your device, readable only by you, outside Git, synced folders and any folder that a cloud AI has open. Save the document there as plain text, `source.md`.
1. **Replace the names on your device.** With the network off, a local model can *list* the exact words that identify a person, a place, an account or a case. You complete the list. Plain find and replace, longest value first, makes `scrubbed.md`. The model never rewrites the document.
1. **Check, read, say yes.** Run the three checks below, read the whole copy and approve that exact file. If you edit it later, repeat this phase.
1. **Ask the cloud AI.** Send only `scrubbed.md`, in a new chat, with the instruction below. New facts and later answers go through phases 2 and 3 first.
1. **Put the names back.** Save the answer as `reply.md`. Stop if a label was reworded or is not in your list. Restore the values with find and replace, compare the claims with the source, and never paste the result back into the cloud. Then delete the list and the drafts, or lock them if you must keep records.

```text
Keep every [LABEL_N] exactly as written. Do not guess who or what it is. Ask if a fact is missing.
```

## The list of names

One file, `case.toml`, holds the labels and the words to look for. Give each label one exact value, and list every form: the full name, the surname alone, an initial, a nickname.

```text
[placeholders]
"[PARTY_1]" = "Jordan Rivera"
"[PARTY_1_SHORT]" = "Rivera"

[controls.audience.cloud]
deny_terms = ["Jordan Rivera", "Rivera"]
```

Keep this file in the case folder. Never put real names in `rules/controls.toml` or `CONTEXT.toml`, because those files live in Git. Use new labels for every case, so that nobody can link two of them.

## The three checks

```text
wayslate rules review-draft --file source.md --audience cloud --project case.toml
wayslate rules review-draft --file scrubbed.md --audience cloud --project case.toml
wayslate rules scan-output --identifiers --text scrubbed.md --audience cloud --project case.toml
```

| Check | Must end with | What it proves |
| --- | --- | --- |
| **1. The original** | Exit code 1 and a count of forbidden terms | Your list is loaded, because the check finds the names in the original. A card or password alone also gives exit code 1. |
| **2. The copy** | Exit code 0 | None of the listed names, card numbers or secrets it knows is left. |
| **3. Other identifiers** | Exit code 0 | Again none of those names, and no email, IP address, numeric date, long number, private key, well-known token, address with a password or password next to its name. |

**Exit code 2 means that the check could not run,** for example because a file name was wrong or no control defines that audience. It is never a clean result. In most shells, `echo $?` right after a command shows its exit code.

## What the checks cannot see

- A name you did not list, a street address, or a date written in words.
- A password in the middle of a sentence.
- A name split across two lines. List each distinctive word alone as well.
- Comments, tracked changes, metadata and images. Work from plain text.

That is why a person reads the whole copy. A model that says “all clear” is not evidence: local models miss names, and they can repeat one while they explain what they removed.

## Who does what

| Who | Does | Never does |
| --- | --- | --- |
| **You** | Decide, complete the list, read the copy and say yes. | Skip the reading because the checks passed. |
| **The local model** | Suggests words for the list. | Rewrites the document or decides that it is clean. |
| **Plain code** | Replaces, checks and restores. | Judges whether someone could recognize the case. |
| **The cloud AI** | Works on the cleaned copy. | Opens the case folder, the list or the original. |

## Before you share or commit anything else

- **Commits.** With `scan_output = true` in your [controls](configuration.md#4-model-controls-and-commit_format) and the [product guard's Git hooks](https://github.com/RavenEibu/wayslate/tree/main/modules/product-guard), a commit stops when it adds one of your terms, a card number, a private key, a well-known token, or a password or key written next to its name.
- **Replies.** The [draft review hook](client-hooks.md) holds a reply with the same kinds of data, at most once per turn.
- **Reports.** `scan-output` prints a fingerprint of each listed term, and a name can be guessed from it. Tell a cloud AI only “passed” or “failed”.
- **Leftovers.** Snapshots, backups and the logs of your local chat may hold copies of the original.

These checks fail closed: if one cannot read its input, it says so and does not pass. [What each check finds and misses](gates.md#before-something-leaves-your-computer). The complete text of the skill is [in the repository](https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/wayslate/scrub-rehydrate/SKILL.md).
