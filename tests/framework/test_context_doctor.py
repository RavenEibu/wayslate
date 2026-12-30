import argparse
import hashlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tests._env import isolated_env

# context_doctor takes its helpers from `wayslate`. Without this folder it would load reduced ones, and keep them for
# every test that runs later in the same process.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

from tools.wayslate import doctor  # noqa: E402
from tools.context_doctor import diagnose, diagnose_home  # noqa: E402


class DoctorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def put(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        return path

    def snapshot(self):
        return {p: (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
                for p in self.root.rglob("*")}

    def ids(self):
        before = self.snapshot()
        rows = diagnose(self.root)
        self.assertEqual(before, self.snapshot())
        for row in rows:
            self.assertEqual(set(row), {"id", "severity", "category", "path", "message", "evidence"})
        return {row["id"] for row in rows}

    def test_links_duplicates_and_supersession(self):
        self.put("CONTEXT.toml", """
[[facts]]
id = "old"
status = "CURRENT"
evidence = "missing.md"
[[facts]]
id = "new"
supersedes = "old"
""")
        self.put("docs/a.md", "ID: new\nRule: Keep this\n[proof](missing.md)")
        self.put("docs/b.md", "Rule: keep  this")
        self.assertEqual(self.ids(), {"DUPLICATE_ID", "DUPLICATE_RULE", "SUPERSEDED_CURRENT",
                                      "BROKEN_LOCAL_LINK", "DANGLING_REFERENCE"})

    def test_capsule_learning_and_baseline(self):
        self.put("AI_BOOTSTRAP.md", "x"*8001)
        self.put("resume.md", "x"*12001)
        for i in range(2):
            self.put(f"learning/inbox/{i}.md", f"---\ntask: {i}\n---\n\nSame body")
        self.put("tools/demo.py", "p.read_text()\r\n")
        self.assertEqual(self.ids(), {"ROOT_BOOTSTRAP_BUDGET", "CAPSULE_BUDGET",
                                      "DUPLICATE_LEARNING", "CRLF", "MISSING_UTF8"})

    def test_index_digest_and_no_sidecars(self):
        self.put("library.md", "original")
        index = self.put(".wayslate-state/index.sqlite", "")
        with closing(sqlite3.connect(index)) as db, db:
            db.execute("CREATE TABLE chunks(repo, path, digest)")
            db.execute("INSERT INTO chunks VALUES('home','library.md',?)",
                       (hashlib.sha256(b"original").hexdigest(),))
        self.assertEqual(self.ids(), set())
        self.put("library.md", "changed")
        self.assertEqual(self.ids(), {"STALE_INDEX"})
        self.put(".wayslate-state/index.sqlite", "invalid")
        self.assertEqual(self.ids(), {"INDEX_UNVERIFIED"})

    def test_real_index_detects_new_source(self):
        from modules.knowledge.store import database, roots, update

        self.put("library.md", "Original")
        with database(self.root) as db:
            update(db, roots(self.root, {}, "reader"))
        self.assertEqual(self.ids(), set())
        self.put("learning/applied/new.md", "Added")
        self.assertEqual(self.ids(), {"STALE_INDEX"})

    def test_invalid_registry_and_duplicate_rules(self):
        self.put("CONTEXT.toml", 'rules = ["Keep", "keep"]')
        self.assertEqual(self.ids(), {"DUPLICATE_RULE"})
        self.put("CONTEXT.toml", 'x=1\nx=2')
        self.assertEqual(self.ids(), {"CONTEXT_REGISTRY_PARSE"})

    def test_genealogy_and_cli(self):
        revision = "a"*40
        self.put("upstream.lock.json", json.dumps({"commit": revision, "genealogy": [revision]}))
        self.put("tools/demo.py", "p.read_text(encoding='utf-8')\nopen('f', 'rb')")
        self.assertEqual(self.ids(), set())
        self.put("upstream.lock.json", json.dumps({"commit": revision, "genealogy": ["b"*40]}))
        self.assertEqual(self.ids(), {"BROKEN_UPSTREAM_LOCK"})
        parser = argparse.ArgumentParser()
        doctor.register(parser.add_subparsers())
        args = parser.parse_args(["doctor", str(self.root), "--json"])
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(args.run(args), 1)
        self.assertEqual(json.loads(out.getvalue())["findings"][0]["id"], "BROKEN_UPSTREAM_LOCK")

    def test_vendored_catalog_links_ignored(self):
        self.put("modules/skills-learning/catalog/vendor/SKILL.md", "[upstream](../../docs/missing.md)\n")
        self.put("catalog/third-party/SKILL.md", "[other](./missing.md)\n")
        self.assertEqual(self.ids(), set())

    def test_storage_connector_validation_and_secret_detection(self):
        valid_manifest = {
            "schema_version": "wayslate-storage-connector/v1",
            "connector_id": "personal-drive",
            "backend_type": "google_drive",
            "root_locator": "gdrive://folder/abc123",
            "approval_mode": "proposal_folder",
            "capabilities": {
                "versioning": True,
                "atomic_cas": False,
                "offline_cache": True,
                "branch_review": False,
                "binary_attachments": True,
            },
            "auth": {
                "mode": "oauth_external_connector",
                "credential_ref": "keyring:wayslate/personal-drive",
            },
        }
        self.put("storage-connector.json", json.dumps(valid_manifest))
        self.assertEqual(self.ids(), set())

        bad_manifest = dict(valid_manifest, auth={
            "mode": "oauth_external_connector",
            "credential_ref": "ya29.a0AfH6SMBxFakeLeakToken1234567890",
        })
        self.put("connectors/leaked.json", json.dumps(bad_manifest))
        self.put("connectors/broken.json", "{not valid json")
        ids = self.ids()
        self.assertIn("STORAGE_CONNECTOR_SECRET", ids)
        self.assertIn("STORAGE_CONNECTOR_INVALID", ids)
        self.assertIn("STORAGE_CONNECTOR_PARSE", ids)

    def test_home_diagnostics_and_provider_symlinks(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            # Installed clients are detected from the account, so never use the real one.
            self.enterContext(patch.dict(os.environ, isolated_env(base / "isolated"), clear=True))
            missing = base / "nonexistent-home"
            self.assertEqual({f["id"] for f in diagnose_home(missing)}, {"HOME_MISSING"})

            home_dir = base / "wayslate-home"
            home_dir.mkdir()
            ids = {f["id"] for f in diagnose_home(home_dir)}
            self.assertTrue({"HOME_CORE_RULES_MISSING", "HOME_USER_RULES_MISSING",
                             "HOME_HUMANS_CONFIG_MISSING"} <= ids)

            (home_dir / "rules").mkdir()
            (home_dir / "config").mkdir()
            (home_dir / "skills" / "demo").mkdir(parents=True)
            (home_dir / "rules" / "core.md").write_text("# Core\n", encoding="utf-8")
            (home_dir / "rules" / "user.md").write_text("# User\n", encoding="utf-8")
            (home_dir / "config" / "humans.toml").write_text('[default]\nlanguage = "auto"\n', encoding="utf-8")
            (home_dir / "skills" / "demo" / "SKILL.md").write_text("# Demo\n", encoding="utf-8")

            provider_skills = base / "provider-skills"
            provider_skills.mkdir()
            (home_dir / "config" / "providers.toml").write_text(
                f'[providers.claude]\nskills_dir = "{provider_skills.as_posix()}"\n'
                '[providers.codex]\nenabled = false\n'
                '[providers.gemini]\nenabled = false\n',
                encoding="utf-8",
            )
            (provider_skills / "demo").symlink_to(home_dir / "skills" / "demo")
            self.assertEqual(diagnose_home(home_dir), [])

            (provider_skills / "stale").symlink_to(home_dir / "skills" / "removed-skill")
            self.assertEqual({f["id"] for f in diagnose_home(home_dir)}, {"BROKEN_PROVIDER_SKILL_LINK"})

            (home_dir / "config" / "humans.toml").write_text('[default]\nlanguage = ""\n', encoding="utf-8")
            parser = argparse.ArgumentParser()
            doctor.register(parser.add_subparsers())
            args = parser.parse_args(["doctor", str(self.root), "--home-dir", str(home_dir), "--json"])
            with redirect_stdout(io.StringIO()) as out:
                rc = args.run(args)
            self.assertEqual(rc, 1)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["home"], str(home_dir))
            found_ids = {f["id"] for f in payload["findings"]}
            self.assertIn("HOME_HUMANS_CONFIG_INVALID", found_ids)
            self.assertIn("BROKEN_PROVIDER_SKILL_LINK", found_ids)

    def test_team_state_diagnostics(self):
        def run_git(*argv):
            subprocess.run(
                ["git", "-c", "gc.auto=0", "-c", "maintenance.auto=false", "-C", str(self.root), *argv],
                check=True, capture_output=True, text=True,
            )

        run_git("init", "-b", "main")
        run_git("config", "user.name", "Test User")
        run_git("config", "user.email", "test@example.invalid")
        self.put("README.md", "# Team Repo\n")
        run_git("add", "README.md")
        run_git("commit", "-m", "initial")

        team_toml = self.root / ".git" / "wayslate-team.toml"
        team_toml.write_text(
            'branch_prefix = "user/"\ntarget_branch = "main"\nremote = "origin"\n',
            encoding="utf-8",
        )
        ids = self.ids()
        self.assertIn("TEAM_HOOK_MISSING", ids)
        self.assertIn("TEAM_BRANCH_MISMATCH", ids)

        run_git("checkout", "-b", "user/alice")
        hooks_dir = self.root / ".git" / "hooks"
        hooks_dir.mkdir(exist_ok=True)
        for hook in ("pre-commit", "pre-push", "post-checkout"):
            hf = hooks_dir / hook
            hf.write_text("#!/bin/sh\n# Wayslate team guard\nexit 0\n", encoding="utf-8")
            os.chmod(hf, 0o700)
        self.assertEqual(self.ids(), set())

        with tempfile.TemporaryDirectory() as extra_td:
            extra_wt = Path(extra_td) / "extra-wt"
            run_git("worktree", "add", "-b", "user/stray", str(extra_wt))
            try:
                self.assertIn("TEAM_EXTRA_WORKTREE", self.ids())
            finally:
                run_git("worktree", "remove", "--force", str(extra_wt))

        team_toml.write_text("broken = [\n", encoding="utf-8")
        self.assertIn("TEAM_CONFIG_INVALID", self.ids())
