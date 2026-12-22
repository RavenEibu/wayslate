"""End-to-end checks of portable adoption, discovery and validator diagnostics."""
import json
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools/bin/wayslate"


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = isolated_env(self.base)
        self.home = self.base / "home"
        self.repo = self.base / "garden"
        self.repo.mkdir()

    def cli(self, *args, cwd=None, success=True):
        result = subprocess.run([sys.executable, CLI, *args], env=self.env, cwd=cwd or self.repo,
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result

    def start(self, *args, **kwargs):
        return self.cli("start", "--yes", "--no-sync", *args, **kwargs)

    def git(self, *args):
        return subprocess.run(["git", *args], env=self.env, cwd=self.repo, capture_output=True,
                              text=True, check=True).stdout.strip()

    def test_adopt_portable_without_forking_state(self):
        shutil.copytree(ROOT / "examples/personal-gdrive", self.repo, dirs_exist_ok=True)
        for folder in ("Skills", "Proposals"):
            (self.repo / folder).mkdir()
        before = {p.name: p.read_bytes() for p in self.repo.glob("*.md")}
        self.assertIn("WARN CRITICAL_MARKER_MISSING", self.cli("check").stdout)
        self.start("--full")
        self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check").stdout)
        self.assertEqual([p.name for p in self.repo.iterdir() if p.name.casefold() == "context.md"], ["CONTEXT.md"])
        for name, content in before.items():
            self.assertTrue((self.repo / name).read_bytes().startswith(content))
        config = tomllib.loads((self.repo / "CONTEXT.toml").read_text(encoding="utf-8"))
        self.assertEqual(config["framework"]["name"], "wayslate")
        project = config["projects"][0]
        self.assertEqual(project["context"], "CONTEXT.md")
        self.assertEqual(project["task_glob"], "Tasks/*/current.md")
        self.assertTrue({"Skills/", "Proposals/", "Tasks/", "RULES.md"} <= set(project["routes"].values()))
        deployment = json.loads((self.repo / "deployment.json").read_bytes())
        self.assertEqual(deployment["work_contexts"][0]["context_ref"], "CONTEXT.md")
        snapshot = (self.repo / "AI_BOOTSTRAP.md").read_bytes()
        self.start()
        self.assertEqual((self.repo / "AI_BOOTSTRAP.md").read_bytes(), snapshot)

    def test_solo_identity_and_clean_home(self):
        self.start("--owner", "Ana López", "--language", "es")
        self.assertFalse((self.repo / "templates").is_dir())
        self.assertFalse((self.repo / "deployment.json").is_file())
        self.assertTrue((self.repo / "RULES.md").is_file())
        for alias in ("Ana López", "  ana   LÓPEZ ", "sam"):
            self.assertEqual(self.cli("lang", "--human", alias).stdout.strip(), "es")
        findings = json.loads(self.cli("doctor", "--home", "--json").stdout)["findings"]
        self.assertTrue(all(item["severity"] == "INFO" for item in findings), findings)
        with (self.home / "config/humans.toml").open("a", encoding="utf-8") as stream:
            stream.write('\n[humans.other]\naliases = ["ANA LÓPEZ"]\n')
        self.assertIn("collision", self.cli("lang", success=False).stderr)
        self.assertIn("HOME_HUMANS_CONFIG_INVALID", self.cli("doctor", "--home", success=False).stdout)

    def test_team_uses_existing_lowercase_rules_and_uppercase_state(self):
        (self.repo / "rules.md").write_bytes(b"original rules")
        (self.repo / "CONTEXT.md").write_bytes(b"original state")
        self.start("--mode", "team")
        self.assertTrue((self.repo / "templates/task-context.md").is_file())
        self.assertEqual(json.loads((self.repo / "deployment.json").read_bytes())["mode"], "GIT_REVIEWED_TEAM")
        bootstrap = (self.repo / "AI_BOOTSTRAP.md").read_text(encoding="utf-8")
        self.assertIn("`rules.md`", bootstrap)
        self.assertIn("`CONTEXT.md`", bootstrap)
        self.assertIn("rules/personal.toml", bootstrap)
        self.assertEqual((self.repo / "rules.md").read_bytes(), b"original rules")
        self.assertNotIn("RULES.md", {p.name for p in self.repo.iterdir()})

    def test_missing_indexed_state_does_not_create_a_second_spelling(self):
        self.git("init", "-q")
        (self.repo / "CONTEXT.md").write_bytes(b"tracked")
        self.git("add", "CONTEXT.md")
        (self.repo / "CONTEXT.md").unlink()
        self.assertIn("restore", self.start(success=False).stderr)
        self.assertEqual({p.name for p in self.repo.iterdir()}, {".git"})

    def test_case_collision_in_git_index_and_directory(self):
        self.git("init", "-q")
        (self.repo / "CONTEXT.md").write_bytes(b"one")
        self.git("add", "CONTEXT.md")
        oid = self.git("hash-object", "CONTEXT.md")
        self.git("-c", "core.ignorecase=false", "update-index", "--add", "--cacheinfo", f"100644,{oid},context.md")
        self.assertIn("WORKSPACE_AMBIGUOUS", self.start(success=False).stderr)
        self.assertFalse((self.repo / "CONTEXT.toml").is_file())
        if "context.md" not in {p.name for p in self.repo.iterdir()}:
            (self.repo / "context.md").write_bytes(b"two")
        (self.repo / "AI_BOOTSTRAP.md").write_bytes(b"Portable")
        self.assertIn("ERROR WORKSPACE_AMBIGUOUS", self.cli("check", success=False).stdout)

    def test_marker_compatibility_and_actionable_errors(self):
        self.start()
        bootstrap = self.repo / "AI_BOOTSTRAP.md"
        for marker in ("MODE = AUDIT", "MODE = READ_ONLY"):
            bootstrap.write_text(f"{marker}\nEVIDENCE != AUTHORIZATION\nCONTEXT.toml\n", encoding="utf-8")
            self.cli("check")
        bootstrap.write_text("EVIDENCE != AUTHORIZATION\nCONTEXT.toml\n## Entry files\n"
                             "```text\nmissing.md\n```\nRead `another.md`.\n", encoding="utf-8")
        result = self.start(success=False)
        self.assertNotIn("Ready.", result.stdout)
        self.assertIn("wayslate check", result.stderr)
        self.assertIn("ERROR CRITICAL_MARKER_MISSING", result.stdout)
        self.assertIn("ERROR BOOTSTRAP_TARGET_MISSING", result.stdout)
        self.assertIn("WARN BOOTSTRAP_TARGET_MISSING", result.stdout)
        (self.repo / "CONTEXT.toml").write_bytes(b"bad = [")
        result = self.cli("check", success=False)
        self.assertIn("cannot read", result.stderr)
        self.assertIn("ERROR CONTEXT_REGISTRY_PARSE", result.stdout)
        self.assertIn("(TOML)", result.stdout)

    def test_legacy_0_18_bootstrap_and_owner_entry_remain_compatible(self):
        # Frozen 0.18.0-style bootstrap mentioning optional/prose docs and directory entries.
        self.start("--owner", "Ana López", "--language", "es")
        (self.repo / "docs").mkdir()
        (self.repo / "my file.md").write_text("# Spaced\n", encoding="utf-8")
        (self.repo / "AI_BOOTSTRAP.md").write_text(
            "# AI bootstrap\n\n"
            "Adapters (`.github/copilot-instructions.md`) stay thin.\n"
            "Never write `secrets.json`.\n"
            "Follow `core/SAFE_WRITE.md` and [spaced](my%20file.md \"My Title\") and [docs](docs/).\n\n"
            "## Default entry files\n\n"
            "```text\nAI_BOOTSTRAP.md\nCONTEXT.toml\ncontext.md\ndocs/\n```\n\n"
            "Start in `MODE = AUDIT`.\nEVIDENCE != AUTHORIZATION\n",
            encoding="utf-8",
        )
        check_out = self.cli("check").stdout
        self.assertIn("WAYSLATE_CHECK=PASS", check_out)
        self.assertNotIn("ERROR BOOTSTRAP_TARGET_MISSING", check_out)

        # Simulate legacy 0.18.0 humans.toml slug entry without login/aliases.
        (self.home / "config/humans.toml").write_text(
            '[default]\nlanguage = "auto"\n\n[humans.ana-l-pez]\nname = "Ana López"\nlanguage = "es"\n',
            encoding="utf-8",
        )
        self.start("--owner", "Ana López", "--language", "es")
        self.assertEqual(self.cli("lang", "--human", "Ana López").stdout.strip(), "es")

    def test_companion_ask_preserves_home_and_cross_dir_receipt(self):
        self.git("init", "-q")
        (self.repo / "package.json").write_text('{"name":"demo"}\n', encoding="utf-8")
        context = self.base / "demo-context"
        self.start("--context-repo", context)
        # Home skills must remain queryable from inside the companion code repository.
        home_chunks = json.loads(self.cli("ask", "diagnose", "--json", cwd=self.repo).stdout)["chunks"]
        self.assertTrue(any(c["repo"] == "home" for c in home_chunks), home_chunks)
        # Asking in code repo and verifying citations from companion context share the same receipt key.
        pack = json.loads(self.cli("ask", "garden", "--json", cwd=self.repo).stdout)
        self.assertTrue(pack["chunks"], pack)
        answer = self.base / "answer.md"
        answer.write_text(f"Grounded in [{pack['chunks'][0]['citation']}].\n", encoding="utf-8")
        self.cli("ask", "--check", str(answer), cwd=context)

    def test_minimal_team_and_partial_adoption_and_monorepo_package(self):
        # --minimal with --mode team must still omit deployment.json and templates/.
        self.start("--mode", "team", "--minimal")
        self.assertFalse((self.repo / "deployment.json").is_file())
        self.assertFalse((self.repo / "templates").is_dir())

        # Partial adoption: AI_BOOTSTRAP.md + lowercase context.md adopts cleanly.
        partial = self.base / "partial"
        partial.mkdir()
        (partial / "AI_BOOTSTRAP.md").write_text("# Custom\n", encoding="utf-8")
        (partial / "context.md").write_text("# State\n", encoding="utf-8")
        self.start(str(partial))
        self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check", str(partial)).stdout)

        # Monorepo package with its own package.json keeps its own companion instead of hijacking root.
        mono = self.base / "mono"
        pkg = mono / "packages" / "foo"
        pkg.mkdir(parents=True)
        subprocess.run(["git", "init", "-q"], env=self.env, cwd=mono, check=True)
        (mono / "package.json").write_text('{"name":"mono"}\n', encoding="utf-8")
        (pkg / "package.json").write_text('{"name":"foo"}\n', encoding="utf-8")
        self.start(cwd=pkg)
        self.assertTrue((pkg.parent / "foo-context" / "CONTEXT.toml").is_file())
        self.assertFalse((mono.parent / "mono-context").exists())

    def test_companion_resolution_and_opt_in_pointer(self):
        self.git("init", "-q")
        sub = self.repo / "src"
        sub.mkdir()
        context = self.base / "custom"
        self.start("--context-repo", context)
        self.assertFalse((self.repo / "AGENTS.md").is_file())
        mapping = tomllib.loads((self.home / ".wayslate-state/companions.toml").read_text(encoding="utf-8"))
        self.assertEqual(mapping["companions"][str(self.repo)], str(context))
        self.start(cwd=sub)
        self.assertIn("ROUTING_CHECK=PASS", self.cli("route", "--check", cwd=sub).stdout)
        self.assertEqual(json.loads(self.cli("check", "--json", cwd=sub).stdout)["repo"], str(context))
        self.assertEqual(json.loads(self.cli("doctor", "--json", cwd=sub).stdout)["findings"], [])
        chunks = json.loads(self.cli("ask", "garden", "--json", cwd=sub).stdout)["chunks"]
        self.assertEqual({c["repo"] for c in chunks}, {"garden"})
        self.start("--link-code-pointer", cwd=sub)
        self.assertIn(str(context), (self.repo / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertEqual(self.git("status", "--porcelain"), "")
        nested = sub / "nested"
        nested.mkdir()
        (nested / ".git").write_bytes(b"gitdir: ../other")
        self.assertEqual(json.loads(self.cli("check", "--json", cwd=nested).stdout)["repo"], str(nested))
        config = self.home / "config/knowledge.toml"
        registered = config.read_bytes()
        config.write_bytes(b"")
        self.assertEqual(json.loads(self.cli("check", "--json", cwd=sub).stdout)["repo"], str(sub))
        config.write_bytes(registered)
        context.rename(self.base / "moved")
        self.assertEqual(json.loads(self.cli("check", "--json", cwd=sub).stdout)["repo"], str(sub))
