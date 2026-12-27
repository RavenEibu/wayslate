"""Regression tests for Batch 4: executable storage connectors, CLI gov group, short citations, GPU detection, receipt writer, and Apache-2.0 license."""
from __future__ import annotations

import hashlib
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
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "examples/storage-connector")]

import host_awareness  # noqa: E402
import storage_connector_drivers  # noqa: E402


class Batch4ConnectorsUxLicenseTests(unittest.TestCase):
    def test_executable_local_fs_connector_all_6_primitives(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            vault = base / "vault"
            cache = base / "cache"
            vault.mkdir()
            (vault / "context.md").write_text("# Context\nInitial state.\n", encoding="utf-8")

            manifest = {
                "schema_version": "wayslate-storage-connector/v1",
                "connector_id": "local-test-vault",
                "display_name": "Local Test Vault",
                "backend_type": "local_fs",
                "root_locator": str(vault),
                "storage_boundary": "LOCAL_ONLY",
                "approval_mode": "proposal_folder",
                "write_policy": "approved_apply",
                "freshness_token_kind": "content_sha256",
                "capabilities": {
                    "versioning": False,
                    "atomic_cas": True,
                    "offline_cache": True,
                    "branch_review": False,
                    "binary_attachments": True,
                },
                "auth": {"mode": "none"},
            }
            self.enterContext(patch.dict(os.environ, isolated_env(base / "operator"), clear=True))
            os.environ.pop("CODEX_HOME")  # the CODEX_ prefix marks an agent session
            conn = storage_connector_drivers.open_connector(manifest)

            # 1. list
            items = conn.list()
            self.assertEqual([i["path"] for i in items], ["context.md"])

            # 2. read + 3. stat_revision
            raw, rev = conn.read("context.md")
            self.assertIn(b"Initial state.", raw)
            st = conn.stat_revision("context.md")
            self.assertTrue(st["exists"])
            self.assertEqual(st["revision"], rev)

            # 4. stage_proposal (rejects inline secrets, stages valid proposal)
            with self.assertRaises(storage_connector_drivers.StorageConnectorError):
                conn.stage_proposal("bad.md", "token " + "ghp_" + "0123456789abcdef0123456789")
            staged = conn.stage_proposal("update-01.md", "# Context\nApproved update.\n")
            self.assertEqual(staged["path"], "proposals/update-01.md")

            # 5. commit_approved (rejects stale expected_revision, commits matching revision)
            with self.assertRaises(storage_connector_drivers.StorageConnectorError):
                conn.commit_approved("update-01.md", "context.md", expected_revision="sha256:stale")
            with self.assertRaisesRegex(storage_connector_drivers.StorageConnectorError, "APPROVAL_REQUIRED"):
                conn.commit_approved("update-01.md", "context.md", expected_revision=rev)
            storage_connector_drivers.issue_approval_receipt(
                conn, "update-01.md", "context.md", expected_revision=rev, confirm=lambda request, preview: True)
            committed = conn.commit_approved("update-01.md", "context.md", expected_revision=rev)
            self.assertEqual(committed["committed"], "context.md")
            new_raw, _ = conn.read("context.md")
            self.assertIn(b"Approved update.", new_raw)
            self.assertTrue((vault / "applied" / "update-01.md").is_file())

            # 6. sync_cache
            synced = conn.sync_cache(cache)
            self.assertGreaterEqual(synced["synced_files"], 1)
            self.assertTrue((cache / "context.md").is_file())

    def test_gov_subcommand_group_and_start_minimal(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            proj = base / "lean-proj"
            env = isolated_env(base, wayslate_home=base / "ws-home")
            res = subprocess.run([sys.executable, str(BIN), "gov", "replay"], env=env,
                                 capture_output=True, text=True, timeout=20)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("8/8 replay cases passed", res.stdout)

            st = subprocess.run(
                [sys.executable, str(BIN), "start", str(proj), "--name", "Lean", "--owner", "Sam", "--minimal", "--yes", "--no-sync"],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(st.returncode, 0, st.stdout + st.stderr)
            self.assertTrue((proj / "AI_BOOTSTRAP.md").is_file())
            self.assertFalse((proj / "deployment.json").exists())
            self.assertFalse((proj / "templates").exists())

    def test_ask_tokens_budget_and_short_ref_citations(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            proj = base / "p"
            env = isolated_env(base, wayslate_home=base / "ws-home")
            subprocess.run(
                [sys.executable, str(BIN), "start", str(proj), "--name", "ShortRef", "--owner", "Sam", "--yes", "--no-sync"],
                env=env,
                check=True,
                capture_output=True,
            )
            (proj / "guide.md").write_text("# Policy\n\nDeploy only after green tests.\n", encoding="utf-8")
            subprocess.run([sys.executable, str(BIN), "index", "update"], env=env, check=True, capture_output=True)
            pack = json.loads(subprocess.run(
                [sys.executable, str(BIN), "ask", "Deploy green tests", "--tokens", "512", "--json"],
                env=env,
                check=True,
                capture_output=True,
                text=True,
            ).stdout)
            self.assertEqual(pack["budget"], 2048)
            chunk = next(c for c in pack["chunks"] if c["path"] == "guide.md")
            self.assertIn("short_ref", chunk)
            self.assertLess(len(chunk["short_ref"]), len(chunk["citation"]))

            # Verify --check accepts short_ref
            ans = base / "answer.md"
            ans.write_text(f"# Answer\n\nDeploy only after green tests [{chunk['short_ref']}].\n", encoding="utf-8")
            chk = subprocess.run([sys.executable, str(BIN), "ask", "--check", str(ans)], env=env, capture_output=True, text=True)
            self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)

    def test_team_status_write_receipt_cli(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td).resolve() / "repo"
            env = isolated_env(td)
            subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], env=env, check=True)
            (repo / "README.md").write_text("# Repo\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "README.md"], env=env, check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-qm", "init"], env=env, check=True)
            subprocess.run(["git", "-C", str(repo), "switch", "-q", "-c", "user/alice"], env=env, check=True)

            res = subprocess.run(
                [sys.executable, str(BIN), "team-status", "--repo", str(repo), "--write-receipt", "receipts/alice.json", "--user", "alice", "--task", "batch-4", "--epoch", "1", "--json"],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            written = json.loads((repo / "receipts" / "alice.json").read_text(encoding="utf-8"))
            self.assertEqual(written["user_id"], "alice")
            self.assertEqual(written["branch"], "user/alice")
            self.assertEqual(written["epoch"], 1)

    def test_apache_2_0_license_and_version_0_14_0(self) -> None:
        self.assertEqual(hashlib.sha256((ROOT / "LICENSE").read_bytes()).hexdigest(),
                         "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30")
        self.assertIn("Apache License, Version 2.0", (ROOT / "NOTICE.md").read_text(encoding="utf-8"))
        pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        version = pyproject["project"]["version"]
        self.assertRegex(version, r"^0\.(?:1[4-9]|[2-9]\d)\.\d+$")
        self.assertEqual(pyproject["project"]["license"], {"file": "LICENSE"})
        self.assertIsInstance(host_awareness.detect_gpu(), bool)


if __name__ == "__main__":
    unittest.main()
