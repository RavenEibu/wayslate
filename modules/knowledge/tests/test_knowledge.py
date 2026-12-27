"""Exercise the checkout entry point using independent temporary source repositories."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests._env import isolated_env

KIT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KIT / "tools"))
from wayslate import index
from modules.knowledge import query, store


class Knowledge(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.home = base / "home"
        self.public = base / "manual"
        self.private = base / "vault"
        self.public.mkdir()
        self.private.mkdir()
        self.env = isolated_env(base)
        self.env["PYTHONPATH"] = str(KIT / "tools")
        self.cli("init-home", "--no-seed")
        (self.home / "config/knowledge.toml").write_text(
            f'[roots.manual]\npath="../manual"\nvisibility="shared"\nexclude=["omit*"]\n'
            f'[roots.vault]\npath="../vault"\nowner={json.dumps(index.login())}\n')
        (self.public / "start.md").write_text("# Compass\nConsult [map](map.md).\n")
        (self.public / "map.md").write_text("An atlas refers to end.md.\n")
        (self.public / "end.md").write_text("Destination.\n")
        (self.public / "omit.md").write_text("Compass excluded.\n")
        (self.private / "hidden.md").write_text("Compass restricted material.\n")
        (self.public / "mixed.md").write_text("Compass links vault:hidden.md.\n")
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "Add documents")
        self.cli("index", "build")

    def cli(self, *args, code=0):
        result = subprocess.run([sys.executable, "-m", "wayslate", *args], cwd=self.home.parent,
                                env=self.env, capture_output=True, text=True)
        self.assertEqual(code, result.returncode, result.stderr + result.stdout)
        return result.stdout

    def git(self, *args):
        return subprocess.check_output(["git", "-C", self.public, *args], env=self.env).decode().strip()

    def ask(self, *args):
        pack = json.loads(self.cli("ask", "--json", *args))
        self.assertRegex(pack.pop("pack_id"), r"^[0-9a-f]{16}$")  # new for every answer, so no comparison may depend on it
        return pack

    def test_build_update_stale_and_rebuild(self):
        before = self.ask("Compass")
        first = next(c for c in before["chunks"] if c["path"] == "start.md")
        self.assertEqual(first["citation"], f'manual:start.md:L1-L2@{self.git("rev-parse", "HEAD")}')
        self.assertEqual(json.loads(self.cli("index", "update"))["updated_files"], 0)
        (self.public / "start.md").write_text("New heading.\n")
        self.assertIn("STALE", {c["status"] for c in self.ask("Compass", "--no-auto-update")["chunks"]})
        (self.public / "end.md").unlink()
        change = json.loads(self.cli("index", "update"))
        self.assertEqual((change["updated_files"], change["removed_files"]), (1, 1))
        after = self.ask("heading")
        self.assertIn("@worktree-", after["chunks"][0]["citation"])
        (self.home / ".wayslate-state/index.sqlite").unlink()
        self.cli("index", "build")
        self.assertEqual(self.ask("heading"), after)

    def test_bounded_explicit_expansion_and_projection(self):
        full = self.ask("Compass", "--shared")
        self.assertEqual([c["path"] for c in full["chunks"]], ["start.md", "map.md"])
        self.assertEqual(full["chunks"][1]["relation"], "EXPLICIT")
        self.assertEqual(full["chunks"][1]["via"], full["chunks"][0]["citation"])
        self.assertNotIn("vault", json.dumps(full))
        self.assertEqual(self.ask("Compass", "--shared", "--budget", "8")["chunks"], [])
        self.assertLessEqual(full["used"], full["budget"])
        self.assertIn("vault:hidden", json.dumps(self.ask("Compass")))
        self.assertEqual(self.ask("absentword")["chunks"], [])

    def test_citations_check_stale_and_miss(self):
        ref = self.ask("atlas", "--shared")["chunks"][0]["citation"]
        answer = self.home.parent / "answer.txt"
        answer.write_text(f"An atlas refers to a destination [{ref}].")
        self.cli("ask", "--shared", "--check", answer)
        for body in ("Uncited.", f"Unsupported. An atlas refers to a destination [{ref}].",
                     f"An atlas [{ref.replace('manual:', 'vault:')}]."):
            answer.write_text(body)
            self.cli("ask", "--shared", "--check", answer, code=1)
        answer.write_text(f"An atlas [{ref}].")
        (self.public / "map.md").write_text("Changed.")
        self.cli("ask", "--shared", "--check", answer, code=1)
        # --check is strictly read-only by default
        self.assertEqual(list((self.home / "learning/inbox").glob("*.md")), [])
        self.cli("ask", "--feedback", "miss", "Missing reference?")
        inbox = list((self.home / "learning/inbox").glob("*.md"))
        self.assertEqual(len(inbox), 1)
        self.cli("ask", "--feedback", "miss", "password=example", code=3)
        self.assertEqual(len(list((self.home / "learning/inbox").glob("*.md"))), 1)

    def test_revocation_before_update(self):
        cfg = self.home / "config/knowledge.toml"
        cfg.write_text(cfg.read_text().replace('owner=' + json.dumps(index.login()), 'owner="other-seat"'))
        self.cli("ask", "restricted", code=1)
        self.cli("index", "update")
        self.env["WAYSLATE_HUMAN"] = "other-seat"
        self.assertEqual(self.ask("restricted")["chunks"], [])

    def test_without_fts(self):
        class NoFTS(sqlite3.Connection):
            def execute(self, sql, *args):
                if "using fts5" in sql.lower():
                    raise sqlite3.OperationalError("no such module: fts5")
                return super().execute(sql, *args)
        db = sqlite3.connect(":memory:", factory=NoFTS)
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        with patch.dict(os.environ, self.env, clear=True):
            roots = index.sources()
            self.assertEqual(store.update(db, roots)["backend"], "python")
            result = query.pack(db, roots, None, "Compass", 4096)
        self.assertEqual([r["path"] for r in result["chunks"]], ["start.md", "map.md"])

    def test_apply_and_learn_update_hooks(self):
        library = self.home / "library.md"
        library.write_text("Before edits.\n")
        self.cli("index", "update")
        for args in (("init", "-q"), ("add", "."), ("-c", "user.name=Test", "-c",
                     "user.email=test@example.invalid", "commit", "-qm", "Initialize")):
            subprocess.run(["git", "-C", self.home, *args], env=self.env, check=True)
        library.write_text("After applying.\n")
        patch_file = self.home.parent / "update.patch"
        patch_file.write_bytes(subprocess.check_output(["git", "-C", self.home, "diff"], env=self.env))
        library.write_text("Before edits.\n")
        self.cli("apply", "--yes", patch_file)
        self.assertEqual(self.ask("applying")["chunks"][0]["path"], "library.md")
        (self.home / ".wayslate-state/index.sqlite").unlink()
        result = subprocess.run([sys.executable, "-m", "wayslate", "learn", "fixture"],
                                env=self.env, text=True, input="Candidate only.", capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ask("candidate")["chunks"], [])
        self.assertEqual(self.ask("applying")["chunks"][0]["path"], "library.md")

    def test_shared_output_independent_of_private_root(self):
        before = self.ask("Compass", "--shared")
        cfg = self.home / "config/knowledge.toml"
        cfg.write_text(cfg.read_text().split("[roots.vault]")[0])
        self.cli("index", "update")
        self.assertEqual(before, self.ask("Compass", "--shared"))

    def test_relation_types_ranges_and_ambiguous_alias(self):
        fixtures = {"lessons/AB-01.md": "A lesson.", "skills/orient/SKILL.md": "A skill.",
                    "example.md": "First.\n\nSecond.",
                    "paths.md": "Navigation manual:example.md:L3-L3, AB-01 and /orient."}
        for name, body in fixtures.items():
            file = self.public / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(body)
        self.cli("index", "update")
        chunks = self.ask("Navigation", "--shared")["chunks"]
        self.assertEqual({r["text"] for r in chunks[1:]}, {"A lesson.", "A skill.", "Second."})
        duplicate = self.public / "other/lessons/AB-01.md"
        duplicate.parent.mkdir(parents=True)
        duplicate.write_text("Duplicate identifier.")
        self.cli("index", "update")
        self.assertEqual({r["text"] for r in self.ask("Navigation")["chunks"][1:]}, {"A skill.", "Second."})

    def test_router_comparison_on_synthetic_registry(self):
        from tools.route_context import resolve_project
        registry = {"projects": {"manual": {"aliases": ["Compass"]}, "atlas": {"aliases": ["Chart"]}}}
        self.assertEqual(resolve_project(registry, "Compass", root=self.public)[0], "manual")
        self.assertEqual([r["path"] for r in self.ask("Compass", "--shared")["chunks"]],
                         ["start.md", "map.md"])
        with self.assertRaisesRegex(LookupError, "UNKNOWN"):
            resolve_project(registry, "absentword", root=self.public)
        self.assertEqual(self.ask("absentword")["chunks"], [])
        registry["projects"]["atlas"]["aliases"].append("Compass")
        with self.assertRaisesRegex(LookupError, "AMBIGUOUS"):
            resolve_project(registry, "Compass", root=self.public)

    def test_failed_refresh_preserves_index_and_lesson(self):
        cfg = self.home / "config/knowledge.toml"
        previous = cfg.read_text()
        cfg.write_text(previous + '\n[roots.absent]\npath="../absent"\nvisibility="shared"\n')
        self.cli("index", "update", code=1)
        self.cli("ask", "--feedback", "miss", "Missing direction?")
        self.assertEqual(len(list((self.home / "learning/inbox").glob("*.md"))), 1)
        cfg.write_text(previous)
        self.assertEqual(self.ask("atlas")["chunks"][0]["path"], "map.md")

    def test_rewritten_history_invalidates_saved_citation(self):
        ref = self.ask("atlas")["chunks"][0]["citation"]
        tree = self.git("rev-parse", "HEAD^{tree}")
        orphan = self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                          "commit-tree", tree, "-m", "Independent root")
        self.git("reset", "--soft", orphan)
        answer = self.home.parent / "answer.txt"
        answer.write_text(f"A map is available [{ref}].")
        self.cli("ask", "--check", answer, code=1)
        self.assertEqual(self.ask("atlas", "--no-auto-update")["chunks"][0]["status"], "STALE")

    def test_nested_private_tree_is_excluded_from_shared_parent(self):
        nested = self.public / "supplement"
        nested.mkdir()
        (nested / "entry.md").write_text("Restricted needle.")
        (self.public / "link.md").write_text("See [needle](supplement/entry.md).")
        cfg = self.home / "config/knowledge.toml"
        with cfg.open("a") as stream:
            stream.write(f'\n[roots.supplement]\npath="../manual/supplement"\nowner={json.dumps(index.login())}\n')
        self.cli("index", "update")
        self.assertEqual(self.ask("needle", "--shared")["chunks"], [])
        self.assertIn("supplement", [r["repo"] for r in self.ask("needle")["chunks"]])
