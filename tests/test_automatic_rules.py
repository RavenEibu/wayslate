"""Rules, cards, controls and the bootstrap reach a session without anyone asking for them, also from a code repository."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest import mock

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
CARD = '[[card]]\nid = "team-commit"\ntopics = ["commit"]\ntext = "Ask for a review first."\n'


class Companion(unittest.TestCase):
    """`start` keeps the context of a code repository in a folder next to it. What that folder says applies in the code."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        base = Path(cls.tmp.name).resolve()
        cls.env, cls.code, cls.context, cls.state = isolated_env(base), base / "app", base / "app-context", base / "state"
        for folder in (cls.code / "src", cls.state):
            folder.mkdir(parents=True)
        (cls.code / "package.json").write_text('{"name": "app"}\n', encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(cls.code)], check=True, env=cls.env)
        done = cls.run_cli("start", str(cls.code), "--name", "App", "--yes", "--no-sync", cwd=base)
        if done.returncode or not (cls.context / "CONTEXT.toml").is_file():
            raise AssertionError(done.stdout + done.stderr)
        with (cls.context / "RULES.md").open("a", encoding="utf-8") as stream:
            stream.write("- Prices are in euros.\n")
        with (cls.context / "CONTEXT.toml").open("a", encoding="utf-8") as stream:
            stream.write(f'\n[controls]\ndeny_terms = ["moonlight project"]\nprotect_repos = [{json.dumps(str(cls.code))}]\n')
        (cls.context / "rules").mkdir()
        (cls.context / "rules" / "cards.toml").write_text(CARD, encoding="utf-8")
        cls.registry = Path(cls.env["WAYSLATE_HOME"]) / ".wayslate-state" / "companions.toml"

    @classmethod
    def run_cli(cls, *argv, cwd=None, stdin=""):
        return subprocess.run([sys.executable, str(ROOT / "tools/bin/wayslate"), *argv], cwd=cwd or cls.code / "src", env=cls.env,
                              input=stdin, capture_output=True, text=True, encoding="utf-8")

    def guard(self, tool, path):
        event = json.dumps({"tool_name": tool, "tool_input": {"file_path": str(path)}})
        return self.run_cli("gate", "guard", "--root", str(self.context), "--state", str(self.state), stdin=event)

    def test_the_session_start_names_the_bootstrap_and_brings_rules_and_state(self):
        done = self.run_cli("rules", "reload", "--event", "start", "--limit", "9000")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(done.stdout.startswith(f"FIRST read `AI_BOOTSTRAP.md` in {self.context}, unless you already see the text. "
                                               "Do it before you answer, without being asked.\n"), done.stdout[:300])
        self.assertIn("- Prices are in euros.", done.stdout)
        self.assertIn("## Where we left off (`context.md`)", done.stdout)

    def test_cards_and_controls_apply_in_the_code(self):
        self.assertIn("[team-commit] Ask for a review first.", self.run_cli("rules", "card", "--query", "ready to commit").stdout)
        self.assertEqual(len(json.loads(self.run_cli("rules", "controls").stdout)["deny_terms"]), 1)
        self.assertEqual(self.run_cli("rules", "review-draft", stdin="notes on the Moonlight Project").returncode, 1)
        note = self.state / "note.txt"
        note.write_text("the moonlight project\n", encoding="utf-8")
        self.assertEqual(self.run_cli("rules", "scan-output", "--text", str(note)).returncode, 1)

    def test_the_guard_holds_the_repository_that_the_context_protects(self):
        subprocess.run(["git", "-C", str(self.code), "commit", "-qm", "seed", "--allow-empty"], check=True, env=self.env)
        refused = self.guard("Write", self.code / "src" / "a.js")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("Protected repository app: it needs an edit receipt for exactly src/a.js", refused.stderr)
        self.assertEqual(self.guard("Read", self.code / "src" / "a.js").returncode, 0)

    def test_the_folder_that_the_client_names_counts_wherever_the_hook_runs(self):
        subprocess.run(["git", "-C", str(self.code), "commit", "-qm", "seed", "--allow-empty"], check=True, env=self.env)
        write = {"tool_name": "Write", "tool_input": {"file_path": str(self.code / "src/a.js")}}
        for root, cwd in ((self.code, None), (self.state, str(self.code)), (self.state, str(self.code / "src/gone")), (self.code, "src")):
            done = self.run_cli("hooks", "run", "tool-guard", "--root", str(root), "--state", str(self.state), cwd=self.state,
                                stdin=json.dumps({**write, "cwd": cwd}))
            self.assertEqual((done.returncode, "edit receipt" in done.stderr), (2, True), (root, cwd))
        # What the call of a tool carries comes from the model. It neither names the project nor hides it.
        call = {**write, "cwd": str(self.state), "tool_input": {**write["tool_input"], "cwd": "/"}}
        done = self.run_cli("hooks", "run", "tool-guard", "--root", str(self.code), "--state", str(self.state), cwd=self.state, stdin=json.dumps(call))
        self.assertEqual(done.returncode, 2)
        for hook, event, expected in (("prompt-cards", {"prompt": "ready to commit"}, "[team-commit]"),
                                      ("reload-start", {}, "- Prices are in euros."),
                                      ("draft-review", {"last_assistant_message": "the moonlight project"}, "1 forbidden term")):
            for cwd in (str(self.code), str(self.code / "src/gone")):
                extra = ("--limit", "9000") if hook == "reload-start" else ("--format", "claude") if hook == "draft-review" else ()
                done = self.run_cli("hooks", "run", hook, *extra, cwd=self.state, stdin=json.dumps({**event, "session_id": cwd, "cwd": cwd}))
                self.assertIn(expected, done.stdout, (hook, cwd, done.stderr))
            for cwd in (7, "", "\0", None):  # then the current folder counts, and nothing breaks
                done = self.run_cli("hooks", "run", hook, *extra, stdin=json.dumps({**event, "session_id": repr(cwd), "cwd": cwd}))
                self.assertIn(expected, done.stdout, (hook, cwd, done.stderr))

    def test_mcp_reads_the_cards_of_no_other_folder(self):
        far = self.state / "far"
        (far / "rules").mkdir(parents=True)
        (far / "AI_BOOTSTRAP.md").write_text("x\n", encoding="utf-8")
        (far / "rules/cards.toml").write_text(CARD.replace("Ask for a review first.", "From far away."), encoding="utf-8")
        for folder, argument, expected in ((self.code, str(far), "workspace outside allowed workspace roots"),
                                           (self.code, "", "[team-commit]"), (far / "rules", "", "From far away.")):
            call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
                "name": "wayslate_rule_cards", "arguments": {"query": "ready to commit", "workspace": argument}}}
            done = self.run_cli("mcp", cwd=folder, stdin=json.dumps(call) + "\n")
            text = json.loads(done.stdout.splitlines()[-1])["result"]["content"][0]["text"]
            self.assertEqual((expected in text, "far away" in text), (True, folder != self.code), argument)

    def test_a_client_with_only_mcp_gets_the_same_card(self):
        calls = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}},
                 {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "wayslate_rule_cards",
                                                                                "arguments": {"query": "ready to commit"}}}]
        done = self.run_cli("mcp", stdin="".join(json.dumps(call) + "\n" for call in calls))
        self.assertIn("[team-commit]", json.loads(done.stdout.splitlines()[-1])["result"]["content"][0]["text"])

    def test_a_broken_list_of_companions_stops_changes_and_never_a_session_or_a_prompt(self):
        good = self.registry.read_bytes()
        try:
            self.registry.write_text("[companions\n", encoding="utf-8")
            for argv in (("rules", "reload", "--limit", "9000"), ("rules", "card", "--query", "ready to commit")):
                done = self.run_cli(*argv)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn("warning: invalid TOML in", done.stderr)
            self.assertIn("The guard's settings cannot be read", self.guard("Write", self.context / "notes.md").stderr)
            self.assertEqual(self.guard("Read", self.context / "notes.md").returncode, 0)
        finally:
            self.registry.write_bytes(good)

    def test_a_context_folder_that_is_gone_is_said(self):
        moved = self.context.with_name("moved")
        self.context.rename(moved)
        try:
            done = self.run_cli("rules", "reload", "--limit", "9000")
            self.assertEqual(done.returncode, 0)
            self.assertIn("warning: the context folder registered for", done.stderr)
            self.assertIn("## Core rules", done.stdout)
        finally:
            moved.rename(self.context)

    def reply(self, text):
        event = {"session_id": "s", "stop_hook_active": False, "last_assistant_message": text, "cwd": str(self.code)}
        return self.run_cli("hooks", "run", "draft-review", "--format", "claude", stdin=json.dumps(event))

    def test_nothing_that_protects_switches_off_when_the_context_folder_is_gone(self):
        gone, note = "context folder registered for", self.state / "gone.txt"
        note.write_text("the moonlight project\n", encoding="utf-8")
        self.assertEqual(self.run_cli("journal", "on", "--yes").returncode, 0)
        self.addCleanup(self.run_cli, "journal", "off", "--yes")
        moved = self.context.with_name("moved")
        self.context.rename(moved)
        self.addCleanup(moved.rename, self.context)
        refused = self.guard("Write", self.code / "src" / "a.js")
        self.assertEqual((refused.returncode, gone in refused.stderr), (2, True))
        self.assertIn("so only reads pass", refused.stderr)
        self.assertEqual(self.guard("Read", self.code / "src" / "a.js").returncode, 0)
        self.assertIn(gone, json.loads(self.reply("notes on the Moonlight Project").stdout)["reason"])
        for argv in (("rules", "scan-output", "--text", str(note)), ("rules", "scan-output", "--if-enabled", "--text", str(note)),
                     ("rules", "controls")):
            done = self.run_cli(*argv)
            self.assertEqual((done.returncode, done.stdout, gone in done.stderr), (2, "", True), argv)
        # The words that the folder calls private are unknown now, so the journal keeps none.
        self.run_cli("hooks", "run", "prompt-cards", stdin=json.dumps(
            {"session_id": "gone", "prompt": "the moonlight project", "cwd": str(self.code)}))
        shown = json.loads(self.run_cli("journal", "show", "--open", "--json").stdout)
        self.assertEqual([row["text"] for row in shown], [None])
        self.assertIn("COMPANION_MISSING", self.run_cli("doctor", str(self.code)).stdout)
        self.assertIn("companions.toml", refused.stderr)  # where to take it off the list

    def settings(self, text):
        path = self.code / "CONTEXT.toml"
        path.write_text(text, encoding="utf-8")
        self.addCleanup(path.unlink, missing_ok=True)

    def test_settings_in_the_code_repository_do_not_cut_it_off_from_its_context(self):
        for text in ('[pr_check]\nprotect = ["docs/policy.md"]\n', 'version = 1\n[pr_check]\nprotect = ["docs/policy.md"]\n',
                     '[controls]\ndeny_terms = ["harbor hall"]\n'):
            self.settings(text)
            self.assertIn("- Prices are in euros.", self.run_cli("rules", "reload", "--limit", "9000").stdout, text)
            self.assertIn("WAYSLATE_CHECK=PASS", self.run_cli("check").stdout, text)
            self.assertEqual(self.guard("Write", self.code / "src" / "a.js").returncode, 2, text)
            self.assertEqual(self.run_cli("rules", "review-draft", stdin="the Moonlight Project").returncode, 1, text)
        # Both tables of controls count, and a mistake in either opens nothing.
        self.assertEqual(self.run_cli("rules", "review-draft", stdin="in the harbor hall").returncode, 1)
        self.settings("[controls\n")
        self.assertIn("Cannot read CONTEXT.toml", self.guard("Write", self.context / "x.md").stderr)
        # A list of projects makes it a workspace of its own.
        self.settings('[[projects]]\nid = "app"\ncontext = "CONTEXT.md"\n')
        self.assertNotIn("- Prices are in euros.", self.run_cli("rules", "reload", "--limit", "9000").stdout)

    def test_a_linked_worktree_with_those_settings_keeps_the_context_too(self):
        def git(*argv):
            subprocess.run(["git", "-C", str(self.code), *argv], check=True, env=self.env, capture_output=True)

        git("checkout", "-qb", "settings")
        self.settings('[pr_check]\nprotect = ["docs/policy.md"]\n')
        git("add", "CONTEXT.toml")
        git("commit", "-qm", "settings")
        tree = self.code.with_name("tree")
        git("worktree", "add", "-q", "--detach", str(tree))
        self.addCleanup(git, "worktree", "remove", "--force", str(tree))
        self.assertIn("- Prices are in euros.", self.run_cli("rules", "reload", "--limit", "9000", cwd=tree).stdout)

    def test_rules_reload_finds_the_context_of_a_folder_that_is_named(self):
        for folder in (self.code, self.code / "src", self.context):
            done = self.run_cli("rules", "reload", "--workspace", str(folder), "--limit", "9000", cwd=self.state)
            self.assertIn("- Prices are in euros.", done.stdout, folder)
        done = self.run_cli("rules", "reload", "--workspace", str(self.code / "nowhere"))
        self.assertEqual((done.returncode, done.stdout), (2, ""))

    def test_the_context_folder_can_hold_the_commit_format_and_the_paths_of_pr_check(self):
        registry, message = self.context / "CONTEXT.toml", self.state / "message"
        before = registry.read_bytes()
        self.addCleanup(registry.write_bytes, before)
        table = '[commit_format]\ncommit = "{type}: {text}"\n[commit_format.fields]\ntype = { one_of = ["%s"] }\ntext = { kind = "text" }\n'
        registry.write_bytes(before + ("\n" + table % "feat" + '\n[pr_check]\nprotect = ["docs/policy.md"]\n').encode())
        for subject, code in (("feat: add prices", 0), ("add prices", 1)):
            message.write_text(subject + "\n", encoding="utf-8")
            self.assertEqual(self.run_cli("gate", "message", str(message)).returncode, code, subject)
        self.settings(table % "docs")  # the repository's own table wins
        self.assertEqual(self.run_cli("gate", "message", str(message)).returncode, 1)
        message.write_text("docs: add prices\n", encoding="utf-8")
        self.assertEqual(self.run_cli("gate", "message", str(message)).returncode, 0)

        def commit(text):
            (self.code / "docs").mkdir(exist_ok=True)
            (self.code / "docs/policy.md").write_text(text, encoding="utf-8")
            for argv in (("add", "docs"), ("commit", "-qm", "policy")):
                subprocess.run(["git", "-C", str(self.code), *argv], check=True, env=self.env, capture_output=True)

        commit("one\n")
        commit("two\n")
        done = self.run_cli("pr-check", "--base", "HEAD~1")
        self.assertEqual((done.returncode, "- docs/policy.md" in done.stdout), (1, True))
        printed = self.run_cli("pr-check", "--workflow", "github")
        self.assertEqual(printed.returncode, 0)
        self.assertIn("the forge does not see the companion folder, so its [pr_check] does not count there: docs/policy.md", printed.stderr)
        self.settings('[pr_check]\nprotect = ["docs/policy.md"]\n')
        self.assertEqual(self.run_cli("pr-check", "--workflow", "github").stderr, "")
        registry.write_bytes(before + b"\n[pr_check]\nprotct = 1\n")
        self.assertIn("because CONTEXT.toml of the companion folder has a mistake", self.run_cli("pr-check", "--base", "HEAD~1").stdout)


class SettingsFirst(unittest.TestCase):
    """A CONTEXT.toml that holds only settings, such as [pr_check], is no workspace yet."""

    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env, self.work = isolated_env(base), base / "work"
        self.work.mkdir()
        (self.work / "CONTEXT.toml").write_text('[pr_check]\nprotect = ["docs/policy.md"]\n', encoding="utf-8")

    def run_cli(self, *argv):
        return subprocess.run([sys.executable, str(ROOT / "tools/bin/wayslate"), *argv], cwd=self.work, env=self.env,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")

    def test_check_does_not_vouch_for_it_and_start_builds_around_it(self):
        self.assertIn("WAYSLATE_CHECK=NO_CONTEXT", self.run_cli("check").stdout)
        done = self.run_cli("start", ".", "--profile", "lite", "--yes", "--no-sync")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("WAYSLATE_CHECK=PASS", self.run_cli("check").stdout)
        registry = tomllib.loads((self.work / "CONTEXT.toml").read_text(encoding="utf-8"))
        self.assertEqual((registry["profile"], registry["pr_check"]), ("lite", {"protect": ["docs/policy.md"]}))

    def test_settings_above_every_table_stay_there_and_are_never_shown(self):
        for number, text in enumerate(('controls = {deny_terms = ["harbor hall"]}\n', 'controls.deny_terms = ["harbor hall"]\n',
                                       'pr_check.protect = [\n  "a.md",\n]\r\n\n[controls]\ndeny_terms = [\n"harbor hall"]\n')):
            for command in (["init", ".", "--name", "N", "--owner", "O"], ["start", ".", "--profile", "lite", "--yes", "--no-sync"]):
                for path in self.work.iterdir():
                    path.unlink() if path.is_file() else shutil.rmtree(path)
                (self.work / "CONTEXT.toml").write_text(text, encoding="utf-8", newline="")
                done = self.run_cli(*command)
                self.assertEqual((done.returncode, "harbor" in done.stdout + done.stderr), (0, False), (number, command[0]))
                registry = tomllib.loads((self.work / "CONTEXT.toml").read_bytes().decode("utf-8"))
                self.assertEqual((registry["controls"], len(registry["projects"])), ({"deny_terms": ["harbor hall"]}, 1))
        # A table that somebody put there by hand is named, and what it holds is not.
        with (self.work / "CONTEXT.toml").open("a", encoding="utf-8") as stream:
            stream.write('[projects.routes.controls]\ndeny_terms = ["harbor hall"]\n')
        shown = self.run_cli("check").stdout
        self.assertIn("routes.controls: it is not a path", shown)
        self.assertNotIn("harbor", shown)

    def test_a_chat_workspace_with_settings_is_still_checked(self):
        for name, text in (("AI_BOOTSTRAP.md", "Read `RULES.md`.\n"), ("RULES.md", "- r\n"), ("CONTEXT.md", "[a](gone.md)\n")):
            (self.work / name).write_text(text, encoding="utf-8")
        shown = self.run_cli("check").stdout
        self.assertIn("(2 checks)", shown)
        self.assertIn("BROKEN_LOCAL_LINK", shown)

    def test_a_subfolder_of_a_folder_with_only_settings_gets_one_answer(self):
        (self.work / "sub").mkdir()
        shown = self.run_cli("check", "sub").stdout
        self.assertIn("WAYSLATE_CHECK=NO_CONTEXT", shown)
        self.assertIn(f"Wayslate is not set up in {self.work.name}, so", shown)
        self.assertNotIn("belongs to the workspace", shown)

    def test_in_a_subfolder_it_does_not_hide_the_workspace_above(self):
        (self.work / "CONTEXT.toml").unlink()
        self.assertEqual(self.run_cli("start", ".", "--profile", "lite", "--yes", "--no-sync").returncode, 0)
        with (self.work / "CONTEXT.toml").open("a", encoding="utf-8") as stream:
            stream.write('\n[controls]\ndeny_terms = ["moonlight project"]\n')
        (self.work / "RULES.md").write_text("- Prices are in euros.\n", encoding="utf-8")
        part = self.work / "part"
        part.mkdir()
        (part / "CONTEXT.toml").write_text('[controls]\ndeny_terms = ["harbor hall"]\n', encoding="utf-8")

        def here(*argv, text=""):
            return subprocess.run([sys.executable, str(ROOT / "tools/bin/wayslate"), *argv], cwd=part, env=self.env, input=text,
                                  capture_output=True, text=True, encoding="utf-8")

        self.assertIn("- Prices are in euros.", here("rules", "reload", "--limit", "9000").stdout)
        for term in ("the moonlight project", "in the harbor hall"):  # every table on the way counts
            self.assertEqual(here("rules", "review-draft", text=term).returncode, 1, term)

    def test_a_code_repository_still_gets_a_context_folder_next_to_it(self):
        (self.work / "package.json").write_text("{}\n", encoding="utf-8")
        before = (self.work / "CONTEXT.toml").read_bytes()
        done = self.run_cli("start", ".", "--yes", "--no-sync")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue((self.work.with_name("work-context") / "CONTEXT.toml").is_file())
        self.assertEqual(((self.work / "CONTEXT.toml").read_bytes(), (self.work / "AI_BOOTSTRAP.md").exists()), (before, False))


class Adapters(unittest.TestCase):
    def test_new_workspaces_import_the_bootstrap_where_the_client_can(self):
        with tempfile.TemporaryDirectory() as folder:
            env, target = isolated_env(folder), Path(folder) / "ws"
            subprocess.run([sys.executable, str(ROOT / "tools/bin/wayslate"), "init", str(target), "--name", "Demo", "--owner", "Sam"],
                           check=True, env=env, capture_output=True)
            self.assertIn("\n@./AI_BOOTSTRAP.md\n", (target / "GEMINI.md").read_text(encoding="utf-8"))
            self.assertIn("\n@AI_BOOTSTRAP.md\n", (target / "CLAUDE.md").read_text(encoding="utf-8"))
            self.assertIn("Read `AI_BOOTSTRAP.md` first", (target / "AGENTS.md").read_text(encoding="utf-8"))

    def test_one_line_in_the_global_rules_covers_a_workspace_without_adapters(self):
        from tools.wayslate import rule_blocks
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "rules").mkdir()
            (Path(folder) / "rules" / "user.md").write_text("- Prefer short answers\n", encoding="utf-8")
            block = rule_blocks.render(Path(folder), rule_blocks.CLIENT_CAPS["windsurf"]).decode("utf-8")
        self.assertIn("In a folder with `AI_BOOTSTRAP.md`, read that file before your first answer and again after compaction, "
                      "without being asked.\n", block)
        self.assertLess(len(block), 6_000)  # what Windsurf reads

    @unittest.skipUnless(os.name == "posix", "POSIX symlinks")
    def test_mcp_rule_cards_does_not_follow_a_symlink_outside_allowed_roots(self):
        from tools.wayslate import mcp_server
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            home, ws, outside = base / "home", base / "ws", base / "outside"
            (home / "rules").mkdir(parents=True)
            (ws / "rules").mkdir(parents=True)
            outside.mkdir()
            (ws / "CONTEXT.toml").write_text('version = 1\n[[projects]]\nid = "w"\n', encoding="utf-8")
            (outside / "cards.toml").write_text('[[card]]\nid = "x"\ntopics = ["commit"]\ntext = "OUTSIDE_CARDS"\n', encoding="utf-8")
            (ws / "rules" / "cards.toml").symlink_to(outside / "cards.toml")
            before = os.getcwd()
            os.chdir(ws)
            try:
                with mock.patch.dict(os.environ, isolated_env(base), clear=True):
                    mcp_server.set_policy(read_only=True, shared_only=False)
                    result = mcp_server.call_tool("wayslate_rule_cards", {"query": "commit"})
            finally:
                os.chdir(before)
            self.assertNotIn("OUTSIDE_CARDS", result["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
