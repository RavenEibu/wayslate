import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_zipapp  # noqa: E402
from tools.wayslate import hooks  # noqa: E402
from tools.wayslate.__main__ import main  # noqa: E402

CLEAN = {"PATH": os.environ.get("PATH", "")}


def invoke(*argv, env=None):
    with mock.patch.dict(os.environ, env or {}, clear=True), mock.patch.object(sys, "argv", ["wayslate", *argv]):
        code = main()
    return code


class HookInstall(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.env = {**CLEAN, "WAYSLATE_HOME": str(self.base / "home"), "HOME": str(self.base), "USERPROFILE": str(self.base)}
        self.config = self.base / "settings.json"

    def write(self, data, **options):
        self.config.write_text(json.dumps(data, **options) + "\n", encoding="utf-8")
        return self.config.read_bytes()

    def run_cli(self, action, *extra):
        argv = ["hooks", action, "--client", "claude", "--config", str(self.config), *extra]
        return invoke(*argv, env=self.env)

    def install(self, *extra):
        return self.run_cli("install", "--portable", "./wayslate.pyz", "--root", "/product",
                            "--state", "/state", *extra)

    def test_install_twice_and_remove_restore_the_original_bytes(self):
        foreign = {"model": "x", "hooks": {"PreToolUse": [{"matcher": "Bash",
                   "hooks": [{"type": "command", "command": "keep-me"}]}],
                   "Stop": [{"hooks": [{"type": "command", "command": "other"}]}]}}
        for options in ({"indent": 2}, {"indent": 4}, {"indent": "\t"}):
            original = self.write(foreign, **options)
            self.assertEqual(self.install("--yes"), 0)
            first = self.config.read_bytes()
            self.assertNotEqual(first, original)
            self.assertEqual(self.install("--yes"), 0)
            self.assertEqual(self.config.read_bytes(), first)
            data = json.loads(first)
            self.assertIn("keep-me", json.dumps(data))
            self.assertEqual(self.run_cli("remove", "--yes"), 0)
            self.assertEqual(self.config.read_bytes(), original)

    def test_a_file_with_windows_line_endings_round_trips(self):
        original = json.dumps({"model": "x"}, indent=2).replace("\n", "\r\n").encode() + b"\r\n"
        self.config.write_bytes(original)
        self.assertEqual(self.install("--yes"), 0)
        self.assertIn(b"\r\n", self.config.read_bytes())
        self.assertNotIn(b"\r\r", self.config.read_bytes())
        self.assertEqual(self.run_cli("remove", "--yes"), 0)
        self.assertEqual(self.config.read_bytes(), original)

    def test_new_file_is_created_and_removed_again(self):
        self.assertEqual(self.install("--yes"), 0)
        self.assertTrue(self.config.exists())
        self.assertEqual(self.run_cli("remove", "--yes"), 0)
        self.assertFalse(self.config.exists())

    def test_dry_run_and_missing_confirmation_write_nothing(self):
        original = self.write({"model": "x"}, indent=2)
        self.assertEqual(self.install("--dry-run"), 0)
        self.assertEqual(self.config.read_bytes(), original)
        self.assertEqual(self.install(), 2)  # no terminal and no --yes
        self.assertEqual(self.config.read_bytes(), original)

    def test_unsafe_files_are_refused(self):
        self.config.write_text("{ not json", encoding="utf-8")
        self.assertEqual(self.install("--yes"), 2)
        self.config.write_text('{"model":"x","hooks":{"Stop":[]}}', encoding="utf-8")  # not standard layout
        before = self.config.read_bytes()
        self.assertEqual(self.install("--yes"), 2)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual(self.install("--yes", "--reformat"), 0)
        self.config.write_text('{"hooks": []}\n', encoding="utf-8")
        self.assertEqual(self.install("--yes", "--reformat"), 2)

    def test_agent_sessions_cannot_change_hooks(self):
        original = self.write({"model": "x"}, indent=2)
        self.env["CLAUDECODE"] = "1"
        self.assertEqual(self.install("--yes"), 2)
        self.assertEqual(self.run_cli("remove", "--yes"), 2)
        self.assertEqual(self.config.read_bytes(), original)
        self.assertEqual(self.install("--dry-run"), 0)

    def test_doctor_tells_portable_installed_and_connected_apart(self):
        from tools.context_doctor import diagnose_home
        home = self.base / "home"
        self.assertEqual(self.install("--yes"), 0)  # ./wayslate.pyz does not exist yet
        findings = {f["id"]: f for f in diagnose_home(home) if f["id"].startswith("HOOKS_")}
        self.assertIn("HOOKS_NOT_CONNECTED", findings)
        self.assertIn("portable", findings["HOOKS_NOT_CONNECTED"]["message"])
        archive = self.base / "wayslate.pyz"
        archive.write_bytes(b"")
        data = json.loads(self.config.read_text())
        command = data["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        data["hooks"]["PreToolUse"][0]["hooks"][0]["command"] = command.replace("./wayslate.pyz", str(archive))
        self.config.write_text(json.dumps(data, indent=2) + "\n")
        findings = {f["id"] for f in diagnose_home(home)}
        self.assertIn("HOOKS_CONNECTED", findings)
        self.assertNotIn("HOOKS_NOT_CONNECTED", findings)
        self.assertEqual(self.run_cli("remove", "--yes"), 0)
        self.assertFalse([f for f in diagnose_home(home) if f["id"].startswith("HOOKS_")])

    def test_owned_entries_are_recognized_only_by_the_wayslate_command(self):
        self.assertEqual(hooks.owner("python3 /x/wayslate.pyz hooks run tool-guard --root r"), "tool-guard")
        self.assertEqual(hooks.owner("wayslate hooks run tool-guard"), "tool-guard")
        self.assertIsNone(hooks.owner("my-tool hooks run tool-guard"))
        self.assertIsNone(hooks.owner("echo wayslate"))

    def test_core_names_no_client(self):
        text = (ROOT / "tools/wayslate/hooks.py").read_text(encoding="utf-8").lower()
        for name in ("claude", "codex", "gemini", "junie", "cursor", "copilot"):
            self.assertNotIn(name, text)


class Portable(unittest.TestCase):
    """The hooks must work from wayslate.pyz alone: no pip install, no PATH entry, no network."""

    def test_install_and_run_from_the_archive_in_a_clean_environment(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            pyz = build_zipapp.build_zipapp(base / "bin" / "wayslate.pyz")
            product, state, work = base / "product", base / "state", base / "work"
            for path in (product, state, work):
                path.mkdir()
            subprocess.run(["git", "init", "-q", str(product)], check=True)
            env = {"PATH": "/nonexistent", "HOME": str(base), "USERPROFILE": str(base), "WAYSLATE_HOME": str(base / "home"),
                   "XDG_CACHE_HOME": str(base / "cache")}
            config = base / "settings.json"
            common = [sys.executable, "-I", str(pyz), "hooks"]
            install = subprocess.run(
                [*common, "install", "--client", "claude", "--config", str(config), "--portable", str(pyz),
                 "--python", sys.executable, "--root", str(product), "--state", str(state), "--yes"],
                cwd=work, env=env, capture_output=True, text=True)
            self.assertEqual(install.returncode, 0, install.stderr)
            command = json.loads(config.read_text())["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
            self.assertIn(".pyz", command)
            words = [w.strip('"') for w in shlex.split(command, posix=os.name != "nt")]
            for target, expected in ((state / "receipt.json", 2), (product / "notes.md", 0)):
                payload = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(target)}})
                result = subprocess.run([sys.executable, "-I", *words[1:]], input=payload, cwd=work, env=env,
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, expected, result.stderr)
            status = subprocess.run([*common, "status", "--client", "claude", "--config", str(config), "--json"],
                                    cwd=work, env=env, capture_output=True, text=True)
            report = json.loads(status.stdout)[0]
            self.assertEqual(report["state"], "connected")
            self.assertEqual(report["hooks"]["tool-guard"]["mode"], "portable")
            remove = subprocess.run([*common, "remove", "--client", "claude", "--config", str(config), "--yes"],
                                    cwd=work, env=env, capture_output=True, text=True)
            self.assertEqual(remove.returncode, 0, remove.stderr)
            self.assertFalse(config.exists())


if __name__ == "__main__":
    unittest.main()
