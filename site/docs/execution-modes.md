# Execution modes and privacy

> The same rules work in a web chat, with cloud models, with local tools and on a computer with no network. Choose the mode, and how much may leave your device.

- **For:** People who decide which models may see which files.
- **You get:** Six modes, six privacy and cost presets, and five layers of work.

HTML page: `execution-modes.html`

## Supported execution modes

A mode says where the model runs and which tools it has. Your files and rules stay the same in all six, so you can use one mode today and another tomorrow. The full description is in `core/EXECUTION_TOPOLOGY.md`.

| Mode | How it runs | Best fit |
| --- | --- | --- |
| `CHAT_ONLY` | A web or app chat that reads your storage or the files you upload. No terminal. | Everyday personal work, budgets, study notes, Google Docs, Notion. |
| `CLOUD_ONLY` | Cloud models or services that route between them (OpenRouter, web chats, agents in an editor). It says where the model runs, not whether it can run commands. | Strong models with no graphics card of your own. |
| `CLI_AND_IDE` | An agent in a terminal or editor (OpenCode, Copilot, custom CLIs) that works on a checkout, on your computer or on a cloud machine. | Code, scripts and checks on a repository. |
| `LOCAL_EXECUTOR` | Local scripts and sandboxes do the work, and a local or cloud model does the thinking. | Verified tests, private networks and strict limits on what may run. |
| `LOCAL_ONLY` | A model on your own computer (`llama.cpp`, Ollama, vLLM) with the Full size from about 26B up. For short tasks on smaller models (tested from 4B up, not recommended at 1B), use the [Lite profile](quickstart.md#lite-the-smallest-workspace), which keeps what the model reads small. | No network, or nothing may be stored in a cloud. See [Local and small models](local-models.md). |
| `HYBRID` | A mix: local scripts, a small local model to sort the work, a cloud model for the hard part and another one to review. | Teams that watch costs, and [private documents with a cloud AI](private-documents.md). |

Not sure which one is yours? [Choose your setup](choose-your-setup.md) starts from how you work.

## Privacy and cost presets

A preset is a short way to say what matters most to you. It guides the assistant when it chooses a model. It is not a setting that blocks anything, so write the one you want in your project rules:

- `PRIVACY_FIRST`: sensitive work never reaches a cloud. It runs on your own computers, or on one with no network.
- `LOCAL_FIRST`: local scripts and models first. A cloud model only after your explicit yes.
- `COST_FIRST`: plain code, local models and flat-rate tools first, with a limit on what you pay per use.
- `BALANCED`: fast or local models to sort and extract (`L2`), larger ones for hard thinking (`L3`).
- `QUALITY_FIRST`: the best model for complex work (`L3`), whatever it costs.
- `CLOUD_FIRST`: everything in the cloud, when your own computer cannot run a model.

## Five execution layers

Not every step needs a model. Wayslate uses the lowest layer that can do the job (`LOWEST_SUFFICIENT_LAYER_WINS`), so plain checks run before a larger model is asked:

| Layer | Who does it | Examples |
| --- | --- | --- |
| **L0** | Plain code, with the same result every time | Schema checks, hashing, Git, linters, arithmetic, hiding private data. |
| **L1** | Code with a template | Templates, the project map in `CONTEXT.toml`, structured generators. |
| **L2** | A small or local model with a narrow task | Sorting, extracting, small edits. |
| **L3** | A larger model | Design, writing from many sources, hard debugging. |
| **L4** | A person | Approvals (`HUMAN_GATE`), new rules, final merges, releases. |

To put this to work, see [cheap first, stronger when needed](choose-your-setup.md#cheap-first-stronger-when-needed).
