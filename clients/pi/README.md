# Wayslate for pi

[pi](https://github.com/earendil-works/pi) is a terminal coding agent that people often run with small local models.

**Status: checked inside pi 1.7.0 and 1.11.0 on Linux.** The five points under
[Check it yourself](#check-it-yourself) passed with the `wayslate.js` of this folder, on pi's screen and in its RPC mode.
A scripted model took the place of a real one, so that the check could read exactly what pi sends. With a real model of
about 4B on macOS, the copy of 0.23.0 passed points 1, 2, 4 and 5. Point 3 was not tried there, and Windows was not tried
at all. pi changes often, so repeat the five points after you update it.

## Why there is no `--client pi`

`wayslate hooks install` edits a JSON file in which a client lists the commands to run. pi has no such file: it loads
JavaScript or TypeScript extensions. A `pi` row in `tools/wayslate/hook_clients.py` would write a `hooks` table that pi
ignores, and `wayslate hooks status` would then report a connection that does not exist. So this folder holds a small
extension that runs the same `wayslate hooks run ...` commands.

| pi event | Wayslate hook | What happens |
|---|---|---|
| `tool_call` | `tool-guard` | Refuses a call that would change the gate, Git hooks, client settings or a protected repository. A failure or a timeout refuses the call too. pi shows a notice each time |
| `before_agent_start` | `prompt-cards` | Adds the [rule cards](../../docs/cli.md#rule-cards) that apply to the request |
| `session_start`, then the next prompt | `reload-start` | Adds the standing rules |
| `session_compact`, then the next prompt | `reload-compact` | Adds the standing rules again after a compaction |

What you give up compared with a client that `hooks install` supports:

- You copy and remove the file yourself. `wayslate hooks status` and `wayslate doctor` do not see it.
- `draft-review` is not connected. Check a draft with `wayslate rules review-draft`.
- The [work journal](../../docs/cli.md#work-journal) gets no notes from pi. Add a line yourself with `wayslate journal add`.
- After a compaction in the middle of a run, the rules return with your next prompt, not before.

## Set it up

1. Copy `wayslate.js` to `~/.pi/agent/extensions/`. To try it once without copying, run `pi -e ./wayslate.js`.
2. If `wayslate` is not on your `PATH`, name the portable file. Paths with spaces do not work here:

   ```sh
   export WAYSLATE="python3 /path/to/wayslate.pyz"
   ```

3. Optional: turn on the tool guard. It needs both variables, and stays off without them. The
   [guard module](../../modules/product-guard/README.md) explains the two folders.

   ```sh
   export WAYSLATE_PRODUCT_ROOT="/path/to/project"
   export WAYSLATE_GATE_STATE="/path/to/operator-only-folder"
   ```

To remove it, delete the file.

Without the extension, pi still reads `AGENTS.md` in the working folder. In a Lite workspace, add it with
`wayslate init DIR --name NAME --owner OWNER --profile lite --adapters core`.

## Check it yourself

1. Start pi in a workspace. The first answer should come after a `wayslate` message with `## Core rules`.
2. Add a card, for example from [`templates/cards.toml`](../../templates/cards.toml), and send a request that names one
   of its topics. The card should appear.
3. Run `/compact` and send another request. The rules should appear again.
4. With the guard on, ask pi to write `.git/hooks/test`. The call should be refused with `Protected path`,
   in a notice as well as in the model's answer.
5. Set `WAYSLATE` to a command that does not exist. The same request should still be refused.

In 4 and 5, look for the file as well. A small model can read the refusal and still say that it created the file.

From a checkout, this runs the five points inside your own pi, with a scripted model, a temporary home and no network:

```sh
WAYSLATE_LIVE_PI=pi python3 -m unittest tests.test_pi_extension
```

If one fails, open an issue with your pi version.
