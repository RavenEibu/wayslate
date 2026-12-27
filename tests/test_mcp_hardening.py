"""Server restrictions, client entries and bounded frames."""
import contextlib
import io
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

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "tools/bin/wayslate"
sys.path.insert(0, str(ROOT / "tools"))

import build_zipapp
from wayslate import client_config, index, mcp_server


def tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


class Fixture(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = isolated_env(self.base)
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        self.home = self.base / "home"
        self.addCleanup(mcp_server.set_policy)

    def write(self, files):
        for name, text in files.items():
            (self.base / name).parent.mkdir(parents=True, exist_ok=True)
            (self.base / name).write_text(text, encoding="utf-8")

    def cli(self, *args, code=0, **options):
        result = subprocess.run([sys.executable, str(BIN), *args], env=self.env, cwd=self.base,
                                capture_output=True, text=True, **options)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    def call(self, name, /, **arguments):
        reply = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                       "params": {"name": "wayslate_" + name, "arguments": arguments}})
        if "error" in reply:
            return True, reply["error"]["message"]
        return reply["result"]["isError"], reply["result"]["content"][0]["text"]

    def names(self):
        reply = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        return {tool["name"].removeprefix("wayslate_") for tool in reply["result"]["tools"]}

    def uris(self):
        return {item["uri"] for item in mcp_server.list_resources()}


class PolicyTests(Fixture):
    def populate(self):
        self.write({
            "home/config/knowledge.toml":
                '[roots.shared]\npath="../shared"\nvisibility="shared"\nexclude=["omit*"]\n'
                f'[roots.vault]\npath="../vault"\nowner={json.dumps(index.login())}\n'
                f'[roots.nested]\npath="../mixed/nested"\nowner={json.dumps(index.login())}\n'
                '[roots.mixed]\npath="../mixed"\nvisibility="shared"\n',
            "home/rules/user.md": "Always SECRETRULE.", "home/rules/core.md": "Local core.",
            "home/skills/own/SKILL.md": "---\nname: own\ndescription: SECRETSKILL\n---\n",
            "home/learning/inbox/a.md": "---\nsha: x\n---\n\nSECRETLESSON\n",
            "shared/a.md": "needle public", "shared/omit.md": "omitted", "shared/proposals/p.md": "draft",
            "shared/.env": "hidden", "vault/v.md": "needle SECRETVAULT",
            "mixed/m.md": "needle mixed", "mixed/nested/n.md": "needle SECRETNESTED",
        })
        self.cli("index", "build")

    def test_new_tools_and_private_rules_resource(self):
        self.populate()
        self.assertEqual(len(mcp_server.TOOLS), 18)
        error, text = self.call("rules_list")
        self.assertFalse(error, text)
        self.assertEqual([(r["scope"], r["text"]) for r in json.loads(text)["rules"]],
                         [("core", "Local core."), ("user", "Always SECRETRULE.")])
        self.assertEqual(["uri" in r for r in json.loads(text)["rules"]], [False, True])
        self.assertEqual(len(json.loads(self.call("rules_list", scope="user")[1])["rules"]), 1)
        self.assertTrue(self.call("rules_list", scope="all")[0])
        self.assertEqual(json.loads(self.call("review_list")[1]), [])
        self.assertEqual(json.loads(self.call("review_list", inbox=True)[1])["pending"][0]["summary"], "SECRETLESSON")
        self.assertIn("wayslate://home/rules/user.md", self.uris())
        self.assertIn("SECRETRULE", json.dumps(mcp_server.read_resource("wayslate://home/rules/user.md")))
        for uri in ("wayslate://home/rules/../config/knowledge.toml", "wayslate://home/library.md"):
            with self.assertRaises(ValueError):
                mcp_server.read_resource(uri)

    def test_read_only_creates_nothing_on_an_empty_home(self):
        before = tree(self.base)
        mcp_server.set_policy(read_only=True)
        self.assertNotIn("learn", self.names())
        self.assertIn("--read-only", self.call("learn", slug="x", note="y")[1])
        error, text = self.call("ask", question="anything")
        self.assertTrue(error)
        self.assertIn("Run `wayslate start .`", text)
        self.call("ask_check", draft_text="Claim [x].")
        self.call("review_list", inbox=True)
        self.call("rules_list")
        self.call("doctor", home=True)
        self.assertEqual(tree(self.base), before)
        self.assertFalse((self.home / ".wayslate-state").exists())

    def test_read_only_answers_can_still_be_checked(self):
        self.populate()
        before = tree(self.home)
        mcp_server.set_policy(read_only=True)
        error, text = self.call("ask", question="public", shared=True)
        self.assertFalse(error, text)
        ref = text.split("\n[", 1)[1].split("]", 1)[0]
        self.assertFalse(self.call("ask_check", draft_text=f"A needle [{ref}].", shared=True)[0])
        self.assertTrue(self.call("ask_check", draft_text="A needle [other].", shared=True)[0])
        self.assertEqual(tree(self.home), before)

    def test_a_check_with_no_earlier_question_explains_it_without_a_path(self):
        self.populate()
        for arguments in ({}, {"shared": True}):
            error, text = self.call("ask_check", draft_text="Claim [x].", **arguments)
            self.assertTrue(error)
            self.assertIn("no saved evidence pack", text)
            self.assertIn("wayslate_ask", text)
            for leaked in ("Errno", "last-pack-", ".wayslate-state", str(self.base)):
                self.assertNotIn(leaked, text)

    def test_shared_only_hides_private_material_everywhere(self):
        self.populate()
        self.enterContext(contextlib.chdir(self.base / "vault"))
        mcp_server.set_policy(shared_only=True)
        self.assertEqual({"learn", "review_list", "where", "fleet", "route", "check", "doctor", "team_status", "journal", "reflect"}
                         & self.names(), set())
        self.assertNotIn("wayslate://home/rules/user.md", self.uris())
        self.assertNotIn("wayslate://skills/own", self.uris())
        for uri in ("wayslate://home/rules/user.md", "wayslate://skills/own"):
            with self.assertRaises(ValueError):
                mcp_server.read_resource(uri)
        denied = [self.call(*c[:1], **c[1]) for c in (
            ("learn", {"slug": "a", "note": "b"}), ("review_list", {"inbox": True}), ("where", {}), ("fleet", {}),
            ("skill_read", {"name": "own"}), ("check", {}), ("check", {"repo": str(self.base / "vault")}),
            ("doctor", {"repo": str(self.base / "shared"), "home": True}), ("route", {"root": str(self.home)}),
            ("doctor", {"repo": str(self.base / "shared")}), ("check", {"repo": str(self.base / "shared")}),
            ("doctor", {"repo": str(self.base / "mixed")}), ("team_status", {"repo": str(self.base)}),
            ("journal", {}), ("journal", {"workspace": str(self.base / "shared")}), ("reflect", {}),
            ("reflect", {"workspace": str(self.base / "shared")}), ("ask", {"question": "needle", "include_journal": True}),
            *(("slice", {"path": str(self.base / p), "outline": True}) for p in (
                "home/rules/user.md", "home/learning/inbox/a.md", "home/.wayslate-state/index.sqlite", "vault/v.md",
                "mixed/nested/n.md", "shared/omit.md", "shared/proposals/p.md", "shared/.env")))]
        self.assertTrue(all(error for error, _ in denied), denied)
        allowed = [self.call("ask", question="needle", budget=9000), self.call("skills_list", include_catalog=True),
                   self.call("rules_list"), self.call("slice", path=str(self.base / "shared/a.md"), lines="1:1")]
        self.assertFalse(any(error for error, _ in allowed), allowed)
        self.assertIn("needle public", allowed[0][1])
        self.assertNotIn("SECRET", json.dumps(denied + allowed))
        self.assertEqual([r["scope"] for r in json.loads(allowed[2][1])["rules"]], ["core"])

    def test_flags_reach_the_running_server(self):
        self.populate()
        request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n"
        reply = json.loads(self.cli("mcp", "--read-only", "--shared-only", input=request).stdout)
        self.assertEqual({tool["name"].removeprefix("wayslate_") for tool in reply["result"]["tools"]},
                         {"ask", "ask_check", "slice", "skills_list", "skill_read", "rules_list", "replay"})


class InstallTests(Fixture):
    def test_every_format_carries_the_argument_list(self):
        args = ["/opt/way slate.pyz", "mcp", "--read-only"]
        for client in mcp_server.MCP_CLIENTS:
            path = self.base / f"{client}.cfg"
            with contextlib.redirect_stdout(io.StringIO()):
                mcp_server.install_mcp_client(client, config_path=path, command="python3", args=args)
            raw = path.read_text(encoding="utf-8")
            data = tomllib.loads(raw) if client == "codex" else json.loads(raw)
            entry = next(iter(data.values()))["wayslate"]
            command = entry["command"]
            if isinstance(command, dict):
                command = [command["path"], *command["args"]]
            elif isinstance(command, str):
                command = [command, *entry["args"]]
            self.assertEqual(command, ["python3", *args], client)

    def test_gemini_cli_and_antigravity_destinations(self):
        with patch.object(Path, "home", return_value=self.base):
            self.assertEqual(mcp_server._client_config_spec("gemini-cli"),
                             (self.base / ".gemini/settings.json", "json", "mcpServers"))
            self.assertEqual(mcp_server._client_config_spec("antigravity"),
                             (self.base / ".gemini/config/mcp_config.json", "json", "mcpServers"))

    def test_toml_replaces_an_argument_array_over_several_lines(self):
        raw = '[mcp_servers.wayslate]\ncommand = "a"\nargs = [\n  "x", # note\n  "y",\n]\nenabled = true\n[other]\nz = 1\n'
        parsed = tomllib.loads(client_config.edit_toml(raw, "b", False, ["mcp"]))
        self.assertEqual(parsed, {"mcp_servers": {"wayslate": {"command": "b", "args": ["mcp"], "enabled": True}},
                                  "other": {"z": 1}})

    def test_preview_never_shows_other_settings(self):
        entries = {"other": {"command": "x", "env": {"KEY": "CANARY1"}},
                   "wayslate": {"command": "old", "args": ["mcp"], "env": {"KEY": "CANARY2"}}}
        for client, key in (("claude-desktop", "mcpServers"), ("vscode", "servers"), ("zed", "context_servers")):
            path = self.base / f"{client}.json"
            original = json.dumps({"apiKey": "CANARY3", key: entries})
            path.write_text(original)
            for action in ("--install", "--uninstall"):
                shown = self.cli("mcp", action, client, "--config-path", str(path), "--dry-run")
                self.assertNotIn("CANARY", shown.stdout + shown.stderr)
                self.assertIn("old", shown.stdout)
            self.assertEqual(path.read_text(), original)
        zed_path = self.base / "zed-nested.json"
        zed_original = json.dumps({
            "context_servers": {
                "wayslate": {
                    "command": {
                        "path": "old",
                        "args": ["mcp"],
                        "env": {"MY_SECRET": "CANARY_ZED_ENV"},
                    }
                }
            }
        })
        zed_path.write_text(zed_original, encoding="utf-8")
        for action in ("--install", "--uninstall"):
            shown = self.cli("mcp", action, "zed", "--config-path", str(zed_path), "--dry-run")
            self.assertNotIn("CANARY_ZED_ENV", shown.stdout + shown.stderr)
        self.cli("mcp", "--install", "zed", "--config-path", str(zed_path))
        installed_zed = json.loads(zed_path.read_text(encoding="utf-8"))
        self.assertEqual(installed_zed["context_servers"]["wayslate"]["command"]["env"]["MY_SECRET"], "CANARY_ZED_ENV")

        path = self.base / "c.toml"
        path.write_text('key = "CANARY"\n[mcp_servers.other]\ncommand = "x"\nenv = {K = "CANARY"}\n')
        shown = self.cli("mcp", "--install", "codex", "--config-path", str(path), "--dry-run").stdout
        self.assertNotIn("CANARY", shown)
        self.assertIn('+    "wayslate": {', shown)

    def test_conflicting_flags_fail_before_any_work(self):
        for flags in (["--install", "codex", "--uninstall", "codex"], ["--http", "127.0.0.1:0", "--install", "codex"],
                      ["--token-env", "X", "--allow-unauthenticated", "--http", "127.0.0.1:0"], ["--dry-run"],
                      ["--token-env", "X"], ["--command", "x"], ["--uninstall", "codex", "--command", "x"],
                      ["--install", "codex", "--command-arg", "x"], ["--uninstall", "codex", "--read-only"]):
            self.assertIn("usage:", self.cli("mcp", *flags, code=2).stderr, flags)

    def test_zipapp_entry_starts_the_same_archive(self):
        pyz = build_zipapp.build_zipapp(self.base / "wayslate.pyz")
        config = self.base / "claude.json"
        subprocess.run([sys.executable, "wayslate.pyz", "mcp", "--install", "claude-code", "--shared-only",
                        "--config-path", str(config)], cwd=self.base, env=self.env, check=True, capture_output=True)
        entry = json.loads(config.read_text())["mcpServers"]["wayslate"]
        self.assertEqual(entry, {"command": sys.executable, "args": [str(pyz.resolve()), "mcp", "--shared-only"]})
        reply = subprocess.run([entry["command"], *entry["args"]], cwd="/" if os.name == "posix" else None,
                               env=self.env, input='{"jsonrpc":"2.0","id":7,"method":"ping"}\n',
                               text=True, capture_output=True, check=True)
        self.assertEqual(json.loads(reply.stdout)["id"], 7)


class FrameTests(unittest.TestCase):
    def test_oversized_and_malformed_frames_leave_the_next_message_readable(self):
        ping = b'{"jsonrpc":"2.0","id":1,"method":"ping"}'
        body = b"Content-Length: %d\r\n\r\n" % len(ping) + ping
        cases = {
            "long line": b"[" + b"1," * 600 + b"1]\n",
            "long body": b"Content-Length: 5000\r\n\r\n" + b"x" * 5000,
            "long first header": b"Content-Length: " + b" " * 200 + b"2\r\n\r\n",
            "long other header": b"Content-Length: 0\r\nX: " + b"y" * 5000 + b"\r\n\r\n",
            "long other header with body": b"Content-Length: 50\r\nX-Huge: " + b"y" * 200 + b"\r\n\r\n" + b"Z" * 50,
            "two lengths": b"Content-Length: 0\r\nContent-Length: 1\r\n\r\n",
            "negative": b"Content-Length: -1\r\n\r\n",
            "no length": b"Content-Type: application/json\r\n\r\n",
        }
        with patch.object(mcp_server, "MAX_FRAME_BYTES", 1000), patch.object(mcp_server, "MAX_HEADER_LINE", 100):
            for name, raw in cases.items():
                stream = io.BytesIO(raw + body)
                with self.assertRaises(ValueError, msg=name):
                    mcp_server._read_stdio_message(stream)
                self.assertEqual(mcp_server._read_stdio_message(stream)[0]["id"], 1, name)
        typed = b"Content-Type: application/json\r\n" + body
        self.assertEqual(mcp_server._read_stdio_message(io.BytesIO(typed))[1], "lsp")
        with self.assertRaisesRegex(ValueError, "nested"):
            mcp_server._read_stdio_message(io.BytesIO(b"[" * 200_000 + b"\n"))


if __name__ == "__main__":
    unittest.main()
