"""Rules, cards, controls and the bootstrap reach a session without anyone asking for them, also from a code repository."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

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


if __name__ == "__main__":
    unittest.main()
