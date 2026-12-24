"""End-to-end tests for the single-file wayslate.pyz zipapp."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_zipapp  # noqa: E402
from wayslate._version import __version__  # noqa: E402


class ZipappTests(unittest.TestCase):
    def test_zipapp_runs_isolated_outside_repo(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            pyz = build_zipapp.build_zipapp(base / "wayslate.pyz")
            self.assertTrue(pyz.is_file())
            self.assertLess(pyz.stat().st_size, 2_000_000, "zipapp should remain compact (<2 MB)")

            with zipfile.ZipFile(pyz) as archive:
                self.assertFalse(any(name.startswith(("dev/", "tools/dev/")) for name in archive.namelist()))
                self.assertEqual(archive.read("share/wayslate/CHANGELOG.md"), (ROOT / "CHANGELOG.md").read_bytes())

            # Run from an isolated temp directory with clean environment (no repo on PYTHONPATH)
            env = isolated_env(base)

            ver = subprocess.run(
                [sys.executable, str(pyz), "--version"],
                cwd=base,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(ver.stdout.strip(), f"wayslate {__version__}")
            cache = Path(env["XDG_CACHE_HOME"]) / "wayslate-zipapp"
            self.assertFalse(cache.exists(), "--version should not extract the kit")
            example = ROOT / "examples/personal-gdrive"
            self.assertTrue((example / "storage-connector.json").is_file())
            doctor = subprocess.run([sys.executable, str(pyz), "doctor", str(example)],
                                    cwd=base, env=env, text=True, capture_output=True, check=True)
            self.assertNotIn("STORAGE_CONNECTOR_UNVERIFIED", doctor.stdout + doctor.stderr)
            self.assertIn("0 findings", doctor.stdout)

            consumer = base / "consumer"
            consumer.mkdir()
            (consumer / "upstream.lock.json").write_text('{"framework_version":"0.1.0"}', encoding="utf-8")
            update = subprocess.run([sys.executable, str(pyz), "rollout", "--check-update", str(consumer), "--json"],
                                    cwd=base, env=env, text=True, capture_output=True, check=True)
            info = json.loads(update.stdout)
            self.assertEqual(info["status"], "UPDATE_AVAILABLE")
            self.assertEqual(info["latest_version"], __version__)

            index = next(cache.glob("kit-*/SKILLS_INDEX.md"))
            self.assertTrue((index.parent / "modules/skills-learning/catalog/README.md").is_file())
            index.unlink()
            invalid = base / "invalid"
            invalid.mkdir()
            (invalid / "CONTEXT.toml").write_text("invalid toml", encoding="utf-8")
            result = subprocess.run([sys.executable, str(pyz), "check", str(invalid), "--json"],
                                    cwd=base, env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual(len(json.loads(result.stdout)["checks"]), 3)
            self.assertTrue(index.is_file())

            rep = subprocess.run(
                [sys.executable, str(pyz), "replay"],
                cwd=base,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("OK: 8/8 replay cases passed", rep.stdout)

            proj = base / "demo-app"
            proj.mkdir()
            started = subprocess.run(
                [
                    sys.executable,
                    str(pyz),
                    "start",
                    str(proj),
                    "--name",
                    "Demo App",
                    "--owner",
                    "Sam",
                    "--language",
                    "auto",
                    "--mode",
                    "solo",
                    "--yes",
                    "--no-sync",
                ],
                cwd=base,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("WAYSLATE_CHECK=PASS", started.stdout)

            doc = subprocess.run(
                [sys.executable, str(pyz), "doctor", str(proj)],
                cwd=base,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("0 findings", doc.stdout)

            # Verify MCP stdio also works directly from the single-file zipapp
            mcp_req = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n"
            mcp_req += json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}) + "\n"
            mcp = subprocess.run(
                [sys.executable, str(pyz), "mcp"],
                cwd=base,
                env=env,
                input=mcp_req,
                capture_output=True,
                text=True,
                check=True,
            )
            initialized, resp = map(json.loads, mcp.stdout.splitlines())
            self.assertEqual(initialized["result"]["serverInfo"]["version"], __version__)
            tool_names = {t["name"] for t in resp["result"]["tools"]}
            self.assertIn("wayslate_ask", tool_names)
            self.assertIn("wayslate_replay", tool_names)


if __name__ == "__main__":
    unittest.main()
