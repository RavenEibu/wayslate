"""clients/pi/wayslate.js with a stand-in for pi and, when WAYSLATE_LIVE_PI names one, inside a real pi.

The stand-in checks our side of the adapter and nothing about pi itself. The live check is opt-in, because it needs pi:
WAYSLATE_LIVE_PI=pi python3 -m unittest tests.test_pi_extension
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import queue
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
EXTENSION = ROOT / "clients/pi/wayslate.js"
sys.path.insert(0, str(ROOT / "tools"))
from wayslate import hook_clients, hooks  # noqa: E402

# Registers the handlers, sends the events given on standard input in order and prints what each handler returned.
STAND_IN = """
import { readFileSync } from "node:fs";
import extension from "./wayslate.mjs";
const { cwd, events } = JSON.parse(readFileSync(0, "utf8"));
const handlers = {}, notes = [], results = [];
extension({ on: (name, handler) => (handlers[name] = handler) });
const ctx = { cwd, hasUI: true, ui: { notify: (text) => notes.push(text) } };
for (const [name, event] of events) results.push((await handlers[name]?.({ type: name, ...event }, ctx)) ?? null);
console.log(JSON.stringify({ registered: Object.keys(handlers).sort(), results, notes }));
"""
CARD = '[[card]]\nid = "commit-review"\ntopics = ["commit"]\ntext = "Read the diff first."\n'
NOT_RUN = "The call did not run. Say so in your reply."


class Declared(unittest.TestCase):
    def test_pi_has_no_row_that_would_write_a_file_it_ignores(self):
        self.assertNotIn("pi", hook_clients.CLIENTS)
        self.assertIn("no JSON hook file", hook_clients.__doc__)
        self.assertEqual(hook_clients.MARKERS["pi"], {"env": ("PI_CODING_AGENT",), "settings": (".pi",)})

    def test_every_page_names_the_same_checked_versions(self):
        checked = "pi 1.7.0 and 1.11.0"
        for name in ("README.md", "clients/README.md", "clients/pi/README.md", "clients/pi/wayslate.js", "docs/cli.md",
                     "docs/features-matrix.md", "MANIFEST.toml", "site/src/pages/client-hooks.html"):
            with self.subTest(name):
                self.assertTrue(checked in (ROOT / name).read_text(encoding="utf-8"), f"{name} does not say {checked}")

    def test_it_runs_only_known_hooks(self):
        source = EXTENSION.read_text(encoding="utf-8")
        readme = (EXTENSION.parent / "README.md").read_text(encoding="utf-8")
        used = set(re.findall(r'"((?:tool|prompt|reload|draft)-[a-z]+)"', source))
        self.assertEqual(used, set(hooks.DEFINITIONS) - {"draft-review"})
        for name in hooks.DEFINITIONS:
            self.assertIn(f"`{name}`", readme)


class Workspace(unittest.TestCase):
    """A Lite workspace with one rule card, in a throwaway home."""

    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = isolated_env(self.base)
        cli = [sys.executable, str(ROOT / "tools/bin/wayslate")]
        if any(" " in word for word in cli):
            self.skipTest("the launcher variable cannot hold a path with spaces")
        self.env["WAYSLATE"] = " ".join(cli)
        self.work = self.base / "work"
        subprocess.run([*cli, "start", str(self.work), "--profile", "lite", "--yes", "--no-sync"], env=self.env,
                       check=True, capture_output=True)
        (self.work / "rules").mkdir()
        (self.work / "rules/cards.toml").write_text(CARD, encoding="utf-8")

    def guard(self, **env):
        (self.base / "state").mkdir(exist_ok=True)
        return {"WAYSLATE_PRODUCT_ROOT": str(self.work), "WAYSLATE_GATE_STATE": str(self.base / "state"), **env}


@unittest.skipIf(shutil.which("node") is None, "needs Node.js")
class StandIn(Workspace):
    def setUp(self):
        super().setUp()
        shutil.copy(EXTENSION, self.base / "wayslate.mjs")
        (self.base / "pi.mjs").write_text(STAND_IN, encoding="utf-8")

    def send(self, *events, **env):
        run = subprocess.run([shutil.which("node"), str(self.base / "pi.mjs")], cwd=self.base, env={**self.env, **env},
                             input=json.dumps({"cwd": str(self.work), "events": events}), capture_output=True, text=True,
                             encoding="utf-8", timeout=90)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_rules_come_at_the_start_and_after_compaction_and_cards_when_they_apply(self):
        ask = ["before_agent_start", {"prompt": "hello"}]
        report = self.send(["session_start", {"reason": "startup"}], ask, ask,
                           ["before_agent_start", {"prompt": "ready to commit"}],
                           ["session_compact", {"reason": "threshold"}], ask, ask, ["before_agent_start", {}])
        first, second, card, _, compacted, after, no_prompt = report["results"][1:]
        for message, event in ((first, "session start"), (compacted, "after compaction")):
            content = message["message"]["content"]
            self.assertIn(event, content)
            self.assertIn("## Core rules", content)
            self.assertIn("Never invent missing values.", content)
        self.assertEqual((second, after, no_prompt), (None, None, None))
        self.assertIn("[commit-review] Read the diff first.", card["message"]["content"])
        self.assertNotIn("## Core rules", card["message"]["content"])
        self.assertEqual(report["registered"], ["before_agent_start", "session_compact", "session_start"])  # no guard
        self.assertEqual(report["notes"], [])

    def test_the_guard_refuses_what_it_protects_and_lets_the_rest_through(self):
        agent = self.base / "agent"
        calls = [("write", {"path": ".git/hooks/test", "content": "x"}, "Protected path"),
                 ("write", {"path": ".pi/extensions/a.js", "content": "x"}, "Protected path"),
                 ("write", {"path": str(agent / "extensions/wayslate.js"), "content": ""}, "Protected path"),
                 ("bash", {"command": f"rm {agent}/settings.json"}, "Protected path"),
                 ("edit", {"path": ".git/config", "edits": [{"oldText": "a", "newText": "b"}]}, "Protected path"),
                 ("bash", {"command": "git commit --no-verify"}, "Protected command"),
                 ("edit", {"path": "CONTEXT.md", "edits": [{"oldText": "a", "newText": ".git/config"}]}, None),
                 ("write", {"path": "notes.md", "content": "plain text"}, None), ("bash", {"command": "ls"}, None),
                 ("read", {"path": ".git/config"}, None)]
        report = self.send(*(["tool_call", {"toolName": name, "input": given}] for name, given, _ in calls),
                           **self.guard(PI_CODING_AGENT_DIR=str(agent)))
        for (name, given, expected), result in zip(calls, report["results"], strict=True):
            with self.subTest(name=name, given=given):
                if expected is None:
                    self.assertIsNone(result)
                else:
                    self.assertTrue(result["block"])
                    self.assertIn(expected, result["reason"])
                    self.assertEqual(result["reason"].count(NOT_RUN), 1)
        # The person sees each refusal, without the line meant for the model.
        self.assertEqual(report["notes"], [f"Wayslate refused a tool call. {expected}: the gate surface is read-only for agents."
                                           for _, _, expected in calls if expected])

    def test_a_guard_that_cannot_answer_refuses_and_advice_does_not_stop_the_request(self):
        read = ["tool_call", {"toolName": "read", "input": {"path": "a.md"}}]
        ask = ["before_agent_start", {"prompt": "ready to commit"}]
        for launcher in (str(self.base / "missing-command"), f"{sys.executable} {self.base / 'missing.pyz'}"):
            report = self.send(read, ask, ask, **self.guard(WAYSLATE=launcher))
            self.assertTrue(report["results"][0]["block"], launcher)
            self.assertTrue(report["results"][0]["reason"].endswith("\n" + NOT_RUN), report["results"][0]["reason"])
            self.assertEqual(report["results"][1:], [None, None])
            refusal, advice = report["notes"]  # the advice says it once for both requests
            self.assertIn("Wayslate refused a tool call. ", refusal)
            self.assertNotIn(NOT_RUN, refusal)
            self.assertIn("its rules were not added", advice)
        for missing in ("WAYSLATE_PRODUCT_ROOT", "WAYSLATE_GATE_STATE"):
            report = self.send(read, **self.guard(**{missing: ""}))
            self.assertTrue(report["results"][0]["block"])
            self.assertIn("Set both", report["results"][0]["reason"])
            self.assertIn(NOT_RUN, report["results"][0]["reason"])
            self.assertIn("Set both", report["notes"][0])

    def test_without_a_screen_a_refusal_still_blocks_and_notifies_nobody(self):
        script = self.base / "pi.mjs"
        script.write_text(STAND_IN.replace("hasUI: true, ui: { notify: (text) => notes.push(text) }", "hasUI: false"), encoding="utf-8")
        report = self.send(["tool_call", {"toolName": "write", "input": {"path": ".git/hooks/test", "content": "x"}}], **self.guard())
        self.assertTrue(report["results"][0]["block"])
        self.assertEqual(report["notes"], [])


class ScriptedModel(BaseHTTPRequestHandler):
    """An OpenAI-compatible model on localhost. It keeps what pi sent, and `WRITE path` makes it ask for that file."""

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        said = [(m["role"], m["content"] if isinstance(m["content"], str) else
                 "\n".join(part.get("text", "") for part in m["content"] or [])) for m in body["messages"]]
        answered = max((i for i, (role, _) in enumerate(said) if role == "assistant"), default=-1)
        new = "\n".join(text for _, text in said[answered + 1:])
        self.server.heard.append(new)
        path = re.search(r"WRITE (\S+)", new) if said[-1][0] != "tool" else None
        delta, reason = {"content": "Done."}, "stop"
        if path:
            call = {"name": "write", "arguments": json.dumps({"path": path[1], "content": "x"})}
            delta, reason = {"tool_calls": [{"index": 0, "id": "call_1", "type": "function", "function": call}]}, "tool_calls"
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for choice in ({"delta": {"role": "assistant", **delta}}, {"delta": {}, "finish_reason": reason}):
            self.wfile.write(f"data: {json.dumps({'id': 'x', 'choices': [{'index': 0, **choice}]})}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")


@unittest.skipUnless(os.environ.get("WAYSLATE_LIVE_PI"), "the run inside a real pi is opt-in: WAYSLATE_LIVE_PI=pi")
class InsidePi(Workspace):
    """The five points of clients/pi/README.md, over pi's RPC mode. No real model and no network."""

    def setUp(self):
        super().setUp()
        self.model = ThreadingHTTPServer(("127.0.0.1", 0), ScriptedModel)
        self.model.heard = []
        threading.Thread(target=self.model.serve_forever, daemon=True).start()
        self.addCleanup(self.model.server_close)
        self.addCleanup(self.model.shutdown)
        self.agent = self.base / "agent"
        self.agent.mkdir()
        (self.agent / "settings.json").write_text('{"compaction": {"keepRecentTokens": 1}}', encoding="utf-8")
        (self.agent / "models.json").write_text(json.dumps({"providers": {"scripted": {
            "baseUrl": f"http://127.0.0.1:{self.model.server_port}/v1", "api": "openai-completions", "apiKey": "none",
            "compat": {"supportsStore": False, "supportsDeveloperRole": False},
            "models": [{"id": "scripted", "contextWindow": 32768, "maxTokens": 1024}]}}}), encoding="utf-8")

    def start(self, **env):
        command = [*shlex.split(os.environ["WAYSLATE_LIVE_PI"]), "--mode", "rpc", "--no-session", "--provider", "scripted",
                   "--model", "scripted", "-e", str(EXTENSION)]
        env = {**self.env, "PI_CODING_AGENT_DIR": str(self.agent), "PI_OFFLINE": "1", **self.guard(**env)}
        self.pi = subprocess.Popen(command, cwd=self.work, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL)
        self.events, self.notes = queue.Queue(), []
        threading.Thread(target=lambda pipe, events: [events.put(json.loads(line)) for line in pipe],
                         args=(self.pi.stdout, self.events), daemon=True).start()
        self.addCleanup(lambda pi=self.pi: (pi.stdin.close(), pi.wait(20), pi.stdout.close()))

    def ask(self, command, done):
        """Send one command, wait for it to end and return what the model read meanwhile."""
        before = len(self.model.heard)
        self.pi.stdin.write(json.dumps(command).encode() + b"\n")
        self.pi.stdin.flush()
        while True:
            event = self.events.get(timeout=60)
            if event.get("method") == "notify":
                self.notes.append(event["message"])
            if done(event):
                self.assertTrue(event.get("success", True), event)
                return "\n".join(self.model.heard[before:])

    def say(self, text):
        return self.ask({"type": "prompt", "message": text}, lambda event: event["type"] == "agent_settled")

    def test_the_five_points_of_the_guide(self):
        self.start()
        first = self.say("hello")
        self.assertIn("## Core rules", first)
        self.assertIn("session start", first)
        self.assertIn("[commit-review] Read the diff first.", self.say("ready to commit"))
        self.ask({"type": "compact"}, lambda event: event.get("command") == "compact")
        after = self.say("hello again")
        self.assertIn("## Core rules", after)
        self.assertIn("after compaction", after)
        self.assertNotIn("## Core rules", self.say("and again"))
        refused = self.say("WRITE .git/hooks/test")
        self.assertIn("Protected path", refused)
        self.assertIn(NOT_RUN, refused)
        self.assertFalse((self.work / ".git/hooks/test").exists())
        self.assertEqual(len(self.notes), 1, self.notes)
        self.say("WRITE notes.md")
        self.assertTrue((self.work / "notes.md").exists())  # the refusal above came from the guard, not from the tool

        self.start(WAYSLATE=str(self.base / "missing-command"))
        self.assertIn(NOT_RUN, self.say("WRITE other.md"))
        self.assertFalse((self.work / "other.md").exists())
        self.assertIn("Wayslate refused a tool call. ", self.notes[-1])


if __name__ == "__main__":
    unittest.main()
