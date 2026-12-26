# Execution Topology, Modes, and Privacy Presets

Wayslate adapts to each user's setup, technical comfort, hardware, budget, and privacy boundary without changing its core rules or file contracts.

## 1. Epistemic Thesis

```text
CONTEXT BELONGS TO THE USER
LEARNING BELONGS TO THE USER
CONFIGURATION BELONGS TO THE USER

MODELS ARE REPLACEABLE
PROVIDERS ARE REPLACEABLE
DEVICES ARE REPLACEABLE
SESSIONS ARE EPHEMERAL

MODEL_MEMORY != FRAMEWORK_MEMORY
CAPABILITY != AUTHORITY
ROLE != PROVIDER
```

Model scale affects semantic quality (fluency and synthesis depth). It never overrides state integrity, authority ceilings, or citation provenance.

## 2. Supported Execution Modes

Users choose whichever mode matches their workflow and can mix modes across tasks:

| Mode | How it runs | Typical user setup |
|---|---|---|
| `CHAT_ONLY` | Web or app chat with storage connectors or file uploads; zero terminal. | Non-technical or mobile workflows (household budgets, study notes, Google Docs, Notion). |
| `CLOUD_ONLY` | Managed cloud models or API routers (OpenRouter, hosted chats, IDE assistants). It says where the model runs, not whether it can run commands. | Fast setup with no local GPU hardware. |
| `CLI_AND_IDE` | CLI agents or IDE assistants (OpenCode, Copilot, subscription CLIs) running on a checkout, on your computer or on a cloud machine. | Developers and technical operators running checks and tests. |
| `LOCAL_EXECUTOR` | Local scripts and deterministic tools (`L0`/`L1`) paired with either local or cloud reasoning (`L2`/`L3`). | Workspaces requiring local verification, sandboxing, or private network access. |
| `LOCAL_ONLY` | Local inference runtimes (`llama.cpp`, Ollama, vLLM) on your own computer. Use Full from about 26B up, and Lite from about 4B up (not recommended at 1B). | Air-gapped, offline, or zero-cloud-retention environments. |
| `HYBRID` / `MULTI_PROVIDER` | Different backends assigned by task class (for example local scripts + small local triage + specialist cloud reasoning + independent reviewer). | Cost-controlled, multi-domain, or team workflows. |

## 3. Privacy and Routing Presets

A preset is a name for a choice that you make about data exposure and cost, for all tasks or for one kind. No command reads it:

- **`PRIVACY_FIRST`:** Zero cloud exposure for sensitive scopes; forces local or air-gapped execution on protected project data.
- **`LOCAL_FIRST`:** Uses local runtimes and local scripts first; cloud escalation happens only when explicitly allowed.
- **`COST_FIRST`:** Prioritizes deterministic scripts, free local models, and flat-rate tools; caps metered token spend.
- **`BALANCED`:** Routes bounded classification and extraction (`L2`) to fast/local models and complex synthesis (`L3`) to stronger models.
- **`QUALITY_FIRST`:** Assigns high-capacity reasoning models to complex `L3` work regardless of plane.
- **`CLOUD_FIRST`:** Offloads inference to cloud providers when local hardware is unavailable.

## 4. Lowest Sufficient Layer (`L0-L4`)

Every task resolves to the lowest layer that can verify and complete it safely (`LOWEST_SUFFICIENT_LAYER_WINS`). `wayslate plan` has its own names for its layers, from `DIRECT_TOOL` to `REMOTE_ENVIRONMENT`:

| Layer | Executor | Examples |
|---|---|---|
| **L0** | Deterministic code | Schema validation, hashing, Git operations, linters, arithmetic, privacy filters. |
| **L1** | Deterministic scaffold | Templates, `CONTEXT.toml` routing, structured generators, rule checks. |
| **L2** | Bounded semantics | Small/fast or local models doing classification, extraction, or bounded edits. |
| **L3** | Semantic specialist | Larger reasoning models handling ambiguous design, cross-file synthesis, or root-cause analysis. |
| **L4** | Human authority | Approvals (`HUMAN_GATE`), canonical merges, rule promotions, and public releases. |

## 5. Domain-Agnostic Authority

Wayslate separates truth by domain question instead of applying one rigid rule to every field:

- **Software & operations:** live code, verified tests, and runtime readback outrank summaries (`CLAIM_STRENGTH <= EVIDENCE_STRENGTH`).
- **Analysis & business workflows:** source datasets and approved business definitions outrank ad-hoc chat assumptions (`INTERESTING != LEARNING`).
- **Personal workflows:** owner statements are `CURRENT`; AI inferences stay `CANDIDATE` until confirmed in natural conversation (`STATED_BY_OWNER != INFERRED`).
- **Creative & authorial work:** authorial decisions outrank AI drafts and experiments (`EXPERIMENT != ACCEPTED_CANON`, `AI_ANALYSIS != AUTHORIAL_CANON`).
