"""Regression tests for Batch 2: retrieval quality, secret hygiene, retired skills, and team-status."""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "tools" / "bin" / "wayslate"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

from modules.knowledge import embeddings, query, store  # noqa: E402
from wayslate import mcp_server  # noqa: E402


class _FakeEmbedder:
    """Deterministic local embedder that maps 'architecture' and 'diseño' close together."""

    def embed(self, texts):
        vecs = []
        for t in texts:
            low = t.lower()
            v0 = 1.0 if ("architecture" in low or "diseño" in low) else 0.0
            v1 = 1.0 if ("cooking" in low or "recipe" in low) else 0.0
            vecs.append([v0, v1, 0.1])
        return vecs


class Batch2RetrievalAndHygieneTests(unittest.TestCase):
    def test_node_modules_excluded_heading_attached_and_cjk_search(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            home_dir = base / "home"
            proj = base / "proj"
            (proj / "node_modules" / "pkg").mkdir(parents=True)
            (proj / "venv" / "lib").mkdir(parents=True)
            (proj / "node_modules" / "pkg" / "README.md").write_text("POISON_DEPENDENCY_NEEDLE\n", encoding="utf-8")
            (proj / "venv" / "lib" / "README.md").write_text("POISON_VENV_NEEDLE\n", encoding="utf-8")
            (proj / "guide.md").write_text(
                "# Deployment Architecture\n\nThis paragraph explains the blue-green rollout.\n\n"
                "# 日本語ガイド\n\n設定ファイルは必ず検証してください。\n",
                encoding="utf-8",
            )
            sources = [
                store.Root("home", home_dir, "private", "sam", ("library.md",), ()),
                store.Root("proj", proj, "shared", "", ("*.md",), ()),
            ]
            home_dir.mkdir(parents=True)
            db = sqlite3.connect(":memory:")
            db.row_factory = sqlite3.Row
            self.addCleanup(db.close)
            store.update(db, sources, full=True)

            # Dependency trees must not be indexed
            paths = [r["path"] for r in db.execute("SELECT DISTINCT path FROM chunks")]
            self.assertEqual(paths, ["guide.md"])

            # Heading must remain attached to its body paragraph
            chunks = [r["text"] for r in db.execute("SELECT text FROM chunks ORDER BY start")]
            self.assertTrue(any("# Deployment Architecture" in c and "blue-green rollout" in c for c in chunks), chunks)

            # CJK substring query must find the Japanese section
            cjk_pack = query.pack(db, sources, "sam", "設定ファイル", 4096)
            self.assertGreaterEqual(len(cjk_pack["chunks"]), 1)
            self.assertIn("設定ファイル", cjk_pack["chunks"][0]["text"])

            # Cross-language hybrid reranking via embedder must retrieve architecture chunk for Spanish query
            sem_pack = query.pack(db, sources, "sam", "diseño", 4096, embedder=_FakeEmbedder())
            self.assertGreaterEqual(len(sem_pack["chunks"]), 1)
            self.assertIn("Deployment Architecture", sem_pack["chunks"][0]["text"])

    def test_expanded_secret_filter_in_learn_and_index(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            home_dir = base / "home"
            proj = base / "proj"
            proj.mkdir()
            env = isolated_env(base)
            subprocess.run([sys.executable, str(BIN), "init-home", "--no-seed"], env=env, check=True, capture_output=True)

            synthetic_secrets = (
                "Google key " + "AIza" + "SyAbCdEfGhIjKlMnOpQrStUvWxYz1234567",
                "OAuth " + "ya29." + "a0AfH6SMC_synthetic_token_value",
                "Stripe " + "sk_" + "live_" + "0123456789abcdef01234567",
                "HF " + "hf_" + "abcdefghijklmnopqrstuvwxyz012345",
                "Header " + "Bearer " + "eySyntheticTokenValue1234567890",
                "DB " + "postgresql://admin:" + "supersecret99@db.example.com:5432/app",
            )
            for sample in synthetic_secrets:
                res = subprocess.run(
                    [sys.executable, str(BIN), "learn", "sec-check"],
                    input=sample + "\n",
                    env=env,
                    text=True,
                    capture_output=True,
                )
                self.assertEqual(res.returncode, 3, f"Secret not rejected: {sample}")

            # Verify knowledge store skips credential chunks
            (proj / "notes.md").write_text(
                "Safe public design note.\n\n"
                "postgresql://admin:supersecret99@db.example.com:5432/app\n",
                encoding="utf-8",
            )
            sources = [
                store.Root("home", home_dir, "private", "sam", ("library.md",), ()),
                store.Root("proj", proj, "shared", "", ("*.md",), ()),
            ]
            db = sqlite3.connect(":memory:")
            db.row_factory = sqlite3.Row
            self.addCleanup(db.close)
            store.update(db, sources, full=True)
            all_text = "\n".join(r["text"] for r in db.execute("SELECT text FROM chunks"))
            self.assertIn("Safe public design note", all_text)
            self.assertNotIn("supersecret99", all_text)

    def test_cited_allows_markdown_headings_and_rejects_uncited_prose(self) -> None:
        valid = {"manual:guide.md:L1-L3@abc123"}
        formatted = "# Summary\n\n---\nThe rollout is verified [manual:guide.md:L1-L3@abc123].\n"
        self.assertTrue(query.cited(formatted, valid))
        bad = "# Summary\n\nUncited prose claim.\nThe rollout is verified [manual:guide.md:L1-L3@abc123].\n"
        self.assertFalse(query.cited(bad, valid))

    def test_retired_skills_do_not_resurrect_on_init_home_or_mcp(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            home_dir = base / "home"
            env = isolated_env(base)
            subprocess.run([sys.executable, str(BIN), "init-home"], env=env, check=True, capture_output=True)
            # Retire a seeded skill via proposal + apply
            subprocess.run([sys.executable, str(BIN), "skills", "retire", "diagnose"], env=env, check=True, capture_output=True)
            patch_file, = (home_dir / "learning" / "proposals").glob("*-retire-*.patch")
            subprocess.run([sys.executable, str(BIN), "apply", "--yes", patch_file.name], env=env, check=True, capture_output=True)
            self.assertFalse((home_dir / "skills" / "diagnose").exists())
            self.assertTrue((home_dir / "catalog" / "retired" / "diagnose" / "SKILL.md").is_file())

            # Re-running init-home must NOT resurrect diagnose
            subprocess.run([sys.executable, str(BIN), "init-home"], env=env, check=True, capture_output=True)
            self.assertFalse((home_dir / "skills" / "diagnose").exists())

            # MCP must NOT serve kit copy of retired diagnose
            with patch.dict(os.environ, env, clear=True):
                listed = json.loads(mcp_server.call_tool("wayslate_skills_list", {})["content"][0]["text"])
                names = {item["name"] for item in listed["active"]}
                self.assertNotIn("diagnose", names)

    def test_team_status_exits_2_on_conflict_and_supports_remote_branches(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            bare = base / "origin.git"
            repo = base / "work"
            env = isolated_env(base)
            subprocess.run(["git", "init", "--bare", "-q", str(bare)], env=env, check=True)
            subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], env=env, check=True)
            subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", str(bare)], env=env, check=True)
            (repo / "shared.txt").write_text("line1\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "shared.txt"], env=env, check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-qm", "base"], env=env, check=True)
            subprocess.run(["git", "-C", str(repo), "push", "-q", "-u", "origin", "main"], env=env, check=True)

            # Create a remote-only user/remote-dev branch with a conflict against main
            subprocess.run(["git", "-C", str(repo), "switch", "-q", "-c", "user/remote-dev"], env=env, check=True)
            (repo / "shared.txt").write_text("remote-change\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "commit", "-qam", "remote edit"], env=env, check=True)
            subprocess.run(["git", "-C", str(repo), "push", "-q", "origin", "user/remote-dev"], env=env, check=True)
            subprocess.run(["git", "-C", str(repo), "switch", "-q", "main"], env=env, check=True)
            subprocess.run(["git", "-C", str(repo), "branch", "-D", "user/remote-dev"], env=env, check=True)
            (repo / "shared.txt").write_text("main-change\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "commit", "-qam", "main edit"], env=env, check=True)

            res = subprocess.run(
                [sys.executable, str(BIN), "team-status", "--repo", str(repo), "--include-remote", "--json"],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
            payload = json.loads(res.stdout)
            self.assertEqual(payload["branches"][0]["branch"], "origin/user/remote-dev")
            self.assertEqual(payload["branches"][0]["classification"], "CONFLICT")

    def test_embeddings_rrf_and_cosine(self) -> None:
        self.assertAlmostEqual(embeddings.cosine_similarity([1.0, 0.0], [1.0, 0.0]), 1.0)
        self.assertAlmostEqual(embeddings.cosine_similarity([1.0, 0.0], [0.0, 1.0]), 0.0)
        fused = embeddings.rerank_rrf([10, 20, 30], [20, 40, 10])
        self.assertEqual(fused[0], 20)


if __name__ == "__main__":
    unittest.main()
