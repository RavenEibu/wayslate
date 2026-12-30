# Quota-Aware Routing Reference (`wayslate quota`)

Companion reference for `providers/SKILL.md`. Maximizes utilization across all contracted 5-hour session and 7-day weekly provider plans while protecting a 15% 5h reserve floor and using strictly documented, sanctioned sources (never credentials, OAuth stores, cookies, or undocumented endpoints).

## 1. Configuration (`$WAYSLATE_HOME/config/quota.toml`)

Keep `config/quota.toml` separate from `config/providers.toml` (which enables or disables installed AI clients). Follow `contracts/quota.schema.json` (`schema = "wayslate-quota/v1"`):

- `[defaults]`: `soft_5h_pct` (`65`), `hard_5h_pct` (`85`, leaving a protected 15% 5h reserve floor), `soft_7d_pct` (`85`), `hard_7d_pct` (`95`), `expiring_soon_hours` (`36`), `pacing_guard` (`true`), `stale_after_mins` (`30`), `reservation_ttl_mins` (`20`, how long `record` takes a repeated `--task-id` for the same task, and never less than the 5h window. After `complete`, it is another attempt that counts).
- `[weights]`: baseline virtual 5h burn at `medium` effort per task size (`xs = 1.0`, `small = 2.5`, `medium = 5.0`, `large = 10.0`, `xl = 18.0`).
- `[effort_multipliers]`: effort scaling (`low = 0.65`, `medium = 1.0`, `high = 1.35`, `xhigh = 1.75`).
- `[instances."<provider>:<label>"]`: logical account catalog (`provider`, `pool`, `priority`, optional per-instance threshold overrides, optional `t3_instance_id`, optional `local_cmd` / `usage_cmd`, optional `t3_windows` / `t3_windows_3p`, and `models`). A probe finds the session and the weekly window by the kind that the provider reports. Set `t3_windows = { session = "ID", weekly = "ID" }` when it reports several of one kind, of which the highest counts until then, or none. `status`, `pick` and `doctor` say so when a reading cannot be used or T3 answers without the account or its windows. An account whose usage is unknown for that reason ranks after the measured ones.
- `[task_routing.<type>]`: candidate models per task type (`mechanical`, `explore`, `multimodal-web`, `impl-scoped`, `debug`, `impl-broad`, `design-risk`, `review`) with minimum-effort `options`, optional `high_risk_options`, `cost_multiplier`, `effort_key` / `effort_map`, `tier` (`default`, `fallback`, `escalate`), and optional `bucket` (`default` or `3p`).

Use only accounts that each provider's terms let you use: several providers forbid sharing or pooling accounts between people.

Never store emails, tokens, or API keys in `config/quota.toml`. Run `wayslate quota doctor` to check config syntax, PII/secret hygiene, and state permissions.

## 2. Three-tier signal fusion

Runtime state lives outside Git in `$WAYSLATE_HOME/.wayslate-state/quota/` (override with `WAYSLATE_QUOTA_STATE_DIR`):

1. **Tier 1a (`t3 usage limits --log-level none`):** Optional sanctioned probe when `t3_instance_id` is configured and `t3` is on `PATH`. Strips account emails immediately on parse. Expired `resetsAt` timestamps auto-reset the window to `0%`.
2. **Tier 1b (`<usage_cmd> usage --json`):** Optional sanctioned probe outside T3 (`T3CODE_THREAD_ID` absent), cached for 60 seconds (skipped in `--read-only` mode).
3. **Tier 2 (local sliding-window ledger & cooldowns):** Adds every dispatch since the last Tier 1/3 reading of a window on top of it, finished or not, until the next reading or the reset. `complete` records that a task ended and does not lower the percentage, because the work was spent after that reading. When a probe does not answer, its last saved reading still counts (`t3-cached`, `usage-cached`), until its reset or, without one, until its window has passed. `--no-probe` runs nothing and uses that saved reading too. Without any reading, acts as a standalone sliding-window fallback. Explicit cooldowns hard-block an instance until `reset_at`.
4. **Tier 3 (manual snapshots via `wayslate quota set`):** Calibrates 5h and/or 7d windows independently until each window's reset expires (or the window duration elapses when no reset timestamp is given). After its reset, a window counts from 0% again. A reset is how long from now (`+2h30m`) or a time with its zone (`2026-01-31T14:00-03:00`); one without a zone is refused. The newest reading wins: a stale Tier 1 probe still beats an older snapshot.

## 3. Adaptive 5h + 7d optimization, sizing, and overrides

- **Protected 15% 5h reserve floor:** Accounts with `effective_5h >= hard_5h_pct` (`85%`) or `effective_5h + task_weight_5h > hard_5h_pct` are `BLOCKED` unless the user explicitly passes `--allow-reserve` (alias `--allow-tight`, yielding `TIGHT` / `throttle`). Accounts at `100%` stay `BLOCKED` unconditionally.
- **Weekly pacing & even consumption:** Accounts under elapsed weekly pace (`projected_7d <= elapsed_7d_pct`) are preferred — with extra urgency when weekly reset is within `36h` — to maximize paid weekly utilization without overshooting schedule. When all eligible accounts are over weekly pace, scoring favors whichever has the most remaining quota (`100 - effective_7d_pct` + usable 5h headroom) so all contracted services drain evenly.
- **Unused / expiring 5h window capture:** Idle 5h headroom resetting soon (`<= 2h`) while under weekly pace or below `soft_7d_pct` receives a strong boost so short-window capacity is used before it resets; untouched `0%` 5h windows with weekly room also receive a `+6` clock-starter nudge.
- **Load-driven waves & minimum effort:** Capable providers share `tier = "default"` and parallel waves (`--count > 1`) apply per-slot burst-spread damping (`-7 * assigned_slots`) so concurrent tasks balance across accounts. Sizing auto-scales from `default_size`, `--files N`, and `risk = high`, multiplied by effort and optional `cost_multiplier`.
- **Explicit user overrides** (pass only when the human requests them): `--size`, `--effort`, `--allow-reserve`, `--instance`, `--model`, and `--escalate-ok`. Unapproved `escalate` tiers always rank behind non-escalate `OK` candidates and return `action = "escalate_needs_ok"` (refusing `--reserve`).
- **MCP tool (`wayslate_quota`):** Available in full private MCP sessions (`action`: `status`, `pick`, `record`, `complete`, `cooldown`, `set`, supporting `files`, `effort`, `allow_reserve`, `instance`, `model`). It takes no `config`, because a config names programs to run. Withheld under `--shared-only`; restricted to `status` and non-reserving `pick` under `--read-only`.
