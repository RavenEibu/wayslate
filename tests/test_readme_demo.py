"""The demo in the README prints what the README says. Its GIF shows the same commands."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]


def demo():
    """Pairs of (command, lines the README shows under it)."""
    block = re.search(r"```console\n(.*?)```", (ROOT / "README.md").read_text(encoding="utf-8"), re.S)[1]
    steps = []
    for line in block.splitlines():
        if line.startswith("$ "):
            steps.append((line[2:], []))
        elif line and not line.startswith("# "):
            steps[-1][1].append(line)
    return steps


class ReadmeDemo(unittest.TestCase):
    @unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "the demo is written for a POSIX shell")
    def test_every_line_shown_is_printed_by_its_command(self):
        steps = demo()
        self.assertEqual([len(shown) for _, shown in steps], [3, 0, 0, 2, 0, 1, 0, 1])
        with tempfile.TemporaryDirectory() as tmp:
            env = isolated_env(tmp)
            env["PATH"] = str(ROOT / "tools/bin") + os.pathsep + env["PATH"]
            script = "".join(f"{command} 2>&1; echo END-OF-STEP\n" for command, _ in steps)
            run = subprocess.run(["bash", "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                 encoding="utf-8", timeout=120)
        for (command, shown), printed in zip(steps, run.stdout.split("END-OF-STEP\n"), strict=False):
            for line in shown:
                with self.subTest(command=command):
                    self.assertIn(line, printed)

    def test_the_demo_names_nothing_that_ages(self):
        text = "\n".join([command + "\n".join(shown) for command, shown in demo()])
        self.assertNotRegex(text, r"\d+\.\d+\.\d+|\d+ (active|catalog|optional) ")


if __name__ == "__main__":
    unittest.main()
