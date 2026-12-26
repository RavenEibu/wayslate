import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tests._env import isolated_env

from tools.wayslate.agent_guard import Repo, decide, in_agent_session, session_sign
from tools.wayslate import write_gate


def call(tool, **tool_input):
    return {"tool_name": tool, "tool_input": tool_input}


class AgentGuard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name).resolve()
        self.root, self.state = base / "product", base / "state"
        self.root.mkdir()
        self.state.mkdir()
        (self.root / "notes").mkdir()
        self.addCleanup(self.tmp.cleanup)

    def check(self, event):
        return decide(event, self.root, self.state)

    def test_file_tools_cannot_touch_the_gate_surface(self):
        for tool in ("Edit", "Write", "MultiEdit", "NotebookEdit", "apply_patch", "custom_tool"):
            for target in (self.state / "receipt.json", self.root / ".git" / "hooks" / "pre-push",
                           self.root / ".claude" / "settings.json", self.root / ".mcp.json",
                           self.root / "notes" / ".." / ".codex" / "config.toml"):
                self.assertTrue(self.check(call(tool, file_path=str(target))), (tool, target))

    def test_relative_paths_use_the_event_directory(self):
        event = {"tool_name": "Write", "cwd": str(self.root), "tool_input": {"file_path": ".git/config"}}
        self.assertTrue(self.check(event))
        event["tool_input"]["file_path"] = "notes/a.md"
        self.assertIsNone(self.check(event))

    def test_symlink_into_state_is_resolved(self):
        link = self.root / "alias"
        try:
            link.symlink_to(self.state, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        self.assertTrue(self.check(call("Write", file_path=str(link / "receipt.json"))))

    def test_shell_commands(self):
        denied = ("rm -rf " + str(self.state), "cat .claude/settings.json", "echo x > .git/hooks/pre-push",
                  "git -c core.hooksPath=/tmp/h commit -m x", "git commit --no-verify -m x",
                  "wayslate gate approve --root r --state s edit f", "sed -i s/a/b/ .mcp.json")
        for command in denied:
            self.assertTrue(self.check(call("Bash", command=command)), command)
        for command in ("git status", "git commit -m 'Fix parser'", "ls notes", "cat .github/workflows/ci.yml",
                        "cat .gitignore", "python3 -m unittest"):
            self.assertIsNone(self.check(call("Bash", command=command)), command)

    def test_normal_work_and_reads_pass(self):
        self.assertIsNone(self.check(call("Edit", file_path=str(self.root / "notes" / "a.md"))))
        self.assertIsNone(self.check(call("Read", file_path=str(self.state / "receipt.json"))))
        self.assertIsNone(self.check(call("Grep", path=str(self.root / ".git"))))

    def test_the_reading_tools_of_every_client_only_read(self):
        # The names in the documentation of Gemini CLI and pi, and what Claude Code and Codex offer their model. A receipt that
        # they spent was missing for the edit itself.
        product = [Repo(self.root)]
        for tool in ("read_file", "read_many_files", "list_directory", "glob", "grep_search", "search_file_content", "web_fetch",
                     "google_web_search", "read_mcp_resource", "find", "ls", "read", "view_image", "LSP", "ReportFindings"):
            event = call(tool, file_path=str(self.root / "a.md"))
            self.assertIsNone(decide(event, self.root / "notes", self.state, (), None, product), tool)
        for tool in ("write_file", "replace", "edit", "write"):
            event = call(tool, file_path=str(self.root / "a.md"))
            self.assertTrue(decide(event, self.root / "notes", self.state, (), None, product), tool)

    def test_malformed_events_fail_closed(self):
        for event in (None, [], {"tool_name": "Edit", "tool_input": "x"}):
            self.assertTrue(self.check(event))

    def test_tool_name_must_be_a_nonempty_string(self):
        for name in (None, "", "  ", 7, ["Read"], {"a": 1}):
            self.assertTrue(self.check({"tool_name": name, "tool_input": {}}), name)
        self.assertTrue(self.check({"tool_input": {}}))
        self.assertTrue(self.check({"tool_name": "Write", "payload": {"file_path": ".git/config"}}))
        self.assertIsNone(self.check({"tool_name": " Read "}))

    def test_client_event_shapes_are_normalized(self):
        for shape in (
            lambda path: {"toolName": "edit", "toolArgs": json.dumps({"filePath": path})},
            lambda path: {"toolName": "edit", "toolInput": {"filePath": path}},
            lambda path: {"tool": "write", "args": {"filePath": path}},
            lambda path: {"agent_action_name": "pre_write_code", "tool_info": {"TargetFile": path}},
            lambda path: {"tool_name": "MultiEdit", "tool_input": {"edits": [{"file_path": path}]}},
        ):
            self.assertTrue(self.check(shape(".git/config")), shape("x"))
            self.assertIsNone(self.check(shape("notes/a.md")), shape("x"))
        self.assertTrue(self.check({"agent_action_name": "pre_run_command",
                                    "tool_info": {"command_line": "git commit --no-verify"}}))
        # Two spellings of one field could hide the real call from the check.
        self.assertTrue(self.check({"tool_name": "Read", "toolName": "Write", "tool_input": {}}))
        self.assertTrue(self.check({"tool_name": "Write", "tool_input": {}, "args": {"file_path": ".git/x"}}))
        self.assertTrue(self.check(call("Write", cwd="/elsewhere", file_path=".git/config")))

    def test_more_client_settings_are_protected(self):
        for target in (".windsurf/rules/a.md", ".opencode/plugin/a.js", ".pi/extensions/a.js", "opencode.json",
                       ".github/copilot-instructions.md"):
            self.assertTrue(self.check(call("Write", file_path=target)), target)
            self.assertTrue(self.check(call("Bash", command=f"echo x > {target}")), target)
        self.assertTrue(self.check(call("Bash", command="cd .github && rm copilot-instructions.md")))
        self.assertIsNone(self.check(call("Write", file_path=".github/workflows/ci.yml")))

    def test_extra_protected_paths(self):
        extra = self.root / "hooks-copy"
        self.assertTrue(decide(call("Write", file_path=str(extra / "x")), self.root, self.state, [extra]))

    def test_cli_exit_codes(self):
        env = isolated_env(self.tmp.name)
        base = [sys.executable, "-m", "tools.wayslate", "gate", "guard", "--root", str(self.root),
                "--state", str(self.state)]
        bad = subprocess.run(base, input=json.dumps(call("Write", file_path=str(self.state / "r"))),
                             text=True, capture_output=True, env=env)
        ok = subprocess.run(base, input=json.dumps(call("Write", file_path=str(self.root / "a.md"))),
                            text=True, capture_output=True, env=env)
        junk = subprocess.run(base, input="not json", text=True, capture_output=True, env=env)
        broken = subprocess.run(base, input=json.dumps(call("Write", file_path="a\0b")),
                                text=True, capture_output=True, env=env)
        self.assertEqual((bad.returncode, ok.returncode, junk.returncode, broken.returncode), (2, 0, 2, 2))
        self.assertNotIn(str(self.state), bad.stderr)
        for refused in (bad, junk, broken):
            self.assertTrue(refused.stderr.endswith("\nThe call did not run. Say so in your reply.\n"), refused.stderr)
        self.assertEqual(bad.stderr.splitlines()[0], "Protected path: the gate surface is read-only for agents.")
        self.assertEqual(ok.stderr, "")


    def test_broken_settings_name_the_key_and_stop_everything_but_reads(self):
        env = isolated_env(self.tmp.name)
        settings = Path(env["WAYSLATE_HOME"], "rules", "controls.toml")
        settings.parent.mkdir(parents=True, exist_ok=True)

        def guard(event):
            return subprocess.run([sys.executable, "-m", "tools.wayslate", "gate", "guard", "--root", str(self.root), "--state",
                                   str(self.state)], input=event, text=True, capture_output=True, env=env)

        write = json.dumps(call("Write", file_path=str(self.root / "a.md")))
        for text, hint in (("[controls]\ndeny_term = []\n", "controls.toml: Unknown key 'deny_term'"),
                           ("deny_terms = ['x']\n", "Key 'deny_terms' is outside [controls]"),
                           ("[controls]\nscan_output = 1\n", "`scan_output` must be true or false"),
                           ("[controls\n", "Cannot read controls.toml: Expected ']'")):
            settings.write_text(text, encoding="utf-8")
            refused = guard(write)
            self.assertEqual(refused.returncode, 2, text)
            self.assertIn(hint, refused.stderr)
            self.assertIn("Ask the operator to fix them", refused.stderr)
            for tool in ("Read", "read_file"):
                passed = guard(json.dumps(call(tool, file_path=str(self.root / "a.md"))))
                self.assertEqual((passed.returncode, passed.stderr), (0, ""), text)
            self.assertEqual(guard(json.dumps(call("Bash", command="cat a.md"))).returncode, 2)  # a shell can do more than read
        settings.unlink()
        self.assertEqual(guard(write).returncode, 0)
        deep = '{"tool_name":"Write","tool_input":' + '{"a":' * 200_000 + "1" + "}" * 200_001
        self.assertEqual(guard(deep).returncode, 2)  # a hook that crashes would let the call through


class ApproveRefusal(unittest.TestCase):
    def test_agent_environment_detection(self):
        for name in ("CLAUDECODE", "CODEX_SANDBOX", "T3CODE_THREAD_ID", "CLAUDE_CODE_ENTRYPOINT",
                     "PI_CODING_AGENT", "WAYSLATE_AGENT_SESSION"):
            self.assertTrue(in_agent_session({name: "1"}), name)
        self.assertFalse(in_agent_session({"PATH": "/usr/bin", "HOME": "/home/x"}))

    def test_a_refusal_names_the_variable_that_looks_like_a_session(self):
        self.assertIsNone(session_sign({"PATH": "/usr/bin", "CLAUDE_CODE_MAX_OUTPUT_TOKENS": "9", "CLAUDE_CODE_GIT_BASH_PATH": "x"}))
        self.assertEqual(session_sign({"CLAUDE_CODE_SESSION_ID": "x", "PATH": "/"}), "CLAUDE_CODE_SESSION_ID")
        self.assertEqual(session_sign({"CLAUDE_CODE_SESSION_ID": "x", "CLAUDECODE": "1"}), "CLAUDECODE")  # the clearest one
        args = argparse.Namespace(action="approve")
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SOMETHING_NEW": "1"}, clear=True):
            with self.assertRaisesRegex(ValueError, "inside an agent session, and CLAUDE_CODE_SOMETHING_NEW is set here"):
                write_gate.run(args)

    def test_static_configuration_is_not_a_session(self):
        static = {"CODEX_HOME": "/home/x/.codex", "CLAUDE_CODE_USE_BEDROCK": "1",
                  "CLAUDE_CODE_USE_VERTEX": "1", "CLAUDE_CODE_USE_FOUNDRY": "1",
                  "PI_CODING_AGENT_DIR": "/home/x/pi", "PI_OFFLINE": "1", "PI_HOME": "/opt/pi"}
        self.assertFalse(in_agent_session(static))
        for name in ("CODEX_THREAD_ID", "CODEX_HOME_EXTRA", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_USE_OTHER",
                     "T3CODE_THREAD_ID", "T3CODE_HOME", "GEMINI_CLI"):
            self.assertTrue(in_agent_session({**static, name: "1"}), name)

    def test_approve_is_refused_before_prompting(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder, "product")
            root.mkdir()
            subprocess.run(["git", "init", "-q", "-b", "t", str(root)], check=True)
            state = Path(folder, "state")
            state.mkdir()
            args = mock.Mock(action="approve", operation="edit", root=root, state=state,
                             files=["a.md"], destination=None, updates=None)
            with mock.patch.dict(os.environ, {"CLAUDECODE": "1"}), \
                    mock.patch("builtins.input", side_effect=AssertionError("prompted")):
                with self.assertRaises(ValueError):
                    write_gate.run(args)
            self.assertEqual(list(state.iterdir()), [])
