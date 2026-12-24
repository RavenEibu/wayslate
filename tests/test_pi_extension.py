"""clients/pi/wayslate.js with a stand-in for pi. This checks our side of the adapter and nothing about pi itself."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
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


class Declared(unittest.TestCase):
    def test_pi_has_no_row_that_would_write_a_file_it_ignores(self):
        self.assertNotIn("pi", hook_clients.CLIENTS)
        self.assertIn("no JSON hook file", hook_clients.__doc__)
        self.assertEqual(hook_clients.MARKERS["pi"], {"env": ("PI_CODING_AGENT",), "settings": (".pi",)})

    def test_it_is_marked_unverified_and_runs_only_known_hooks(self):
        source = EXTENSION.read_text(encoding="utf-8")
        readme = (EXTENSION.parent / "README.md").read_text(encoding="utf-8")
        self.assertIn("UNVERIFIED", source.split("import ")[0])
        self.assertIn("**Status: unverified.**", readme)
        used = set(re.findall(r'"((?:tool|prompt|reload|draft)-[a-z]+)"', source))
        self.assertEqual(used, set(hooks.DEFINITIONS) - {"draft-review"})
        for name in hooks.DEFINITIONS:
            self.assertIn(f"`{name}`", readme)


@unittest.skipIf(shutil.which("node") is None, "needs Node.js")
class StandIn(unittest.TestCase):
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
        shutil.copy(EXTENSION, self.base / "wayslate.mjs")
        (self.base / "pi.mjs").write_text(STAND_IN, encoding="utf-8")

    def send(self, *events, **env):
        run = subprocess.run([shutil.which("node"), str(self.base / "pi.mjs")], cwd=self.base, env={**self.env, **env},
                             input=json.dumps({"cwd": str(self.work), "events": events}), capture_output=True, text=True,
                             encoding="utf-8", timeout=90)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def guard(self, **env):
        (self.base / "state").mkdir(exist_ok=True)
        return {"WAYSLATE_PRODUCT_ROOT": str(self.work), "WAYSLATE_GATE_STATE": str(self.base / "state"), **env}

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
                    self.assertIn("The call did not run. Say so in your reply.", result["reason"])
        # The person sees each refusal, without the line meant for the model.
        self.assertEqual(report["notes"], [f"Wayslate refused a tool call. {expected}: the gate surface is read-only for agents."
                                           for _, _, expected in calls if expected])

    def test_a_guard_that_cannot_answer_refuses_and_advice_does_not_stop_the_request(self):
        read = ["tool_call", {"toolName": "read", "input": {"path": "a.md"}}]
        ask = ["before_agent_start", {"prompt": "ready to commit"}]
        for launcher in (str(self.base / "missing-command"), f"{sys.executable} {self.base / 'missing.pyz'}"):
            report = self.send(read, ask, ask, **self.guard(WAYSLATE=launcher))
            self.assertTrue(report["results"][0]["block"], launcher)
            self.assertTrue(report["results"][0]["reason"])
            self.assertEqual(report["results"][1:], [None, None])
            refusal, advice = report["notes"]  # the advice says it once for both requests
            self.assertIn("Wayslate refused a tool call. ", refusal)
            self.assertIn("its rules were not added", advice)
        for missing in ("WAYSLATE_PRODUCT_ROOT", "WAYSLATE_GATE_STATE"):
            report = self.send(read, **self.guard(**{missing: ""}))
            self.assertTrue(report["results"][0]["block"])
            self.assertIn("Set both", report["results"][0]["reason"])
            self.assertIn("Set both", report["notes"][0])

    def test_without_a_screen_a_refusal_still_blocks_and_notifies_nobody(self):
        script = self.base / "pi.mjs"
        script.write_text(STAND_IN.replace("hasUI: true, ui: { notify: (text) => notes.push(text) }", "hasUI: false"), encoding="utf-8")
        report = self.send(["tool_call", {"toolName": "write", "input": {"path": ".git/hooks/test", "content": "x"}}], **self.guard())
        self.assertTrue(report["results"][0]["block"])
        self.assertEqual(report["notes"], [])


if __name__ == "__main__":
    unittest.main()
