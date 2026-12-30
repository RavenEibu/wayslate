"""Tests for adaptive multi-agent quota-aware routing (CLI, zipapp, MCP, route-log, schema)."""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from tests._env import cached_zipapp, isolated_env

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "tools" / "bin" / "wayslate"
SCHEMA_FILE = ROOT / "contracts" / "quota.schema.json"

sys.path.insert(0, str(ROOT / "tools"))
from wayslate import mcp_server  # noqa: E402

SAMPLE_QUOTA_TOML = """
schema = "wayslate-quota/v1"

[defaults]
stale_after_mins = 30
reservation_ttl_mins = 20
soft_5h_pct = 65.0
hard_5h_pct = 85.0
soft_7d_pct = 85.0
hard_7d_pct = 95.0
expiring_soon_hours = 36.0
pacing_guard = true
ledger_5h_capacity_units = 100.0
ledger_7d_capacity_units = 600.0

[weights]
xs = 1.0
small = 2.5
medium = 5.0
large = 10.0
xl = 18.0

[effort_multipliers]
low = 0.65
medium = 1.0
high = 1.35
xhigh = 1.75

[instances."claude:primary"]
provider = "claude"
t3_instance_id = "claudePrimary"
local_cmd = "claude"
owner = "alice"
pool = "primary"
priority = 10
enabled = true
windows = { session_mins = 300, weekly_mins = 10080 }
t3_windows = { session = "five_hour", weekly = "seven_day" }
models = ["claude-fast", "claude-balanced", "claude-frontier"]

[instances."claude:shared"]
provider = "claude"
t3_instance_id = "claudeShared"
owner = "bob"
pool = "shared"
priority = 20
enabled = true
windows = { session_mins = 300, weekly_mins = 10080 }
t3_windows = { session = "five_hour", weekly = "seven_day" }
models = ["claude-fast", "claude-balanced", "claude-frontier"]

[instances."codex:primary"]
provider = "codex"
t3_instance_id = "codexPrimary"
local_cmd = "codex"
owner = "shared"
pool = "primary"
priority = 10
enabled = true
windows = { session_mins = 300, weekly_mins = 10080 }
t3_windows = { session = "primary", weekly = "secondary" }
models = ["codex-scoped", "codex-frontier"]

[instances."agy:primary"]
provider = "agy"
t3_instance_id = "agyPrimary"
local_cmd = "agy-primary"
usage_cmd = "agy-primary"
owner = "alice"
pool = "primary"
priority = 10
enabled = true
windows = { session_mins = 300, weekly_mins = 10080 }
t3_windows = { session = "gemini-5h", weekly = "gemini-weekly" }
t3_windows_3p = { session = "3p-5h", weekly = "3p-weekly" }
models = ["gemini-fast", "gemini-pro"]

[instances."agy:shared"]
provider = "agy"
t3_instance_id = "agyShared"
local_cmd = "agy-shared"
usage_cmd = "agy-shared"
owner = "bob"
pool = "shared"
priority = 20
enabled = true
windows = { session_mins = 300, weekly_mins = 10080 }
t3_windows = { session = "gemini-5h", weekly = "gemini-weekly" }
t3_windows_3p = { session = "3p-5h", weekly = "3p-weekly" }
models = ["gemini-fast", "gemini-pro"]

[task_routing.explore]
default_size = "small"
candidates = [
  { provider = "agy", model = "gemini-fast", options = { thought_level = "low" }, high_risk_options = { thought_level = "medium" }, tier = "default", cost_multiplier = 0.6 },
  { provider = "agy", model = "gemini-pro", options = { thought_level = "low" }, high_risk_options = { thought_level = "medium" }, tier = "escalate", cost_multiplier = 1.2 },
  { provider = "codex", model = "codex-scoped", options = { reasoningEffort = "low" }, high_risk_options = { reasoningEffort = "medium" }, tier = "default", cost_multiplier = 1.0 },
]

[task_routing.impl-scoped]
default_size = "medium"
candidates = [
  { provider = "codex", model = "codex-scoped", options = { reasoningEffort = "low" }, high_risk_options = { reasoningEffort = "medium" }, tier = "default", cost_multiplier = 1.0 },
  { provider = "codex", model = "codex-frontier", options = { reasoningEffort = "medium" }, high_risk_options = { reasoningEffort = "high" }, tier = "escalate", cost_multiplier = 1.4 },
  { provider = "claude", model = "claude-balanced", options = { effort = "low" }, high_risk_options = { effort = "medium" }, tier = "default", cost_multiplier = 1.0 },
]

[task_routing.debug]
default_size = "medium"
candidates = [
  { provider = "codex", model = "codex-scoped", options = { reasoningEffort = "medium" }, high_risk_options = { reasoningEffort = "high" }, tier = "default", cost_multiplier = 1.0 },
  { provider = "claude", model = "claude-balanced", options = { effort = "medium" }, high_risk_options = { effort = "high" }, tier = "default", cost_multiplier = 1.0 },
  { provider = "claude", model = "claude-frontier", options = { effort = "medium" }, high_risk_options = { effort = "high" }, tier = "escalate", cost_multiplier = 1.8 },
]

[task_routing.impl-broad]
default_size = "large"
candidates = [
  { provider = "claude", model = "claude-balanced", options = { effort = "medium" }, high_risk_options = { effort = "high" }, tier = "default", cost_multiplier = 1.0 },
  { provider = "claude", model = "claude-frontier", options = { effort = "medium" }, high_risk_options = { effort = "high" }, tier = "escalate", cost_multiplier = 1.8 },
  { provider = "codex", model = "codex-frontier", options = { reasoningEffort = "medium" }, high_risk_options = { reasoningEffort = "high" }, tier = "default", cost_multiplier = 1.4 },
]

[task_routing.review]
default_size = "small"
candidates = [
  { provider = "claude", model = "claude-balanced", options = { effort = "low" }, high_risk_options = { effort = "medium" }, tier = "default", cost_multiplier = 1.0 },
  { provider = "codex", model = "codex-scoped", options = { reasoningEffort = "low" }, high_risk_options = { reasoningEffort = "medium" }, tier = "default", cost_multiplier = 1.0 },
  { provider = "agy", model = "gemini-pro", options = { thought_level = "low" }, high_risk_options = { thought_level = "medium" }, tier = "default", cost_multiplier = 1.2 },
  { provider = "claude", model = "claude-frontier", options = { effort = "medium" }, high_risk_options = { effort = "high" }, tier = "escalate", cost_multiplier = 1.8, effort_map = { xhigh = "max" } },
]
"""

SAMPLE_T3_LIMITS = {
    "readAt": "2026-12-30T16:06:00Z",
    "cached": True,
    "accounts": [
        {
            "id": "env-demo:codexPrimary",
            "driver": "codex",
            "email": "codex-pii@example.invalid",
            "limits": {
                "checkedAt": "2026-12-30T16:00:00Z",
                "windows": [
                    {"id": "primary", "kind": "session", "usedPercent": 47, "resetsAt": "2026-12-30T19:10:00Z", "windowDurationMins": 300},
                    {"id": "secondary", "kind": "weekly", "usedPercent": 7, "resetsAt": "2027-01-06T03:00:00Z", "windowDurationMins": 10080},
                ],
                "resetCredits": {"availableCount": 0},
            },
        },
        {
            "id": "env-demo:claudePrimary",
            "driver": "claudeAgent",
            "email": "alice-pii@example.invalid",
            "limits": {
                "checkedAt": "2026-12-30T16:04:00Z",
                "windows": [
                    {"id": "five_hour", "kind": "session", "usedPercent": 28, "resetsAt": "2026-12-30T19:10:00Z", "windowDurationMins": 300},
                    {"id": "seven_day", "kind": "weekly", "usedPercent": 65, "resetsAt": "2027-01-02T06:00:00Z", "windowDurationMins": 10080},
                ],
            },
        },
        {
            "id": "env-demo:claudeShared",
            "driver": "claudeAgent",
            "email": "bob-pii@example.invalid",
            "limits": {
                "checkedAt": "2026-12-30T16:04:00Z",
                "windows": [
                    {"id": "five_hour", "kind": "session", "usedPercent": 72, "resetsAt": "2026-12-30T20:00:00Z", "windowDurationMins": 300},
                    {"id": "seven_day", "kind": "weekly", "usedPercent": 12, "resetsAt": "2027-01-01T00:00:00Z", "windowDurationMins": 10080},
                ],
            },
        },
        {
            "id": "env-demo:agyPrimary",
            "driver": "antigravity",
            "email": "agy-a-pii@example.invalid",
            "limits": {
                "checkedAt": "2026-12-30T16:02:00Z",
                "windows": [
                    {"id": "gemini-5h", "kind": "session", "usedPercent": 50.5, "resetsAt": "2026-12-30T19:11:00Z", "windowDurationMins": 300},
                    {"id": "gemini-weekly", "kind": "weekly", "usedPercent": 45.3, "resetsAt": "2027-01-03T22:01:00Z", "windowDurationMins": 10080},
                    {"id": "3p-5h", "kind": "session", "usedPercent": 0, "windowDurationMins": 300},
                    {"id": "3p-weekly", "kind": "weekly", "usedPercent": 0, "windowDurationMins": 10080},
                ],
            },
        },
        {
            "id": "env-demo:agyShared",
            "driver": "antigravity",
            "email": "agy-b-pii@example.invalid",
            "limits": {
                "checkedAt": "2026-12-30T16:02:00Z",
                "windows": [
                    {"id": "gemini-5h", "kind": "session", "usedPercent": 31.7, "resetsAt": "2026-12-30T20:09:00Z", "windowDurationMins": 300},
                    {"id": "gemini-weekly", "kind": "weekly", "usedPercent": 8.5, "resetsAt": "2026-12-30T23:17:00Z", "windowDurationMins": 10080},
                    {"id": "3p-5h", "kind": "session", "usedPercent": 0, "windowDurationMins": 300},
                    {"id": "3p-weekly", "kind": "weekly", "usedPercent": 0, "windowDurationMins": 10080},
                ],
            },
        },
    ],
}


def make_fake_probe(bin_dir: Path, name: str, payload_file: Path) -> None:
    if os.name == "nt":
        p = bin_dir / f"{name}.cmd"
        p.write_text(f'@echo off\r\ntype "{payload_file}"\r\n', encoding="utf-8")
    else:
        p = bin_dir / name
        p.write_text(f'#!/bin/sh\nset -eu\ncat "{payload_file}"\n', encoding="utf-8")
        os.chmod(p, 0o755)


class QuotaRoutingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="wayslate-quota-")))
        self.env = isolated_env(str(self.tmp))
        self.home = Path(self.env["WAYSLATE_HOME"])
        (self.home / "config").mkdir(parents=True, exist_ok=True)
        (self.home / "config" / "quota.toml").write_text(SAMPLE_QUOTA_TOML, encoding="utf-8")
        self.bin_dir = self.tmp / "fake-bin"
        self.bin_dir.mkdir()
        self.now = "2026-12-30T16:06:00Z"

    def run_cli(
        self,
        args: list[str],
        *,
        now: str | None = None,
        t3_thread_id: str | None = "t3-demo-thread",
        extra_env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        env = dict(self.env)
        env["PATH"] = f"{self.bin_dir}{os.pathsep}{env.get('PATH', '')}"
        env["WAYSLATE_QUOTA_NOW"] = now or self.now
        if t3_thread_id is not None:
            env["T3CODE_THREAD_ID"] = t3_thread_id
        else:
            env.pop("T3CODE_THREAD_ID", None)
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            [sys.executable, str(BIN), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            stdin=subprocess.DEVNULL,
            check=False,
        )

    def install_fake_t3(self, payload: dict) -> None:
        f = self.tmp / "t3_limits.json"
        f.write_text(json.dumps(payload), encoding="utf-8")
        make_fake_probe(self.bin_dir, "t3", f)

    def test_schema_contract_is_valid_json_schema_and_validates_sample(self) -> None:
        schema = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["schema"]["const"], "wayslate-quota/v1")
        try:
            import jsonschema
            import tomllib
        except ImportError:
            return
        sample = tomllib.loads(SAMPLE_QUOTA_TOML)
        jsonschema.validate(instance=sample, schema=schema)

    def test_t3_live_strips_emails_scores_expiring_surplus_and_balances_wave(self) -> None:
        self.install_fake_t3(SAMPLE_T3_LIMITS)
        st = self.run_cli(["quota", "status", "--json"])
        self.assertEqual(st.returncode, 0, st.stderr)
        self.assertNotIn("example.invalid", st.stdout)
        self.assertNotIn("email", st.stdout.lower())

        pk = self.run_cli(["quota", "pick", "--type", "explore", "--risk", "low", "--size", "large", "--count", "6", "--reserve", "--json"])
        self.assertEqual(pk.returncode, 0, pk.stderr)
        data = json.loads(pk.stdout)
        self.assertEqual(data["action"], "dispatch")
        self.assertTrue(data["reserved"])
        self.assertEqual(data["allocated_count"], 6)
        self.assertEqual(data["picks"][0]["instance"], "agy:shared")
        self.assertIn("expiring-7d-surplus", " ".join(data["picks"][0]["reasons"]))
        chosen = {p["instance"] for p in data["picks"]}
        self.assertGreaterEqual(len(chosen), 2, f"expected wave spread, got {chosen}")
        self.assertNotIn("local_cmd", data["picks"][0])

    def test_escalate_gate_atomic_reserve_and_per_window_snapshots(self) -> None:
        # Escalate gate precedes throttle and NEVER reserves without --escalate-ok (only escalate candidate available).
        esc_cfg = self.tmp / "esc_only.toml"
        esc_cfg.write_text(
            'schema = "wayslate-quota/v1"\n'
            '[instances."claude:primary"]\nprovider = "claude"\nt3_instance_id = "claudePrimary"\nmodels = ["claude-frontier"]\n'
            '[task_routing.debug]\ndefault_size = "medium"\ncandidates = [\n'
            '  { provider = "claude", model = "claude-frontier", options = { effort = "high" }, tier = "escalate" },\n]\n',
            encoding="utf-8",
        )
        tight = json.loads(json.dumps(SAMPLE_T3_LIMITS))
        for a in tight["accounts"]:
            if a["driver"] == "claudeAgent":
                a["limits"]["windows"][0]["usedPercent"] = 90
        self.install_fake_t3(tight)
        pk = self.run_cli([
            "quota", "pick", "--config", str(esc_cfg), "--type", "debug", "--risk", "high",
            "--provider", "claude", "--allow-reserve", "--reserve", "--json",
        ])
        self.assertEqual(pk.returncode, 0, pk.stderr)
        d = json.loads(pk.stdout)
        self.assertEqual(d["action"], "escalate_needs_ok")
        self.assertFalse(d["reserved"])

        # Per-window manual snapshot: updating ONLY 7d preserves pending 5h burn.
        self.assertEqual(self.run_cli(["quota", "set", "codex:primary", "--used-5h", "80", "--reset-5h", "+2h"], now="2026-12-30T16:00:00Z").returncode, 0)
        self.assertEqual(self.run_cli(["quota", "record", "--instance", "codex:primary", "--type", "impl-scoped", "--weight", "10", "--task-id", "dup-1"], now="2026-12-30T16:01:00Z").returncode, 0)
        # Duplicate task-id is idempotent.
        self.assertEqual(self.run_cli(["quota", "record", "--instance", "codex:primary", "--type", "impl-scoped", "--weight", "10", "--task-id", "dup-1"], now="2026-12-30T16:01:05Z").returncode, 0)
        self.assertEqual(self.run_cli(["quota", "set", "codex:primary", "--used-7d", "25", "--reset-7d", "+3d"], now="2026-12-30T16:02:00Z").returncode, 0)
        st = json.loads(self.run_cli(["quota", "status", "--no-probe", "--json"], now="2026-12-30T16:03:00Z").stdout)
        cx = next(x for x in st["instances"] if x["instance"] == "codex:primary")
        self.assertAlmostEqual(cx["effective_5h_pct"], 90.0)
        self.assertAlmostEqual(cx["effective_7d_pct"], 25.0)

        # Atomic concurrent --reserve on 75% against 85% ceiling (15% reserve floor): at most ONE 10% task succeeds.
        self.assertEqual(self.run_cli(["quota", "set", "claude:primary", "--used-5h", "75", "--reset-5h", "+2h"], now="2026-12-30T16:04:00Z").returncode, 0)

        def reserve_one(_: int) -> dict:
            r = self.run_cli(
                ["quota", "pick", "--type", "impl-broad", "--risk", "low", "--size", "large", "--effort", "medium", "--provider", "claude", "--pool", "primary", "--reserve", "--no-probe", "--json"],
                now="2026-12-30T16:05:00Z",
            )
            return json.loads(r.stdout)

        with ThreadPoolExecutor(max_workers=2) as ex:
            results = list(ex.map(reserve_one, range(2)))
        self.assertEqual(sum(1 for r in results if r["reserved"]), 1)
        self.assertEqual(sum(1 for r in results if r["action"] == "wait_for_reset"), 1)

    def test_v2_reserve_floor_pacing_expiring_5h_equalization_cost_mult_and_overrides(self) -> None:
        # 1. Protected 15% 5h reserve floor (hard=85%): 81%+small@low(1.62%) OK, 81%+medium@medium(5%) blocked,
        #    --allow-reserve -> throttle/TIGHT, 100% stays BLOCKED even with --allow-reserve.
        self.assertEqual(self.run_cli(["quota", "set", "codex:primary", "--used-5h", "81", "--reset-5h", "+2h", "--used-7d", "10", "--reset-7d", "+3d"]).returncode, 0)
        pk_ok = json.loads(self.run_cli(["quota", "pick", "--type", "impl-scoped", "--risk", "low", "--size", "small", "--provider", "codex", "--no-probe", "--json"]).stdout)
        self.assertEqual(pk_ok["action"], "dispatch")
        self.assertAlmostEqual(pk_ok["picks"][0]["weight_5h"], 1.62, delta=0.05)

        pk_blk = json.loads(self.run_cli(["quota", "pick", "--type", "impl-scoped", "--risk", "low", "--size", "medium", "--effort", "medium", "--provider", "codex", "--no-probe", "--json"]).stdout)
        self.assertEqual(pk_blk["action"], "wait_for_reset")

        pk_ov = json.loads(self.run_cli(["quota", "pick", "--type", "impl-scoped", "--risk", "low", "--size", "medium", "--effort", "medium", "--provider", "codex", "--allow-reserve", "--no-probe", "--json"]).stdout)
        self.assertEqual(pk_ov["action"], "throttle")
        self.assertEqual(pk_ov["picks"][0]["status"], "TIGHT")

        self.assertEqual(self.run_cli(["quota", "set", "codex:primary", "--used-5h", "100", "--reset-5h", "+2h"]).returncode, 0)
        pk_ex = json.loads(self.run_cli(["quota", "pick", "--type", "impl-scoped", "--risk", "low", "--provider", "codex", "--allow-reserve", "--no-probe", "--json"]).stdout)
        self.assertEqual(pk_ex["action"], "wait_for_reset")

        # 2. All over weekly pace -> equalizes by picking the account with MORE remaining weekly quota.
        for inst, u7 in (("claude:primary", "75"), ("claude:shared", "55"), ("codex:primary", "60"), ("agy:primary", "80"), ("agy:shared", "70")):
            self.assertEqual(self.run_cli(["quota", "set", inst, "--used-5h", "20", "--reset-5h", "+3h", "--used-7d", u7, "--reset-7d", "+3d12h"]).returncode, 0)
        pk_eq = json.loads(self.run_cli(["quota", "pick", "--type", "impl-scoped", "--risk", "low", "--no-probe", "--json"]).stdout)
        self.assertEqual(pk_eq["picks"][0]["instance"], "claude:shared")

        # 3. Expiring 5h window (40m left) beats 4h left, AND day-7 under-pace (86% at 92% week) still captures expiring 5h.
        self.assertEqual(self.run_cli(["quota", "set", "claude:primary", "--used-5h", "10", "--reset-5h", "+40m", "--used-7d", "86", "--reset-7d", "+13h"]).returncode, 0)
        self.assertEqual(self.run_cli(["quota", "set", "claude:shared", "--used-5h", "55", "--reset-5h", "+4h", "--used-7d", "86", "--reset-7d", "+13h"]).returncode, 0)
        pk_d7 = json.loads(self.run_cli(["quota", "pick", "--type", "impl-scoped", "--risk", "low", "--provider", "claude", "--no-probe", "--json"]).stdout)
        self.assertEqual(pk_d7["picks"][0]["instance"], "claude:primary")
        self.assertIn("unused-5h-expiring", " ".join(pk_d7["picks"][0]["reasons"]))

        # 4. Model cost_multiplier (1.8x frontier vs 1.0x balanced) + auto-sizing (--files) + explicit overrides + effort_map.
        self.assertEqual(self.run_cli(["quota", "set", "claude:primary", "--used-5h", "70", "--reset-5h", "+2h", "--used-7d", "20", "--reset-7d", "+3d"]).returncode, 0)
        pk_heavy = json.loads(self.run_cli([
            "quota", "pick", "--type", "impl-broad", "--risk", "high", "--size", "large",
            "--instance", "claude:primary", "--model", "claude-frontier", "--no-probe", "--json",
        ]).stdout)
        self.assertEqual(pk_heavy["action"], "wait_for_reset")

        self.assertEqual(self.run_cli(["quota", "set", "claude:primary", "--used-5h", "20", "--reset-5h", "+3h", "--used-7d", "20", "--reset-7d", "+3d"]).returncode, 0)
        pk_files = json.loads(self.run_cli(["quota", "pick", "--type", "review", "--risk", "high", "--files", "8", "--no-probe", "--json"]).stdout)
        self.assertEqual(pk_files["size"], "large")
        self.assertTrue(pk_files["sizing"]["auto_sized"])
        self.assertEqual(pk_files["picks"][0]["effort"], "medium")

        pk_user = json.loads(self.run_cli([
            "quota", "pick", "--type", "review", "--risk", "high", "--files", "20",
            "--size", "xs", "--effort", "xhigh", "--instance", "claude:primary", "--model", "claude-frontier",
            "--no-probe", "--json",
        ]).stdout)
        self.assertEqual(pk_user["action"], "dispatch")
        self.assertEqual(pk_user["size"], "xs")
        self.assertEqual(pk_user["picks"][0]["options"]["effort"], "max")  # effort_map xhigh -> max

        # 5. MCP pick supports files, effort, allow_reserve, instance, model overrides.
        env = dict(self.env)
        env["WAYSLATE_QUOTA_NOW"] = self.now
        with patch.dict(os.environ, env, clear=True):
            mcp_server.set_policy(read_only=False, shared_only=False, profile="full")
            r_mcp = mcp_server.call_tool("wayslate_quota", {
                "action": "pick", "type": "review", "risk": "high", "files": 8,
                "effort": "xhigh", "instance": "claude:primary", "model": "claude-frontier", "no_probe": True,
            })
            self.assertFalse(r_mcp["isError"], r_mcp["content"][0]["text"])
            mcp_data = json.loads(r_mcp["content"][0]["text"])
            self.assertEqual(mcp_data["picks"][0]["options"]["effort"], "max")
            self.assertEqual(mcp_data["size"], "large")

        # 6. Adversarial v2 regressions: cross-type --model override, weight > 50 clamp, over-pace monotonicity,
        #    weekly hard cap immunity to --allow-reserve, impossible pins / empty pins, and measured > ledger-only.
        self.assertEqual(self.run_cli(["quota", "set", "claude:primary", "--used-5h", "75", "--reset-5h", "+2h", "--used-7d", "10", "--reset-7d", "+3d"]).returncode, 0)
        pk_cross = json.loads(self.run_cli([
            "quota", "pick", "--type", "explore", "--risk", "high", "--size", "large",
            "--instance", "claude:primary", "--model", "claude-frontier", "--no-probe", "--json",
        ]).stdout)
        self.assertEqual(pk_cross["action"], "wait_for_reset")

        self.assertEqual(self.run_cli(["quota", "set", "claude:primary", "--used-5h", "34", "--reset-5h", "+2h", "--used-7d", "10", "--reset-7d", "+3d"]).returncode, 0)
        pk_xl = json.loads(self.run_cli([
            "quota", "pick", "--type", "impl-broad", "--risk", "high", "--size", "xl", "--effort", "xhigh",
            "--instance", "claude:primary", "--model", "claude-frontier", "--no-probe", "--json",
        ]).stdout)
        self.assertEqual(pk_xl["action"], "wait_for_reset")
        rec_xl = self.run_cli([
            "quota", "record", "--instance", "claude:primary", "--type", "impl-broad",
            "--size", "xl", "--effort", "xhigh", "--model", "claude-frontier",
        ])
        self.assertEqual(rec_xl.returncode, 0, rec_xl.stderr)
        self.assertIn("weight=56.7%", rec_xl.stdout)
        self.assertEqual(self.run_cli(["quota", "complete", "--instance", "claude:primary"]).returncode, 0)

        self.assertEqual(self.run_cli(["quota", "set", "claude:primary", "--used-5h", "10", "--reset-5h", "+3h", "--used-7d", "60", "--reset-7d", "+5d14h"]).returncode, 0)
        self.assertEqual(self.run_cli(["quota", "set", "claude:shared", "--used-5h", "10", "--reset-5h", "+3h", "--used-7d", "70", "--reset-7d", "+2d5h"]).returncode, 0)
        pk_ovp = json.loads(self.run_cli(["quota", "pick", "--type", "impl-scoped", "--risk", "low", "--provider", "claude", "--no-probe", "--json"]).stdout)
        self.assertEqual(pk_ovp["picks"][0]["instance"], "claude:primary")

        self.assertEqual(self.run_cli(["quota", "set", "claude:primary", "--used-5h", "20", "--reset-5h", "+3h", "--used-7d", "97", "--reset-7d", "+1d"]).returncode, 0)
        pk_w7 = json.loads(self.run_cli([
            "quota", "pick", "--type", "impl-scoped", "--risk", "low",
            "--instance", "claude:primary", "--allow-reserve", "--no-probe", "--json",
        ]).stdout)
        self.assertEqual(pk_w7["action"], "wait_for_reset")

        self.assertNotEqual(self.run_cli(["quota", "pick", "--type", "explore", "--risk", "low", "--instance", "claude:primary", "--no-probe"]).returncode, 0)
        self.assertNotEqual(self.run_cli(["quota", "pick", "--type", "impl-broad", "--risk", "low", "--provider", "codex", "--model", "claude-frontier", "--no-probe"]).returncode, 0)
        self.assertNotEqual(self.run_cli(["quota", "pick", "--type", "explore", "--risk", "low", "--instance", "", "--no-probe"]).returncode, 0)
        self.assertNotEqual(self.run_cli(["quota", "pick", "--type", "explore", "--risk", "low", "--model", "", "--no-probe"]).returncode, 0)
        self.assertNotEqual(self.run_cli(["quota", "pick", "--type", "explore", "--risk", "low", "--pool", "", "--no-probe"]).returncode, 0)
        self.assertNotEqual(self.run_cli(["quota", "pick", "--type", "explore", "--risk", "low", "--current-instance", "", "--no-probe"]).returncode, 0)
        self.assertNotEqual(self.run_cli(["quota", "record", "--instance", "claude:primary", "--type", "explore", "--model", ""]).returncode, 0)

        # Empty-string MCP args rejected cleanly (pick + record).
        with patch.dict(os.environ, env, clear=True):
            mcp_server.set_policy(read_only=False, shared_only=False, profile="full")
            for bad_mcp in (
                {"action": "pick", "type": "explore", "risk": "low", "instance": "", "no_probe": True},
                {"action": "pick", "type": "explore", "risk": "low", "model": "", "no_probe": True},
                {"action": "pick", "type": "explore", "risk": "low", "pool": "", "no_probe": True},
                {"action": "pick", "type": "explore", "risk": "low", "current_instance": "", "no_probe": True},
                {"action": "record", "instance": "claude:primary", "type": "explore", "model": ""},
            ):
                self.assertTrue(mcp_server.call_tool("wayslate_quota", bad_mcp)["isError"], f"expected MCP error for {bad_mcp}")

        # Measured under-pace beats BOTH ledger-only AND partial 5h-only snapshot (per-window measured tracking).
        (self.home / ".wayslate-state" / "quota" / "snapshots.json").unlink()
        self.assertEqual(self.run_cli(["quota", "set", "claude:primary", "--used-5h", "2", "--reset-5h", "+3h", "--used-7d", "55", "--reset-7d", "+1d"]).returncode, 0)
        pk_meas = json.loads(self.run_cli(["quota", "pick", "--type", "impl-scoped", "--risk", "low", "--provider", "claude", "--no-probe", "--json"]).stdout)
        self.assertEqual(pk_meas["picks"][0]["instance"], "claude:primary")

        self.assertEqual(self.run_cli(["quota", "set", "claude:shared", "--used-5h", "2", "--reset-5h", "+3h"]).returncode, 0)
        pk_part = json.loads(self.run_cli(["quota", "pick", "--type", "impl-scoped", "--risk", "low", "--provider", "claude", "--no-probe", "--json"]).stdout)
        self.assertEqual(pk_part["picks"][0]["instance"], "claude:primary")

        # Cross-type --model override preserves bucket = "3p" AND unlisted model gets 1.5x fallback multiplier.
        b3p_cfg = self.tmp / "bucket3p.toml"
        b3p_cfg.write_text(
            SAMPLE_QUOTA_TOML
            .replace('models = ["gemini-fast", "gemini-pro"]', 'models = ["gemini-fast", "gemini-pro", "thirdparty-pro", "gemini-experimental"]')
            .replace(
                '{ provider = "agy", model = "gemini-pro", options = { thought_level = "low" }, high_risk_options = { thought_level = "medium" }, tier = "default", cost_multiplier = 1.2 },',
                '{ provider = "agy", model = "gemini-pro", options = { thought_level = "low" }, high_risk_options = { thought_level = "medium" }, tier = "default", cost_multiplier = 1.2 },\n'
                '  { provider = "agy", model = "thirdparty-pro", options = { thought_level = "low" }, tier = "default", bucket = "3p", cost_multiplier = 1.2 },',
            ),
            encoding="utf-8",
        )
        self.assertEqual(self.run_cli(["quota", "set", "agy:primary", "--used-5h", "99", "--reset-5h", "+2h", "--bucket", "3p", "--config", str(b3p_cfg)]).returncode, 0)
        self.assertEqual(self.run_cli(["quota", "set", "agy:shared", "--used-5h", "99", "--reset-5h", "+2h", "--bucket", "3p", "--config", str(b3p_cfg)]).returncode, 0)
        pk_3p = json.loads(self.run_cli([
            "quota", "pick", "--config", str(b3p_cfg), "--type", "debug", "--risk", "low",
            "--model", "thirdparty-pro", "--no-probe", "--json",
        ]).stdout)
        self.assertEqual(pk_3p["action"], "wait_for_reset")

        pk_un = json.loads(self.run_cli([
            "quota", "pick", "--config", str(b3p_cfg), "--type", "explore", "--risk", "low", "--size", "large",
            "--instance", "agy:primary", "--model", "gemini-experimental", "--no-probe", "--json",
        ]).stdout)
        self.assertAlmostEqual(pk_un["picks"][0]["cost_multiplier"], 1.5)
        self.assertAlmostEqual(pk_un["picks"][0]["weight_5h"], 15.0)

    def test_security_pre_argparse_escaped_toml_corrupt_cooldown_and_route_log(self) -> None:
        # 1. Pre-argparse secret & email rejection (exit 3, zero echo) including unknown leading flags.
        fake_gh = "gh" + "p_1234567890abcdef1234"
        for cmd in (
            ["quota", "record", "--instance", "alice@example.invalid", "--type", "explore"],
            ["--unknown-flag", "quota", "status", "alice@example.invalid"],
            ["quota", "pick", "--type", fake_gh, "--risk", "low"],
            ["route-log", "log", "--model", f"claude:{fake_gh}:high", "--type", "explore", "--risk", "low", "--first-try", "yes", "--verdict", "ok"],
            ["route-log", "log", "--model", "codex:scoped:med", "--type", "explore", "--risk", "low", "--first-try", "yes", "--verdict", "ok", "--quota-5h", "alice@example.invalid"],
        ):
            r = self.run_cli(cmd)
            self.assertEqual(r.returncode, 3, f"expected exit 3 for {cmd}, got {r.returncode}: {r.stderr}")
            self.assertNotIn("example.invalid", r.stderr)
            self.assertNotIn(fake_gh, r.stderr)

        # 1b. Huge relative duration returns clean error (no OverflowError traceback).
        r_ovf = self.run_cli(["quota", "cooldown", "--instance", "codex:primary", "--reset-at", "+999999999d"])
        self.assertEqual(r_ovf.returncode, 1)
        self.assertIn("out of range", r_ovf.stderr)
        self.assertNotIn("Traceback", r_ovf.stderr)

        # 1c. Strict schema validation catches unknown keys, bad/falsy types, list enums, missing candidate model, and legacy schema_version.
        invalid_patches = (
            SAMPLE_QUOTA_TOML.replace('schema = "wayslate-quota/v1"', "schema_version = 1"),
            SAMPLE_QUOTA_TOML.replace("hard_5h_pct = 85.0", "hard_5h_pc = 85.0"),
            SAMPLE_QUOTA_TOML.replace("enabled = true", 'enabled = "false"', 1),
            SAMPLE_QUOTA_TOML.replace("windows = { session_mins = 300, weekly_mins = 10080 }", 'windows = "x"', 1),
            SAMPLE_QUOTA_TOML.replace('{ provider = "agy", model = "gemini-fast"', '{ provider = "agy"'),
            SAMPLE_QUOTA_TOML.replace("[defaults]\n", "defaults = false\n[unused_removed]\n").split("[unused_removed]")[0]
            + "\n[instances.\"codex:primary\"]\nprovider = \"codex\"\n",
            'schema = "wayslate-quota/v1"\nweights = []\n[instances."codex:primary"]\nprovider = "codex"\n',
            SAMPLE_QUOTA_TOML.replace('pool = "primary"', 'pool = ["primary"]', 1),
            SAMPLE_QUOTA_TOML.replace('tier = "default"', 'tier = ["default"]', 1),
            SAMPLE_QUOTA_TOML.replace("cost_multiplier = 0.6", "cost_multiplier = 0.0", 1),
            SAMPLE_QUOTA_TOML.replace("low = 0.65", "low = -1.0", 1),
        )
        for idx, bad_text in enumerate(invalid_patches):
            cfg_f = self.tmp / f"invalid_{idx}.toml"
            cfg_f.write_text(bad_text, encoding="utf-8")
            dr = self.run_cli(["quota", "doctor", "--no-probe", "--json", "--config", str(cfg_f)])
            self.assertEqual(dr.returncode, 1, f"invalid config #{idx} wrongly passed doctor")
            self.assertNotIn("Traceback", dr.stderr)

        # 1d. Manual snapshot without explicit reset_at expires after window duration (300m) on both read and _cmd_set carry-forward.
        self.assertEqual(self.run_cli(["quota", "set", "claude:primary", "--used-5h", "99"], now="2026-01-01T00:00:00Z").returncode, 0)
        st_exp = json.loads(self.run_cli(["quota", "status", "--no-probe", "--json"], now="2026-12-30T16:00:00Z").stdout)
        cp = next(x for x in st_exp["instances"] if x["instance"] == "claude:primary")
        self.assertAlmostEqual(cp["effective_5h_pct"], 0.0)
        self.assertEqual(cp["source"], "ledger-only")
        # Carrying forward via --used-7d drops the expired 5h window instead of keeping 99%.
        self.assertEqual(self.run_cli(["quota", "set", "claude:primary", "--used-7d", "20"], now="2026-12-30T16:01:00Z").returncode, 0)
        st_cf = json.loads(self.run_cli(["quota", "status", "--no-probe", "--json"], now="2026-12-30T16:02:00Z").stdout)
        cp_cf = next(x for x in st_cf["instances"] if x["instance"] == "claude:primary")
        self.assertAlmostEqual(cp_cf["effective_5h_pct"], 0.0)
        self.assertAlmostEqual(cp_cf["effective_7d_pct"], 20.0)

        # 2. Escaped email in invalid instance key never leaks in doctor.
        bad_cfg = self.tmp / "bad_quota.toml"
        bad_cfg.write_text(SAMPLE_QUOTA_TOML + '\n[instances."leak\\u0040example.invalid"]\nprovider = "agy"\n', encoding="utf-8")
        doc = self.run_cli(["quota", "doctor", "--no-probe", "--json", "--config", str(bad_cfg)])
        self.assertEqual(doc.returncode, 1)
        self.assertNotIn("example.invalid", doc.stdout)
        self.assertNotIn("example.invalid", doc.stderr)

        # 3. Null cooldown entry fails closed.
        qdir = self.home / ".wayslate-state" / "quota"
        qdir.mkdir(parents=True, exist_ok=True)
        (qdir / "cooldowns.json").write_text('{"codex:primary": null}\n', encoding="utf-8")
        if os.name != "nt":
            os.chmod(qdir / "cooldowns.json", 0o600)
        r_cd = self.run_cli(["quota", "pick", "--type", "impl-scoped", "--risk", "low", "--provider", "codex", "--no-probe"])
        self.assertNotEqual(r_cd.returncode, 0)
        self.assertIn("corrupted cooldown entry", r_cd.stderr)
        (qdir / "cooldowns.json").unlink()

        # 4. route-log with --instance, --quota-5h/7d, --rerouted-from, --settle-quota (default + 3p bucket & task-id), and --by-instance.
        self.assertEqual(self.run_cli(["quota", "set", "agy:primary", "--used-5h", "10", "--bucket", "3p"]).returncode, 0)
        self.assertEqual(self.run_cli(["quota", "record", "--instance", "agy:primary", "--type", "explore", "--weight", "15", "--bucket", "3p", "--task-id", "t3p-1"]).returncode, 0)
        rl3p = self.run_cli([
            "route-log", "log", "--model", "agy:pro:high", "--type", "explore",
            "--risk", "low", "--first-try", "yes", "--verdict", "ok",
            "--instance", "agy:primary", "--settle-quota", "--quota-bucket", "3p", "--task-id", "t3p-1",
        ])
        self.assertEqual(rl3p.returncode, 0, rl3p.stderr)
        st3p = json.loads(self.run_cli(["quota", "status", "--no-probe", "--bucket", "3p", "--json"]).stdout)
        ap3p = next(x for x in st3p["instances"] if x["instance"] == "agy:primary")
        self.assertAlmostEqual(ap3p["effective_5h_pct"], 25.0)  # finished work was still spent after that snapshot

        self.assertEqual(self.run_cli(["quota", "record", "--instance", "codex:primary", "--type", "impl-scoped", "--weight", "5"]).returncode, 0)
        rl = self.run_cli([
            "route-log", "log", "--model", "codex:scoped:medium", "--type", "impl-scoped",
            "--risk", "low", "--first-try", "yes", "--verdict", "ok",
            "--instance", "codex:primary", "--quota-5h", "47", "--quota-7d", "7",
            "--rerouted-from", "claude:primary", "--settle-quota",
        ])
        self.assertEqual(rl.returncode, 0, rl.stderr)
        summ = self.run_cli(["route-log", "summary", "--days", "14", "--by-instance"])
        self.assertEqual(summ.returncode, 0, summ.stderr)
        self.assertIn("codex:primary", summ.stdout)
        self.assertIn("rerouted 1", summ.stdout)

        # Missing instance with --settle-quota rejected; unknown instance warns and returns 1.
        self.assertNotEqual(self.run_cli([
            "route-log", "log", "--model", "codex:scoped:medium", "--type", "impl-scoped",
            "--risk", "low", "--first-try", "yes", "--verdict", "ok", "--settle-quota",
        ]).returncode, 0)
        bad_settle = self.run_cli([
            "route-log", "log", "--model", "codex:scoped:medium", "--type", "impl-scoped",
            "--risk", "low", "--first-try", "yes", "--verdict", "ok",
            "--instance", "codex:missing", "--settle-quota",
        ])
        self.assertEqual(bad_settle.returncode, 1)
        self.assertIn("quota settlement failed", bad_settle.stderr)

    def test_mcp_wayslate_quota_read_only_and_shared_only_policies(self) -> None:
        env = dict(self.env)
        env["WAYSLATE_QUOTA_NOW"] = self.now
        env.pop("T3CODE_THREAD_ID", None)
        usage_file = self.tmp / "usage_cli.json"
        usage_file.write_text(json.dumps({
            "command": {"data": {"groups": [{"buckets": [
                {"id": "gemini-5h", "window": "5h", "remaining_fraction": 0.7},
                {"id": "gemini-weekly", "window": "weekly", "remaining_fraction": 0.8},
            ]}]}}
        }), encoding="utf-8")
        make_fake_probe(self.bin_dir, "agy-primary", usage_file)
        env["PATH"] = f"{self.bin_dir}{os.pathsep}{env.get('PATH', '')}"

        qdir = self.home / ".wayslate-state" / "quota"
        with patch.dict(os.environ, env, clear=True):
            # Under --read-only: status and non-reserving pick succeed and write ZERO files/locks/caches.
            mcp_server.set_policy(read_only=True, shared_only=False, profile="full")
            r_ro_st = mcp_server.call_tool("wayslate_quota", {"action": "status"})
            self.assertFalse(r_ro_st["isError"], r_ro_st["content"][0]["text"])
            self.assertFalse(qdir.exists(), "--read-only status must not create state dir, lock, or cache files")
            self.assertFalse(mcp_server.call_tool("wayslate_quota", {"action": "pick", "type": "explore", "risk": "low", "no_probe": True})["isError"])
            self.assertFalse(qdir.exists())

            r_res = mcp_server.handle_rpc({
                "jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": "wayslate_quota", "arguments": {"action": "pick", "type": "explore", "risk": "low", "reserve": True, "no_probe": True}},
            })
            self.assertTrue(r_res["result"]["isError"])
            self.assertIn("disabled by --read-only", r_res["result"]["content"][0]["text"])
            r_wr = mcp_server.handle_rpc({
                "jsonrpc": "2.0", "id": 2, "method": "tools/call",
                "params": {"name": "wayslate_quota", "arguments": {"action": "set", "instance": "codex:primary", "used_5h": 10}},
            })
            self.assertTrue(r_wr["result"]["isError"])
            self.assertIn("disabled by --read-only", r_wr["result"]["content"][0]["text"])

            # Full mode allows read + write.
            mcp_server.set_policy(read_only=False, shared_only=False, profile="full")
            r_set = mcp_server.call_tool("wayslate_quota", {"action": "set", "instance": "codex:primary", "used_5h": 35, "reset_5h": "+2h"})
            self.assertFalse(r_set["isError"], r_set["content"][0]["text"])
            r_st = mcp_server.call_tool("wayslate_quota", {"action": "status", "no_probe": True})
            self.assertFalse(r_st["isError"], r_st["content"][0]["text"])
            self.assertEqual(len(json.loads(r_st["content"][0]["text"])["instances"]), 5)

            # Under --shared-only: wayslate_quota is withheld completely.
            mcp_server.set_policy(read_only=False, shared_only=True, profile="full")
            r_sh = mcp_server.handle_rpc({
                "jsonrpc": "2.0", "id": 3, "method": "tools/call",
                "params": {"name": "wayslate_quota", "arguments": {"action": "status", "no_probe": True}},
            })
            self.assertTrue(r_sh["result"]["isError"])
            self.assertIn("disabled by --shared-only", r_sh["result"]["content"][0]["text"])
            mcp_server.set_policy()

    def test_portable_zipapp_runs_quota_and_route_log_settle(self) -> None:
        pyz = cached_zipapp(self.tmp / "wayslate.pyz")
        env = dict(self.env)
        env["WAYSLATE_QUOTA_NOW"] = self.now
        env["XDG_CACHE_HOME"] = str(self.tmp / "cache")
        r1 = subprocess.run(
            [sys.executable, "-I", str(pyz), "quota", "doctor", "--no-probe", "--json"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, stdin=subprocess.DEVNULL, check=False,
        )
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertTrue(json.loads(r1.stdout)["ok"])

        r2 = subprocess.run(
            [sys.executable, "-I", str(pyz), "quota", "pick", "--type", "explore", "--risk", "low", "--reserve", "--no-probe", "--json"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, stdin=subprocess.DEVNULL, check=False,
        )
        self.assertEqual(r2.returncode, 0, r2.stderr)
        picked = json.loads(r2.stdout)
        self.assertEqual(picked["action"], "dispatch")
        inst = picked["picks"][0]["instance"]
        res_id = picked["picks"][0]["reservation_id"]

        r3 = subprocess.run(
            [sys.executable, "-I", str(pyz), "route-log", "log", "--model", "agy:fast:high", "--type", "explore",
             "--risk", "low", "--first-try", "yes", "--verdict", "ok", "--instance", inst,
             "--settle-quota", "--task-id", res_id],
            capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, stdin=subprocess.DEVNULL, check=False,
        )
        self.assertEqual(r3.returncode, 0, r3.stderr)


if __name__ == "__main__":
    unittest.main()
