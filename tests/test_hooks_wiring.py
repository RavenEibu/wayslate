import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_zipapp  # noqa: E402

CARDS = '[[card]]\nid = "commit-review"\ntopics = ["commit"]\ntext = "Run the tests and read the diff first."\n'
CONTROLS = '[controls]\ndeny_terms = ["moonlight project"]\n'


class Wiring(unittest.TestCase):
    """Every hook the installer writes works from wayslate.pyz alone, for each verified client."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls.tmp.name).resolve()
        cls.pyz = build_zipapp.build_zipapp(cls.base / "wayslate.pyz")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.work = Path(tempfile.mkdtemp(dir=self.base))
        (self.work / "ws").mkdir()
        (self.work / "ws" / "CONTEXT.toml").write_text('profile = "full"\n', encoding="utf-8")
        (self.work / "ws" / "RULES.md").write_text("- Project rule: keep changes small.\n", encoding="utf-8")
        for folder in ("state", "product", "home/rules"):
            (self.work / folder).mkdir(parents=True)
        (self.work / "home" / "rules" / "cards.toml").write_text(CARDS, encoding="utf-8")
        (self.work / "home" / "rules" / "controls.toml").write_text(CONTROLS, encoding="utf-8")
        (self.work / "home" / "rules" / "user.md").write_text("- Personal rule: answer plainly.\n", encoding="utf-8")
        self.env = {"PATH": "/nonexistent", "HOME": str(self.work), "USERPROFILE": str(self.work), "WAYSLATE_HOME": str(self.work / "home"),
                    "XDG_CACHE_HOME": str(self.work / "cache"), "CODEX_HOME": str(self.work / "codex"),
                    "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}

    def install(self, client):
        config = self.work / f"{client}.json"
        run = subprocess.run(
            [sys.executable, "-I", str(self.pyz), "hooks", "install", "--client", client, "--config", str(config),
             "--portable", str(self.pyz), "--python", sys.executable, "--root", str(self.work / "product"),
             "--state", str(self.work / "state"), "--yes", "--accept-unverified"],
            cwd=self.work / "ws", env=self.env, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        from tools.wayslate.hook_clients import CLIENTS
        data = json.loads(config.read_text())
        commands = {}
        for neutral, (event, matcher) in CLIENTS[client]["events"].items():
            for group in data["hooks"].get(event, []):
                if group.get("matcher") == matcher:
                    commands[neutral] = group["hooks"][0]["command"]
        return commands

    def fire(self, command, event, cwd=None):
        words = [w.strip('"') for w in shlex.split(command, posix=os.name != "nt")]
        return subprocess.run([*words[:1], "-I", *words[1:]], input=json.dumps(event), text=True,
                              capture_output=True, env=self.env, cwd=cwd or self.work / "ws")

    def test_all_five_hooks_are_written_and_run_for_both_clients(self):
        for client in ("claude", "codex"):
            commands = self.install(client)
            self.assertEqual(set(commands), {"before-tool", "prompt", "session-start", "after-compact", "stop"}, client)
            # a prompt that names a topic gets its card, one that does not gets nothing
            hit = self.fire(commands["prompt"], {"prompt": "ready to commit?"})
            miss = self.fire(commands["prompt"], {"prompt": "hello"})
            self.assertIn("[commit-review]", hit.stdout)
            self.assertEqual((hit.returncode, miss.returncode, miss.stdout), (0, 0, ""))
            # session start and compaction reload the rules within this client's limit
            from tools.wayslate.hook_clients import CLIENTS
            limit = CLIENTS[client]["context_limit"]
            start = self.fire(commands["session-start"], {"source": "startup"})
            compact = self.fire(commands["after-compact"], {})
            for result, label in ((start, "session start"), (compact, "after compaction")):
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(label, result.stdout)
                self.assertIn("## Core rules", result.stdout)
                self.assertIn("Project rule: keep changes small", result.stdout)
                self.assertLessEqual(len(result.stdout.encode()), limit + 1)
            # the guard denies the gate's own state and lets normal work through
            for target, code in ((self.work / "state" / "r.json", 2), (self.work / "product" / "n.md", 0)):
                tool = {"tool_name": "Write", "tool_input": {"file_path": str(target)}}
                self.assertEqual(self.fire(commands["before-tool"], tool).returncode, code, (client, target))
            # a reply with a forbidden term is held once per turn, in this client's own block format
            event = {"session_id": client, "turn_id": "t1", "last_assistant_message": "the Moonlight Project plan"}
            first = self.fire(commands["stop"], event)
            self.assertEqual(json.loads(first.stdout)["decision"], CLIENTS[client]["decision"] and "block")
            self.assertNotIn("moonlight", first.stdout.lower())
            second = self.fire(commands["stop"], event)
            self.assertEqual((second.returncode, second.stdout), (0, ""))

    def test_a_client_that_reads_only_json_gets_json(self):
        """The events and the envelope of Gemini CLI, from its documentation."""
        commands = self.install("gemini-cli")
        self.assertEqual(set(commands), {"before-tool", "prompt", "session-start", "stop"})
        base = {"session_id": "s", "transcript_path": str(self.work / "t.json"), "cwd": str(self.work / "ws"), "timestamp": "x"}

        def told(name, **fields):
            event = {"BeforeAgent": "prompt", "SessionStart": "session-start"}[name]
            result = self.fire(commands[event], {**base, "hook_event_name": name, **fields})
            self.assertEqual((result.returncode, result.stderr), (0, ""))
            output = json.loads(result.stdout).get("hookSpecificOutput", {})
            self.assertEqual(output.get("hookEventName", name), name)
            return output.get("additionalContext")

        self.assertIn("[commit-review]", told("BeforeAgent", prompt="ready to commit?"))
        self.assertIsNone(told("BeforeAgent", prompt="hello"))
        rules = told("SessionStart", source="startup")
        self.assertIn("session start", rules)
        self.assertIn("Project rule: keep changes small", rules)
        # Without a screen, it puts that text in front of the first request. A word in our rules is not what the person asked.
        wrapped = f"<hook_context>{rules}\nready to commit?</hook_context>\n\n"
        self.assertIsNone(told("BeforeAgent", prompt=wrapped + "hello"))
        self.assertIn("[commit-review]", told("BeforeAgent", prompt=wrapped + "ready to commit?"))
        (self.work / "home/.wayslate-state/journal").mkdir(parents=True)  # as `wayslate journal on` does
        told("BeforeAgent", prompt=wrapped + "draw a map")
        noted = next((self.work / "home/.wayslate-state/journal").glob("*.jsonl")).read_text(encoding="utf-8")
        self.assertEqual(json.loads(noted)["text"], "draw a map")
        blocked = self.fire(commands["before-tool"], {**base, "hook_event_name": "BeforeTool", "tool_name": "write_file",
                                                      "tool_input": {"file_path": str(self.work / "state/r.json")}})
        self.assertEqual((blocked.returncode, blocked.stdout), (2, ""))
        self.assertIn("The call did not run", blocked.stderr)
        for active, decision in ((False, "deny"), (True, None), (False, "deny")):  # the second turn is held too
            reply = self.fire(commands["stop"], {**base, "hook_event_name": "AfterAgent", "prompt": "hi", "stop_hook_active": active,
                                                 "prompt_response": "the Moonlight Project plan"}).stdout
            self.assertEqual(json.loads(reply)["decision"] if reply else None, decision)

    def test_a_stop_event_that_only_names_a_transcript_is_read(self):
        commands = self.install("claude")
        transcript = self.work / "t.jsonl"
        transcript.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": "hi"}}) + "\n" +
                              json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [
                                  {"type": "text", "text": "notes on the moonlight project"}]}}) + "\n[1]\n", encoding="utf-8")
        result = self.fire(commands["stop"], {"session_id": "s", "turn_id": "x", "transcript_path": str(transcript)})
        self.assertEqual(json.loads(result.stdout)["decision"], "block")

    def test_only_the_hooks_with_their_inputs_are_installed_by_default(self):
        config = self.work / "partial.json"
        run = subprocess.run([sys.executable, "-I", str(self.pyz), "hooks", "install", "--client", "claude",
                              "--config", str(config), "--portable", str(self.pyz), "--yes"],
                             cwd=self.work, env=self.env, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertNotIn("PreToolUse", json.loads(config.read_text())["hooks"])  # tool-guard needs --root and --state

    def test_remove_takes_out_every_hook_and_status_sees_all_of_them(self):
        self.install("codex")
        config = self.work / "codex.json"
        status = subprocess.run([sys.executable, "-I", str(self.pyz), "hooks", "status", "--client", "codex",
                                 "--config", str(config), "--json"], cwd=self.work, env=self.env, capture_output=True, text=True)
        report = json.loads(status.stdout)[0]
        self.assertEqual(report["state"], "connected")
        self.assertEqual(set(report["hooks"]), {"tool-guard", "prompt-cards", "reload-start", "reload-compact", "draft-review"})
        run = subprocess.run([sys.executable, "-I", str(self.pyz), "hooks", "remove", "--client", "codex",
                              "--config", str(config), "--yes"], cwd=self.work, env=self.env, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertFalse(config.exists())


if __name__ == "__main__":
    unittest.main()
