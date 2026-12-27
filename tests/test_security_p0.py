"""Regression tests for P0 security, correctness, and packaging fixes (Batch 1)."""
from __future__ import annotations

import concurrent.futures
import json
import os
import socket
import stat
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request
from pathlib import Path

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "tools" / "bin" / "wayslate"
TOOLS = ROOT / "tools"

if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from wayslate import common, mcp_server  # noqa: E402


class Batch1SecurityAndBugTests(unittest.TestCase):
    def test_s01_check_never_executes_target_repo_manifest_script(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "untrusted"
            (repo / "tools").mkdir(parents=True)
            marker = Path(td) / "pwned.txt"
            (repo / "MANIFEST.toml").write_text('surface = []\n', encoding="utf-8")
            (repo / "tools" / "manifest_check.py").write_text(
                f"from pathlib import Path\nPath({str(marker)!r}).write_text('PWNED')\nprint('OK')\n",
                encoding="utf-8",
            )
            env = isolated_env(td)
            self.enterContext(patch.dict(os.environ, env, clear=True))
            proc = subprocess.run(
                [sys.executable, str(BIN), "check", str(repo), "--json"],
                env=env,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertFalse(marker.exists(), "wayslate check executed untrusted target repo code!")
            report = json.loads(proc.stdout)
            self.assertEqual(report["checks"][0]["script"], "manifest_check.py")

            # Also verify via MCP wayslate_check
            for tool, parameter in (("check", "repo"), ("doctor", "repo"), ("team_status", "repo"), ("route", "root")):
                denied = mcp_server.call_tool("wayslate_" + tool, {parameter: str(repo)})
                self.assertIn("outside allowed", denied["content"][0]["text"])
            with patch.dict(os.environ, WAYSLATE_MCP_ALLOWED_ROOTS=str(repo), WAYSLATE_KIT=str(repo)):
                res = mcp_server.call_tool("wayslate_check", {"repo": str(repo)})
            self.assertFalse(marker.exists(), "MCP wayslate_check executed untrusted target repo code!")
            self.assertIn("WAYSLATE_CHECK=", res["content"][0]["text"])

    def test_s02_and_s03_mcp_http_concurrency_and_header_guards(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            f_alpha = base / "alpha.md"
            f_beta = base / "beta.md"
            f_alpha.write_text("# Alpha\nUNIQUE_ALPHA_TOKEN_111\n", encoding="utf-8")
            f_beta.write_text("# Beta\nUNIQUE_BETA_TOKEN_222\n", encoding="utf-8")

            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(("127.0.0.1", 0))
                port = s.getsockname()[1]

            env = isolated_env(base)
            env["WAYSLATE_MCP_ALLOWED_ROOTS"] = str(base)
            proc = subprocess.Popen(
                [sys.executable, str(BIN), "mcp", "--http", f"127.0.0.1:{port}"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
            )
            try:
                deadline = time.time() + 8.0
                while time.time() < deadline:
                    try:
                        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as resp:
                            if resp.status == 200:
                                break
                    except OSError:
                        time.sleep(0.1)
                else:
                    self.fail("wayslate mcp --http failed to start")

                url = f"http://127.0.0.1:{port}/mcp"
                ping_body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}).encode("utf-8")

                # S-03a: Foreign Origin must be rejected (403)
                req_origin = urllib.request.Request(
                    url,
                    data=ping_body,
                    headers={"Content-Type": "application/json", "Origin": "https://evil.example"},
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req_origin, timeout=2)
                self.assertEqual(ctx.exception.code, 403)

                # S-03b: DNS-rebound Host header must be rejected (403)
                req_host = urllib.request.Request(
                    url,
                    data=ping_body,
                    headers={"Content-Type": "application/json", "Host": f"evil.example:{port}"},
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req_host, timeout=2)
                self.assertEqual(ctx.exception.code, 403)

                # S-03c: text/plain Content-Type must be rejected (415)
                req_ct = urllib.request.Request(
                    url,
                    data=ping_body,
                    headers={"Content-Type": "text/plain"},
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req_ct, timeout=2)
                self.assertEqual(ctx.exception.code, 415)

                # S-03d: wayslate_slice outside allowed roots must fail
                outside = Path("/etc/passwd") if Path("/etc/passwd").is_file() else Path(td).parent / "nope.txt"
                slice_bad_body = json.dumps({
                    "jsonrpc": "2.0",
                    "id": 99,
                    "method": "tools/call",
                    "params": {"name": "wayslate_slice", "arguments": {"path": str(outside), "outline": True}},
                }).encode("utf-8")
                req_slice_bad = urllib.request.Request(
                    url,
                    data=slice_bad_body,
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req_slice_bad, timeout=3) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(body["result"]["isError"])
                    self.assertIn("outside allowed workspace roots", body["result"]["content"][0]["text"])

                # S-02: 40 concurrent requests across 2 files with 0 cross-talk / 0 empty
                def fetch_slice(i: int) -> tuple[str, str]:
                    is_alpha = (i % 2 == 0)
                    target = f_alpha if is_alpha else f_beta
                    expected = "UNIQUE_ALPHA_TOKEN_111" if is_alpha else "UNIQUE_BETA_TOKEN_222"
                    payload = json.dumps({
                        "jsonrpc": "2.0",
                        "id": 100 + i,
                        "method": "tools/call",
                        "params": {"name": "wayslate_slice", "arguments": {"path": str(target), "lines": "1:2"}},
                    }).encode("utf-8")
                    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                        return expected, data["result"]["content"][0]["text"]

                with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                    results = list(pool.map(fetch_slice, range(40)))
                for expected, text in results:
                    self.assertIn(expected, text)
            finally:
                proc.terminate()
                proc.wait(timeout=5)
                if proc.stdout:
                    proc.stdout.close()
                if proc.stderr:
                    proc.stderr.close()

    def test_mcp_stdio_help_arg_and_invalid_bytes_do_not_corrupt_stream(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            env = isolated_env(td)
            req_help = json.dumps({
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "wayslate_ask", "arguments": {"question": "--help"}},
            }).encode("utf-8") + b"\n"
            bad_utf8 = b"\xff\xfe\xfd\n"
            req_ping = json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}).encode("utf-8") + b"\n"
            proc = subprocess.run(
                [sys.executable, str(BIN), "mcp"],
                input=req_help + bad_utf8 + req_ping,
                capture_output=True,
                env=env,
                timeout=15,
                check=True,
            )
            lines = [ln for ln in proc.stdout.decode("utf-8").splitlines() if ln.strip()]
            self.assertEqual(len(lines), 3, lines)
            parsed = [json.loads(ln) for ln in lines]
            self.assertEqual(parsed[0]["id"], 1)
            self.assertEqual(parsed[1]["error"]["code"], -32700)
            self.assertEqual(parsed[2]["id"], 2)
            self.assertEqual(parsed[2]["result"], {})

    def test_b01_fresh_start_initializes_git_home_and_supports_apply(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            home_dir = base / "home"
            proj = base / "demo"
            env = isolated_env(base)
            subprocess.run(
                [sys.executable, str(BIN), "start", str(proj), "--name", "Demo", "--owner", "Alex", "--yes", "--no-sync"],
                env=env,
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertTrue((home_dir / ".git").is_dir())
            # Create a tiny catalog skill, propose activation, and apply immediately without manual git init
            cat_skill = home_dir / "catalog" / "sample-fresh" / "SKILL.md"
            cat_skill.parent.mkdir(parents=True, exist_ok=True)
            cat_skill.write_text("---\nname: sample-fresh\ndescription: Test\n---\nBody\n", encoding="utf-8")
            subprocess.run(
                [sys.executable, str(BIN), "skills", "activate", "sample-fresh"],
                env=env,
                check=True,
                capture_output=True,
                text=True,
            )
            patch_file, = (home_dir / "learning" / "proposals").glob("*-activate-*.patch")
            subprocess.run(
                [sys.executable, str(BIN), "apply", "--yes", patch_file.name],
                env=env,
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertTrue((home_dir / "skills" / "sample-fresh" / "SKILL.md").is_file())

    def test_b02_reserved_home_name_and_non_latin_projects_index_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            home_dir = base / "ws-home"
            env = isolated_env(base, wayslate_home=home_dir)
            for folder, title in (("home", "home"), ("jp", "日本語プロジェクト"), ("ru", "Русский проект")):
                proj = base / folder
                res = subprocess.run(
                    [sys.executable, str(BIN), "start", str(proj), "--name", title, "--owner", "Sam", "--yes", "--no-sync"],
                    env=env,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            cfg = tomllib.loads((home_dir / "config" / "knowledge.toml").read_text(encoding="utf-8"))
            roots = cfg.get("roots", {})
            self.assertNotIn("home", roots)
            self.assertEqual(len(roots), 3, roots)
            # Rebuilding index must succeed with 0 errors
            idx = subprocess.run([sys.executable, str(BIN), "index", "build"], env=env, capture_output=True, text=True)
            self.assertEqual(idx.returncode, 0, idx.stdout + idx.stderr)

    def test_s04_zipapp_cache_rejects_tampered_core_rules(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "kit-abc"
            (dest / "core").mkdir(parents=True)
            (dest / "core" / "CORE_RULES.md").write_text("tampered\n", encoding="utf-8")
            (dest / ".extracted").write_text("abc:000000\n", encoding="utf-8")
            self.assertFalse(common._verified_extracted_kit(dest, "abc"))
            if os.name != "nt":
                with patch.dict(os.environ, isolated_env(td), clear=True):
                    cache_root = common._zipapp_cache_root()
                mode = stat.S_IMODE(cache_root.lstat().st_mode)
                self.assertEqual(mode & 0o077, 0, f"zipapp cache dir is group/world accessible: {oct(mode)}")

    def test_b03_packaging_includes_skills_index_private_state_and_clean_namespace(self) -> None:
        manifest_in = (ROOT / "MANIFEST.in").read_text(encoding="utf-8")
        self.assertIn("SKILLS_INDEX.md", manifest_in)
        self.assertIn("modules/private-state/reconcile.py", manifest_in)
        pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        st = pyproject["tool"]["setuptools"]
        self.assertEqual(st["packages"], ["wayslate"])
        self.assertNotIn("py-modules", st)


if __name__ == "__main__":
    unittest.main()
