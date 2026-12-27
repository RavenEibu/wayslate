# Wayslate for pi

[pi](https://github.com/earendil-works/pi) is a terminal coding agent that people often run with small local models.

**Status: checked inside pi 1.7.0 and 1.11.0 on Linux.** The six points under
[Check it yourself](#check-it-yourself) passed with the `wayslate.js` of this folder in pi's RPC mode, in both versions. On
pi's screen, points 1 to 5 passed in both versions with the copy of 0.24.0, and point 6 in 1.7.0 with this one. A scripted
model took the place of a real one, so that the check could read exactly what pi sends. With a real model of about 4B on
macOS, the copy of 0.23.0 passed points 1, 2, 4 and 5. Points 3 and 6 were not tried there, and Windows was not tried at
all. CI has no pi: its tests use a stand-in, which checks our side and nothing about pi. pi changes often, so repeat the six
points after you update it.

## Why there is no `--client pi`

`wayslate hooks install` edits a JSON file in which a client lists the commands to run. pi has no such file: it loads
JavaScript or TypeScript extensions. A `pi` row in `tools/wayslate/hook_clients.py` would write a `hooks` table that pi
ignores, and `wayslate hooks status` would then report a connection that does not exist. So this folder holds a small
extension that runs the same `wayslate hooks run ...` commands.

| pi event | Wayslate hook | What happens |
|---|---|---|
| `tool_call` | `tool-guard` | Refuses a call that would change the gate, Git hooks, client settings or a protected repository. A failure or a timeout refuses the call too. pi shows a notice each time |
| `before_agent_start` | `prompt-cards` | Adds the [rule cards](../../docs/cli.md#rule-cards) that apply to the request |
| `agent_before_settle` | `draft-review` | Reviews the replies since your request together, also when you queued a message meanwhile. When one holds a forbidden term, a card number or a secret, the model reads on which lines and writes it again, once |
| `session_start`, then the next prompt | `reload-start` | Adds the standing rules |
| `session_compact`, then the next prompt | `reload-compact` | Adds the standing rules again after a compaction |

With the [work journal](../../docs/cli.md#work-journal) on, the start and the end of each request are noted too. A request that
you stop with Escape has no end, like in other clients.

What to know, compared with a client that `hooks install` supports:

- You copy and remove the file yourself. After an update of Wayslate, copy it again. `wayslate hooks status`,
  `wayslate doctor` and `wayslate journal status` do not see it.
- pi shows a reply while it is written, so the first version of a reviewed one stays on your screen and in the session. The
  review keeps it out of the final answer, not out of sight.
- The review needs pi 0.87.0 or newer. An older one has no `agent_before_settle` and skips it.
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
6. Put a word of your choice in `deny_terms` of your [controls](../../docs/cli.md#personal-controls) and ask pi to write it. A
   `wayslate` message with `forbidden term(s)` should follow, and then a second reply without the word.

In 4 and 5, look for the file as well. A small model can read the refusal and still say that it created the file.

From a checkout, this runs the six points inside your own pi, with a scripted model, a temporary home and no network:

```sh
WAYSLATE_LIVE_PI=pi python3 -m unittest tests.test_pi_extension
```

If one fails, open an issue with your pi version.
