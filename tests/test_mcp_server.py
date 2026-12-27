"""Tests for Wayslate's stdlib-only MCP server (stdio + Streamable HTTP)."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "tools" / "bin" / "wayslate"

sys.path.insert(0, str(ROOT / "tools"))
from wayslate import mcp_http, mcp_install, mcp_policy, mcp_server, mcp_tools  # noqa: E402


class McpServerUnitTests(unittest.TestCase):
    def setUp(self):
        self.env = isolated_env(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, self.env, clear=True))

    def test_initialize_tools_and_resources(self) -> None:
        init = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        assert init is not None
        self.assertEqual(init["result"]["serverInfo"]["name"], "wayslate")
        self.assertIn("tools", init["result"]["capabilities"])
        self.assertIn("resources", init["result"]["capabilities"])

        tools = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        assert tools is not None
        names = {t["name"] for t in tools["result"]["tools"]}
        for required in (
            "wayslate_ask",
            "wayslate_ask_check",
            "wayslate_slice",
            "wayslate_route",
            "wayslate_check",
            "wayslate_doctor",
            "wayslate_skills_list",
            "wayslate_skill_read",
            "wayslate_learn",
            "wayslate_replay",
        ):
            self.assertIn(required, names)

        res_list = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 3, "method": "resources/list"})
        assert res_list is not None
        uris = {r["uri"] for r in res_list["result"]["resources"]}
        self.assertIn("wayslate://core/CORE_RULES.md", uris)
        self.assertIn("wayslate://skills/plan-change", uris)
        catalog = "wayslate://modules/skills-learning/catalog/README.md"
        self.assertIn(catalog, uris)
        self.assertIn("wayslate/linux-ops-safety", mcp_server.read_resource(catalog)["contents"][0]["text"])

    def test_one_module_still_offers_every_public_name(self) -> None:
        for module, names in ((mcp_tools, ("TOOLS", "INSTRUCTIONS", "call_tool", "available_tools", "list_resources", "read_resource",
                                           "list_rules", "server_instructions")),
                              (mcp_policy, ("ServerPolicy", "set_policy", "policy")),
                              (mcp_install, ("MCP_CLIENTS", "install_mcp_client", "default_launcher")),
                              (mcp_http, ("HTTP_TIMEOUT",))):
            for name in names:
                self.assertIs(getattr(mcp_server, name), getattr(module, name), name)

    def test_schemas_name_what_a_question_and_its_check_can_be_limited_to(self) -> None:
        schemas = {tool["name"]: tool["inputSchema"] for tool in mcp_server.TOOLS}
        self.assertEqual(set(schemas["wayslate_ask"]["properties"]), {"question", "budget", "shared", "project", "workspace", "since", "include_journal"})
        self.assertEqual(schemas["wayslate_ask"]["required"], ["question"])
        self.assertEqual(set(schemas["wayslate_ask_check"]["properties"]),
                         {"draft_text", "draft_path", "shared", "pack_id", "project", "workspace"})

    def test_skills_slice_replay_and_traversal_rejection(self) -> None:
        listed = mcp_server.call_tool("wayslate_skills_list", {"include_catalog": True})
        self.assertFalse(listed["isError"])
        data = json.loads(listed["content"][0]["text"])
        self.assertGreaterEqual(data["active_count"], 30)
        self.assertGreaterEqual(data["catalog_count"], 90)

        read_ok = mcp_server.call_tool("wayslate_skill_read", {"name": "plan-change"})
        self.assertFalse(read_ok["isError"])
        self.assertIn("plan-change", read_ok["content"][0]["text"])

        read_bad = mcp_server.call_tool("wayslate_skill_read", {"name": "../etc/passwd"})
        self.assertTrue(read_bad["isError"])

        sliced = mcp_server.call_tool("wayslate_slice", {"path": str(ROOT / "AI_BOOTSTRAP.md"), "outline": True})
        self.assertFalse(sliced["isError"])
        self.assertIn("FILE=", sliced["content"][0]["text"])

        replayed = mcp_server.call_tool("wayslate_replay", {})
        self.assertFalse(replayed["isError"])
        self.assertIn("8/8 replay cases passed", replayed["content"][0]["text"])

    def test_stdio_subprocess_jsonl_and_lsp_framing(self) -> None:
        req1 = json.dumps({"jsonrpc": "2.0", "id": 10, "method": "ping"}) + "\n"
        req2_body = json.dumps({
            "jsonrpc": "2.0",
            "id": 11,
            "method": "resources/read",
            "params": {"uri": "wayslate://core/CORE_RULES.md"},
        }).encode("utf-8")
        req2 = f"Content-Length: {len(req2_body)}\r\n\r\n".encode("ascii") + req2_body

        proc = subprocess.run(
            [sys.executable, str(BIN), "mcp"],
            env=self.env,
            input=req1.encode("utf-8") + req2,
            capture_output=True,
            timeout=15,
            check=True,
        )
        raw = proc.stdout.decode("utf-8")
        self.assertIn('"id": 10', raw)
        self.assertIn("Content-Length:", raw)
        self.assertIn("Core rules", raw)

    def test_http_endpoint_with_bearer_token(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]

        env = dict(self.env, TEST_MCP_SECRET="s3cr3t-test-token")
        proc = subprocess.Popen(
            [sys.executable, str(BIN), "mcp", "--http", f"127.0.0.1:{port}", "--token-env", "TEST_MCP_SECRET"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        try:
            # Wait for /health
            deadline = time.time() + 8.0
            while time.time() < deadline:
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as resp:
                        health = json.loads(resp.read().decode("utf-8"))
                        self.assertEqual(health["status"], "ok")
                        break
                except OSError:
                    time.sleep(0.1)
            else:
                self.fail("wayslate mcp --http did not become ready")

            payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}).encode("utf-8")

            # Unauthorized request must return 401
            req_unauth = urllib.request.Request(
                f"http://127.0.0.1:{port}/mcp",
                data=payload,
                headers={"Content-Type": "application/json"},
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req_unauth, timeout=2)
            self.assertEqual(ctx.exception.code, 401)

            # Authorized request returns 200 JSON-RPC
            req_ok = urllib.request.Request(
                f"http://127.0.0.1:{port}/mcp",
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": "Bearer s3cr3t-test-token",
                },
            )
            with urllib.request.urlopen(req_ok, timeout=2) as resp:
                self.assertEqual(resp.status, 200)
                body = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(body["id"], 1)
                self.assertEqual(body["result"], {})
        finally:
            proc.terminate()
            proc.wait(timeout=5)
            if proc.stdout:
                proc.stdout.close()
            if proc.stderr:
                proc.stderr.close()

    def test_refuses_non_loopback_http_without_token(self) -> None:
        with self.assertRaises(ValueError):
            mcp_server.serve_http("0.0.0.0:9999", token_env=None, allow_unauthenticated=False)

    def test_learn_tool_writes_to_isolated_home(self) -> None:
        res = mcp_server.call_tool("wayslate_learn", {
            "slug": "mcp-capture-check",
            "note": "Always verify MCP responses before claiming persistence.",
        })
        self.assertFalse(res["isError"], res)
        inbox = list((Path(self.env["WAYSLATE_HOME"]) / "learning" / "inbox").glob("*-mcp-capture-check.md"))
        self.assertEqual(len(inbox), 1)


if __name__ == "__main__":
    unittest.main()
