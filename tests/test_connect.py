"""`wayslate connect`: one preview and one question for skills, rules, the MCP server, hooks and the journal."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest
from unittest import mock

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_zipapp  # noqa: E402

from wayslate import client_config, common, connect, hook_clients, hooks, journal  # noqa: E402
from wayslate.__main__ import main  # noqa: E402

URL = "https://notes-pc.tail1.ts.net/mcp"
SETTINGS = {"claude": ".claude/settings.json", "codex": "codex/hooks.json", "gemini-cli": ".gemini/settings.json"}
RULES = {"claude": ".claude/CLAUDE.md", "codex": "codex/AGENTS.md", "gemini-cli": ".gemini/GEMINI.md"}
SERVERS = {"claude": ".claude.json", "gemini-cli": ".gemini/settings.json", "cursor": ".cursor/mcp.json"}


def tree(root):
    """Files, links and folders, so that also an empty folder that appears counts as a change."""
    return {path.relative_to(root).as_posix(): os.readlink(path) if path.is_symlink() else path.read_bytes() if path.is_file() else None
            for path in root.rglob("*")}


class Fixture(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        env = isolated_env(self.base)
        env.pop("WAYSLATE_HOME")  # the usual home, unless a test moves it
        bin_folder = self.base / "bin"
        bin_folder.mkdir()
        for name in ("wayslate", "wayslate.bat"):  # the commands only look for it
            (bin_folder / name).write_text("", encoding="utf-8")
            (bin_folder / name).chmod(0o755)
        env["PATH"] = str(bin_folder) + os.pathsep + env["PATH"]
        self.enterContext(mock.patch.dict(os.environ, env, clear=True))
        self.account = self.base / "account"
        self.home = self.account / ".wayslate"
        for folder in (".claude", "codex", ".gemini/tmp", ".cursor"):
            (self.account / folder).mkdir(parents=True)
        (self.base / "work").mkdir()
        self.enterContext(contextlib.chdir(self.base / "work"))
        self.start_home()

    def start_home(self):
        """A home with two skills. The whole kit would only make each run slower."""
        self.write({".wayslate/skills/diagnose/SKILL.md": "---\nname: diagnose\n---\nLook first.\n",
                    ".wayslate/skills/learn/SKILL.md": "---\nname: learn\n---\nWrite it down.\n",
                    ".wayslate/rules/core.md": "# Core\n", ".wayslate/rules/user.md": "# User rules\n\n- Use metric units.\n",
                    ".wayslate/config/humans.toml": '[default]\nlanguage = "auto"\n'})

    def write(self, files):
        for name, text in files.items():
            path = self.account / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text if isinstance(text, str) else json.dumps(text, indent=2) + "\n", encoding="utf-8", newline="\n")

    def json(self, name):
        return json.loads((self.account / name).read_text(encoding="utf-8"))

    def cli(self, *argv, answer=None):
        """Run a command in this process: (exit code, output, errors). `answer` is typed at a terminal."""
        out, err, source = io.StringIO(), io.StringIO(), io.StringIO()
        source.isatty = lambda: answer is not None
        with mock.patch.object(sys, "argv", ["wayslate", *map(str, argv)]), mock.patch.object(sys, "stdin", source), \
                mock.patch("builtins.input", lambda question: answer), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main()
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue(), err.getvalue()

    def connect(self, *argv, code=0, **options):
        found, out, err = self.cli("connect", *argv, **options)
        self.assertEqual(found, code, out + err)
        return out + err

    def commands(self, client):
        groups = [group for event in self.json(SETTINGS[client]).get("hooks", {}).values() for group in event]
        return [hook["command"] for group in groups for hook in group["hooks"]]


class Connecting(Fixture):
    def test_a_preview_names_every_file_and_writes_nothing(self):
        before = tree(self.base)
        shown = self.connect("--all", "--dry-run")
        self.assertEqual(tree(self.base), before)
        for name in (*SETTINGS.values(), *RULES.values(), *SERVERS.values(), "codex/config.toml", ".cursor/skills"):
            self.assertIn("~" + os.sep + name.replace("/", os.sep), shown)
        self.assertIn("Nothing was changed", shown)
        self.assertNotIn("journal", shown)  # only on request

    def test_everything_is_connected_once_and_leaves_without_a_trace(self):
        own = {"model": "x", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "keep-me"}]}]}}
        self.write({".claude/settings.json": own, ".claude/CLAUDE.md": "My own rule.\n",
                    ".cursor/mcp.json": {"mcpServers": {"other": {"command": "x"}}}, "codex/config.toml": "# mine\nmodel = \"x\"\n"})
        before = tree(self.account)
        shown = self.connect("--all", "--yes")
        self.assertIn("Health of your Wayslate home: 0 errors", shown)
        for client in SETTINGS:
            self.assertEqual(hooks.status(client, hooks.client_path(client))["state"], "connected", client)
            self.assertIn("Use metric units", (self.account / RULES[client]).read_text(encoding="utf-8"))
        for file in SERVERS.values():
            self.assertEqual(self.json(file)["mcpServers"]["wayslate"], {"command": "wayslate", "args": ["mcp"]}, file)
        self.assertIn("mcp_servers", tomllib.loads((self.account / "codex/config.toml").read_text(encoding="utf-8")))
        self.assertTrue((self.account / ".cursor/skills/diagnose/SKILL.md").is_file())
        self.assertFalse(journal.enabled())
        connected = tree(self.account)
        self.assertIn("Nothing to change.", self.connect("--all", "--yes"))
        self.assertEqual(tree(self.account), connected)
        # And back. What the person had stays, byte for byte.
        self.assertIn("This was a preview", self.connect("--all", "--disconnect", "--dry-run"))
        self.assertEqual(tree(self.account), connected)
        self.connect("--all", "--disconnect", "--yes")
        after = tree(self.account)
        for name in (".claude/settings.json", ".claude/CLAUDE.md", ".cursor/mcp.json", "codex/config.toml"):
            self.assertEqual(after[name], before[name], name)
        text = "".join(path.read_text(encoding="utf-8") for path in self.account.rglob("*")
                       if path.is_file() and not path.is_relative_to(self.home))
        self.assertNotIn("wayslate", text.lower())
        self.assertEqual([path for path in self.account.rglob("skills/*") if not path.is_relative_to(self.home)], [])
        self.assertIn("Nothing to disconnect.", self.connect("--all", "--disconnect", "--yes"))
        self.assertEqual(tree(self.account), after)

    def test_antigravity_connects_and_disconnects_preserving_sibling_hooks(self):
        sibling = {"custom-hook": {"Stop": [{"type": "command", "command": "custom-check"}]}}
        self.write({".gemini/config/hooks.json": sibling})
        before_hooks = (self.account / ".gemini/config/hooks.json").read_bytes()
        shown = self.connect("--client", "agy", "--dry-run")
        self.assertIn(".gemini" + os.sep + "config" + os.sep + "hooks.json", shown)
        self.assertIn(".gemini" + os.sep + "config" + os.sep + "mcp_config.json", shown)
        self.connect("--client", "agy", "--yes")
        self.assertEqual(hooks.status("antigravity", hooks.client_path("antigravity"))["state"], "connected")
        self.assertEqual(self.json(".gemini/config/hooks.json")["custom-hook"], sibling["custom-hook"])
        self.assertEqual(self.json(".gemini/config/mcp_config.json")["mcpServers"]["wayslate"], {"command": "wayslate", "args": ["mcp"]})
        self.assertTrue((self.account / ".gemini/config/skills/diagnose/SKILL.md").is_file())
        self.assertIn("Use metric units", (self.account / ".gemini/GEMINI.md").read_text(encoding="utf-8"))
        self.assertRegex(self.connect("--status"), r"antigravity +2 of 2 +current +local +connected")
        # Keeps an explicitly installed tool-guard across a reconnect.
        for name in ("product", "state"):
            (self.base / name).mkdir(exist_ok=True)
        self.cli("hooks", "install", "--client", "antigravity", "--root", self.base / "product", "--state", self.base / "state", "--yes")
        self.connect("--client", "antigravity", "--yes")
        self.assertIn("tool-guard", hooks.status("antigravity", hooks.client_path("antigravity"))["hooks"])
        self.connect("--client", "antigravity", "--disconnect", "--yes")
        self.assertEqual((self.account / ".gemini/config/hooks.json").read_bytes(), before_hooks)
        self.assertEqual(self.json(".gemini/config/mcp_config.json"), {"mcpServers": {}})
        self.assertFalse((self.account / ".gemini/config/skills/diagnose").exists())

    def test_a_client_answers_to_each_of_its_names_and_the_others_stay_alone(self):
        for name in ("claude", "claude-code"):
            self.connect("--client", name, "--yes")
            self.assertEqual(len(self.commands("claude")), 4)
            self.assertFalse((self.account / SETTINGS["codex"]).exists())
            self.connect("--client", name, "--disconnect", "--yes")
            self.assertFalse((self.account / SETTINGS["claude"]).exists())
        self.connect("--client", "gemini", "--client", "cursor", "--yes")
        self.assertTrue((self.account / SERVERS["cursor"]).exists())
        self.assertEqual(len(self.commands("gemini-cli")), 3)
        self.assertFalse((self.account / SETTINGS["claude"]).exists())
        self.assertIn("unknown client: vim", self.connect("--client", "vim", "--yes", code=1))

    def test_a_client_that_was_turned_off_gets_nothing_and_can_still_be_disconnected(self):
        self.write({".wayslate/config/providers.toml": "[providers.claude-code]\nenabled = false\n"})
        shown = self.connect("--all", "--yes")
        self.assertRegex(shown, r"claude +off +off +off +off")
        self.assertEqual(list((self.account / ".claude").iterdir()), [])
        self.assertFalse((self.account / ".claude.json").exists())
        self.assertIn("There is no client to connect", self.connect("--client", "claude", "--yes", code=1))
        self.write({".wayslate/config/providers.toml": ""})
        self.connect("--client", "claude", "--yes")
        self.write({".wayslate/config/providers.toml": "[providers.claude]\nenabled = false\n"})
        self.connect("--all", "--disconnect", "--yes")
        self.assertEqual([path for path in (self.account / ".claude").rglob("*") if path.is_file() or path.is_symlink()], [])

    def test_steps_can_be_left_out(self):
        self.connect("--all", "--no-hooks", "--no-mcp", "--no-rules", "--yes")
        self.assertTrue((self.account / ".claude/skills/learn").exists())
        for name in (*SETTINGS.values(), *RULES.values(), *SERVERS.values()):
            self.assertFalse((self.account / name).exists(), name)

    def test_the_person_is_asked_once(self):
        before = tree(self.base)
        self.assertIn("no terminal to confirm in", self.connect("--all", code=1))
        self.assertIn("aborted", self.connect("--all", answer="no", code=2))
        self.assertEqual(tree(self.base), before)
        self.connect("--all", answer="yes")
        self.assertTrue(self.commands("claude"))

    def test_without_a_choice_it_means_every_client_and_always_asks(self):
        before = tree(self.base)
        self.assertRegex(self.connect("--dry-run"), r"cursor +yes +- +yes +-")
        self.assertIn("no terminal to confirm in", self.connect(code=1))
        for flag in ("--yes", "--disconnect"):
            self.assertIn(f"{flag} needs --all, or --client NAME", self.connect(flag, code=2))
        self.assertEqual(tree(self.base), before)
        self.connect(answer="yes")
        self.assertTrue(self.commands("claude") and self.commands("codex"))

    def test_one_file_with_a_mistake_stops_no_other(self):
        self.write({".claude/settings.json": "{ broken", ".cursor/mcp.json": "{ broken"})
        shown = self.connect("--all", "--yes", code=1)
        self.assertIn("hooks claude: The client configuration is not valid JSON", shown)
        self.assertIn("mcp cursor: ", shown.split("Cannot be done here")[1])
        self.assertEqual((self.account / ".cursor/mcp.json").read_text(encoding="utf-8"), "{ broken")
        self.assertEqual(len(self.commands("codex")), 4)
        self.assertEqual(self.connect("--all", "--dry-run").count("broken"), 0)

    def test_rules_that_somebody_edited_or_linked_stay(self):
        self.connect("--client", "claude", "--client", "codex", "--yes")
        copy = self.account / RULES["claude"]
        copy.write_text(copy.read_text(encoding="utf-8").replace("metric", "imperial"), encoding="utf-8")
        edited = copy.read_bytes()
        self.assertIn("rules claude: its managed block was changed outside Wayslate", self.connect("--all", "--yes", code=1))
        self.assertEqual(copy.read_bytes(), edited)
        copy.unlink()
        self.write({"dotfiles/rules.md": "Mine.\n"})
        try:
            copy.symlink_to(self.account / "dotfiles/rules.md")
        except OSError:
            self.skipTest("links need a privilege here")
        self.assertIn("rules claude: it is a symbolic link. Use `wayslate sync --rules --follow-links`", self.connect("--all", "--yes"))
        self.assertEqual(copy.read_text(encoding="utf-8"), "Mine.\n")

    def test_no_home_and_no_client(self):
        for name in sorted(self.home.rglob("*"), reverse=True):
            name.rmdir() if name.is_dir() else name.unlink()
        self.assertIn("there is no Wayslate home on this machine yet", self.connect("--all", "--yes", code=1))
        self.start_home()
        with mock.patch.dict(hook_clients.INSTALLED, {name: lambda: False for name in hook_clients.INSTALLED}):
            self.assertIn("No AI client was found", self.connect("--all", "--dry-run"))
            self.connect("--all", "--yes", code=1)

    def test_flags_that_would_be_ignored_are_refused(self):
        before = tree(self.base)
        for flags in (["--status", "--yes"], ["--status", "--url", URL], ["--status", "--disconnect"], ["--disconnect"],
                      ["--all", "--disconnect", "--journal"], ["--all", "--disconnect", "--url", URL], ["--all", "--token-env", "X"],
                      ["--all", "--url", URL, "--no-mcp"], ["--all", "--client", "claude"], ["--all", "--url", "https://a:b@c.example/"],
                      ["--all", "--url", URL, "--token-env", "gh" + "p_" + "a1B2" * 9]):
            self.connect(*flags, code=2)
        self.assertIn("There is no Wayslate archive", self.connect("--all", "--portable", "gone.pyz", code=1))
        self.assertEqual(tree(self.base), before)


class WhatWasChosenBefore(Fixture):
    def test_the_guard_and_its_folders_stay(self):
        for name in ("product", "state"):
            (self.base / name).mkdir()
        self.cli("hooks", "install", "--client", "claude", "--root", self.base / "product", "--state", self.base / "state",
                 "--audience", "partner", "--yes")
        installed = self.commands("claude")
        self.assertEqual(len(installed), 5)
        self.connect("--all", "--yes")
        self.assertEqual(self.commands("claude"), installed)
        self.connect("--client", "claude", "--disconnect", "--no-mcp", "--no-rules", "--yes")
        # An older install without the home that has moved since gets it, and keeps the guard.
        self.cli("hooks", "install", "--client", "claude", "--root", self.base / "product", "--state", self.base / "state", "--yes")
        moved = self.home.rename(self.base / "moved home")
        os.environ["WAYSLATE_HOME"] = str(moved)
        self.assertIn("update the hooks and keep the tool guard", self.connect("--client", "claude", "--dry-run"))
        self.connect("--client", "claude", "--yes")
        updated = self.commands("claude")
        self.assertEqual(len(updated), 5)
        self.assertTrue(all(hooks._named(command)["home"] == str(moved) for command in updated), updated)

    def test_the_limits_and_the_command_of_a_server_stay(self):
        self.write({".cursor/mcp.json": {"mcpServers": {"wayslate": {"command": sys.executable, "args": ["-m", "wayslate", "mcp", "--read-only"]}}},
                    ".claude.json": {"mcpServers": {"wayslate": {"command": "/gone/wayslate", "args": ["mcp", "--shared-only"]}}}})
        works = self.json(".cursor/mcp.json")
        self.connect("--all", "--yes")
        self.assertEqual(self.json(".cursor/mcp.json"), works)
        self.assertEqual(self.json(".claude.json")["mcpServers"]["wayslate"], {"command": "wayslate", "args": ["mcp", "--shared-only"]})

    def test_an_entry_with_a_mistake_is_repaired_and_stops_no_other_client(self):
        for wrong in (7, True, "mcp", {"mcp": 1}, ["mcp", 7]):
            with self.subTest(wrong):
                self.write({".cursor/mcp.json": {"mcpServers": {"wayslate": {"command": "wayslate", "args": wrong}}}})
                self.assertRegex(self.connect("--status"), r"(?s)claude .*cursor +\d of 2 +- +program missing")
                self.connect("--client", "cursor", "--yes")
                self.assertEqual(self.json(".cursor/mcp.json")["mcpServers"]["wayslate"], {"command": "wayslate", "args": ["mcp"]})

    def test_a_server_elsewhere_stays_until_somebody_changes_it(self):
        self.connect("--client", "cursor", "--url", URL, "--token-env", "NOTES_TOKEN", "--yes")
        entry = self.json(".cursor/mcp.json")
        self.assertIn(f"mcp cursor: calls {URL}", self.connect("--all", "--yes"))
        self.assertEqual(self.json(".cursor/mcp.json"), entry)

    def test_a_journal_without_text_stays_so(self):
        self.cli("journal", "on", "--no-text", "--yes")
        self.connect("--all", "--journal", "--yes")
        self.assertTrue((journal.folder() / journal.NO_TEXT).exists())

    def test_a_skill_of_the_person_keeps_its_name(self):
        self.write({".claude/skills/learn/SKILL.md": "mine\n"})
        self.assertIn("1 name is taken by skills of your own", self.connect("--all", "--yes"))
        self.assertEqual((self.account / ".claude/skills/learn/SKILL.md").read_text(encoding="utf-8"), "mine\n")

    def test_one_file_for_hooks_and_server_also_in_an_unusual_layout(self):
        self.write({".gemini/settings.json": '{"mcpServers": {"wayslate": {"command": "wayslate", "args": ["mcp"]}}, "a": 1}'})
        self.assertIn("the file gets the usual JSON layout", self.connect("--client", "gemini-cli", "--dry-run"))
        self.connect("--client", "gemini-cli", "--yes")
        self.assertEqual((len(self.commands("gemini-cli")), self.json(".gemini/settings.json")["a"]), (3, 1))
        self.connect("--client", "gemini-cli", "--disconnect", "--yes")
        self.assertEqual(self.json(".gemini/settings.json"), {"mcpServers": {}, "a": 1})


class Elsewhere(Fixture):
    def test_a_server_at_an_address_and_only_the_name_of_the_variable(self):
        os.environ["NOTES_TOKEN"] = "CANARY"
        (self.account / ".config/zed").mkdir(parents=True)
        shown = self.connect("--all", "--url", URL, "--token-env", "NOTES_TOKEN", "--yes")
        self.assertIn("mcp zed: this client does not read environment variables", shown)
        self.assertIn("reads the token from NOTES_TOKEN", shown)
        self.assertEqual(self.json(".claude.json")["mcpServers"]["wayslate"],
                         {"type": "http", "url": URL, "headers": {"Authorization": "Bearer ${NOTES_TOKEN}"}})
        self.assertNotIn(b"CANARY", b"".join(data for data in tree(self.account).values() if isinstance(data, bytes)))
        self.assertIn("is not encrypted", self.connect("--all", "--url", "http://10.1.2.3:8765/mcp", "--dry-run"))

    def test_a_computer_without_a_home_only_gets_the_server(self):
        os.environ["WAYSLATE_HOME"] = str(self.base / "none")
        shown = self.connect("--all", "--url", URL, "--yes")
        self.assertIn("only the MCP server is connected", shown)
        self.assertFalse((self.base / "none").exists())
        self.assertFalse((self.account / SETTINGS["claude"]).exists())
        self.assertEqual(self.json(".cursor/mcp.json")["mcpServers"]["wayslate"]["url"], URL)

    def test_one_archive_starts_the_hooks_and_the_server(self):
        archive = build_zipapp.build_zipapp(self.base / "my tools" / "wayslate.pyz")
        with contextlib.chdir(archive.parent):
            self.connect("--all", "--portable", "wayslate.pyz", "--yes")
        self.assertEqual(self.json(".cursor/mcp.json")["mcpServers"]["wayslate"], {"command": sys.executable, "args": [str(archive), "mcp"]})
        for command in self.commands("claude"):
            self.assertIn(hooks.subprocess_quote([str(archive)]), command)
        self.assertEqual(hooks.status("claude", hooks.client_path("claude"))["state"], "connected")
        connected = tree(self.account)
        self.assertIn("Nothing to change.", self.connect("--all", "--yes"))  # also from another copy of Wayslate
        self.assertEqual(tree(self.account), connected)


class InAnAgentSession(Fixture):
    def setUp(self):
        super().setUp()
        os.environ["CLAUDECODE"] = "1"

    def test_hooks_wait_for_the_person_and_everything_else_goes_on(self):
        self.assertIn("run this command from your own terminal", self.connect("--all", "--dry-run"))
        shown = self.connect("--all", "--yes")
        for client in SETTINGS:
            self.assertIn(f"hooks {client}: {connect.IN_SESSION}", shown)
        for client in ("claude", "codex"):
            self.assertFalse((self.account / SETTINGS[client]).exists())
        self.assertNotIn("hooks", self.json(SETTINGS["gemini-cli"]))
        self.assertTrue((self.account / RULES["claude"]).exists())
        self.assertIn("wayslate", self.json(".claude.json")["mcpServers"])

    def test_nor_can_it_take_the_hooks_out(self):
        with mock.patch.dict(os.environ):
            del os.environ["CLAUDECODE"]
            self.connect("--all", "--yes")
        files = {client: (self.account / SETTINGS[client]).read_bytes() for client in ("claude", "codex")}
        self.assertIn(f"hooks claude: {connect.IN_SESSION}", self.connect("--all", "--disconnect", "--yes"))
        self.assertEqual({client: (self.account / SETTINGS[client]).read_bytes() for client in files}, files)
        self.assertEqual(len(self.commands("gemini-cli")), 3)
        self.assertFalse((self.account / RULES["claude"]).exists())
        # The command behind it refuses on its own too, whoever calls it.
        with self.assertRaisesRegex(hooks.HookError, "refused inside an agent session"):
            hooks.run_remove(connect._hook_options("claude", "remove"))


class Layout(unittest.TestCase):
    """One client keeps hooks and servers in one file, and a hook is never written into a file that would lose its layout."""
    ENTRY = {"command": "wayslate", "args": ["mcp"]}

    def edit(self, raw, entry=ENTRY):
        return client_config.edit_json(raw, "mcpServers", entry, jsonc=True)

    def test_a_file_in_a_usual_layout_keeps_it(self):
        for indent, ending in ((2, "\n"), (4, ""), ("\t", "\r\n")):
            before = json.dumps({"a": [1, {"b": "\u00e9"}], "mcpServers": {"other": {"command": "x"}}}, indent=indent, ensure_ascii=False)
            before = (before + "\n" * bool(ending)).replace("\n", "\r\n" if ending == "\r\n" else "\n")
            for mark in ("", "\ufeff"):
                edited = self.edit(mark + before)
                self.assertEqual(edited.count("\r\n"), edited.count("\n") if ending == "\r\n" else 0)
                plain = edited.removeprefix(mark).replace("\r\n", "\n")
                self.assertIsNotNone(common.json_layout(plain), indent)
                self.assertEqual(json.loads(plain)["mcpServers"]["wayslate"], self.ENTRY)
                self.assertEqual(self.edit(edited, None), mark + before)

    def test_a_new_file_gets_the_usual_one_and_any_other_stays_as_written(self):
        for raw in ("", "\n", "{}", "{}\n"):
            self.assertEqual(self.edit(raw), json.dumps({"mcpServers": {"wayslate": self.ENTRY}}, indent=2) + "\n")
        for raw in ('{"a":1,\n "b": 2}', '{\n  // mine\n  "a": 1,\n}\n', '{\r\n  "a": 1,\n  "b": 2\r\n}'):
            edited = self.edit(raw)
            for part in raw.strip("{}\r\n ").splitlines():
                self.assertIn(part.strip(), edited)
            self.assertIn("wayslate", edited)


class Status(Fixture):
    def test_it_only_reads(self):
        before = tree(self.base)
        shown = self.connect("--status")
        self.assertRegex(shown, r"claude +0 of 2 +none +none +not-installed")
        self.assertIn("journal: off", shown)
        self.assertEqual(tree(self.base), before)
        self.connect("--all", "--journal", "--yes")
        self.connect("--client", "cursor", "--url", URL, "--yes")
        self.write({".wayslate/rules/user.md": "- Use imperial units.\n", "codex/hooks.json": "{ broken"})
        before = tree(self.base)
        shown = self.connect("--status")
        self.assertRegex(shown, r"claude +2 of 2 +outdated +local +connected")
        self.assertRegex(shown, r"codex +2 of 2 +outdated +local +unreadable")
        self.assertRegex(shown, rf"cursor +2 of 2 +- +{URL} +-")
        self.assertIn("journal: on", shown)
        self.assertEqual(tree(self.base), before)
        self.assertEqual(self.connect("--status", "--client", "cursor").count("2 of 2"), 1)

    def test_the_journal_starts_only_on_request_and_says_what_it_keeps(self):
        shown = self.connect("--client", "cursor", "--journal", "--dry-run")
        self.assertIn("up to 240 characters of the request and the reply", shown)
        self.assertFalse(journal.enabled())
        self.connect("--client", "cursor", "--journal", "--yes")
        self.assertTrue(journal.enabled())


if __name__ == "__main__":
    unittest.main()
