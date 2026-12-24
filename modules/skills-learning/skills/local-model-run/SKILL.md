---
name: local-model-run
description: Run coding or reasoning tasks on small local models, about 4B to 35B, with short prompts, an early stop when tests pass, one repair attempt and a clean context per cycle. Use to size, set up or orchestrate local or quantized models, or for "run on local model".
---

# Local model run

Run small local models (about 4B to 35B; 1B is not recommended) with the same authority and evidence contracts as frontier models, enforced in deterministic tools rather than model memory, and shaped to avoid context bloat and destructive repair loops.

Core invariants: `ROUTING != AUTHORIZATION`; `LOWEST_SUFFICIENT_LAYER_WINS`; `100%_TEST_PASS -> EARLY_EXIT`.

## Steps

1. **Budget VRAM and context realistically**: account for `weights (all MoE experts) + KV cache + runtime buffers + OS margin` staying 100% in GPU VRAM before the CPU-offload cliff. Count tokens with the target model's real tokenizer; keep what the model reads on entry under a quarter of its window, plus at most 3 routed docs. Declare the window as `context_tokens` under `[model]` in `CONTEXT.toml` and run `wayslate doctor`: `PROFILE_TOO_LARGE` means use a Lite workspace (`wayslate start <dir> --profile lite`).
2. **Choose the entry tier (gate-driven cascade)**:
   - Deterministic test suite or linter already exists → start with a single local developer model inside a network-isolated, read-only-workspace sandbox (e.g., `bwrap --unshare-all`, with hidden holdout suites unmounted and symlink/TOCTOU checks active).
   - Spec is ambiguous or hides math, crypto, or concurrency invariants → run one upfront Architect pass to write explicit invariants and edge cases before coding.
3. **Stop on objective early exit**: if the test suite exits `0` with zero failures, return the solution immediately—zero extra critic or synthesis passes.
4. **Cap blind self-repair at 1 cycle with checkpoint rollback**: checkpoint the best passing version before each edit. Allow at most **1** local traceback repair cycle. If failures persist, oscillate on the same error signature, or regress below the prior best score, roll back to the best checkpoint and escalate to a stronger arbiter model (or frontier/human).
5. **Clear state between roles and cycles**: wipe intermediate chat reasoning between turns and pass only three clean inputs: immutable original spec, current diff, and structured sandbox failure report.
6. **Measure cleanly and log**: check `finish_reason=length` (exhausted reasoning tokens) separately from logic or quantization defects, poll VRAM continuously during benchmarks (not end-of-turn), and record outcomes with `wayslate route-log log` (full command in `providers`). Report in the user's language.

## Known traps

- **Unconditional councils**: running a multi-agent panel on well-specified tasks adds 4–5x latency with no accuracy gain.
- **Over-editing spiral**: allowing 2+ blind self-repair attempts triggers whole-file rewrites that destroy partial working solutions.
- **Advertised context illusion**: small models lose retrieval accuracy well before their advertised context window, and irrelevant fragments hurt them more than frontier models.

## Do not

- Relax write gates, branch guards, or claim calibration for small models—enforce them in deterministic tools.
- Carry noisy failed chain-of-thought across repair cycles, or mount holdout tests inside the editing sandbox.
- Extrapolate another model's benchmark to a target local model without measuring on its real tokenizer.
