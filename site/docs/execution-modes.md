# Execution modes and privacy

> Wayslate adapts to chat-only users, cloud API routers, local executors, and air-gapped local models under one consistent setup.

HTML page: `execution-modes.html`

## Supported execution modes

Every person has a different hardware setup, technical background, and privacy boundary. Wayslate separates durable context from execution backends (`core/EXECUTION_TOPOLOGY.md`) so the same rules run across all six modes:

| Mode | How it runs | Best fit |
| --- | --- | --- |
| `CHAT_ONLY` | Web or app chat with connectors or file upload, zero terminal. | Everyday personal work, budgets, study notes, Google Docs, Notion. |
| `CLOUD_ONLY` | Hosted cloud models or routers (OpenRouter, web chats, IDE agents). | Fast cloud reasoning with no local GPU required. |
| `CLI_AND_IDE` | Local agent CLIs or IDE extensions (OpenCode, Copilot, custom CLIs). | Code, scripts, and local repository verification. |
| `LOCAL_EXECUTOR` | Local deterministic scripts and sandboxes paired with local or cloud reasoning. | Verified tests, private network checks, and strict execution bounds. |
| `LOCAL_ONLY` | Local runtimes (`llama.cpp`, Ollama, vLLM) tested down to a 27B quantized floor. For short tasks on smaller models (tested from 4B up, not recommended at 1B), use the [Lite profile](quickstart.md#lite-the-smallest-workspace), which keeps what the model reads small. | Offline, air-gapped, or zero-cloud-retention environments. |
| `HYBRID` | Mix local scripts, small local triage, specialist cloud reasoning, and cross-review. | Cost-controlled engineering and multi-domain teams. |

## Privacy and cost presets

- `PRIVACY_FIRST`: Zero cloud exposure for sensitive scopes; forces local or air-gapped execution.
- `LOCAL_FIRST`: Prefers local scripts and local models; cloud fallback requires explicit approval.
- `COST_FIRST`: Maximizes deterministic code, local models, and flat-rate tools while capping metered API spend.
- `BALANCED`: Fast/local models for classification and extraction (`L2`), larger models for complex synthesis (`L3`).
- `QUALITY_FIRST`: Routes complex `L3` reasoning to top-tier models regardless of cost plane.
- `CLOUD_FIRST`: Offloads inference completely when local compute is unavailable.

## Five execution layers

Wayslate applies `LOWEST_SUFFICIENT_LAYER_WINS` so deterministic checks run before invoking larger models:

| Layer | Executor | Examples |
| --- | --- | --- |
| **L0** | Deterministic code | Schema checks, hashing, Git, linters, arithmetic, privacy projection. |
| **L1** | Deterministic scaffold | Templates, `CONTEXT.toml` routing, structured generators. |
| **L2** | Bounded semantics | Small/local models handling triage, extraction, or scoped edits. |
| **L3** | Semantic specialist | Larger reasoning models handling design, synthesis, or hard debugging. |
| **L4** | Human authority | `HUMAN_GATE` approvals, rule promotions, canonical merges, releases. |
