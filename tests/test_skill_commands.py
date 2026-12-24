"""Skills may only show commands, fields and sizes that the real tools accept."""
import argparse
import contextlib
import io
import json
import re
import shlex
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import handoff_preflight  # noqa: E402
from wayslate.__main__ import build_parser  # noqa: E402

SKILLS = {path.parent.name: path.read_text(encoding="utf-8") for path in ROOT.glob("modules/*/skills/*/SKILL.md")}
FENCE = re.compile(r"^[ \t]*```(\w*)\n(.*?)^[ \t]*```", re.M | re.S)
SAMPLES = {"origin": "AI_DETECTED", "level": "PROJECT", "severity": "LOW", "decision": "REJECT", "N": "3", "n": "3",
           "type": "debug", "provider:model:level": "local:model:none"}


def children(parser):
    return next((a.choices for a in parser._actions if isinstance(a, argparse._SubParsersAction)), {})


def sample(match):
    """A value for one <placeholder>: the first of its choices, a known sample, or a plain word."""
    return SAMPLES.get(match[1], match[1].split("|")[0] if "|" in match[1] else "x")


class SkillCommands(unittest.TestCase):
    def setUp(self):
        self.parser = build_parser()

    def test_every_mentioned_command_and_option_exists(self):
        for name, text in SKILLS.items():
            for command in re.findall(r"`wayslate ([^`\n]+)`", text):
                parser, words = self.parser, command.split()
                if words[0].startswith("<"):
                    continue
                self.assertIn(words[0], children(parser), f"{name}: wayslate {command}")
                for word in words:
                    if word in children(parser):
                        parser = children(parser)[word]
                    elif re.match(r"--[a-z]", word):
                        self.assertIn(word.split("=")[0], parser._option_string_actions, f"{name}: wayslate {command}")

    def test_commands_in_code_blocks_are_complete(self):
        for name, text in SKILLS.items():
            for language, block in FENCE.findall(text):
                if language not in ("bash", "sh"):
                    continue
                for line in block.replace("\\\n", " ").splitlines():
                    line = re.sub(r"\s+#.*$|\s*<<.*$", "", line.strip())
                    if not line.startswith("wayslate "):
                        continue
                    line = re.sub(r"<([^<>]+)>", sample, re.sub(r"\[[^\[\]]*\]", "", line))
                    with self.subTest(skill=name, command=line), contextlib.redirect_stderr(io.StringIO()) as errors:
                        try:
                            self.parser.parse_args(shlex.split(line)[1:])
                        except SystemExit:
                            self.fail(errors.getvalue().strip().splitlines()[-1])

    def test_home_variable_has_a_default(self):
        """`wayslate start` never exports WAYSLATE_HOME, so a bare "$WAYSLATE_HOME" is empty on a default install."""
        for name, text in SKILLS.items():
            for language, block in FENCE.findall(text):
                if '"$WAYSLATE_HOME' in block:
                    self.assertIn('WAYSLATE_HOME="${WAYSLATE_HOME:-', block.split('"$WAYSLATE_HOME')[0], name)
            for command in re.findall(r"`((?:grep|git|rg|ls|cat) [^`\n]+)`", FENCE.sub("", text)):
                self.assertNotIn('"$WAYSLATE_HOME/learning"', command, name)

    def test_handoff_example_passes_the_real_preflight(self):
        examples = [json.loads(block) for language, block in FENCE.findall(SKILLS["unblock-handoff"]) if language == "json"]
        self.assertTrue(examples, "unblock-handoff shows no handoff.json")
        for data in examples:
            files = {item["filename"]: b"x" for item in data["payload_files"]}
            self.assertEqual(handoff_preflight.preflight_handoff(data, disk_entries=files)["errors"], [])

    def test_descriptions_are_short_and_portable(self):
        for name, text in SKILLS.items():
            description = re.search(r"^description:[ \t]*(.+)$", text, re.M)[1].strip().strip('"')
            self.assertLessEqual(len(description.encode("utf-8")), 320, name)
            self.assertNotRegex(description, r"[<>]", f"{name}: some clients refuse angle brackets in a description")
            if "\ndisable-model-invocation: true\n" in text.split("\n---\n")[0] + "\n":
                self.assertIn("Only when the user asks", description, f"{name}: other clients ignore that key")


if __name__ == "__main__":
    unittest.main()
