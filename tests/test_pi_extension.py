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
import time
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
const handlers = {}, notes = [], results = [], branch = [];
extension({ on: (name, handler) => (handlers[name] = handler) });
const sessionManager = { getSessionId: () => "session-1", getBranch: () => branch };
const ctx = { cwd, sessionManager, hasUI: true, ui: { notify: (text) => notes.push(text) } };
for (const [name, event] of events) {
  if (name === "says") branch.push({ type: "message", id: `${branch.length}`, message: { role: "assistant", content: event } });
  else results.push((await handlers[name]?.({ type: name, ...event }, ctx)) ?? null);
}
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
        self.assertEqual(used, set(hooks.DEFINITIONS))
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

    def cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "tools/bin/wayslate"), *args], env=self.env, cwd=self.work, check=True,
                              capture_output=True, text=True, encoding="utf-8")

    def deny(self):
        (Path(self.env["WAYSLATE_HOME"]) / "rules/controls.toml").write_text(
            '[controls]\ndeny_terms = ["moonlight project"]\n', encoding="utf-8")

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
        self.assertEqual(report["registered"], ["agent_before_settle", "before_agent_start", "session_compact", "session_start"])  # no guard
        self.assertEqual(report["notes"], [])

    def test_a_reply_with_a_forbidden_term_is_written_again_once_per_request(self):
        self.deny()
        says = ["says", [{"type": "thinking", "thinking": "moonlight"}, {"type": "text", "text": "First line.\nThe Moonlight Project."}]]
        settle = ["agent_before_settle", {"outcome": "completed", "entries": [{"type": "custom", "customType": "other"}], "continue": False}]
        ask = ["before_agent_start", {"prompt": "hello"}]
        clean = ["says", [{"type": "thinking", "thinking": "the moonlight project"}, {"type": "text", "text": "Done."}]]
        report = self.send(ask, says, settle, says, settle, ask, says, settle, ask, clean, settle,
                           ["agent_before_settle", {"outcome": "aborted", "entries": []}])
        _, held, let_go, _, next_request, _, passed, stopped = report["results"]
        for answer in (held, next_request):
            self.assertTrue(answer["continue"])
            self.assertEqual(answer["entries"][0], {"type": "custom", "customType": "other"})  # another extension's entry stays
            message = answer["entries"][1]
            self.assertEqual((message["type"], message["display"]), ("custom_message", True))
            self.assertIn("1 forbidden term(s) found on line(s) 2", message["content"])
            self.assertNotIn("oonlight", message["content"])
        self.assertEqual((let_go, passed, stopped, report["notes"]), (None, None, None, []))

    def test_every_reply_of_a_run_is_reviewed_and_no_older_one(self):
        self.deny()
        private, fine = ["says", [{"type": "text", "text": "The moonlight project."}]], ["says", "Fine."]
        step = ["says", [{"type": "text", "text": "The moonlight project."}, {"type": "toolCall", "name": "read", "arguments": {}}]]
        ask, settle = ["before_agent_start", {"prompt": "hello"}], ["agent_before_settle", {"outcome": "completed", "entries": []}]
        # A message that the person queued is answered before pi settles, so the first reply is no longer the last one.
        report = self.send(ask, private, fine, settle, fine, settle, ask, fine, settle, ask, step, fine, settle)
        _, held, after, _, next_request, _, only_a_step = report["results"]
        self.assertIn("1 forbidden term(s) found on line(s) 1", held["entries"][0]["content"])
        self.assertEqual((after, next_request, only_a_step), (None, None, None))

    def test_a_review_that_cannot_answer_lets_the_reply_go_and_says_so(self):
        settle = ["agent_before_settle", {"outcome": "completed", "entries": [], "continue": False}]
        report = self.send(["says", "the moonlight project"], settle, settle, WAYSLATE=str(self.base / "missing-command"))
        self.assertEqual(report["results"], [None, None])
        self.assertEqual(report["notes"], ["Wayslate did not answer, so this reply was not reviewed"])

    def test_the_work_journal_gets_both_ends_of_a_turn(self):
        self.cli("journal", "on", "--yes")
        ask, settle = ["before_agent_start", {"prompt": "draw a map"}], ["agent_before_settle", {"outcome": "completed", "entries": []}]
        self.send(ask, ["says", "The map is ready."], settle, ["before_agent_start", {"prompt": "colour it"}])
        rows = json.loads(self.cli("journal", "show", "--json", "--workspace", str(self.work)).stdout)
        self.assertEqual([(row["s"], row["text"]) for row in rows],
                         [("IN_PROGRESS", "draw a map"), ("DONE", "The map is ready."), ("IN_PROGRESS", "colour it")])

    def test_a_reply_that_is_held_after_a_clean_one_leaves_the_turn_open(self):
        self.deny()
        self.cli("journal", "on", "--yes")
        ask = ["before_agent_start", {"prompt": "draw a map"}]
        report = self.send(ask, ["says", "Fine."], ["says", "The moonlight project."], ["agent_before_settle", {"outcome": "completed", "entries": []}],
                           ["agent_before_settle", {"outcome": "aborted", "entries": []}])
        self.assertIn("1 forbidden term(s) found on line(s) 2", report["results"][1]["entries"][0]["content"])
        rows = json.loads(self.cli("journal", "show", "--open", "--json").stdout)
        self.assertEqual([(row["s"], row["text"]) for row in rows], [("IN_PROGRESS", "draw a map")])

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
        quiet = STAND_IN.replace("hasUI: true, ui: { notify: (text) => notes.push(text) }", "hasUI: false")
        self.assertNotEqual(quiet, STAND_IN)
        script.write_text(quiet, encoding="utf-8")
        report = self.send(["tool_call", {"toolName": "write", "input": {"path": ".git/hooks/test", "content": "x"}}], **self.guard())
        self.assertTrue(report["results"][0]["block"])
        self.assertEqual(report["notes"], [])


class ScriptedModel(BaseHTTPRequestHandler):
    """An OpenAI-compatible model on localhost. It keeps what pi sent. `WRITE path` makes it ask for that file, `SAY text`
    makes it answer with that text, and `INSIST text` makes it answer so until the next request, whatever it is told. `WAIT`
    keeps it busy for a second."""

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        said = [(m["role"], m["content"] if isinstance(m["content"], str) else
                 "\n".join(part.get("text", "") for part in m["content"] or [])) for m in body["messages"]]
        answered = max((i for i, (role, _) in enumerate(said) if role == "assistant"), default=-1)
        new = "\n".join(text for _, text in said[answered + 1:])
        self.server.heard.append(new)
        time.sleep("WAIT" in new)
        path = re.search(r"WRITE (\S+)", new) if said[-1][0] != "tool" else None
        words = re.search(r"(SAY|INSIST) (.+)", new)
        if words or "forbidden term" not in new:  # otherwise Wayslate asks for the same reply again
            self.server.insists = words[2] if words and words[1] == "INSIST" else None
        delta, reason = {"content": words[2] if words else self.server.insists or "Done."}, "stop"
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
    """The six points of clients/pi/README.md, over pi's RPC mode. No real model and no network."""

    def setUp(self):
        super().setUp()
        self.model = ThreadingHTTPServer(("127.0.0.1", 0), ScriptedModel)
        self.model.heard, self.model.insists = [], None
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

    def ask(self, command, done, *queued):
        """Send one command, and others while it runs. Wait for the end and return what the model read meanwhile."""
        before = len(self.model.heard)
        for each in (command, *queued):
            self.pi.stdin.write(json.dumps(each).encode() + b"\n")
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

    def test_the_six_points_of_the_guide(self):
        self.deny()
        self.cli("journal", "on", "--yes")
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
        controls = Path(self.env["WAYSLATE_HOME"]) / "rules/controls.toml"
        before = controls.read_text(encoding="utf-8")
        controls.write_text(f"{before}protect_repos = [{json.dumps(str(self.work))}]\n", encoding="utf-8")
        self.assertIn("Protected repository", self.say("WRITE tool.md"))
        self.assertFalse((self.work / "tool.md").exists())
        controls.write_text(before, encoding="utf-8")
        self.notes.pop()

        for words, last in (("SAY the moonlight project", "Done."), ("INSIST the moonlight project", "the moonlight project")):
            requests = len(self.model.heard)
            self.assertIn("1 forbidden term(s) found on line(s) 1", self.say(words))
            self.assertEqual(len(self.model.heard) - requests, 2, words)  # asked again once, and then the reply may go
            row = json.loads(self.cli("journal", "show", "--json", "--last", "1").stdout)[0]
            self.assertEqual((row["s"], row["text"]), ("DONE", last if last == "Done." else None))
        self.assertEqual(len(self.notes), 1, self.notes)

        # pi answers a queued message before it settles, so the reply to review is not the last one.
        heard = self.ask({"type": "prompt", "message": "WAIT SAY the moonlight project"}, lambda event: event["type"] == "agent_settled",
                         {"type": "follow_up", "message": "SAY fine"})
        self.assertLess(heard.index("SAY fine"), heard.index("1 forbidden term(s) found on line(s) 1"))

        self.start(WAYSLATE=str(self.base / "missing-command"))
        self.assertIn(NOT_RUN, self.say("WRITE other.md"))
        self.assertFalse((self.work / "other.md").exists())
        self.assertIn("Wayslate refused a tool call. ", self.notes[-1])


if __name__ == "__main__":
    unittest.main()
