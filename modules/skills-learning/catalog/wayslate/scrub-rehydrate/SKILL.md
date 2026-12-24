---
name: scrub-rehydrate
description: "Send a cloud AI a private document with local placeholders, a scan and a human yes, then restore it locally. Use to redact or anonymize."
license: Apache-2.0
---

# Scrub locally, reason in the cloud, rehydrate locally

Get a cloud model's reasoning on a private document without giving it the identities. It adds a reversible round trip to `privacy-gate` (checks before sharing) and `local-model-run` (running the local model).

Core invariants: `PLACEHOLDERS != ANONYMOUS`; `CLEAN_SCAN != SAFE_TO_SEND`; `LOCAL_MODEL = FINDER, NOT GATE`; `NO_HUMAN_YES -> NOTHING_LEAVES`.

**Say this first:** it lowers exposure. It is not legal advice, and it does not certify HIPAA, GDPR, privilege or any other compliance.

**Who runs it:** phases 1, 2, 3 and 5 belong to the person, or to an agent whose model runs on this device. If you are a cloud model, never open, list, search or ask for the case folder. Give the person these steps and wait for the cleared file.

## Phases

1. **Classify.** Confirm that even a de-identified version may leave: contract, professional duty, consent, and the provider's retention and training terms. If the answer is no or unknown, stop and keep the whole task local. Otherwise create a `LOCAL_ONLY` case folder with owner-only access, outside Git, synced folders and any folder a cloud client has open. Save the source there as plain UTF-8 text under a neutral name, `source.md`.
2. **Scrub locally with reversible placeholders.** With the network off, ask the local model to *list* the exact strings that identify a person, organization, place, account, case or machine, in chunks it can finish. It never rewrites the document. The person completes the list and saves it as `case.toml`:
   ```toml
   [placeholders]
   "[PARTY_1]" = "<full name>"
   "[PARTY_1_SHORT]" = "<surname alone>"
   [controls.audience.cloud]
   deny_terms = ["<full name>", "<surname alone>", "<any other form>"]  # every value above; 3 to 64 characters, at most 200
   ```
   Each placeholder stands for one exact string and keeps its role, such as `[CASE_A]` or `[CLINICIAN_1]`. Build `scrubbed.md` by exact find and replace, longest value first, never with a model.
3. **Check, then ask the person.** Run these in the case folder:
   ```bash
   wayslate rules review-draft --file source.md --audience cloud --project case.toml    # must exit 1 and count forbidden terms: the list is loaded
   wayslate rules review-draft --file scrubbed.md --audience cloud --project case.toml  # must exit 0
   wayslate rules scan-output --identifiers --text scrubbed.md --audience cloud --project case.toml  # must exit 0
   ```
   - **What they prove:** no listed term, card number, private key, well-known token, password next to its name, email, IP address, numeric date or long number was found. They cannot find an unlisted name, a street address or a date in words.
   - **Quasi-identifiers:** a rare diagnosis or event + exact date + city + amount can identify someone with no name. Use a year or "day 12", a region and a range. Ask: "Would someone who knows this case recognize it?"
   - **Human review is mandatory:** the person reads all of `scrubbed.md` and says yes to that exact file. Any later edit repeats this phase.
4. **Hand off to the cloud.** Send only `scrubbed.md`, in a new conversation, with: "Keep every `[LABEL_N]` exactly as written. Do not guess who or what it is. Ask if a fact is missing." New facts and answers go through phases 2 and 3 first.
5. **Rehydrate locally and clean up.** Save the answer as `reply.md`. Stop if it holds a placeholder that is not in `case.toml` or that was reworded. Restore the values by exact find and replace, with no model, and check the claims against the source. The result is as private as the source, so never paste it back. Then delete `case.toml` and the drafts, or lock them if you must keep records. Snapshots, backups and local chat logs may hold copies.

## Known traps

- **Local models miss values and repeat them** while explaining what they redacted. "All clear" from a model is not evidence.
- **A list in the wrong place leaks:** `rules/controls.toml` and `CONTEXT.toml` live in Git, so real names go only in `case.toml`.
- **Reports leak too:** `scan-output` prints a plain hash of each listed term, and a name can be guessed from it. Tell a cloud agent only "passed" or "failed".
- **Text the scan cannot see:** comments, tracked changes, metadata, images, and a name split across two lines. List each distinctive word alone as well.

## Do not

- Let a cloud model build the list, see the map, or compare `scrubbed.md` with the source.
- Call the result anonymous, compliant or safe, or save real values in lessons, handoffs, `CONTEXT` or commits.
- Reuse placeholders across cases, which lets someone link them. Report in the human's language (`wayslate lang`).
