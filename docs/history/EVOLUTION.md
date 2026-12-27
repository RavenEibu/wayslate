# Framework Evolution Channel

> Kept for its reasons. No `wayslate` command reads this channel, and its last generation is from `0.17.0`. To upgrade other repositories, use [`wayslate rollout`](../rollout.md). Until `0.26.0` this file was `core/EVOLUTION.md`. The observer ([`tools/framework_evolution.py`](../../tools/framework_evolution.py)) and the format ([`contracts/evolution.schema.json`](../../contracts/evolution.schema.json)) are still in the kit, as a library and a contract that no command uses.

The evolution channel is the semantic discovery surface for downstream consumers. It lets downstream repositories observe what the generic framework has already solved without tracking an upstream development `main` branch as their framework input.

## Channel Separation

```text
UPSTREAM_MAIN
  = development repository authority
  = NOT a downstream observation ref

FRAMEWORK_EVOLUTION_REF
  = refs/heads/framework-evolution
  = published semantic observation channel
  = advances only after validated framework evolution

DOWNSTREAM_ADOPTED_BASELINE
  = exact surfaces a consumer has imported/adapted and validated locally
```

## Permanent Invariants

```text
MAIN_SHA != FRAMEWORK_EVOLUTION_ID
MAIN_REF != DOWNSTREAM_FRAMEWORK_OBSERVATION_REF
UNRELATED_MAIN_COMMIT != FRAMEWORK_EVOLUTION
OBSERVED_EVOLUTION != ADOPTED_BASELINE
OBSERVED_UPSTREAM_FIX != LOCALLY_ADOPTED_FIX
UPSTREAM_SOLVED_FEATURE != NEW_FRAMEWORK_REGRESSION
STALE_OBSERVATION != CURRENT_UPSTREAM_EVOLUTION
MECHANISM_EXISTS != MECHANISM_IS_ENFORCED
OBSERVATION = AUTOMATIC
ADOPTION = EXPLICIT + TESTED
PROMOTION = VALIDATED
```

A downstream consumer must observe `refs/heads/framework-evolution` — not `main` — before filing a new generic framework regression candidate. The observation used for novelty classification must be current at that decision point; a previously recorded `observed_generation` is provenance, not proof that the channel has not advanced.

## Read-Only Observer (`tools/framework_evolution.py`)

`tools/framework_evolution.py` provides an executable, read-only observer that:

- fetches only `refs/heads/framework-evolution` into a temporary bare Git repository;
- reads only the evolution manifest (`evolution.json`, described by `contracts/evolution.schema.json`; the tool checks less than that schema) from that fetched commit;
- records the observed ref SHA and semantic generation;
- never modifies the consumer checkout, remotes, or remote-tracking refs;
- removes the temporary repository before returning;
- fails closed when the remote, ref, or manifest cannot be verified.

## Mechanical Novelty Classification

```text
candidate framework defect
  -> framework_evolution.py classify-live
     -> live observation unavailable / freshness unproven
        => BLOCK_NEW_FRAMEWORK_REGRESSION
        => local diagnosis may continue
     -> current channel observed
        -> compare mechanism / contract
           -> solved upstream + not adopted locally
              => ALREADY_SOLVED_UPSTREAM / ADOPTION_PENDING
           -> solved upstream + adopted locally but behavior violates it
              => LOCAL_OR_RUNTIME_REGRESSION_CANDIDATE
           -> not represented upstream
              => NEW_FRAMEWORK_CANDIDATE
```

This gate is deliberately asymmetric:

```text
UPSTREAM OBSERVATION MUST BE FRESH FOR NOVELTY CLAIMS
LOCAL ADOPTION MAY REMAIN PINNED UNTIL EXPLICITLY UPGRADED
```

A temporary inability to reach the evolution channel blocks only new **generic regression** claims; it never blocks bounded local troubleshooting.

## Frontdoor Enforcement Requirement

Shipping a helper file or writing policy prose is insufficient. A consumer may claim adoption of a framework evolution gate only when:

```text
OBSERVER_PRESENT
+ PRECHECK_WRAPPER_PRESENT
+ FRONTDOOR_REGISTERED
+ BOOTSTRAP_OR_ROUTING_REQUIRES_PRECHECK
+ REMOVAL_BREAKS_DETERMINISTIC_CI
```

```text
HELPER_FILE_PRESENT != FRONTDOOR_ENFORCED
POLICY_TEXT_PRESENT != EXECUTION_PATH_ENFORCED
FRONTDOOR_ENFORCEMENT_REQUIRED_FOR_ADOPTION = YES
FRONTDOOR_REMOVAL_MUST_FAIL_CI = YES
```

## Explicit Adoption Workflow

Observation never mutates the consumer. Adoption is always explicit and tested:

```text
observe evolution
  -> inspect relevant semantic delta
  -> compatibility analysis
  -> import/adapt bounded surfaces
  -> register the consumer frontdoor
  -> run deterministic tests including frontdoor-removal guard
  -> run representative replay when applicable
  -> record adopted generation
```

```text
PUBLISHED_GENERATION != ALL_CONSUMERS_ADOPTED
SEMANTIC_RELEASE != PRODUCTION_ACTIVATION
HUMAN_OPERATIONAL_ACCEPTANCE != INDEPENDENT_SECURITY_CERTIFICATION
```

## Current upstream

Observe `https://github.com/RavenEibu/wayslate.git` at `framework-evolution`
using `framework/evolution.json`. Keep observations from the predecessor as
historical evidence only. Do not compare generation numbers across channels.
A new channel starts with adopted generation zero until a tested import.
