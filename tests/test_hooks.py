import contextlib
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_zipapp  # noqa: E402
from tools.wayslate import common, hook_clients, hooks  # noqa: E402
from tools.wayslate.__main__ import ANSWER_WITHIN, main  # noqa: E402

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
        hint = findings["HOOKS_NOT_CONNECTED"]["evidence"]
        self.assertIn("wayslate hooks install --client claude --dry-run", hint)
        named = hint.split("wayslate ")[-1].split()  # the command it names works
        self.assertEqual(invoke(*named, "--config", str(self.config), env=self.env), 0)
        archive = self.base / "wayslate.pyz"
        build_zipapp.build_zipapp(archive)
        data = json.loads(self.config.read_text())
        for groups in data["hooks"].values():
            for group in groups:
                for handler in group["hooks"]:
                    handler["command"] = handler["command"].replace("./wayslate.pyz", str(archive))
        self.config.write_text(json.dumps(data, indent=2) + "\n")
        findings = {f["id"] for f in diagnose_home(home)}
        self.assertIn("HOOKS_CONNECTED", findings)
        self.assertNotIn("HOOKS_NOT_CONNECTED", findings)
        self.assertEqual(self.run_cli("remove", "--yes"), 0)
        self.assertFalse([f for f in diagnose_home(home) if f["id"].startswith("HOOKS_")])

    def test_copied_kit_is_not_a_connection_and_a_bad_launcher_is_not_enough(self):
        from tests._env import isolated_env
        env = isolated_env(self.base)
        workspace = self.base / "workspace"
        workspace.mkdir()
        archive = build_zipapp.build_zipapp(workspace / "wayslate.pyz")
        command = [sys.executable, "-I", str(archive)]

        def run(*args):
            proc = subprocess.run([*command, *args], env=env, cwd=self.base, text=True, capture_output=True)
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            return proc.stdout

        run("start", str(workspace), "--profile", "lite", "--yes", "--no-sync")
        report = json.loads(run("doctor", str(workspace), "--json"))["connection"]
        self.assertEqual(report["runtime"], "portable")
        self.assertTrue(report["copied"])
        self.assertFalse(report["connected"])
        self.assertIn("hooks install --client CLIENT --dry-run", report["next"])
        run("hooks", "install", "--client", "claude", "--config", str(self.config),
            "--python", sys.executable, "--portable", "./wayslate.pyz", "--yes")
        self.assertIn("Connected: not checked", run("doctor", str(workspace)))
        report = json.loads(run("doctor", str(workspace), "--home", "--json"))["connection"]
        self.assertTrue(report["connected"])
        self.assertEqual(report["next"], "")
        broken = self.base / "wayslate.pyz"
        broken.write_bytes(b"")
        self.assertEqual(hooks._launcher_state("python3 wayslate.pyz hooks run prompt-cards", self.base),
                         ("portable", False))

    def test_owned_entries_are_recognized_only_by_the_wayslate_command(self):
        self.assertEqual(hooks.owner("python3 /x/wayslate.pyz hooks run tool-guard --root r"), "tool-guard")
        self.assertEqual(hooks.owner("wayslate hooks run tool-guard"), "tool-guard")
        self.assertIsNone(hooks.owner("my-tool hooks run tool-guard"))
        self.assertIsNone(hooks.owner("echo wayslate"))

    def test_the_core_and_the_guard_name_no_client(self):
        names = ("claude", "codex", "gemini", "junie", "cursor", "copilot", "windsurf", "opencode", "antigravity",
                 "t3code", "vscode")
        for module in ("hooks", "agent_guard", "shell_reader", "write_gate", "receipts", "commit_format"):
            source = ROOT / "tools" / "wayslate" / f"{module}.py"
            if not source.exists():
                continue
            text = source.read_text(encoding="utf-8").lower()
            for name in names:
                self.assertFalse(name in text, f"{module} names {name}")


class ClientFiles(unittest.TestCase):
    """A throwaway account in which each client has its own file."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        (self.base / "state").mkdir()
        (self.base / "product").mkdir()
        self.archive = self.base / "wayslate.pyz"
        zipfile.ZipFile(self.archive, "w").close()
        self.env = {**CLEAN, "WAYSLATE_HOME": str(self.base / "home"), "HOME": str(self.base),
                    "USERPROFILE": str(self.base), "CODEX_HOME": str(self.base / "codex")}

    def run_cli(self, *argv):
        return invoke("hooks", *argv, env=self.env)

    def install(self, client, *extra):
        return self.run_cli("install", "--client", client, "--portable", str(self.archive), "--root",
                            str(self.base / "product"), "--state", str(self.base / "state"), *extra)


class Clients(ClientFiles):
    """Every adapter writes its own file and shape, and all of them make the same decision."""

    def test_each_verified_adapter_round_trips_in_its_own_file(self):
        from tools.wayslate.hook_clients import CLIENTS
        for name, row in CLIENTS.items():
            if not row["verified"]:
                continue
            with mock.patch.dict(os.environ, self.env, clear=True):
                path = row["path"]()
            path.parent.mkdir(parents=True, exist_ok=True)
            sample = ({"other": {"Stop": [{"type": "command", "command": "keep"}]}}
                      if row.get("layout") == "named"
                      else {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "keep"}]}]}})
            original = json.dumps(sample, indent=2) + "\n"
            path.write_text(original, encoding="utf-8")
            self.assertEqual(self.install(name, "--yes"), 0, name)
            self.assertNotEqual(path.read_text(), original)
            self.assertEqual(self.install(name, "--yes"), 0)
            self.assertEqual(self.run_cli("remove", "--client", name, "--yes"), 0)
            self.assertEqual(path.read_text(), original, name)
        self.assertTrue((self.base / "codex").is_dir())  # CODEX_HOME was honored

    def test_a_folder_that_the_person_chose_for_the_client_is_used(self):
        # The client reads only that one. In the usual folder, the hooks looked connected and never ran.
        self.env["CLAUDE_CONFIG_DIR"] = str(self.base / "second account")
        self.assertEqual(self.install("claude", "--yes"), 0)
        self.assertTrue((self.base / "second account/settings.json").is_file())
        self.assertFalse((self.base / ".claude").exists())

    def test_the_clients_own_file_gets_the_full_path_of_an_archive_that_is_there(self):
        # Those settings count in every folder. In the next one a relative path finds no archive, Python ends with 2, and
        # Claude Code, Codex and Gemini CLI refused every prompt.
        self.enterContext(contextlib.chdir(self.base))
        relative = ["--portable", "./wayslate.pyz", "--yes"]
        self.assertEqual(self.run_cli("install", "--client", "claude", *relative), 0)
        groups = json.loads((self.base / ".claude/settings.json").read_text(encoding="utf-8"))["hooks"].values()
        written = [hook["command"] for event in groups for group in event for hook in group["hooks"]]
        self.assertEqual([hooks.subprocess_quote([str(self.archive)]) in command for command in written], [True] * 4, written)
        project = self.base / "project.json"  # one that a team shares keeps a path that is right in every clone
        self.assertEqual(self.run_cli("install", "--client", "claude", "--config", str(project), *relative), 0)
        self.assertIn(" ./wayslate.pyz hooks run", project.read_text(encoding="utf-8"))
        self.archive.unlink()
        self.assertEqual(self.run_cli("install", "--client", "codex", *relative), 2)
        self.assertFalse((self.base / "codex/hooks.json").exists())

    def test_an_archive_that_kept_its_version_in_the_name_is_known(self):
        own = self.base / ".claude/settings.json"
        for name in ("wayslate-0.25.0.pyz", "wayslate (1).pyz"):
            archive = self.archive.rename(self.base / name)
            install = ["install", "--client", "claude", "--portable", str(archive), "--yes"]
            self.assertEqual([self.run_cli(*install), self.run_cli(*install)], [0, 0])
            self.assertEqual(own.read_text(encoding="utf-8").count("hooks run prompt-cards"), 1, name)
            with mock.patch.dict(os.environ, self.env, clear=True):
                self.assertEqual(len(hooks.status("claude", own)["hooks"]), 4)
            self.assertEqual(self.run_cli("remove", "--client", "claude", "--yes"), 0)
            self.assertFalse(own.exists(), name)
            archive.rename(self.archive)
        # With another name, `status` and `remove` could not find what the install wrote.
        other = self.archive.rename(self.base / "ws.pyz")
        self.assertEqual(self.run_cli("install", "--client", "claude", "--portable", str(other), "--yes"), 2)
        self.assertFalse(own.exists())

    def test_a_client_file_with_an_odd_layout_is_reported_and_stops_nothing_else(self):
        self.assertEqual(self.install("codex", "--yes"), 0)
        self.assertEqual(self.install("claude", "--yes"), 0)
        (self.base / "home/.wayslate-state/journal").mkdir(parents=True)
        for text in ('{"hooks": [1]}', '{"hooks": 5}', "[]", "{"):
            (self.base / ".claude/settings.json").write_text(text, encoding="utf-8")
            shown = io.StringIO()
            with contextlib.redirect_stdout(shown), contextlib.redirect_stderr(shown):
                self.assertEqual(self.run_cli("status"), 2, text)
                self.assertEqual(invoke("journal", "status", env=self.env), 0, text)
            self.assertIn("claude: unreadable", shown.getvalue())
            self.assertIn("codex: ", shown.getvalue())

    def test_a_client_file_whose_hooks_are_null_has_none_yet(self):
        (self.base / ".claude").mkdir(exist_ok=True)
        path = self.base / ".claude/settings.json"
        path.write_text('{\n  "hooks": null\n}\n', encoding="utf-8")
        self.assertEqual(hooks.status("claude", path)["state"], "not-installed")
        self.assertEqual(self.install("claude", "--yes"), 0)
        self.assertIn("UserPromptSubmit", json.loads(path.read_text(encoding="utf-8"))["hooks"])

    def test_an_install_that_cannot_start_says_so_at_once(self):
        self.env["PATH"] = str(self.base / "nothing here")
        shown = io.StringIO()
        with contextlib.redirect_stderr(shown):
            self.assertEqual(self.run_cli("install", "--client", "claude", "--yes"), 0)
        self.assertIn("warning: these hooks do not run yet, because `wayslate` does not start here", shown.getvalue())

    def test_a_hook_at_a_moment_that_the_client_ignores_is_reported_and_reinstalled(self):
        from tools.context_doctor import diagnose_home
        archive = build_zipapp.build_zipapp(self.base / "wayslate.pyz")
        options = ("--portable", str(archive), "--python", sys.executable, "--yes")
        self.assertEqual(self.run_cli("install", "--client", "codex", *options), 0)
        path = self.base / "codex" / "hooks.json"
        data = json.loads(path.read_text())
        self.assertEqual([group["matcher"] for group in data["hooks"]["SessionStart"]], ["startup|resume|clear", "compact"])
        self.assertNotIn("PostCompact", data["hooks"])
        # As 0.24.0 wrote it. The client runs this hook and drops what it prints.
        moved = data["hooks"]["SessionStart"].pop()
        del moved["matcher"]
        data["hooks"]["PostCompact"] = [moved]
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

        def status():
            shown = io.StringIO()
            with contextlib.redirect_stdout(shown):
                self.assertEqual(self.run_cli("status", "--client", "codex"), 0)
            return shown.getvalue()

        self.assertIn("codex: installed-but-outdated", status())
        self.assertIn("Run wayslate hooks install --client codex again", status())
        found = {f["id"]: f for f in diagnose_home(self.base / "home")}
        self.assertEqual(found["HOOKS_OUTDATED"]["severity"], "WARN")
        self.assertIn("wayslate hooks install --client codex", found["HOOKS_OUTDATED"]["evidence"])
        self.assertEqual(self.run_cli("install", "--client", "codex", *options), 0)
        self.assertNotIn("PostCompact", path.read_text())
        self.assertIn("codex: connected", status())

    def test_a_client_that_reads_only_json_is_installed_so_and_an_older_install_is_reported(self):
        archive = build_zipapp.build_zipapp(self.base / "wayslate.pyz")
        options = ("--portable", str(archive), "--python", sys.executable, "--yes", "--accept-unverified")
        path = self.base / ".gemini" / "settings.json"

        def cli(*args):
            shown = io.StringIO()
            with contextlib.redirect_stdout(shown), contextlib.redirect_stderr(shown):
                code = self.run_cli(*args, "--client", "gemini-cli")
            return code, shown.getvalue()

        code, text = cli("install", *options, "--only", "reload-compact")
        self.assertEqual((code, path.exists()), (2, False))
        self.assertIn("no moment at which reload-compact could give the model a text", text)
        code, text = cli("install", *options)
        self.assertEqual(code, 0)
        self.assertIn("so it is left out", text)
        self.assertIn("gemini-cli: connected", cli("status")[1])
        written = path.read_text(encoding="utf-8")
        self.assertNotIn("PreCompress", written)
        self.assertEqual(written.count("--format json"), 2)
        path.write_text(written.replace(" --format json", ""), encoding="utf-8")  # as 0.24.0 wrote it
        self.assertIn("gemini-cli: installed-but-outdated", cli("status")[1])

    def test_two_adapters_give_the_same_decision_for_the_same_call(self):
        from tools.wayslate.hook_clients import CLIENTS
        commands = {}
        for name, row in CLIENTS.items():
            if not row["verified"]:
                continue
            self.assertEqual(self.install(name, "--yes"), 0)
            with mock.patch.dict(os.environ, self.env, clear=True):
                data = json.loads(row["path"]().read_text())
            event = row["events"]["before-tool"][0]
            table = data[row["section"]] if row.get("layout") == "named" else data["hooks"]
            commands[name] = (table[event][0]["hooks"][0]["command"], row.get("guard_format") == "json-decision")
        self.assertGreaterEqual(len(commands), 4)
        calls = ((self.base / "state" / "receipt.json", True), (self.base / "product" / "notes.md", False))
        for name, (command, json_decision) in commands.items():
            for target, denied in calls:
                payload = json.dumps({"toolCall": {"id": "c1", "name": "write_file", "args": {"Path": str(target)}}}
                                     if json_decision else {"tool_name": "Write", "tool_input": {"file_path": str(target)}})
                words = hooks._words(command)
                words[0] = sys.executable
                words[1:2] = ["-m", "tools.wayslate"] if words[1].endswith(".pyz") else words[1:2]
                run = subprocess.run(words, input=payload, text=True, capture_output=True, cwd=ROOT,
                                     env={**os.environ, "PYTHONPATH": str(ROOT)})
                if json_decision:
                    self.assertEqual(run.returncode, 0, (name, target, run.stderr))
                    self.assertEqual(json.loads(run.stdout)["decision"], "deny" if denied else "allow", (name, target))
                else:
                    self.assertEqual(run.returncode, 2 if denied else 0, (name, target, run.stderr))

    def test_antigravity_named_layout_preserves_siblings_and_detects_outdated_hooks(self):
        archive = build_zipapp.build_zipapp(self.archive)
        path = self.base / ".gemini" / "config" / "hooks.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        sibling = {"custom-hook": {"enabled": True, "PostToolUse": [],
                                   "Stop": [{"type": "command", "command": "custom-check", "timeout": 15}]}}
        original = json.dumps(sibling, indent=2) + "\n"
        path.write_text(original, encoding="utf-8")

        def cli(*args):
            shown = io.StringIO()
            with contextlib.redirect_stdout(shown), contextlib.redirect_stderr(shown):
                code = self.run_cli(*args)
            return code, shown.getvalue()

        code, text = cli("install", "--client", "agy", "--portable", str(archive), "--python", sys.executable,
                         "--root", str(self.base / "product"), "--state", str(self.base / "state"), "--yes")
        self.assertEqual(code, 0, text)
        self.assertIn("so it is left out", text)
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["custom-hook"], sibling["custom-hook"])  # empty PostToolUse list preserved too
        ws = data["wayslate"]
        self.assertEqual(set(ws), {"PreToolUse", "PreInvocation", "SessionStart", "Stop"})
        self.assertEqual(ws["PreToolUse"][0]["matcher"], "*")
        self.assertIn("--format json-decision", ws["PreToolUse"][0]["hooks"][0]["command"])
        self.assertIn(" || ", ws["PreToolUse"][0]["hooks"][0]["command"])
        self.assertIn("--format inject-steps", ws["PreInvocation"][0]["command"])
        self.assertIn("--format inject-steps", ws["SessionStart"][0]["command"])
        self.assertIn("--format antigravity --mode block", ws["Stop"][0]["command"])
        self.assertIn("antigravity: connected", cli("status", "--client", "antigravity")[1])

        # Each form of misconfiguration is flagged as installed-but-outdated.
        saved = path.read_text(encoding="utf-8")
        guard_cmd = ws["PreToolUse"][0]["hooks"][0]["command"]
        for broken in (
            saved.replace(" --format json-decision", ""),
            json.dumps({**data, "wayslate": {**ws, "PreToolUse": [{"matcher": "*", "hooks": [{**ws["PreToolUse"][0]["hooks"][0], "command": guard_cmd.split(" || ")[0]}]}]}}, indent=2) + "\n",
            saved.replace(" --format inject-steps", ""),
            json.dumps({**data, "wayslate": {**ws, "SessionStart": [{"hooks": ws["SessionStart"]}]}}, indent=2) + "\n",
            json.dumps({**data, "wayslate": {**ws, "PreToolUse": ws["PreToolUse"][0]["hooks"]}}, indent=2) + "\n",
            json.dumps({**data, "wayslate": {"enabled": False, **ws}}, indent=2) + "\n",
            json.dumps({"misplaced": ws}, indent=2) + "\n",
            json.dumps({**data, "wayslate": {**ws, "Stop": [*ws["Stop"], *ws["Stop"]]}}, indent=2) + "\n",
        ):
            path.write_text(broken, encoding="utf-8")
            self.assertIn("antigravity: installed-but-outdated", cli("status", "--client", "antigravity")[1])

        # Re-installing clears `"enabled": false` even when "wayslate" had no Wayslate hooks or held a custom sibling handler.
        for disabled_case in (
            {"wayslate": {"enabled": False}},
            {"wayslate": {"enabled": False, "Stop": [{"type": "command", "command": "custom-stop"}, *ws["Stop"]]}},
            {**data, "wayslate": {"enabled": False, **ws}},
        ):
            path.write_text(json.dumps(disabled_case, indent=2) + "\n", encoding="utf-8")
            self.assertEqual(cli("install", "--client", "antigravity", "--portable", str(archive), "--python", sys.executable,
                                 "--root", str(self.base / "product"), "--state", str(self.base / "state"), "--yes")[0], 0)
            self.assertIn("antigravity: connected", cli("status", "--client", "antigravity")[1])
            self.assertNotIn("enabled", json.loads(path.read_text(encoding="utf-8"))["wayslate"])
        path.write_text(saved, encoding="utf-8")

        # Missing --home on a json-decision guard denies with exit 0 + JSON decision (never fail-open exit 2).
        cmd = [sys.executable, "-I", str(archive), "hooks", "run", "tool-guard", "--format", "json-decision",
               "--root", str(self.base / "product"), "--state", str(self.base / "state"), "--home", str(self.base / "gone")]
        sub_env = {**self.env, "XDG_CACHE_HOME": str(self.base / "cache"), "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}
        missing_home = subprocess.run(cmd, input="{}", text=True, capture_output=True, env=sub_env)
        self.assertEqual(missing_home.returncode, 0, missing_home.stderr)
        self.assertEqual(json.loads(missing_home.stdout)["decision"], "deny")

        # Shell fallback keeps a missing, 0-byte, shebang-only, or truncated archive fail-closed under json-decision.
        moved_archive = archive.rename(self.base / "wayslate.pyz.bak")
        try:
            cases = (None, b"", b"#!/usr/bin/env python3\n", b"not-a-zip") if os.name != "nt" else (None, b"not-a-zip")
            for payload_bytes in cases:
                if payload_bytes is not None:
                    archive.write_bytes(payload_bytes)
                shell_run = subprocess.run(guard_cmd, shell=True, input="{}", text=True, capture_output=True, env=sub_env)
                self.assertEqual(shell_run.returncode, 0, (payload_bytes, shell_run.stderr))
                self.assertEqual(json.loads(shell_run.stdout)["decision"], "deny", payload_bytes)
                if payload_bytes is not None:
                    archive.unlink()
        finally:
            moved_archive.rename(archive)
        # Normal allow and deny calls also succeed when invoked through the full shell wrapper.
        for target, expected in ((self.base / "state/r.json", "deny"), (self.base / "product/ok.md", "allow")):
            ev = json.dumps({"toolCall": {"id": "s1", "name": "write_file", "args": {"Path": str(target), "Content": "x"}}})
            shell_run = subprocess.run(guard_cmd, shell=True, input=ev, text=True, capture_output=True, env=sub_env)
            self.assertEqual(shell_run.returncode, 0, (target, shell_run.stderr))
            self.assertEqual(json.loads(shell_run.stdout)["decision"], expected, target)

        # Malformed sibling still leaves hooks.json protected by installed_paths() even without a registry.
        hooks_reg = self.base / "home" / "config" / "hooks-installed.json"
        hooks_reg.unlink(missing_ok=True)
        path.write_text(json.dumps({"bad": [1], "wayslate": ws}, indent=2) + "\n", encoding="utf-8")
        with mock.patch.dict(os.environ, self.env, clear=True):
            self.assertIn(path, hooks.installed_paths())
        self.assertEqual(cli("status", "--client", "antigravity")[0], 2)

        # 0-byte file loads cleanly as an empty hooks object.
        path.write_text("", encoding="utf-8")
        self.assertEqual(cli("status", "--client", "antigravity")[0], 0)
        path.write_text(saved, encoding="utf-8")

        # ANTIGRAVITY_CLI_ALIAS (IDE terminal) is not an agent session, while ANTIGRAVITY_CONVERSATION_ID is.
        self.env["ANTIGRAVITY_CLI_ALIAS"] = "agy"
        self.assertEqual(cli("install", "--client", "antigravity", "--portable", str(archive), "--python", sys.executable,
                             "--root", str(self.base / "product"), "--state", str(self.base / "state"), "--yes")[0], 0)
        self.env.pop("ANTIGRAVITY_CLI_ALIAS")
        self.env["ANTIGRAVITY_CONVERSATION_ID"] = "conv-1"
        self.assertEqual(cli("remove", "--client", "antigravity", "--yes")[0], 2)
        self.env.pop("ANTIGRAVITY_CONVERSATION_ID")

        # Removing strips only Wayslate and keeps sibling hooks (including empty lists) byte-for-byte.
        self.assertEqual(cli("remove", "--client", "antigravity", "--yes")[0], 0)
        self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_an_unverified_row_needs_an_explicit_flag(self):
        self.enterContext(mock.patch.dict(hook_clients.CLIENTS["gemini-cli"], verified=False))
        self.assertEqual(self.install("gemini-cli", "--dry-run"), 0)
        path = self.base / ".gemini" / "settings.json"
        self.assertEqual(self.install("gemini-cli", "--yes"), 2)
        self.assertFalse(path.exists())
        self.assertEqual(self.install("gemini-cli", "--yes", "--accept-unverified"), 0)
        data = json.loads(path.read_text())
        self.assertEqual(data["hooks"]["BeforeTool"][0]["hooks"][0]["timeout"], 10000)  # milliseconds


class EveryClient(ClientFiles):
    """`--client all`: the clients that are on this computer, except the ones that somebody turned off."""

    def setUp(self):
        super().setUp()
        self.files = {"claude": self.base / ".claude/settings.json", "codex": self.base / "codex/hooks.json",
                      "gemini-cli": self.base / ".gemini/settings.json", "antigravity": self.base / ".gemini/config/hooks.json"}

    def every(self, action, *extra, code=0):
        shown = io.StringIO()
        with contextlib.redirect_stdout(shown), contextlib.redirect_stderr(shown):
            self.assertEqual(self.run_cli(action, "--client", "all", *extra), code, shown.getvalue())
        return shown.getvalue()

    def make(self, *names):
        for name in names:
            self.files[name].parent.mkdir(parents=True, exist_ok=True)
        (self.base / ".gemini/tmp").mkdir(parents=True, exist_ok=True)

    def test_every_installed_client_gets_them_and_loses_them(self):
        self.make("claude", "codex", "antigravity")
        self.files["gemini-cli"].write_text('{\n  "model": "x"\n}\n', encoding="utf-8")
        self.every("install", "--dry-run")
        self.assertFalse(self.files["claude"].exists())
        shown = self.every("install", "--portable", str(self.archive), "--yes")
        self.assertIn("so it is left out", shown)  # gemini-cli and antigravity have no moment after a compaction
        for name, count in (("claude", 4), ("codex", 4), ("gemini-cli", 3), ("antigravity", 3)):
            self.assertEqual(self.files[name].read_text(encoding="utf-8").count("hooks run"), count, name)
        self.assertEqual(self.every("status").count("\n"), 4)
        self.assertEqual(self.every("uninstall", "--yes").count(": updated "), 4)
        self.assertEqual(self.files["gemini-cli"].read_text(encoding="utf-8"), '{\n  "model": "x"\n}\n')
        self.assertFalse(self.files["claude"].exists() or self.files["codex"].exists() or self.files["antigravity"].exists())
        self.every("uninstall", "--yes")  # and again

    def test_one_that_is_off_or_absent_or_broken_stops_no_other(self):
        self.make("claude", "codex")
        (self.base / "home/config").mkdir(parents=True)
        (self.base / "home/config/providers.toml").write_text("[providers.claude]\nenabled = false\n", encoding="utf-8")
        self.files["gemini-cli"].write_text("{ broken", encoding="utf-8")
        shown = self.every("install", "--portable", str(self.archive), "--yes", code=2)
        self.assertIn("claude: skipped, because it is turned off", shown)
        self.assertIn("error: gemini-cli was not changed", shown)
        self.assertFalse(self.files["claude"].exists())
        self.assertIn("hooks run", self.files["codex"].read_text(encoding="utf-8"))

    def test_one_that_was_turned_off_since_still_loses_them(self):
        self.make("claude")
        self.every("install", "--portable", str(self.archive), "--yes")
        (self.base / "home/config/providers.toml").write_text("[providers.claude]\nenabled = false\n", encoding="utf-8")
        self.every("remove", "--yes")
        self.assertFalse(self.files["claude"].exists())

    def test_only_some_hooks_go_where_they_can(self):
        self.make("claude")
        shown = self.every("install", "--portable", str(self.archive), "--only", "reload-compact", "--yes")
        self.assertIn("gemini-cli: skipped, because it has no moment for these hooks", shown)
        self.assertFalse(self.files["gemini-cli"].exists())
        self.assertEqual(self.files["claude"].read_text(encoding="utf-8").count("hooks run"), 1)

    def test_a_project_file_is_named_and_kept(self):
        self.make("claude")
        project = self.base / "project.json"
        self.assertEqual(self.install("claude", "--config", str(project), "--yes"), 0)
        self.every("install", "--portable", str(self.archive), "--yes")
        self.assertIn(f'wayslate hooks remove --client claude --config "{project}"', self.every("remove", "--yes"))
        self.assertIn("hooks run", project.read_text(encoding="utf-8"))
        self.every("install", "--config", str(project), "--yes", code=2)

    def test_an_agent_session_changes_none(self):
        self.make("claude")
        self.env["CODEX_THREAD"] = "1"
        self.assertIn("refused inside an agent session", self.every("install", "--portable", str(self.archive), "--yes", code=2))
        self.every("remove", "--yes", code=2)
        self.assertFalse(self.files["claude"].exists())
        self.every("install", "--dry-run")

    def test_nobody_is_there(self):
        self.assertIn("No client that runs hooks was found", self.every("install", "--yes", code=2))
        self.assertIn("No client on this computer has Wayslate hooks", self.every("remove", "--yes"))


class HomeOfTheHooks(ClientFiles):
    """A client does not always pass WAYSLATE_HOME on, so a home that moved stands in each command."""

    def setUp(self):
        super().setUp()
        self.file = self.base / ".claude/settings.json"
        self.moved = self.base / ("my home & 'notes'" if os.name == "posix" else "my home")

    def commands(self):
        groups = [group for event in json.loads(self.file.read_text(encoding="utf-8"))["hooks"].values() for group in event]
        return [hook["command"] for group in groups for hook in group["hooks"]]

    def status(self):
        with mock.patch.dict(os.environ, self.env, clear=True):
            return hooks.status("claude", self.file)

    def test_the_usual_home_stays_out_of_the_commands(self):
        for home in (None, "", str(self.base / ".wayslate"), str(self.base / "x" / ".." / ".wayslate")):
            self.env.pop("WAYSLATE_HOME", None)
            if home is not None:
                self.env["WAYSLATE_HOME"] = home
            self.assertEqual(self.install("claude", "--yes"), 0)
            self.assertEqual([command for command in self.commands() if "--home" in command], [], home)

    def test_a_home_that_moved_is_named_once_in_every_command(self):
        self.env["WAYSLATE_HOME"] = str(self.moved)
        self.assertEqual(self.install("claude", "--audience", "partner", "--yes"), 0)
        self.assertEqual(len(self.commands()), 5)
        for command in self.commands():
            words = [word.strip('"') for word in shlex.split(command, posix=os.name != "nt")]
            self.assertEqual((words.count("--home"), words[words.index("--home") + 1]), (1, str(self.moved)))
        written = self.file.read_bytes()
        self.assertEqual(self.install("claude", "--audience", "partner", "--yes"), 0)
        self.assertEqual(self.file.read_bytes(), written)
        report = self.status()
        self.assertEqual({hook["home"] for hook in report["hooks"].values()}, {str(self.moved)})
        self.assertEqual(self.run_cli("uninstall", "--client", "claude", "--yes"), 0)
        self.assertFalse(self.file.exists())

    def test_a_command_for_windows_quotes_what_its_shell_would_read(self):
        words = ["python", r"C:\Users\R&D\wayslate.pyz", "hooks", "run", "prompt-cards", "--home"]
        for home in (r"C:\Users\R&D\.wayslate", r"C:\a^b", "C:\\a|b", "C:\\a<b>c", r"C:\notes(1)", r"C:\100%\home", r"C:\O'Brien",
                     r"C:\R&D notes\.wayslate", "R&D\\", r"C:\plain\.wayslate"):
            with self.subTest(home), mock.patch.object(hooks.os, "name", "nt"):
                command = hooks.subprocess_quote([*words, home])
                self.assertEqual(hooks.owner(command), "prompt-cards")
                read = hooks._words(command)
                self.assertEqual(read[:-1], words)
                # Backslashes before the closing quote are doubled, as the C runtime of the program expects them.
                self.assertEqual(read[-1], home + "\\" * (home.endswith("\\") and " " not in home))
                outside = re.sub('"[^"]*"', "", command)
                self.assertNotRegex(outside, "[&^|<>()%']")
        with mock.patch.object(hooks.os, "name", "nt"):
            self.assertEqual(hooks.subprocess_quote(["wayslate", "--home", r"C:\plain"]), r"wayslate --home C:\plain")
            self.assertEqual(hooks.subprocess_quote(["", 'a"&b', r"C:\my home"]), r'"" "a\"&b" "C:\my home"')

    def test_commands_of_0_26_are_still_known_and_get_the_home_with_the_next_install(self):
        self.env["WAYSLATE_HOME"] = str(self.moved)
        self.assertEqual(self.install("claude", "--yes"), 0)
        new = self.file.read_text(encoding="utf-8")
        data = json.loads(new)
        for groups in data["hooks"].values():
            for group in groups:
                group["hooks"][0]["command"] = group["hooks"][0]["command"].split(" --home ")[0]
        self.file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        report = self.status()
        self.assertEqual((len(report["hooks"]), [hook for hook in report["hooks"].values() if "home" in hook]), (5, []))
        self.assertEqual(self.install("claude", "--yes"), 0)
        self.assertEqual(self.file.read_text(encoding="utf-8"), new)
        self.file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        self.assertEqual(self.run_cli("remove", "--client", "claude", "--yes"), 0)
        self.assertFalse(self.file.exists())

    def test_the_installed_guard_protects_the_moved_home_in_a_client_without_the_variable(self):
        from tools.context_doctor import diagnose_home
        archive = build_zipapp.build_zipapp(self.archive)
        self.env["WAYSLATE_HOME"] = str(self.moved)
        self.assertEqual(self.install("claude", "--python", sys.executable, "--yes"), 0)
        self.assertEqual(self.status()["state"], "connected")
        with mock.patch.dict(os.environ, self.env, clear=True):
            found = {finding["id"] for finding in diagnose_home(self.moved)}
        self.assertIn("HOOKS_CONNECTED", found)
        self.assertFalse(found & {"HOOKS_NOT_CONNECTED", "HOOKS_OUTDATED"})
        (self.moved / "rules").mkdir()
        product = self.base / "product"
        (self.moved / "rules/controls.toml").write_text(f"[controls]\nprotect_repos = [{json.dumps(product.as_posix())}]\n", encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(product)], check=True)
        command = next(command for command in self.commands() if "tool-guard" in command)
        words = [word.strip('"') for word in shlex.split(command, posix=os.name != "nt")]
        env = {name: value for name, value in self.env.items() if name != "WAYSLATE_HOME"}
        env |= {"XDG_CACHE_HOME": str(self.base / "cache"), "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}
        for target, code in ((product / "a.md", 2), (self.file, 2), (self.moved / "rules/controls.toml", 2),
                             (self.base / "elsewhere.md", 0)):
            event = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(target)}, "cwd": str(self.base)})
            run = subprocess.run(words, input=event, env=env, cwd=self.base, capture_output=True, text=True)
            self.assertEqual(run.returncode, code, (target, run.stderr))
        self.assertTrue(archive.is_file())

    def test_status_names_a_home_that_this_command_does_not_use(self):
        self.env["WAYSLATE_HOME"] = str(self.moved)
        self.assertEqual(self.install("claude", "--yes"), 0)

        def shown():
            text = io.StringIO()
            with contextlib.redirect_stdout(text):
                self.assertEqual(self.run_cli("status", "--client", "claude"), 0)
            return text.getvalue()
        self.assertNotIn("another Wayslate home", shown())
        self.env["WAYSLATE_HOME"] = str(self.base / "home")
        self.assertIn(f"another Wayslate home than this command: {self.moved}\n", shown())
        shutil.move(self.moved, self.base / "home")  # and its record with it
        self.assertIn(f"{self.moved} (gone, so the guard refuses every call)", shown())
        from tools.context_doctor import diagnose_home
        build_zipapp.build_zipapp(self.archive)  # a launcher that works, so that the home is all that is wrong
        with mock.patch.dict(os.environ, self.env, clear=True):
            found = {item["id"]: item for item in diagnose_home(self.base / "home")}
        self.assertIn("It is gone", found["HOOKS_OTHER_HOME"]["message"])
        self.assertNotIn("HOOKS_CONNECTED", found)
        self.assertEqual(self.install("claude", "--yes"), 0)
        with mock.patch.dict(os.environ, self.env, clear=True):
            self.assertIn("HOOKS_CONNECTED", {item["id"] for item in diagnose_home(self.base / "home")})


class Startup(unittest.TestCase):
    """A client lets a call through unless the guard exits with 2, and it waits for each hook."""

    GUARD = ["hooks", "run", "tool-guard"]

    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        for name in ("product", "state", "gone"):
            (self.base / name).mkdir()
        self.env = {"PATH": os.environ["PATH"], "HOME": str(self.base), "USERPROFILE": str(self.base),
                    "WAYSLATE_HOME": str(self.base / "home"), "PYTHONPATH": str(ROOT / "tools"),
                    "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}
        self.folders = ["--root", str(self.base / "product"), "--state", str(self.base / "state")]

    def python(self, code, *argv, **options):
        return subprocess.run([sys.executable, "-c", code, *argv], input=options.pop("input", "{}"), env=self.env,
                              capture_output=True, text=True, **options)

    @unittest.skipUnless(os.name == "posix", "only POSIX lets a program delete the folder it runs in")
    def test_the_guard_refuses_from_a_folder_that_was_deleted(self):
        event = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(self.base / "state/receipt.json")}})
        code = "import os, sys; os.rmdir(os.getcwd()); from wayslate.__main__ import main; sys.exit(main())"
        for command in (self.GUARD, ["gate", "guard"]):
            (self.base / "gone").mkdir(exist_ok=True)
            run = self.python(code, *command, *self.folders, input=event, cwd=self.base / "gone")
            self.assertEqual(run.returncode, 2, run.stderr)
            self.assertIn("The call did not run", run.stderr)

    def test_a_guard_that_breaks_refuses_and_another_hook_does_not(self):
        crash = ("import sys; from unittest import mock; from wayslate import __main__, agent_guard\n"
                 "with mock.patch.object({}, side_effect={}):\n    sys.exit(__main__.main())")
        # An upgrade that is not finished leaves out a module.
        for target, error in (("agent_guard, '_reason'", "KeyError('x')"), ("__main__, 'import_module'", "OSError('x')"),
                              ("__main__, 'import_module'", "ImportError('x')")):
            run = self.python(crash.format(target, error), *self.GUARD, *self.folders)
            self.assertEqual(run.returncode, 2, (target, run.stderr))
        run = self.python(crash.format("__main__, 'import_module'", "OSError('x')"), "hooks", "run", "prompt-cards")
        self.assertEqual(run.returncode, 1)  # advice: a client goes on without it

    def test_a_script_that_makes_many_folders_is_checked_in_time(self):
        # Every `cd` into a folder that is not there yet doubled the work. After a dozen, the client stopped waiting.
        steps = " && ".join(f"mkdir -p pkg{n} && cd pkg{n} && npm init -y && cd .." for n in range(20))
        for end, code in (("ls", 0), ("cd ../state && echo x > receipt.json", 2)):
            event = {"tool_name": "Bash", "tool_input": {"command": f"{steps} && {end}"}, "cwd": str(self.base / "product")}
            run = self.python("import sys; from wayslate.__main__ import main; sys.exit(main())", *self.GUARD, *self.folders,
                              input=json.dumps(event))
            self.assertEqual((run.returncode, run.stderr[:14]), (code, "Protected path" if code else ""))

    def test_a_guard_that_takes_too_long_refuses_while_the_client_still_waits(self):
        code = ("import sys, time; from unittest import mock; from wayslate import __main__, agent_guard\n"
                "__main__.ANSWER_WITHIN = 0.1\n"
                "with mock.patch.object(agent_guard, '_reason', lambda args: time.sleep(20)):\n    sys.exit(__main__.main())")
        run = self.python(code, *self.GUARD, *self.folders, timeout=15)
        self.assertEqual(run.returncode, 2, run.stderr)
        self.assertIn("no answer after 0.1 seconds, so it refuses", run.stderr)
        self.assertIn("The call did not run. Say so in your reply.", run.stderr)
        # What is left of the client's time is for Python to start.
        self.assertLessEqual(ANSWER_WITHIN + 3, hooks.DEFINITIONS["tool-guard"]["timeout"])
        # The reason can find nobody: a full disk, or a pipe that is closed or that nobody empties.
        command = [sys.executable, "-c", code, *self.GUARD, *self.folders]
        for stream in ("full", "closed", "stuck") if os.path.exists("/dev/full") else ("closed",):
            reader, writer = os.pipe()
            self.addCleanup(os.close, reader) if stream != "closed" else os.close(reader)
            if stream == "stuck":
                os.set_blocking(writer, False)
                with contextlib.suppress(BlockingIOError):
                    while os.write(writer, b"x" * 4096):
                        pass
                os.set_blocking(writer, True)
            with open("/dev/full", "w") if stream == "full" else open(writer, "w", closefd=True) as errors:
                done = subprocess.run(command, input="{}", env=self.env, stdout=subprocess.DEVNULL, stderr=errors, text=True, timeout=15)
            self.assertEqual(done.returncode, 2, stream)

    def test_the_time_that_the_archive_waits_for_its_files_counts_too(self):
        # Another process can hold the lock of the extracted files, and the guard then waited past the client's patience.
        archive = build_zipapp.build_zipapp(self.base / "wayslate.pyz")
        self.env |= {"PYTHONPATH": str(archive), "XDG_CACHE_HOME": str(self.base / "cache")}
        code = "import sys; from wayslate import __main__; __main__.ANSWER_WITHIN = {}; sys.exit(__main__.main())"
        self.assertEqual(self.python(code.format(9), "--version").returncode, 0)
        run = self.python(code.format(9), *self.GUARD, *self.folders)  # extracts them
        self.assertIn("Unrecognized tool call", run.stderr)
        with common.locked(next((self.base / "cache/wayslate-zipapp").glob("kit-*.lock"))):
            run = self.python(code.format(0.5), *self.GUARD, *self.folders, timeout=15)
        self.assertEqual(run.returncode, 2, run.stderr)
        self.assertIn("no answer after 0.5 seconds", run.stderr)

    def test_the_rules_come_although_a_client_leaves_its_end_open(self):
        (self.base / "product/AI_BOOTSTRAP.md").write_text("x\n", encoding="utf-8")
        code = ("import sys; from wayslate import __main__, hooks; hooks._event_soon.__defaults__ = ({},)\n"
                "sys.argv = ['wayslate', 'hooks', 'run', 'reload-start', '--limit', '9000']; sys.exit(__main__.main())")
        event = json.dumps({"cwd": str(self.base / "product")}).encode()
        for sent, seconds, folder in ((b"", 0.5, "product"), (event, 30, "state"), (event[:9], 0.5, "product")):
            with subprocess.Popen([sys.executable, "-c", code.format(seconds)], cwd=self.base / folder, env=self.env, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE) as run:
                run.stdin.write(sent)
                run.stdin.flush()  # and it stays open
                self.assertEqual(run.wait(timeout=20), 0, (sent, run.stderr.read() if run.poll() else ""))
                self.assertIn("FIRST read `AI_BOOTSTRAP.md`", run.stdout.read().decode("utf-8"), sent)
                self.assertEqual(run.stderr.read(), b"")

    def test_a_guard_with_a_missing_file_refuses_wherever_it_starts(self):
        shutil.copytree(ROOT / "tools", self.base / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        archive, cut = build_zipapp.build_zipapp(self.base / "wayslate.pyz"), self.base / "cut.pyz"
        checkout = [str(self.base / "tools/bin/wayslate")]
        for name in ("common.py", "_version.py", "agent_guard.py", "shell_reader.py", "__main__.py"):
            with zipfile.ZipFile(archive) as whole, zipfile.ZipFile(cut, "w") as damaged:
                for item in whole.infolist():
                    if item.filename != f"wayslate/{name}":
                        damaged.writestr(item, whole.read(item))
            (self.base / "tools/wayslate" / name).rename(self.base / name)
            # Without __main__.py, `python -m` cannot even start, and Python itself decides the code.
            for start in (checkout, [str(cut)], *([["-m", "tools.wayslate"]] if name != "__main__.py" else [])):
                run = subprocess.run([sys.executable, *start, *self.GUARD, *self.folders], input="{}", env=self.env, cwd=self.base,
                                     capture_output=True, text=True)
                self.assertEqual(run.returncode, 2, (name, start, run.stderr))
                self.assertIn("the guard could not start", run.stderr)
            (self.base / name).rename(self.base / "tools/wayslate" / name)

    @unittest.skipUnless(os.path.exists("/dev/full"), "needs a stream that cannot be written")
    def test_a_guard_that_nobody_listens_to_still_refuses(self):
        with open("/dev/full", "w") as full:  # Python ends with 120 when it cannot write its last words
            run = subprocess.run([sys.executable, str(ROOT / "tools/bin/wayslate"), *self.GUARD, *self.folders], input="{}",
                                 env=self.env, stdout=subprocess.DEVNULL, stderr=full, text=True)
        self.assertEqual(run.returncode, 2)

    def test_a_python_that_is_too_old_says_so_and_does_not_open_the_guard(self):
        old = f"import sys; sys.version_info = (3, 9, 6); exec({build_zipapp.ENTRY!r})"
        for argv, code in ((self.GUARD, 2), (["gate", "guard"], 2), (["hooks", "run", "prompt-cards"], 1), (["ask", "x"], 1)):
            run = self.python(old, *argv)
            self.assertEqual(run.returncode, code, argv)
            self.assertIn("needs Python 3.11 or newer, and this one is 3.9", run.stderr)

    def test_json_decision_guard_fails_closed_on_timeout_crash_bad_args_and_old_python(self):
        flags = [*self.GUARD, *self.folders, "--format", "json-decision"]
        # Timeout returns exit 0 + JSON deny even when imports hang (zero imports inside timer).
        timeout_code = ("import builtins, sys, time; from unittest import mock; from wayslate import __main__, agent_guard\n"
                        "__main__.ANSWER_WITHIN = 0.1\n"
                        "real_import = builtins.__import__\n"
                        "def slow_import(name, *a, **kw):\n"
                        "    if name == 'json':\n        time.sleep(20)\n    return real_import(name, *a, **kw)\n"
                        "def hang(args):\n"
                        "    builtins.__import__ = slow_import\n    time.sleep(20)\n"
                        "with mock.patch.object(agent_guard, '_reason', hang):\n    sys.exit(__main__.main())")
        run = self.python(timeout_code, *flags, timeout=15)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout)["decision"], "deny")
        self.assertIn("no answer after 0.1 seconds", json.loads(run.stdout)["reason"])
        # Crash on import returns exit 0 + JSON deny.
        crash_code = ("import sys; from unittest import mock; from wayslate import __main__\n"
                      "with mock.patch.object(__main__, 'import_module', side_effect=ImportError('x')):\n    sys.exit(__main__.main())")
        run = self.python(crash_code, *flags)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout)["decision"], "deny")
        # Bad/missing CLI options return exit 0 + JSON deny, while --help still exits 0 cleanly without JSON deny.
        main_code = "import sys; from wayslate.__main__ import main; sys.exit(main())"
        bad = self.python(main_code, *self.GUARD, "--format", "json-decision")
        self.assertEqual(bad.returncode, 0, bad.stderr)
        self.assertEqual(json.loads(bad.stdout)["decision"], "deny")
        help_run = self.python(main_code, *self.GUARD, "--format", "json-decision", "--help")
        self.assertEqual(help_run.returncode, 0, help_run.stderr)
        self.assertIn("usage:", help_run.stdout)
        self.assertNotIn('"decision"', help_run.stdout)
        # Old Python returns exit 0 + JSON deny in the zipapp entry point.
        old = f"import sys; sys.version_info = (3, 9, 6); exec({build_zipapp.ENTRY!r})"
        run = self.python(old, *flags)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout)["decision"], "deny")
        # Damaged zipapp and incomplete checkout return exit 0 + JSON deny under --format json-decision.
        shutil.copytree(ROOT / "tools", self.base / "broken_tools", ignore=shutil.ignore_patterns("__pycache__"))
        archive, cut = build_zipapp.build_zipapp(self.base / "wayslate.pyz"), self.base / "cut_jd.pyz"
        with zipfile.ZipFile(archive) as whole, zipfile.ZipFile(cut, "w") as damaged:
            for item in whole.infolist():
                if item.filename != "wayslate/__main__.py":
                    damaged.writestr(item, whole.read(item))
        (self.base / "broken_tools/wayslate/__main__.py").unlink()
        for start in ([str(self.base / "broken_tools/bin/wayslate")], [str(cut)]):
            damaged_run = subprocess.run([sys.executable, *start, *flags], input="{}", env=self.env, cwd=self.base,
                                         capture_output=True, text=True)
            self.assertEqual(damaged_run.returncode, 0, (start, damaged_run.stderr))
            self.assertEqual(json.loads(damaged_run.stdout)["decision"], "deny", start)

    @unittest.skipUnless(os.name == "posix", "the stand-in is a shell script")
    def test_hooks_are_not_installed_for_a_python_that_cannot_run_them(self):
        (self.base / "bin").mkdir()
        old, archive = self.base / "bin/python3", self.base / "wayslate.pyz"
        old.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        old.chmod(0o755)
        build_zipapp.build_zipapp(archive)
        config = self.base / "settings.json"
        client, self.env["PATH"] = ["--client", "claude", "--config", str(config)], str(self.base / "bin")
        main = "import sys; from wayslate.__main__ import main; sys.exit(main())"
        run = self.python(main, "hooks", "install", *client, "--portable", str(archive), "--yes")
        self.assertEqual((run.returncode, config.exists()), (2, False))
        self.assertIn("is not Python 3.11 or newer, so no hook would run. Add --python", run.stderr)
        run = self.python(main, "hooks", "install", *client, "--portable", str(archive), "--python", sys.executable, "--yes")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("claude: connected", self.python(main, "hooks", "status", *client).stdout)
        # Status knows an old one by its name, and runs nothing that the file names.
        written = config.read_text(encoding="utf-8")
        ran = self.base / "ran"
        old.write_text(f"#!/bin/sh\ntouch '{ran}'\n", encoding="utf-8")
        for name, state in (("python3", "connected"), ("python3.9", "installed-but-launcher-missing"),
                            ("python3.11", "connected")):
            named = self.base / "bin" / name
            if name != "python3":
                shutil.copy(old, named)
            (self.base / "link").unlink(missing_ok=True)
            (self.base / "link").symlink_to(named)
            config.write_text(written.replace(sys.executable, str(self.base / "link")), encoding="utf-8")
            self.assertIn(f"claude: {state}", self.python(main, "hooks", "status", *client).stdout, name)
        self.python(main, "doctor", str(self.base), "--home")
        (self.base / "home/.wayslate-state/journal").mkdir(parents=True)
        self.python(main, "journal", "status")
        self.assertFalse(ran.exists())

    def test_a_hook_loads_only_its_own_command(self):
        code = ("import sys; from wayslate.__main__ import main; code = main()\n"
                "print([m for m in ('mcp_server', 'start', 'ask') if 'wayslate.' + m in sys.modules]); sys.exit(code)")
        run = self.python(code, "hooks", "run", "prompt-cards")
        self.assertEqual((run.returncode, run.stdout), (0, "[]\n"), run.stderr)
        for command in ("hooks", "gate", "mcp"):
            helps = [subprocess.run([sys.executable, "-c", f"from wayslate.__main__ import build_parser; {parser}", command, "-h"],
                                    env=self.env, capture_output=True, text=True).stdout
                     for parser in (f"build_parser(command={command!r}).parse_args()", "build_parser().parse_args()")]
            self.assertIn(f"usage: ", helps[0])
            self.assertEqual(helps[0].split("usage:")[1].split(command, 1)[1], helps[1].split("usage:")[1].split(command, 1)[1])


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
