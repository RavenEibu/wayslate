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
