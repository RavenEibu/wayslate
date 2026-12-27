"""The installed hooks inside the real programs, with a scripted model on this computer. Opt-in, because it needs them:

WAYSLATE_LIVE_CLAUDE=claude WAYSLATE_LIVE_CODEX=codex WAYSLATE_LIVE_GEMINI=gemini python3 -m unittest tests.test_live_clients

Every run has a throwaway account and a made-up key, and the only model is the server below. In CI, tests/test_hooks_wiring.py
checks the same hooks with the events of each program's documentation. That proves our side and nothing about the programs:
until 0.24.0, three of these checks failed inside them while every test in CI passed.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import threading
import unittest

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
CLI = [sys.executable, str(ROOT / "tools/bin/wayslate")]
CARD = '[[card]]\nid = "a"\ntopics = ["commit"]\ntext = "Read the diff first."\n'
CONTROLS = '[controls]\ndeny_terms = ["moonlight project"]\n'


class ScriptedModel(BaseHTTPRequestHandler):
    """It keeps what the program sent, and answers "Done.", or `text` after `SAY text`, or with a file after `WRITE path`."""

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.answer({})

    do_HEAD = do_GET

    def do_POST(self):
        client, raw = self.server.client, self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8")
        if not client.asks(self.path):  # it chooses a model or counts tokens
            return self.answer(client.OTHER)
        body = json.loads(raw)
        said = client.said(body)
        self.server.whole.append(raw)
        last = max((i for i, (role, _) in enumerate(said) if role in ("assistant", "model")), default=-1)
        new = "\n".join(text for _, text in said[last + 1:])
        self.server.heard.append((new, "\n".join(text for _, text in said)))
        say, write = re.findall(r"SAY ([^\n<]+)", new), re.search(r"WRITE (\S+)", new)
        self.answer(client.reply(say[-1] if say else "Done.", write and write[1], body))

    def answer(self, content):
        events = isinstance(content, list)
        lines = [(f"event: {event['type']}\n" if "type" in event else "") + f"data: {json.dumps(event)}\n\n"
                 for event in content] if events else [json.dumps(content)]
        data = "".join(lines).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream" if events else "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def texts(parts):
    return "\n".join(part.get("text") or json.dumps(part.get("functionResponse") or part.get("content") or "")
                     for part in parts) if isinstance(parts, list) else str(parts)


class Live:
    """What every client has in common. A subclass knows its protocol and its command line."""
    OTHER = {}

    def setUp(self):
        self.program = shlex.split(os.environ[self.VARIABLE])
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env, self.work = isolated_env(self.base), self.base / "work"
        self.model = ThreadingHTTPServer(("127.0.0.1", 0), ScriptedModel)
        self.model.client, self.model.heard, self.model.whole = self, [], []
        self.url = f"http://127.0.0.1:{self.model.server_port}"
        threading.Thread(target=self.model.serve_forever, daemon=True).start()
        self.addCleanup(self.model.server_close)
        self.addCleanup(self.model.shutdown)
        self.run_in(self.base, *CLI, "start", self.work, "--profile", "lite", "--yes", "--no-sync")
        self.run_in(self.base, "git", "init", "-q", self.work)
        self.run_in(self.base, *CLI, "journal", "on", "--yes")
        self.write({self.work / "rules/cards.toml": CARD, Path(self.env["WAYSLATE_HOME"]) / "rules/controls.toml": CONTROLS})
        (self.base / "state").mkdir()
        archive = self.base / "wayslate.pyz"
        self.run_in(self.base, sys.executable, ROOT / "tools/build_zipapp.py", "--output", archive)
        config = self.account()
        self.run_in(self.base, *CLI, "hooks", "install", "--client", self.CLIENT, "--config", config, "--portable", archive,
                    "--python", sys.executable, "--root", self.work, "--state", self.base / "state", "--yes")
        self.run_in(self.work, sys.executable, archive, "mcp", "--install", self.MCP)
        self.env |= self.login()

    def write(self, files):
        for path, text in files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def run_in(self, folder, *words):
        done = subprocess.run([*map(str, words)], cwd=folder, env=self.env, stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, encoding="utf-8", timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout

    def say(self, text, *options):
        """Send one request. Return (what the model read for the first time, all that it read) for each time it was asked."""
        before = len(self.model.heard)
        self.run_in(self.work, *self.program, *self.request(text, *options))
        return self.model.heard[before:]

    def test_a_protected_repository_needs_a_receipt(self):
        """The client's own editing tool, whatever fields it sends. Without a protected repository, the same call writes."""
        self.edits_need_a_receipt("tool.md")

    def edits_need_a_receipt(self, name, *options):
        controls, file = Path(self.env["WAYSLATE_HOME"]) / "rules/controls.toml", self.work / name
        self.say(f"WRITE {file}", *options)
        self.assertTrue(file.exists(), "this client did not run the call of the scripted model")
        file.unlink()
        self.write({controls: f"[controls]\nprotect_repos = [{json.dumps(str(self.work))}]\n"})
        self.assertIn("Protected repository", self.say(f"WRITE {file}", *options)[1][0])
        self.assertFalse(file.exists())
        self.write({controls: CONTROLS})

    def check_all_but_the_compaction(self, *again):
        (first, _), = self.say("ready to commit?")
        self.assertIn("(session start)", first)  # reload-start
        self.assertIn("## Core rules", first)
        self.assertIn("Read the diff first.", first)  # prompt-cards
        for turn in (1, 2):  # draft-review: once in each turn of one session
            answers = self.say("SAY the moonlight project", *again)
            self.assertEqual(len(answers), 2, f"turn {turn}")
            self.assertIn("1 forbidden term(s) found on line(s) 1", answers[1][0])
        # The MCP server: in the list of tools, or announced by name. A slow computer can miss it in the first request.
        self.assertIn("wayslate_ask", "".join(self.model.whole))
        turns = json.loads(self.run_in(self.work, *CLI, "journal", "show", "--json", "--last", "20"))
        self.assertEqual([(turn["s"], turn["text"]) for turn in turns[:2]],
                         [("IN_PROGRESS", "ready to commit?"), ("DONE", "Done.")])
        self.assertIn("No unfinished turns.", self.run_in(self.work, *CLI, "journal", "show", "--open"))
        for name, written in ((".vscode/settings.json", False), ("notes.md", True)):  # tool-guard
            told = self.say(f"WRITE {self.work / name}")[1][0]
            self.assertEqual(("Protected path" in told, (self.work / name).exists()), (not written, written), told)


@unittest.skipUnless(os.environ.get("WAYSLATE_LIVE_CLAUDE"), "a run inside Claude Code is opt-in: WAYSLATE_LIVE_CLAUDE=claude")
class InsideClaudeCode(Live, unittest.TestCase):
    CLIENT, MCP, VARIABLE, OTHER = "claude", "claude-code", "WAYSLATE_LIVE_CLAUDE", {"input_tokens": 9}

    def account(self):
        folder = self.base / "claude"
        folder.mkdir()
        self.env["CLAUDE_CONFIG_DIR"] = str(folder)
        return folder / "settings.json"

    def login(self):
        return {"ANTHROPIC_BASE_URL": self.url, "ANTHROPIC_API_KEY": "none", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}

    def request(self, text, *options):
        return ["-p", "--permission-mode", "acceptEdits", *options, text]

    def asks(self, path):
        return "/messages" in path and "count_tokens" not in path

    def said(self, body):
        return [(message["role"], texts(message["content"])) for message in body["messages"]]

    def reply(self, text, write, body):
        message = {"id": "m", "type": "message", "role": "assistant", "model": body["model"], "content": [],
                   "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 9, "output_tokens": 2}}
        if not body.get("stream"):
            return {**message, "content": [{"type": "text", "text": text}], "stop_reason": "end_turn"}
        block, delta, reason = {"type": "text", "text": ""}, {"type": "text_delta", "text": text}, "end_turn"
        if write:
            block, reason = {"type": "tool_use", "id": "toolu_1", "name": "Write", "input": {}}, "tool_use"
            delta = {"type": "input_json_delta", "partial_json": json.dumps({"file_path": write, "content": "x"})}
        return [{"type": "message_start", "message": message},
                {"type": "content_block_start", "index": 0, "content_block": block},
                {"type": "content_block_delta", "index": 0, "delta": delta},
                {"type": "content_block_stop", "index": 0},
                {"type": "message_delta", "delta": {"stop_reason": reason}, "usage": {"output_tokens": 2}},
                {"type": "message_stop"}]

    def test_the_hooks_reach_the_model(self):
        self.check_all_but_the_compaction("--continue")
        self.say("/compact", "--continue")
        self.assertIn("(after compaction)", self.say("and again", "--continue")[0][1])  # reload-compact


@unittest.skipUnless(os.environ.get("WAYSLATE_LIVE_CODEX"), "a run inside Codex is opt-in: WAYSLATE_LIVE_CODEX=codex")
class InsideCodex(Live, unittest.TestCase):
    CLIENT, MCP, VARIABLE, tokens = "codex", "codex", "WAYSLATE_LIVE_CODEX", 50

    def account(self):
        home = Path(self.env["CODEX_HOME"])
        self.write({home / "config.toml": f"""model = "scripted"
model_provider = "local"
model_context_window = 40000
model_auto_compact_token_limit = 20000
check_for_update_on_startup = false
[model_providers.local]
name = "local"
base_url = "{self.url}/v1"
wire_api = "responses"
env_key = "SCRIPTED_KEY"
"""})
        return home / "hooks.json"

    def login(self):
        return {"SCRIPTED_KEY": "none"}

    def request(self, text, *options):
        # The first switch is for automation that vets its own hooks, like this account. A person approves them in Codex. The
        # second one lets the scripted model write its one harmless file.
        return ["exec", "--skip-git-repo-check", "--dangerously-bypass-hook-trust",
                "--dangerously-bypass-approvals-and-sandbox", *options, text]

    def asks(self, path):
        return path.endswith("/responses")

    def said(self, body):
        return [("assistant" if item.get("type") in ("function_call", "custom_tool_call") else item.get("role", ""),
                 texts(item.get("content") or item.get("output") or [])) for item in body["input"]]

    def reply(self, text, write, body):
        item = {"type": "message", "id": "m", "role": "assistant", "status": "completed",
                "content": [{"type": "output_text", "text": text, "annotations": []}]}
        patch = f"*** Begin Patch\n*** Add File: {write}\n+x\n*** End Patch"
        if write and write.endswith("tool.md"):
            item = {"type": "custom_tool_call", "id": "f", "call_id": "c", "name": "apply_patch", "input": patch,
                    "status": "completed"}
        elif write:
            command = f"mkdir -p {Path(write).parent} && echo x > {write}"
            if write.endswith("shell.md"):  # Codex takes this out of the command, applies it by itself and asks no hook again
                command = f"apply_patch <<'EOF'\n{patch}\nEOF"
            item = {"type": "function_call", "id": "f", "call_id": "c", "name": "exec_command",
                    "arguments": json.dumps({"cmd": command})}
        usage = {"input_tokens": self.tokens, "output_tokens": 5, "total_tokens": self.tokens + 5}
        return [{"type": "response.created", "response": {"id": "r"}},
                {"type": "response.output_item.done", "output_index": 0, "item": item},
                {"type": "response.completed",
                 "response": {"id": "r", "status": "completed", "output": [item], "usage": usage}}]

    def test_the_hooks_reach_the_model(self):
        self.check_all_but_the_compaction("resume", "--last")
        self.tokens = 30_000  # over the limit, so the next request starts with a compaction
        self.say("one more", "resume", "--last")
        self.tokens = 50
        self.assertIn("(after compaction)", self.say("and again", "resume", "--last")[-1][1])  # reload-compact

    def test_a_protected_repository_needs_a_receipt(self):
        self.edits_need_a_receipt("shell.md")
        self.edits_need_a_receipt("tool.md", "-c", 'model="gpt-5.5"')  # only a model that Codex knows gets this tool


@unittest.skipUnless(os.environ.get("WAYSLATE_LIVE_GEMINI"), "a run inside Gemini CLI is opt-in: WAYSLATE_LIVE_GEMINI=gemini")
class InsideGeminiCli(Live, unittest.TestCase):
    CLIENT, MCP, VARIABLE = "gemini-cli", "gemini-cli", "WAYSLATE_LIVE_GEMINI"
    OTHER = {"totalTokens": 9, "candidates": [
        {"content": {"role": "model", "parts": [{"text": "Done."}]}, "finishReason": "STOP"}]}

    def account(self):
        settings = Path(self.env["HOME"]) / ".gemini/settings.json"
        self.write({settings: json.dumps({
            "security": {"auth": {"selectedType": "gemini-api-key"}, "folderTrust": {"enabled": False}},
            "privacy": {"usageStatisticsEnabled": False}, "telemetry": {"enabled": False},
            "general": {"enableAutoUpdate": False}}, indent=2) + "\n"})
        return settings

    def login(self):
        return {"GEMINI_API_KEY": "none", "GOOGLE_GEMINI_BASE_URL": self.url}

    def request(self, text, *options):
        return ["--approval-mode", "yolo", *options, "-p", text]

    def asks(self, path):
        return ":streamGenerateContent" in path

    def said(self, body):
        return [(turn["role"], texts(turn["parts"])) for turn in body["contents"]]

    def reply(self, text, write, body):
        call = {"functionCall": {"name": "write_file", "args": {"file_path": write, "content": "x"}}}
        part = call if write else {"text": text}
        return [{"candidates": [{"content": {"role": "model", "parts": [part]}, "finishReason": "STOP"}]}]

    def test_the_hooks_reach_the_model(self):
        self.check_all_but_the_compaction()


if __name__ == "__main__":
    unittest.main()
