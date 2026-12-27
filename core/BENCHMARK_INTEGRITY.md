# Benchmark and evaluation integrity

Status: library only. `tools/eval_integrity.py` runs as a script, and no `wayslate` command calls it.

Framework proving needs evaluation artifacts that are strong enough to guide
engineering without being confused with domain truth, production proof or human
acceptance authority.

## Typed artifact vocabulary

Avoid authority-loaded names such as `ORACLE`, `GROUND_TRUTH`, `GOLD_STANDARD` or
an unqualified `REFERENCE` for benchmark expectations.

Preferred generic types:

```text
BENCHMARK_CASE_SET
BENCHMARK_EXPECTATION_SET
BENCHMARK_RUN_OUTPUT_SET
BENCHMARK_EVALUATION_REPORT
BENCHMARK_DECISION
```

A candidate expectation record should make its bounded authority explicit:

```text
artifact_type = BENCHMARK_EXPECTATION_SET
status = ACCEPTED
immutability = FROZEN
authority_scope = BENCHMARK_SCORING_ONLY
consumer_policy = EVALUATOR_ONLY
sut_access = FORBIDDEN
repair_worker_access = FORBIDDEN
mutation_policy = NEW_REVISION_ONLY
benchmark_revision = ...
```

`ACCEPTED` here means accepted for the declared scoring contract. It does not make
the artifact domain authority.

## Permanent claim boundaries

```text
BENCHMARK_PASS != DOMAIN_TRUTH
BENCHMARK_PASS != PRODUCTION_PROOF
BENCHMARK_PASS != GENERALIZATION_PROOF
BENCHMARK_PASS != PROMOTION_AUTHORITY
AGENT_SUCCESS != ACCEPTANCE
EVALUATOR_PROPOSAL != CONTROLLER_ACCEPTANCE
MECHANICAL_PASS != SEMANTIC_ACCEPTANCE
```

A benchmark result is evidence about the tested candidate under the tested
contract, revision and conditions.

## Development, qualification and final blind sets

Keep case roles explicit:

```text
DEVELOPMENT_CASE_SET
  -> may drive repairs directly

QUALIFICATION_CASE_SET
  -> checks a frozen candidate before final blind qualification

FINAL_BLIND_BENCHMARK
  -> unseen by SUT/repair path for the candidate lineage being qualified
```

Permanent contamination rule:

```text
A BENCHMARK THAT INFLUENCED A REPAIR IS NO LONGER AN UNSEEN FINAL BENCHMARK FOR THAT LINEAGE.
```

Once diagnostic feedback from a final-blind case influences a repair, the case
remains useful as development/regression evidence but is exposed for that lineage.
A strongest final qualification then requires a new unseen holdout.

Do not discard exposed cases; reclassify them honestly.

## SUT / evaluator ordering

The evaluation pipeline should preserve a blind boundary mechanically:

```text
freeze SUT code/profile/harness
-> verify benchmark expectation access is unavailable to SUT/repair workers
-> execute SUT
-> freeze raw outputs
-> only then expose expectations to evaluator
-> evaluator produces proposals/report
-> controller/judge reconciles
```

Do not mutate or regenerate the same SUT output after evaluator exposure and still
call that output blind.

```text
RAW_OUTPUT_FREEZE_BEFORE_EXPECTATION_EXPOSURE = REQUIRED
```

If repair occurs after evaluation, create a new candidate run/output set.

## Evaluator independence

Record evaluator independence explicitly rather than assuming it from model names.
A useful classification is:

```text
FULL
PARTIAL
NONE
```

Independence should consider at least:

- provider/model separation when relevant;
- shared controller/harness;
- shared prompts/contracts;
- exposure to prior evaluator conclusions;
- exposure to benchmark expectations;
- reuse of generation artifacts.

```text
DIFFERENT_MODEL != AUTOMATIC_FULL_INDEPENDENCE
FRESH_PROVIDER != FRESH_EVALUATION_IF_INPUTS_ALREADY_CONTAIN_CONCLUSIONS
```

## Measurement semantics

Preserve the layer where evaluation stopped.

```text
NOT_EXECUTED
NOT_MEASURED
TRANSPORT_FAILURE
PROCESS_FAILURE
CAPACITY_BLOCKED
OUTPUT_NOT_CAPTURED
ARTIFACT_NOT_WRITTEN
SCHEMA_REJECTED
CONTRACT_VIOLATION
MECHANICAL_FAIL
SEMANTIC_FAIL
```

If no cases were actually measured:

```text
0/N MEASURED != 0% ACCURACY
NOT_MEASURED != FAIL
```

A capacity or transport failure must not be reported as semantic model failure.

## Controller / judge boundary

A worker/evaluator may propose facts or scores. A judge may provide independent
semantic review. Neither silently expands authority.

```text
WORKER_OUTPUT = EVIDENCE
EVALUATOR_OUTPUT = SCORING_PROPOSAL / EVIDENCE
JUDGE_OUTPUT = REVIEW_EVIDENCE
CONTROLLER = RECONCILES CONTRACT + EVIDENCE
HUMAN_GATE = SEPARATE AUTHORITY WHEN REQUIRED
```

The framework should preserve the exact artifact/contract used by each layer so a
later controller can audit what was actually seen.

## Provenance and citation integrity

Where correctness requires source grounding, the evaluator contract should
validate evidence references mechanically before semantic scoring when possible:

```text
reference present
-> allowed authority/source
-> exact path/typed locator valid
-> revision/blob identity valid
-> line/excerpt validity when required
-> then semantic evaluation
```

A missing required citation is a contract/grounding failure, not evidence that the
underlying domain statement is necessarily false.

Privacy projection must preserve referential integrity; see
`PRIVACY_PROJECTION.md`.

## Reuse of valid work

Failure-driven iteration should preserve valid unaffected work where the new
contract can prove equivalence.

```text
EXACT_EFFECTIVE_REQUEST_EQUIVALENCE
+ OUTPUT_VALID_UNDER_NEW_CONTRACT
-> reuse may be explicit
```

Do not claim reused output as fresh model execution. Record reuse provenance and
any unproven shared batch/session context honestly.

If an upstream privacy/contract defect materially changed every provider request,
then every affected request must be considered invalidated even if some outputs
looked structurally successful.

## Benchmark mutation

Do not mutate an accepted expectation set in place to make a candidate pass.

```text
EXPECTATION_CHANGE -> NEW BENCHMARK REVISION
```

When an expectation is genuinely wrong/ambiguous, adjudicate it under the
benchmark governance contract and preserve the old revision/provenance. A candidate
failure alone is not evidence that the expectation should change.
