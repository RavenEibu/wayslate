import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from tests._env import cached_zipapp  # noqa: E402
from tools.wayslate import cards  # noqa: E402

FILE = '''
[[card]]
id = "commit-review"
topics = ["commit", "push"]
text = "Run the tests and read the diff first."

[[card]]
id = "plain-words"
always = true
text = "Explain in plain words and name the file you change."
'''


class Everywhere(unittest.TestCase):
    """The same card reaches a client with a hook, a client with only MCP, and a client with only a rules file."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        (self.base / "home" / "rules").mkdir(parents=True)
        (self.base / "home" / "rules" / "cards.toml").write_text(FILE, encoding="utf-8")
        (self.base / "home" / "rules" / "user.md").write_text("- Prefer short answers\n", encoding="utf-8")
        (self.base / "account" / ".claude").mkdir(parents=True)
        self.env = {"PATH": os.environ["PATH"], "HOME": str(self.base / "account"), "USERPROFILE": str(self.base / "account"),
                    "WAYSLATE_HOME": str(self.base / "home"), "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}

    def cli(self, *argv, command=None, **kwargs):
        command = command or [sys.executable, str(ROOT / "tools/bin/wayslate")]
        return subprocess.run([*command, *argv], cwd=self.base, env=kwargs.pop("env", self.env), capture_output=True,
                              text=True, input=kwargs.pop("input", ""))

    def test_a_topic_card_reaches_a_hook_cli_and_an_mcp_client_identically(self):
        line = "- [commit-review] Run the tests and read the diff first."
        by_cli = self.cli("rules", "card", "--query", "ready to commit")
        by_hook = self.cli("rules", "card", input=json.dumps({"prompt": "ready to commit"}))
        rpc = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "wayslate_rule_cards", "arguments": {"query": "ready to commit"}}}) + "\n"
        init = json.dumps({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {
            "protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}}) + "\n"
        mcp = self.cli("mcp", "--read-only", input=init + rpc)
        replies = [json.loads(x) for x in mcp.stdout.splitlines() if x.strip()]
        text = replies[-1]["result"]["content"][0]["text"]
        for output in (by_cli.stdout, by_hook.stdout, text):
            self.assertIn(line, output)
        self.assertEqual(by_cli.stdout, by_hook.stdout)
        self.assertEqual(by_cli.stdout.strip(), text.strip())

    def test_an_mcp_request_with_no_topic_gets_a_plain_answer(self):
        rpc = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "wayslate_rule_cards", "arguments": {"query": "hello there"}}}) + "\n"
        init = json.dumps({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {
            "protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}}) + "\n"
        replies = [json.loads(x) for x in self.cli("mcp", input=init + rpc).stdout.splitlines() if x.strip()]
        self.assertIn("No rule card applies", replies[-1]["result"]["content"][0]["text"])

    def test_an_always_card_is_copied_into_a_clients_rules_file_and_removed_again(self):
        target = self.base / "account" / ".claude" / "CLAUDE.md"
        self.assertEqual(self.cli("sync", "--rules").returncode, 0)
        block = target.read_text(encoding="utf-8")
        self.assertIn("- [plain-words] Explain in plain words and name the file you change.", block)
        self.assertNotIn("commit-review", block)  # a topic card needs a hook or MCP: only always-on ones are static
        self.assertIn("Prefer short answers", block)
        self.assertEqual(self.cli("sync", "--rules", "--unsync").returncode, 0)
        self.assertNotIn("plain-words", target.read_text(encoding="utf-8") if target.exists() else "")

    def test_invalid_always_cards_are_rejected_and_secrets_are_not_copied(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "cards.toml"
            for bad in ('[[card]]\nid = "x"\ntext = "t"\n', '[[card]]\nid = "x"\nalways = "yes"\ntext = "t"\n'):
                path.write_text(bad, encoding="utf-8")
                with self.assertRaises(ValueError):
                    cards.load(path)
        (self.base / "home" / "rules" / "cards.toml").write_text(
            '[[card]]\nid = "k"\nalways = true\ntext = "use token ghp_' + "a" * 36 + '"\n', encoding="utf-8")
        self.cli("sync", "--rules")
        target = self.base / "account" / ".claude" / "CLAUDE.md"
        self.assertNotIn("ghp_", target.read_text(encoding="utf-8"))

    def test_the_archive_serves_the_same_card_over_mcp_without_an_installation(self):
        pyz = cached_zipapp(self.base / "wayslate.pyz")
        env = {**self.env, "PATH": "/nonexistent", "XDG_CACHE_HOME": str(self.base / "cache")}
        init = json.dumps({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {
            "protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}}) + "\n"
        rpc = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "wayslate_rule_cards", "arguments": {"query": "please push"}}}) + "\n"
        run = self.cli("mcp", command=[sys.executable, "-I", str(pyz)], env=env, input=init + rpc)
        replies = [json.loads(x) for x in run.stdout.splitlines() if x.strip()]
        self.assertIn("[commit-review]", replies[-1]["result"]["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
