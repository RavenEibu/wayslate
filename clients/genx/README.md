# GenX 0.1.2

GenX is a terminal client for the Generation 10 pre-display controller. Each model
answer passes through `PreDisplayController`. The controller publishes it after
a verified compare-and-swap (CAS) and readback, or after verifying that the turn
requires no writes. This guarantee applies to turns in this CLI.

GenX is a reference client from Generation 10. It is not in any package, needs a
source checkout and a POSIX system, and is not developed further.

## Run from a Wayslate checkout

Requirements are Python 3.11 or newer, Git, and the selected adapter's executable
on `PATH`. Claude Code is the default adapter. Set `GENX_ADAPTER=codex` to select
Codex. Verify the client files from the repository root with
`(cd clients/genx && sha256sum -c SHA256SUMS)`.

```bash
clients/genx/genx init --scope sandbox-demo
clients/genx/genx ask "What is recorded for this scope?"
clients/genx/genx ask --decision "Use the sample dataset" --next "Validate the input" "Summarize the decision"
clients/genx/genx chat
clients/genx/genx note --decision "Save the validated input"
clients/genx/genx status
clients/genx/genx reconcile
clients/genx/genx grant work off
clients/genx/genx grant work on
clients/genx/genx grant seat off
clients/genx/genx grant status
```

`init` authorizes a sandbox scope once. In chat, use `/decision`, `/next`, `/blocker`,
`/note`, and `/prefer` to stage entries for the next question. Use `/quit` to exit.
Only operator-supplied entries update the context. `reconcile` completes a partial
write after the needed grant is restored. Turning off the work grant preserves
stored context.

A `GATE01_VIOLATION` receipt in `GENX_HOME` blocks every turn until you clear it.
`genx gate01 status` shows its ID, and `genx gate01 clear RECEIPT_ID` removes it.
GenX itself never writes one: it is there for a host hook that calls
`genx_core/gate01.py`.

Exit codes are **0** for success, **2** for usage, identity or permission errors,
**3** for a withheld response, and **4** for a persisted checkpoint with possibly
partial output. See [CHANGELOG.md](CHANGELOG.md) for changes and revocation details.

## Configuration

- `GENX_HOME` sets the operator's private state directory. The default is
  `~/.local/state/genx10-host`, with mode 0700. The trust boundary is the local
  account.
- `--detail`, `GENX_DETAIL`, or `detail` in `$GENX_HOME/config.json` controls
  status verbosity.
- `GENX_AI_CONTEXT` can point to the tools directory of an external checkout.
  `pins.json` records the required external commit. `GENX_ALLOW_UNPINNED=1`
  explicitly bypasses the external commit check. A normal Wayslate checkout uses
  the bundled helpers.

Run the automated tests from the Wayslate root with
`python3 -m unittest discover -s tests -v`. The tests use synthetic subprocesses
by default. `GENX_REAL_MODEL=1` enables the live Claude Code smoke test.
