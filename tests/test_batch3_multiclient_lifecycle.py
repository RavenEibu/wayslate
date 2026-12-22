"""Regression tests for Batch 3: multi-client MCP install, Windows sync fallback/unsync, upgrade, apply review gate, and external skill install."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "tools" / "bin" / "wayslate"
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

from wayslate import mcp_server, sync  # noqa: E402


class Batch3MultiClientAndLifecycleTests(unittest.TestCase):
    def test_mcp_install_and_uninstall_across_2026_clients(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()

            # Claude Desktop (preserves existing server)
            claude_cfg = base / "claude.json"
            claude_cfg.write_text(json.dumps({"mcpServers": {"other": {"command": "foo"}}}), encoding="utf-8")
            mcp_server.install_mcp_client("claude-desktop", config_path=claude_cfg)
            data = json.loads(claude_cfg.read_text(encoding="utf-8"))
            self.assertIn("other", data["mcpServers"])
            self.assertEqual(data["mcpServers"]["wayslate"], {"command": "wayslate", "args": ["mcp"]})
            mcp_server.install_mcp_client("claude-desktop", uninstall=True, config_path=claude_cfg)
            data2 = json.loads(claude_cfg.read_text(encoding="utf-8"))
            self.assertIn("other", data2["mcpServers"])
            self.assertNotIn("wayslate", data2["mcpServers"])

            # VS Code / Copilot ("servers" key)
            vs_cfg = base / "vscode.json"
            mcp_server.install_mcp_client("copilot", config_path=vs_cfg)
            vs_data = json.loads(vs_cfg.read_text(encoding="utf-8"))
            self.assertEqual(vs_data["servers"]["wayslate"]["type"], "stdio")

            # OpenCode ("mcp" key)
            oc_cfg = base / "opencode.json"
            mcp_server.install_mcp_client("opencode", config_path=oc_cfg)
            oc_data = json.loads(oc_cfg.read_text(encoding="utf-8"))
            self.assertEqual(oc_data["mcp"]["wayslate"]["command"], ["wayslate", "mcp"])

            # Zed ("context_servers" key)
            zed_cfg = base / "zed.json"
            mcp_server.install_mcp_client("zed", config_path=zed_cfg)
            zed_data = json.loads(zed_cfg.read_text(encoding="utf-8"))
            self.assertEqual(zed_data["context_servers"]["wayslate"]["command"]["path"], "wayslate")

            # Codex TOML ("[mcp_servers.wayslate]")
            codex_cfg = base / "config.toml"
            codex_cfg.write_text('model = "gpt-5"\n\n[mcp_servers.other]\ncommand = "other"\n', encoding="utf-8")
            mcp_server.install_mcp_client("codex", config_path=codex_cfg)
            parsed = tomllib.loads(codex_cfg.read_text(encoding="utf-8"))
            self.assertEqual(parsed["model"], "gpt-5")
            self.assertIn("other", parsed["mcp_servers"])
            self.assertEqual(parsed["mcp_servers"]["wayslate"]["args"], ["mcp"])
            mcp_server.install_mcp_client("codex", uninstall=True, config_path=codex_cfg)
            parsed2 = tomllib.loads(codex_cfg.read_text(encoding="utf-8"))
            self.assertIn("other", parsed2["mcp_servers"])
            self.assertNotIn("wayslate", parsed2["mcp_servers"])

    def test_mcp_2025_protocol_and_new_tools(self) -> None:
        init = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        assert init is not None
        self.assertEqual(init["result"]["protocolVersion"], "2025-03-26")
        names = {t["name"] for t in mcp_server.TOOLS}
        self.assertTrue({"wayslate_where", "wayslate_fleet", "wayslate_team_status"} <= names)
        res_where = mcp_server.call_tool("wayslate_where", {})
        self.assertFalse(res_where["isError"], res_where)
        self.assertIn("wayslate-hosts/v1", res_where["content"][0]["text"])

    def test_init_project_extra_adapters(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "multi-ide"
            subprocess.run(
                [sys.executable, str(BIN), "init", str(proj), "--name", "Multi IDE", "--owner", "Sam", "--adapters", "all"],
                env=isolated_env(td),
                check=True,
                capture_output=True,
                text=True,
            )
            for rel in (
                "AGENTS.md",
                "CLAUDE.md",
                "GEMINI.md",
                ".github/copilot-instructions.md",
                ".cursor/rules/wayslate.mdc",
                ".windsurf/rules/wayslate.md",
            ):
                self.assertTrue((proj / rel).is_file(), f"missing adapter {rel}")

    def test_sync_windows_copy_fallback_and_unsync_preserves_user_skills(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            ws_home = base / "ws-home"
            provider_dir = base / "provider-skills"
            (ws_home / "skills" / "alpha").mkdir(parents=True)
            (ws_home / "skills" / "alpha" / "SKILL.md").write_text("---\nname: alpha\n---\n", encoding="utf-8")
            env = isolated_env(base, wayslate_home=ws_home)
            (ws_home / "config" / "providers.toml").write_text(
                f'[providers.claude]\nenabled = false\n'
                f'[providers.gemini]\nenabled = false\n'
                f'[providers.codex]\nskills_dir = {json.dumps(str(provider_dir))}\n',
                encoding="utf-8",
            )
            # Pre-existing user skill must never be touched
            (provider_dir / "user-owned").mkdir(parents=True)
            (provider_dir / "user-owned" / "SKILL.md").write_text("custom\n", encoding="utf-8")

            with patch.dict(os.environ, env, clear=True):
                rc = sync.refresh(ws_home, only="codex", force_copy=True)
                self.assertEqual(rc, 0)
                copied = provider_dir / "alpha"
                self.assertTrue(copied.is_dir() and not copied.is_symlink())
                self.assertTrue((copied / sync.MANAGED_MARKER).is_file())

                rc_un = sync.unsync(ws_home, only="codex")
                self.assertEqual(rc_un, 0)
                self.assertFalse(copied.exists())
                self.assertTrue((provider_dir / "user-owned" / "SKILL.md").is_file())

    def test_upgrade_refreshes_core_preserves_user_and_retired(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            ws_home = base / "ws-home"
            env = isolated_env(base, wayslate_home=ws_home)
            subprocess.run([sys.executable, str(BIN), "init-home"], env=env, check=True, capture_output=True)

            # Simulate outdated core.md, custom user.md, locally modified skill, and retired skill
            (ws_home / "rules" / "core.md").write_text("# Old Core\n", encoding="utf-8")
            (ws_home / "rules" / "user.md").write_text("# My Personal Rules\nKeep me!\n", encoding="utf-8")
            (ws_home / "skills" / "learn" / "SKILL.md").write_text("# Custom Learn\n", encoding="utf-8")
            (ws_home / "catalog" / "retired" / "diagnose").mkdir(parents=True, exist_ok=True)
            (ws_home / "catalog" / "retired" / "diagnose" / "SKILL.md").write_text("retired\n", encoding="utf-8")
            import shutil
            shutil.rmtree(ws_home / "skills" / "diagnose", ignore_errors=True)

            res = subprocess.run([sys.executable, str(BIN), "upgrade", "--no-sync"], env=env, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertNotEqual((ws_home / "rules" / "core.md").read_text(encoding="utf-8"), "# Old Core\n")
            self.assertIn("Keep me!", (ws_home / "rules" / "user.md").read_text(encoding="utf-8"))
            self.assertEqual((ws_home / "skills" / "learn" / "SKILL.md").read_text(encoding="utf-8"), "# Custom Learn\n")
            self.assertFalse((ws_home / "skills" / "diagnose").exists())

    def test_apply_candidate_gate_and_external_skill_install(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            ws_home = base / "ws-home"
            env = isolated_env(base, wayslate_home=ws_home)
            subprocess.run([sys.executable, str(BIN), "init-home", "--no-seed"], env=env, check=True, capture_output=True)

            # External skill with secret is rejected
            bad_ext = base / "bad-skill"
            bad_ext.mkdir()
            (bad_ext / "SKILL.md").write_text(
                "---\nname: bad-skill\n---\nKey " + "ghp_" + "0123456789abcdef0123456789\n",
                encoding="utf-8",
            )
            res_bad = subprocess.run([sys.executable, str(BIN), "skills", "install", str(bad_ext)], env=env, capture_output=True, text=True)
            self.assertNotEqual(res_bad.returncode, 0)

            # Valid external skill stages proposal and applies cleanly
            good_ext = base / "good-skill"
            good_ext.mkdir()
            (good_ext / "SKILL.md").write_text("---\nname: good-skill\ndescription: Good\n---\nSteps.\n", encoding="utf-8")
            subprocess.run([sys.executable, str(BIN), "skills", "install", str(good_ext)], env=env, check=True, capture_output=True)
            patch_file, = (ws_home / "learning" / "proposals").glob("*-install-good-skill-*.patch")

            # Nominate a lesson and verify --candidate blocks until approved
            lesson_out = subprocess.run(
                [sys.executable, str(BIN), "learn", "ext-note"],
                input="Verified external skill workflow.\n",
                env=env,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            lesson_name = Path(lesson_out).name
            nom = json.loads(subprocess.run(
                [sys.executable, str(BIN), "review", "nominate", lesson_name, "--origin", "HUMAN_NOMINATED", "--ownership-level", "PROJECT", "--severity", "LOW"],
                env=env,
                check=True,
                capture_output=True,
                text=True,
            ).stdout)
            cid = nom["candidate_id"]

            # Before approval -> must fail
            blocked = subprocess.run([sys.executable, str(BIN), "apply", "--yes", patch_file.name, "--candidate", cid], env=env, capture_output=True, text=True)
            self.assertNotEqual(blocked.returncode, 0)

            # After approval -> succeeds
            subprocess.run(
                [sys.executable, str(BIN), "review", "decide", cid, "APPROVE_FOR_PROMOTION", "--patch", str(patch_file), "--reason", "Reviewed and verified", "--yes"],
                env=env,
                check=True,
                capture_output=True,
                text=True,
            )
            command = [sys.executable, str(BIN), "apply", patch_file.name, "--candidate", cid]
            unattended = subprocess.run(command, env=env, capture_output=True, text=True, input="")
            self.assertIn("requires --yes", unattended.stderr)
            original = patch_file.read_bytes()
            patch_file.write_bytes(original + b"\n")
            changed = subprocess.run([*command, "--yes"], env=env, capture_output=True, text=True)
            self.assertIn("does not cover", changed.stderr)
            patch_file.write_bytes(original)
            applied = subprocess.run([sys.executable, str(BIN), "apply", "--yes", patch_file.name, "--candidate", cid], env=env, capture_output=True, text=True)
            self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
            self.assertTrue((ws_home / "skills" / "good-skill" / "SKILL.md").is_file())


if __name__ == "__main__":
    unittest.main()
