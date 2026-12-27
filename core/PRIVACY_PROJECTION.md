# Provenance-preserving privacy projection

Status: enforced by `wayslate privacy-check` (`tools/privacy_project.py`).

Privacy controls must prevent protected values from reaching unauthorized
surfaces without destroying the evidence identity required to prove what an
output was grounded on.

## Core invariants

```text
PRIVACY_TRANSFORM != EVIDENCE_ID_REWRITE
PRIVACY_REDACTION != PROVENANCE_CORRUPTION
VALID_OUTPUT -> REQUIRED_EVIDENCE_REFS_PRESENT
PRIVACY_TRANSFORM -> PROVENANCE_REFERENTIAL_INTEGRITY_PRESERVED
```

Blind global substring replacement is unsafe across structured evidence objects.
A low-entropy protected value may accidentally occur inside a hash, path, source
kind or stable identifier and corrupt provenance even though no secret remains.

## Typed projection classes

Privacy handling should be typed by field/semantic role rather than by raw string
replacement alone.

Candidate classes:

```text
IMMUTABLE_PROVENANCE_METADATA
  exact hashes / revision IDs / typed evidence IDs / source kind / owner identity
  only when those fields are explicitly safe to expose

BOUNDED_LOCATOR_METADATA
  path/source locator exposed only if policy permits; otherwise deterministic alias

SENSITIVE_CONTENT
  credentials / protected values / secret-bearing payload text / private excerpts

ALREADY_SAFE_PROJECTED_PRESENTATION
  renderer output built only from primitives that already passed the privacy gate
```

Each class needs an explicit projection policy.

## Fail-closed provider boundary

Where the contract promises protected material does not reach a worker/provider,
apply privacy checks before persistence/dispatch.

```text
prepare bounded provider request
-> apply typed privacy projection
-> scan/check known protected-value constraints
-> validate required provenance refs still resolve
-> only then persist/dispatch provider payload
```

```text
KNOWN_PROTECTED_VALUE_DETECTED
-> SECURITY_STOP / CONTRACT_REJECT
-> DO NOT PERSIST REJECTED PROVIDER PAYLOAD
```

A hash-only rejection receipt may be kept when policy permits, but must not encode
the protected value itself.

## Referential integrity

A privacy-safe output that claims grounding should still allow the authorized
controller to prove:

```text
reference exists
allowed authority/source
revision/blob identity
path or deterministic alias identity
cited line/excerpt when required
```

If a sensitive locator cannot be exposed directly, use a deterministic typed alias
and keep any reverse mapping inside the authorized private/controller boundary.
Do not replace unrelated bytes inside immutable hashes/IDs.

## Structural versus semantic failure

When privacy projection corrupts the evidence contract, classify the failure at
the contract/privacy layer.

```text
PRIVACY_CONTRACT_FAILURE != SEMANTIC_MODEL_FAILURE
UNGROUNDED_OUTPUT != AUTOMATICALLY_FALSE_DOMAIN_STATEMENT
```

Do not repair a failed provider output after the fact by manually inventing or
injecting citations, or by unredacting it after benchmark/evaluator exposure.
If the provider request itself was materially corrupted, invalidate and recapture
only the affected request set under a corrected frozen contract.

## Reuse after privacy repair

Output reuse is allowed only when the controller can prove both:

```text
OLD_EFFECTIVE_PROVIDER_REQUEST_BYTES == NEW_EFFECTIVE_PROVIDER_REQUEST_BYTES
AND
OLD_OUTPUT_VALID_UNDER_NEW_PRIVACY/EVIDENCE_CONTRACT
```

Otherwise the affected generation is invalidated. Preserve unaffected valid work
rather than rerunning everything by default.

When reused, record it explicitly as reuse; do not call it fresh execution.

## Shared/private source composition

When an output is derived from multiple authorized sources, privacy checks must use
the union of relevant protected-value registries before formatting/persistence.
A context/source split must not create a gap where one source's protected value is
unknown to the renderer handling another source.

```text
AUTHORIZED_INPUTS
-> UNION MATERIAL PROTECTED-VALUE CONSTRAINTS
-> PROJECT SAFE PRIMITIVES
-> FORMAT PRESENTATION
-> FINAL PRIVACY GATE
```

A trusted-renderer shortcut is valid only when the renderer consumes already
privacy-checked primitives; it must never become a generic bypass for untrusted
raw strings.

## Evidence metadata safety

Fields that look non-sensitive can still carry privacy risk. Treat exposure as a
policy decision rather than assuming all provenance metadata is public.

```text
PRESERVE IDENTITY != EXPOSE EVERYTHING
```

The objective is the smallest privacy-safe representation that remains sufficient
for authorized verification.

## Benchmark relationship

Benchmark/evaluator sequencing must not weaken privacy:

- SUT raw outputs are frozen before expectation exposure;
- protected-value gates run before provider persistence when promised;
- evaluator access does not authorize unredacting the SUT artifact;
- benchmark expectations must not be used to reconstruct missing evidence refs;
- privacy repair that changes SUT inputs creates a new candidate output lineage.

See `BENCHMARK_INTEGRITY.md`.
