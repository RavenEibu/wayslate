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
from tools.wayslate.command_index import NEEDS, commands_for  # noqa: E402

PARSE = """
import argparse, json, shlex, sys
from unittest.mock import patch
sys.path.insert(0, "tools")
from wayslate.__main__ import main
with patch.object(argparse.ArgumentParser, "parse_args", autospec=True, side_effect=SystemExit) as parse:
    try:
        main()
    except SystemExit:
        parser = parse.call_args.args[0]
bad = []
for command in json.load(sys.stdin):
    try:
        parser.parse_args(shlex.split(command)[1:])
    except SystemExit:
        bad.append(command)
print(json.dumps(bad))
"""


def concrete(command):
    return " ".join("codex" if w == "CLIENT" else "x" if w.isupper() and w.isalpha() else w for w in command.split())


class Index(unittest.TestCase):
    def test_every_listed_command_parses_and_is_documented(self):
        commands = [concrete(command) for _, command, _ in NEEDS]
        out = subprocess.check_output([sys.executable, "-c", PARSE], cwd=ROOT, input=json.dumps(commands), text=True)
        self.assertEqual(json.loads(out), [])
        reference = (ROOT / "site/src/pages/cli-reference.html").read_text(encoding="utf-8")
        for _, command, _ in NEEDS:
            self.assertIn(f'data-entry="{command.split()[1]}"', reference, command)

    def test_known_needs_get_the_documented_command(self):
        self.assertEqual(commands_for("how do I check my workspace")[0][0], "wayslate check")
        self.assertEqual(commands_for("what is the commit message format here")[0][0], "wayslate gate message FILE")

    def test_unknown_requests_get_nothing(self):
        for query in ("", "zzz qqq", "tell me a story about dragons"):
            self.assertEqual(commands_for(query), [])

    def test_phrases_do_not_overlap_by_accident(self):
        seen = {}
        for phrases, command, _ in NEEDS:
            for phrase in phrases:
                self.assertNotIn(phrase, seen, f"{phrase!r} used by {seen.get(phrase)} and {command}")
                seen[phrase] = command

    def test_route_prints_the_command_for_an_unrecognized_request(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            (base / "CONTEXT.toml").write_text('[projects.atlas]\naliases = ["atlas"]\n', encoding="utf-8")
            env = {"PATH": os.environ["PATH"], "HOME": str(base), "USERPROFILE": str(base)}
            run = subprocess.run([sys.executable, str(ROOT / "tools/bin/wayslate"), "route", "--root", str(base),
                                  "--query", "check my workspace", "--json"], capture_output=True, text=True, env=env)
            self.assertEqual(run.returncode, 3, run.stderr)
            self.assertEqual(json.loads(run.stdout)["commands"][0]["command"], "wayslate check")


class Portable(unittest.TestCase):
    def test_the_archive_answers_without_an_installation(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            pyz = cached_zipapp(base / "wayslate.pyz")
            (base / "CONTEXT.toml").write_text('[projects.atlas]\naliases = ["atlas"]\n', encoding="utf-8")
            env = {"PATH": "/nonexistent", "HOME": str(base), "USERPROFILE": str(base), "XDG_CACHE_HOME": str(base / "cache")}
            run = subprocess.run([sys.executable, "-I", str(pyz), "route", "--root", str(base),
                                  "--query", "is everything ok"], capture_output=True, text=True, env=env, cwd=base)
            self.assertEqual(run.returncode, 3, run.stderr)
            self.assertIn("Try: wayslate check", run.stderr)


if __name__ == "__main__":
    unittest.main()
