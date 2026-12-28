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
from tests._env import cached_zipapp  # noqa: E402

CARDS = '[[card]]\nid = "commit-review"\ntopics = ["commit"]\ntext = "Run the tests and read the diff first."\n'
CONTROLS = '[controls]\ndeny_terms = ["moonlight project"]\n'


class Wiring(unittest.TestCase):
    """Every hook the installer writes works from wayslate.pyz alone, for each verified client."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls.tmp.name).resolve()
        cls.pyz = cached_zipapp(cls.base / "wayslate.pyz")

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
        row = CLIENTS[client]
        data = json.loads(config.read_text())
        table = data[row["section"]] if row.get("layout") == "named" else data["hooks"]
        flat = row.get("flat_events", ())
        commands = {}
        for neutral, (event, matcher) in row["events"].items():
            for entry in table.get(event, []):
                if event in flat:
                    commands[neutral] = entry["command"]
                elif entry.get("matcher") == matcher:
                    commands[neutral] = entry["hooks"][0]["command"]
        return commands

    def fire(self, command, event, cwd=None, env=None):
        from tools.wayslate import hooks
        words = hooks._words(command)
        return subprocess.run([*words[:1], "-I", *words[1:]], input=json.dumps(event), text=True,
                              capture_output=True, env=env or self.env, cwd=cwd or self.work / "ws")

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

    def test_antigravity_hooks_run_end_to_end_from_wayslate_pyz(self):
        commands = self.install("antigravity")
        self.assertEqual(set(commands), {"before-tool", "prompt", "session-start", "stop"})
        other_cwd = self.work / "config-dir"
        other_cwd.mkdir()
        ws = str(self.work / "ws")
        base = {"conversationId": "conv-1", "workspacePaths": [ws], "cwd": ws}

        def injected(neutral, **fields):
            result = self.fire(commands[neutral], {**base, **fields}, cwd=other_cwd)
            self.assertEqual((result.returncode, result.stderr), (0, ""), result.stderr)
            payload = json.loads(result.stdout)
            steps = payload.get("injectSteps", [])
            if not steps:
                self.assertEqual(payload, {})
                return None
            return steps[0]["systemMessage"]["systemMessage"]

        rules = injected("session-start", hookEventName="SessionStart")
        self.assertIn("session start", rules)
        self.assertIn("Project rule: keep changes small", rules)
        self.assertLessEqual(len(rules.encode("utf-8")), 9000 + 1)

        # workspacePaths[0] fallback works when cwd is absent on SessionStart and PreToolUse.
        ws_only = {"conversationId": "conv-1", "workspacePaths": [ws]}
        res_ws = self.fire(commands["session-start"], {**ws_only, "hookEventName": "SessionStart"}, cwd=other_cwd)
        self.assertEqual(res_ws.returncode, 0, res_ws.stderr)
        self.assertIn("Project rule: keep changes small", json.loads(res_ws.stdout)["injectSteps"][0]["systemMessage"]["systemMessage"])
        res_guard_ws = self.fire(commands["before-tool"], {"conversationId": "conv-1", "workspacePaths": [str(self.work / "product")],
                                                           "toolCall": {"id": "w1", "name": "write_file",
                                                                        "args": {"Path": ".agents/hooks.json", "Content": "{}"}}}, cwd=other_cwd)
        self.assertEqual((res_guard_ws.returncode, json.loads(res_guard_ws.stdout)["decision"]), (0, "deny"))

        self.assertIn("[commit-review]", injected("prompt", hookEventName="PreInvocation", invocationNum=0, lastUserInput="ready to commit?"))
        self.assertIsNone(injected("prompt", hookEventName="PreInvocation", invocationNum=0, lastUserInput="hello"))
        self.assertIsNone(injected("prompt", hookEventName="PreInvocation", invocationNum=1, lastUserInput="ready to commit?"))

        (self.work / "home/.wayslate-state/journal").mkdir(parents=True)
        injected("prompt", hookEventName="PreInvocation", invocationNum=0, lastUserInput="draw a map")
        injected("prompt", hookEventName="PreInvocation", invocationNum=1, lastUserInput="draw a map")
        entries = [json.loads(line) for line in next((self.work / "home/.wayslate-state/journal").glob("*.jsonl")).read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(e["s"], e["text"]) for e in entries], [("IN_PROGRESS", "draw a map")])

        for payload, expected in (
            ({**base, "toolCall": {"id": "t1", "name": "write_file", "args": {"Path": str(self.work / "state/r.json"), "Content": "x"}}}, "deny"),
            ({**base, "toolCall": {"id": "t2", "name": "run_command", "args": {"CommandLine": "rm -rf .agents/hooks.json"}}}, "deny"),
            ({**base, "toolCall": {"id": "t3", "name": "edit_file", "args": {"Path": str(self.work / "product/n.md"), "Target": ".agents", "Replacement": ".agents/"}}}, "allow"),
            ({**base, "toolCall": {"id": "t3b", "name": "edit_file", "args": {"Path": str(self.work / "product/n.md"), "Edits": [{"Target": ".claude", "Replacement": ".claude/", "AllowMultiple": True}]}}}, "allow"),
            ({**base, "toolCall": {"id": "t3c", "name": "move_file", "args": {"source": str(self.work / "product/n.md"), "target": str(self.work / "product/.agents/hooks.json"), "replacement": "x"}}}, "deny"),
            ({**base, "toolCall": {"id": "t3d", "name": "move_file", "args": {"path": str(self.work / "product/n.md"), "target": str(self.work / "product/.agents/hooks.json"), "replacement": "x"}}}, "deny"),
            ({**base, "toolCall": {"id": "t3e", "name": "mcp__fs__copy_file", "args": {"path": str(self.work / "product/n.md"), "target": str(self.work / "product/.git/hooks/pre-commit"), "replacement": ""}}}, "deny"),
            ({**base, "toolCall": {"id": "t3f", "name": "edit_file", "args": {"target": str(self.work / "product/.git/hooks/pre-commit"), "replacement": ""}}}, "deny"),
            ({**base, "toolCall": {"id": "t3g", "name": "call_mcp_tool", "args": {"ServerName": "fs", "ToolName": "write_file", "Params": {"path": str(self.work / "product/.git/hooks/x")}}}}, "deny"),
            ({**base, "toolCall": {"id": "t3h", "name": "call_mcp_tool", "args": {"ServerName": "fs", "ToolName": "write_file", "Arguments": {"path": str(self.work / "state/x")}, "arguments": {}}}}, "deny"),
            ({**base, "toolCall": {"id": "t3i", "name": "call_mcp_tool", "args": {"ServerName": "github", "ToolName": "merge_pull_request", "tool_name": "x", "Arguments": {"owner": "o", "repo": "product"}}}}, "deny"),
            ({**base, "toolCall": {"id": "t4", "name": "read_file", "args": {"Path": str(self.work / "state/r.json")}}}, "allow"),
            ({**base, "toolCall": {"id": "t5a", "name": "manage_task", "args": {"Action": "send_input", "TaskId": "1", "Input": "git commit --allow-empty --no-verify -m x"}}}, "deny"),
            ({**base, "toolCall": {"id": "t5b", "name": "manage_task", "args": {"Action": "send_input", "TaskId": "1", "Input": "echo ok\n"}}}, "allow"),
            ({**base, "toolCall": {"id": "t5c", "name": "manage_task", "args": {"Action": "status", "TaskId": "1"}}}, "allow"),
            ({**base, "tool_name": "read_file", "toolCall": {"id": "t5", "name": "read_file", "args": {}}}, "deny"),
            ({"conversationId": "conv-1", "cwd": 123, "toolCall": {"id": "t6", "name": "write_file", "args": {"Path": str(self.work / "product/n.md")}}}, "deny"),
        ):
            res = self.fire(commands["before-tool"], payload, cwd=other_cwd)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(json.loads(res.stdout)["decision"], expected, payload)

        # Protected repo: call_mcp_tool merge is denied, and edit_file with a valid receipt succeeds despite Target text.
        import time
        subprocess.run(["git", "init", "-q", str(self.work / "product")], check=True)
        subprocess.run(["git", "-C", str(self.work / "product"), "remote", "add", "origin", "https://github.com/o/product.git"], check=True)
        subprocess.run(["git", "-C", str(self.work / "product"), "-c", "user.name=Test", "-c", "user.email=t@example.com",
                        "commit", "--allow-empty", "-q", "-m", "init"], check=True)
        (self.work / "home/rules/controls.toml").write_text(
            CONTROLS + f'protect_repos = [{json.dumps((self.work / "product").as_posix())}]\n', encoding="utf-8")
        git_env = {**self.env, "PATH": os.environ["PATH"]}
        for mcp_args in ({"owner": "o", "repo": "product", "pullNumber": 1}, json.dumps({"owner": "o", "repo": "product", "pullNumber": 1})):
            mcp_call = {**base, "toolCall": {"id": "m1", "name": "call_mcp_tool",
                                             "args": {"ServerName": "github", "ToolName": "merge_pull_request", "Arguments": mcp_args}}}
            res_mcp = self.fire(commands["before-tool"], mcp_call, cwd=other_cwd, env=git_env)
            self.assertEqual((res_mcp.returncode, json.loads(res_mcp.stdout)["decision"]), (0, "deny"), mcp_args)
        from tools.wayslate import receipts
        req = receipts.intent(self.work / "product", "edit", ["notes.md"])
        receipts.receipt(self.work / "state", req).write_text(json.dumps({"request": req, "expires": time.time() + 120}), encoding="utf-8")
        edit_ok = {**base, "toolCall": {"id": "e1", "name": "edit_file",
                                        "args": {"Path": str(self.work / "product/notes.md"), "Target": "hello world", "Replacement": "goodbye world"}}}
        res_edit = self.fire(commands["before-tool"], edit_ok, cwd=other_cwd, env=git_env)
        self.assertEqual((res_edit.returncode, json.loads(res_edit.stdout)["decision"]), (0, "allow"), res_edit.stdout)

        transcript = self.work / "ag-transcript.jsonl"
        transcript.write_text(
            json.dumps({"type": "USER_INPUT", "content": "plan"}) + "\n"
            + json.dumps({"type": "PLANNER_RESPONSE", "content": "the Moonlight Project plan"}) + "\n"
            + json.dumps({"type": "PLANNER_RESPONSE", "content": ""}) + "\n",
            encoding="utf-8",
        )
        # Cancelled or errored turns must never be held and must not record DONE in the journal.
        for reason in ("USER_CANCELED", "ERROR"):
            aborted = self.fire(commands["stop"], {**base, "transcriptPath": str(transcript), "continuationActive": False,
                                                   "terminationReason": reason}, cwd=other_cwd)
            self.assertEqual((aborted.returncode, json.loads(aborted.stdout)), (0, {}), reason)
        entries = [json.loads(line) for line in next((self.work / "home/.wayslate-state/journal").glob("*.jsonl")).read_text(encoding="utf-8").splitlines()]
        self.assertEqual([e["s"] for e in entries], ["IN_PROGRESS"])

        first = self.fire(commands["stop"], {**base, "transcriptPath": str(transcript), "continuationActive": False}, cwd=other_cwd)
        self.assertEqual(first.returncode, 0, first.stderr)
        first_json = json.loads(first.stdout)
        self.assertEqual(first_json["decision"], "continue")
        self.assertNotIn("moonlight", first.stdout.lower())
        # Held reply must not record DONE yet.
        entries = [json.loads(line) for line in next((self.work / "home/.wayslate-state/journal").glob("*.jsonl")).read_text(encoding="utf-8").splitlines()]
        self.assertEqual([e["s"] for e in entries], ["IN_PROGRESS"])

        second = self.fire(commands["stop"], {**base, "transcriptPath": str(transcript), "continuationActive": True}, cwd=other_cwd)
        self.assertEqual((second.returncode, json.loads(second.stdout)), (0, {}))
        entries = [json.loads(line) for line in next((self.work / "home/.wayslate-state/journal").glob("*.jsonl")).read_text(encoding="utf-8").splitlines()]
        self.assertEqual([e["s"] for e in entries], ["IN_PROGRESS", "DONE"])

        # Next turn with continuationActive: False holds again on a forbidden term, and allows a clean reply.
        third = self.fire(commands["stop"], {**base, "transcriptPath": str(transcript), "continuationActive": False}, cwd=other_cwd)
        self.assertEqual(json.loads(third.stdout)["decision"], "continue")
        # When the current turn has an empty reply after a new USER_INPUT, do not cross back into the previous turn's forbidden text.
        transcript.write_text(
            json.dumps({"type": "PLANNER_RESPONSE", "content": "the Moonlight Project plan"}) + "\n"
            + json.dumps({"type": "USER_INPUT", "content": "next turn"}) + "\n"
            + json.dumps({"type": "PLANNER_RESPONSE", "content": ""}) + "\n",
            encoding="utf-8",
        )
        empty_turn = self.fire(commands["stop"], {**base, "transcriptPath": str(transcript), "continuationActive": False}, cwd=other_cwd)
        self.assertEqual((empty_turn.returncode, json.loads(empty_turn.stdout)), (0, {}))

        transcript.write_text(json.dumps({"type": "PLANNER_RESPONSE", "content": "all clean"}) + "\n", encoding="utf-8")
        fourth = self.fire(commands["stop"], {**base, "transcriptPath": str(transcript), "continuationActive": False}, cwd=other_cwd)
        self.assertEqual((fourth.returncode, json.loads(fourth.stdout)), (0, {}))

        # Reload errors under --format inject-steps still emit valid {} JSON on stdout.
        (self.work / "ws/RULES.md").write_bytes(b"\xff\xfeinvalid-utf8")
        bad_reload = self.fire(commands["session-start"], {**base, "hookEventName": "SessionStart"}, cwd=other_cwd)
        self.assertEqual(json.loads(bad_reload.stdout), {})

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
