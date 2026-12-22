---
name: privacy-gate
description: "Run pre-persistence privacy checks with wayslate privacy-check: typed privacy projection preserving provenance, multi-source protected-registry union, secret-value scanning, diagnostic path masking, and public-prose sanitization. Use before committing, pushing, dispatching provider payloads, sharing diagnostics, or for 'check privacy', 'sanitize before publish', or 'privacy gate'."
---

# Privacy gate

Block protected values and private markers before data reaches Git, external providers, or public text without corrupting the provenance required to verify claims.

Core invariants: `PRIVATE != SECRET`; `PRIVACY_REDACTION != PROVENANCE_CORRUPTION`; `PRESERVE_IDENTITY != EXPOSE_EVERYTHING`; fail closed before persistence.

## Steps

1. **Compute the union of protected registries** across all combined sources (work, personal, environment, credentials) before formatting or rendering. Never validate one source context in isolation when outputs combine multiple inputs.
2. **Apply typed privacy projection** by field role instead of blind global substring replacement (run `wayslate privacy-check` for structured JSON records):
   ```bash
   wayslate privacy-check <input.json> --registry <protected-1.json> [--registry <protected-2.json>] --salt-file <private-salt> --scope <scope>
   ```
   - **Immutable provenance** (hashes, commit SHAs, typed evidence IDs): never mutate bytes inside hashes or IDs.
   - **Bounded locators** (paths, hostnames, usernames): expose only when policy permits; otherwise emit a deterministic HMAC alias (`loc-...`) and keep any reverse map inside the private boundary.
   - **Sensitive content** (credentials, tokens, private excerpts, employer/customer data): strip or replace with `[REDACTED]` or logical references (`$WAYSLATE_HOME`, credential-store names); keep work, personal, and generic repos strictly separated.
3. **Run pre-persistence automated gates**:
   - Scan for secret-like **values** (key/value assignments, `BEGIN ... PRIVATE KEY`, token prefixes such as `ghp_`/`glpat-`/`sk-`/`AKIA`/`eyJ`), not bare keywords. On rejection, print only **line numbers** — never echo the matched value to stdout or stderr.
   - Run repository checks (e.g., `python3 tools/manifest_check.py`, `wayslate check`, or project lint), scan the full outgoing diff and commit messages against any declared do-not-mention or boundary list before pushing or sharing, and mask user, host, and home paths in diagnostic reports.
   - Verify required provenance references still resolve after projection; if projection broke a ref, reject at the privacy layer rather than fabricating citations.
4. **Verify owner-private file permissions** for local sensitive exports or checkpoints: enforce owner-only access (`0600` + `O_NOFOLLOW` on POSIX; protected owner-only DACL on Windows) and fail closed on shared permissions or symlinks.
5. **Sanitize public prose**: strip verbatim colloquial chat phrasing and defensive privacy/NDA disclaimers from READMEs, docs, and public summaries — omit sensitive details silently without announcing omissions (if the human wants a full prose polish pass, suggest running `/unslop` manually). Report results in the human's language (`wayslate lang`).

## Known traps

- **Global replace breaks hashes**: replacing a short protected string globally rewrites unrelated bytes inside commit SHAs, evidence IDs, and paths.
- **Keyword-only filters and log leaks**: matching bare words like "token" blocks valid security lessons, while echoing rejected lines leaks real secrets into logs.
- **Regex is not semantic proof**: automated private-marker scanners are defense-in-depth, not a guarantee against domain or identity leakage.

## Do not

- Persist rejected payloads, commit plaintext secrets even to private repos, or unredact outputs after evaluator exposure.
- Reuse cached outputs after a privacy repair unless effective request bytes are identical and the output passes the updated contract.
