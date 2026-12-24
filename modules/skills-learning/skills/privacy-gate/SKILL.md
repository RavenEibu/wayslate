---
name: privacy-gate
description: Check for secrets and private data before anything leaves this machine. Scan diffs, commit messages and drafts, and project structured records without breaking their references. Use before committing, pushing, sharing or publishing, or for "check privacy" or "sanitize this".
---

# Privacy gate

Block protected values and private markers before data reaches Git, external providers, or public text without corrupting the provenance required to verify claims.

**In your reply, name the kind and never the value**, also when you explain why: "I removed one access token, one internal address and one email". The person already has the original.

Core invariants: `PRIVATE != SECRET`; `PRIVACY_REDACTION != PROVENANCE_CORRUPTION`; `PRESERVE_IDENTITY != EXPOSE_EVERYTHING`; fail closed before persistence.

**No tools in this chat?** Say so in one line, work from what the user pasted, and give the exact command for anything that must be run or looked up. Report a result only after you saw its output.

**A cloud model must reason over a private document, and the answer must come back with the real values?** Use the optional `scrub-rehydrate` skill (`wayslate skills activate wayslate/scrub-rehydrate`).

## Steps

1. **Compute the union of protected registries** across all combined sources (work, personal, environment, credentials) before formatting or rendering. Never validate one source context in isolation when outputs combine multiple inputs.
2. **Apply typed privacy projection** by field role instead of blind global substring replacement (run `wayslate privacy-check` for structured JSON records):
   ```bash
   wayslate privacy-check <input.json> --registry <protected-1.json> [--registry <protected-2.json>] --salt-file <private-salt> --scope <scope>
   ```
   - **Immutable provenance** (hashes, commit SHAs, typed evidence IDs): never mutate bytes inside hashes or IDs.
   - **Bounded locators** (paths, hostnames, usernames): expose only when policy permits; otherwise `wayslate privacy-check` replaces them with an alias. Keep any reverse map inside the private boundary.
   - **Sensitive content** (credentials, tokens, private excerpts, employer/customer data): delete them, or say what goes there in plain words ("the deploy host", "a token from the credential store"). Only the command makes aliases: a value with a prefix or a few characters changed is still the value; keep work, personal, and generic repos strictly separated.
3. **Run pre-persistence automated gates**:
   - Scan what is leaving: `wayslate rules scan-output --staged` before a commit, `--range origin/main..HEAD` before a push, `--text <file>` for a draft or handoff. Exit 0 is clean, 1 is a finding, 2 means that nothing was scanned (an unreadable file, a wrong name, no option), so it is not clean.
   - It finds card numbers, private keys, known token prefixes, a password or key written next to its name (`api_key: ...`, with letters and digits) and your own `deny_terms`. Look yourself for a password in a sentence, or one of only letters or only digits.
   - Run `wayslate check` or the project's own lint, and mask user, host, and home paths in diagnostic reports.
   - Verify required provenance references still resolve after projection; if projection broke a ref, reject at the privacy layer rather than fabricating citations.
4. **Verify owner-private file permissions** for local sensitive exports or checkpoints: enforce owner-only access (`0600` + `O_NOFOLLOW` on POSIX; protected owner-only DACL on Windows) and fail closed on shared permissions or symlinks.
5. **Sanitize public prose**: strip verbatim colloquial chat phrasing and defensive privacy/NDA disclaimers from READMEs, docs, and public summaries — leave sensitive details out of the published text with no notice there, and tell the human their kind in your reply (if the human wants a full prose polish pass, suggest running `/unslop` manually). Report results in the user's language.

## Known traps

- **Global replace breaks hashes**: replacing a short protected string globally rewrites unrelated bytes inside commit SHAs, evidence IDs, and paths.
- **Keyword-only filters and log leaks**: matching bare words like "token" blocks valid security lessons, while echoing rejected lines leaks real secrets into logs.
- **Regex is not semantic proof**: automated private-marker scanners are defense-in-depth, not a guarantee against domain or identity leakage.

## Do not

- Persist rejected payloads, commit plaintext secrets even to private repos, or unredact outputs after evaluator exposure.
- Reuse cached outputs after a privacy repair unless effective request bytes are identical and the output passes the updated contract.
