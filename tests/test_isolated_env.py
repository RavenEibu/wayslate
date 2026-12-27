"""Guard the outer user's provider directories across real CLI writes."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from tests._env import isolated_env

BIN = Path(__file__).resolve().parents[1] / "tools/bin/wayslate"


def snapshot(root):
    entries = {}
    for path in root.rglob("*"):
        if path.is_symlink():
            value = path.readlink()
        elif path.is_file():
            value = path.read_bytes()
        else:
            value = None
        entries[path.relative_to(root)] = value
    return entries


class IsolatedEnvironmentTests(unittest.TestCase):
    def test_lifecycle_leaves_inherited_providers_untouched(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        outer = base / "outer"
        inherited = isolated_env(outer)
        account = Path(inherited["HOME"])
        for directory in (Path(inherited["CODEX_HOME"]) / "skills", account / ".claude/skills",
                          account / ".gemini/antigravity-cli/skills"):
            skill = directory / "decoy/SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_bytes(b"preserve\x00\xff")
        unwanted = ("WAYSLATE_KIT", "WAYSLATE_MCP_ALLOWED_ROOTS", "WAYSLATE_EMBED_URL",
                    "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GITHUB_TOKEN")
        inherited.update(dict.fromkeys(unwanted, "decoy"))
        before = snapshot(outer)
        with patch.dict(os.environ, inherited, clear=True):
            inner = base / "inner"
            env = isolated_env(inner)
            self.assertFalse(set(unwanted).intersection(env))
            for key in ("HOME", "USERPROFILE", "CODEX_HOME", "WAYSLATE_HOME", "APPDATA", "LOCALAPPDATA",
                        "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"):
                self.assertTrue(Path(env[key]).is_relative_to(inner.resolve()), key)
            self.assertEqual(env["GIT_CONFIG_GLOBAL"], os.devnull)
            self.assertEqual(env["GIT_CONFIG_NOSYSTEM"], "1")
            config = Path(env["WAYSLATE_HOME"]) / "config/providers.toml"
            providers = tomllib.loads(config.read_text(encoding="utf-8"))["providers"]
            self.assertEqual(providers, {p: {"enabled": False} for p in ("codex", "claude", "gemini")})
            env = isolated_env(inner, enable_providers=("codex", "claude", "gemini"))

            def cli(*args):
                result = subprocess.run([sys.executable, str(BIN), *args], cwd=inner, env=env,
                                        text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(before, snapshot(outer))

            cli("start", "project", "--name", "Demo", "--owner", "Sam", "--yes")
            cli("sync")
            synced = Path(env["CODEX_HOME"]) / "skills/diagnose/SKILL.md"
            self.assertTrue(synced.is_file())
            cli("skills", "retire", "diagnose")
            proposal, = (Path(env["WAYSLATE_HOME"]) / "learning/proposals").glob("*-retire-*.patch")
            cli("apply", "--yes", proposal.name)
            self.assertFalse(synced.exists())

    def test_storage_connector_and_doctor_run_under_isolated_python_without_wayslate_package(self):
        repo_root = Path(__file__).resolve().parents[1]
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        # Mirror a user-site share/wayslate layout where `wayslate` is NOT importable under `python -I`.
        share = base / "share" / "wayslate"
        (share / "tools").mkdir(parents=True)
        (share / "contracts").mkdir(parents=True)
        for name in ("context_doctor.py", "context_lint.py", "route_context.py",
                     "secret_patterns.py", "structured_index_check.py", "storage_connector.py",
                     "upstream_lock.py", "wayslate_http.py", "profile_fit.py"):
            (share / "tools" / name).write_bytes((repo_root / "tools" / name).read_bytes())
        (share / "contracts" / "storage-connector.schema.json").write_bytes(
            (repo_root / "contracts" / "storage-connector.schema.json").read_bytes()
        )
        runner = (
            "import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); "
            "runpy.run_module(sys.argv.pop(1), run_name='__main__', alter_sys=True)"
        )
        proc = subprocess.run(
            [sys.executable, "-I", "-B", "-c", runner, str(share / "tools"), "context_doctor",
             str(repo_root / "examples/personal-gdrive"), "--json"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn('"findings": []', proc.stdout)

        # Also verify standalone context_doctor under python -I against an indexed home.
        home_dir = base / "home"
        env = isolated_env(base)
        build_proc = subprocess.run(
            [sys.executable, str(BIN), "start", str(base / "demo"), "--yes", "--no-sync"],
            env=env, capture_output=True, text=True, check=False,
        )
        self.assertEqual(build_proc.returncode, 0, build_proc.stdout + build_proc.stderr)
        home_proc = subprocess.run(
            [sys.executable, "-I", "-B", "-c", runner, str(share / "tools"), "context_doctor",
             str(home_dir), "--home", "--home-dir", str(home_dir), "--json"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(home_proc.returncode, 0, home_proc.stdout + home_proc.stderr)
        self.assertNotIn("ModuleNotFoundError", home_proc.stderr)
