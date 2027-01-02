"""Do the real programs send the copied rules to their model? Opt-in, because it needs them:

WAYSLATE_LIVE_QWEN=qwen WAYSLATE_LIVE_KILO=kilo python3 -m unittest tests.test_live_rules

There is one variable for each row of CLIENTS. Every run has a throwaway account and a made-up key, and the only model is the
server below. A rule that is copied has to be in what the program sends, and a rule that is removed must be gone from the next
request. That proves that the text arrives. Whether a model follows it is another question, which no test here answers.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shlex
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from tests._env import isolated_env

CLI = [sys.executable, str(Path(__file__).resolve().parents[1] / "tools/bin/wayslate")]
STAYS, GOES = "Sign every reply as the lanternfish desk.", "Name the moonlight ferry in every greeting."
OPENAI = {"provider": {"fake": {"npm": "@ai-sdk/openai-compatible", "name": "fake", "options": {"baseURL": "SERVER/v1", "apiKey": "made-up"},
                                "models": {"fake": {"name": "fake"}}}}, "model": "fake/fake"}
CRUSH = {"providers": {"fake": {"type": "openai-compat", "base_url": "SERVER/v1", "api_key": "made-up", "models": [
    {"id": "fake", "name": "fake", "context_window": 200000, "default_max_tokens": 1000}]}},
    "models": {size: {"model": "fake", "provider": "fake"} for size in ("large", "small")}}
PI = {"providers": {"fake": {"baseUrl": "SERVER/v1", "api": "openai-completions", "apiKey": "made-up", "models": [{"id": "fake"}]}}}
CODEX = ('model = "fake"\nmodel_provider = "fake"\n[model_providers.fake]\nname = "fake"\nbase_url = "SERVER/v1"\n'
         'env_key = "OPENAI_API_KEY"\nwire_api = "responses"\n')
CONTINUE = ("name: t\nversion: 0.0.1\nschema: v1\nmodels:\n  - name: fake\n    provider: openai\n    model: fake\n"
            "    apiBase: SERVER/v1\n    apiKey: made-up\n    roles: [chat]\n")
GEMINI = {"security": {"auth": {"selectedType": "gemini-api-key"}, "folderTrust": {"enabled": False}}}
# client -> (its configuration files, what it runs with, its variables, a command that has to run first). A folder has to exist
# before `sync --rules` looks for the client. The variables of OpenAI are set for all of them.
CLIENTS = {
    "claude": ({".claude/settings.json": {}}, ["-p", "say hi"], {"ANTHROPIC_BASE_URL": "SERVER", "ANTHROPIC_API_KEY": "made-up"}, None),
    "codex": ({"codex/config.toml": CODEX}, ["exec", "--skip-git-repo-check", "say hi"], {}, None),
    "gemini-cli": ({".gemini/settings.json": GEMINI}, ["-m", "gemini-2.5-pro", "-p", "say hi"],
                   {"GEMINI_API_KEY": "made-up", "GOOGLE_GEMINI_BASE_URL": "SERVER"}, None),
    "copilot": ({".copilot/config.json": {}}, ["-p", "say hi"],
                {"COPILOT_PROVIDER_BASE_URL": "SERVER/v1", "COPILOT_PROVIDER_API_KEY": "made-up", "COPILOT_MODEL": "fake"}, None),
    "opencode": ({".config/opencode/opencode.json": OPENAI}, ["run", "say hi"], {}, None),
    "kilo": ({".config/kilo/kilo.jsonc": OPENAI}, ["run", "say hi"], {}, None),
    "crush": ({".config/crush/crush.json": CRUSH}, ["run", "say hi"], {}, None),
    "qwen": ({".qwen/settings.json": {}}, ["--auth-type", "openai", "-m", "fake", "-p", "say hi"], {}, None),
    "pi": ({".pi/agent/models.json": PI}, ["-p", "--provider", "fake", "--model", "fake", "say hi"], {}, None),
    "continue": ({".continue/config.yaml": CONTINUE}, ["-p", "say hi", "--config", "ACCOUNT/.continue/config.yaml"], {}, None),
    "cline": ({".cline/note": ""}, ["-P", "openai", "-m", "fake", "say hi"], {"CLINE_TRUST_WORKSPACE": "1"},
              ["auth", "-p", "openai", "-k", "made-up", "-m", "fake", "-b", "SERVER/v1"]),
    # It has no rules file of its own. Its configuration names the file that `sync --rules --to` keeps.
    "aider": ({".aider.conf.yml": "read:\n  - ACCOUNT/my-rules.md\nanalytics-disable: true\ncheck-update: false\n"},
              ["--model", "openai/fake", "--no-git", "--yes-always", "--no-show-model-warnings", "-m", "say hi"], {}, None),
}


class Model(BaseHTTPRequestHandler):
    """It keeps every request, and answers "Done." in the format of OpenAI, Anthropic or Google."""

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.answer({"object": "list", "data": [{"id": "fake", "object": "model"}], "models": []})

    def do_POST(self):
        if self.headers.get("Transfer-Encoding") == "chunked":
            raw = b""
            while size := int(self.rfile.readline().strip() or b"0", 16):
                raw += self.rfile.read(size)
                self.rfile.readline()
            self.rfile.readline()
        else:
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.server.heard.append(raw.decode("utf-8", "replace"))
        try:
            streams = bool(json.loads(raw).get("stream"))
        except (ValueError, AttributeError):
            streams = False
        self.answer(*self.reply(streams))

    def reply(self, streams):
        usage = {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2, "input_tokens": 1, "output_tokens": 1}
        if "chat/completions" in self.path:
            head = {"id": "c", "created": 1, "model": "fake", "usage": usage}
            said = {"index": 0, "finish_reason": "stop"}
            if streams:
                return {**head, "object": "chat.completion.chunk",
                        "choices": [{**said, "delta": {"role": "assistant", "content": "Done."}}]}, True
            return {**head, "object": "chat.completion", "choices": [{**said, "message": {"role": "assistant", "content": "Done."}}]}, False
        if self.path.rstrip("/").endswith("responses"):
            item = {"type": "message", "id": "m", "role": "assistant", "status": "completed",
                    "content": [{"type": "output_text", "text": "Done.", "annotations": []}]}
            whole = {"id": "r", "object": "response", "created_at": 1, "model": "fake", "status": "completed", "output": [item], "usage": usage}
            return ({"type": "response.completed", "response": whole}, True) if streams else (whole, False)
        if "GenerateContent" in self.path or "generateContent" in self.path:
            return {"candidates": [{"content": {"role": "model", "parts": [{"text": "Done."}]}, "finishReason": "STOP", "index": 0}]}, "alt=sse" in self.path
        return {"id": "m", "type": "message", "role": "assistant", "model": "fake", "content": [{"type": "text", "text": "Done."}],
                "stop_reason": "end_turn", "stop_sequence": None, "usage": usage}, False

    def answer(self, body, as_events=False):
        text = json.dumps(body)
        data = (f"data: {text}\n\n" if as_events else text).encode()
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream" if as_events else "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except OSError:
            pass  # the program was stopped, because its request had arrived


@unittest.skipUnless(os.name == "posix", "it stops a program together with the ones that it started")
class RulesInRealPrograms(unittest.TestCase):
    def fill(self, value):
        if isinstance(value, dict):
            value = json.dumps(value)
        return value.replace("SERVER", self.url).replace("ACCOUNT", str(self.account))

    def cli(self, *words):
        done = subprocess.run([*CLI, *map(str, words)], cwd=self.base, env=self.env, stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout

    def requests(self, program, words, extra):
        """Start the program, wait for the rules and what comes right after them, and stop it. Return what the model read.

        Some programs ask for a title first, in a request without rules, and on a busy computer the real one comes much later.
        """
        self.model.heard.clear()
        with (self.base / "out.txt").open("w+", encoding="utf-8") as out:
            process = subprocess.Popen([*program, *map(self.fill, words)], cwd=self.work, stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                                       env=self.env | {key: self.fill(value) for key, value in extra.items()}, start_new_session=True)
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline and process.poll() is None and not any(STAYS in text for text in list(self.model.heard)):
                time.sleep(0.1)
            time.sleep(1)
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
            out.seek(0)
            self.assertTrue(any("say hi" in text for text in self.model.heard), out.read()[-2000:])
        return "\n".join(self.model.heard)

    def check(self, name, program):
        files, words, extra, first = CLIENTS[name]
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))).resolve()
        self.env, self.account, self.work = isolated_env(self.base), self.base / "account", self.base / "work"
        self.work.mkdir()
        self.model = ThreadingHTTPServer(("127.0.0.1", 0), Model)
        self.model.daemon_threads, self.model.heard = True, []
        self.url = f"http://127.0.0.1:{self.model.server_port}"
        threading.Thread(target=self.model.serve_forever, daemon=True).start()
        self.addCleanup(self.model.server_close)
        self.addCleanup(self.model.shutdown)
        self.env |= {"OPENAI_API_KEY": "made-up", "OPENAI_BASE_URL": f"{self.url}/v1", "OPENAI_API_BASE": f"{self.url}/v1",
                     "NO_PROXY": "127.0.0.1", "TERM": "dumb"}
        for path, text in files.items():
            (self.account / path).parent.mkdir(parents=True, exist_ok=True)
            (self.account / path).write_text(self.fill(text), encoding="utf-8")
        if first:
            subprocess.run([*program, *map(self.fill, first)], cwd=self.work, env=self.env, stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=60, check=True)
        self.cli("init-home", "--no-seed")
        (self.base / "home/config/providers.toml").write_text("", encoding="utf-8")
        for rule in (STAYS, GOES):
            self.cli("rules", "add", rule, "--global", "--yes")
        self.cli("sync", "--rules", *(("--to", self.account / "my-rules.md") if name == "aider" else ("--only", name)))
        sent = self.requests(program, words, extra)
        self.assertIn(STAYS, sent)
        self.assertIn(GOES, sent)
        self.cli("rules", "remove", GOES, "--global", "--yes")  # and no other command
        sent = self.requests(program, words, extra)
        self.assertIn(STAYS, sent)
        self.assertNotIn(GOES, sent)


def _case(name, variable):
    @unittest.skipUnless(os.environ.get(variable), f"set {variable} to the command that starts it")
    def test(self):
        self.check(name, shlex.split(os.environ[variable]))
    return test


for _name in CLIENTS:
    setattr(RulesInRealPrograms, f"test_{_name.replace('-', '_')}", _case(_name, f"WAYSLATE_LIVE_{_name.removesuffix('-cli').upper()}"))

if __name__ == "__main__":
    unittest.main()
