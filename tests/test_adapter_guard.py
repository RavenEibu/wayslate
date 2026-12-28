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
from tools.wayslate.agent_guard import decide  # noqa: E402


class Base(unittest.TestCase):
    """Client files in the person's own folder must be as hard to change from a terminal as the project's."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.home = self.base / "home"
        (self.home / "rules").mkdir(parents=True)
        self.state, self.work, self.other = self.base / "state", self.base / "work", self.base / "other"
        for folder in (self.state, self.work, self.other / "custom-client", self.base / "user" / "custom-client"):
            folder.mkdir(parents=True)
        self.adapter = self.base / "user" / "custom-client" / "hooks.json"
        self.look_alike = self.other / "custom-client" / "hooks.json"
        self.env = {"PATH": os.environ["PATH"], "HOME": str(self.base), "USERPROFILE": str(self.base),
                    "WAYSLATE_HOME": str(self.home), "XDG_CACHE_HOME": str(self.base / "cache"),
                    "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}

    def install(self, command=None):
        run = subprocess.run([*(command or [sys.executable, str(ROOT / "tools/bin/wayslate")]), "hooks", "install",
                              "--client", "claude", "--config", str(self.adapter), "--root", str(self.work),
                              "--state", str(self.state), "--portable", "./wayslate.pyz", "--yes"],
                             capture_output=True, text=True, env=self.env, cwd=self.work)
        self.assertEqual(run.returncode, 0, run.stderr)

    def call(self, **tool_input):
        import unittest.mock as mock
        tool = "Bash" if "command" in tool_input else "Write"
        with mock.patch.dict(os.environ, self.env):
            return decide({"tool_name": tool, "tool_input": tool_input, "cwd": str(self.work)}, self.work, self.state)


class Adapter(Base):
    def test_the_installed_file_cannot_be_edited_or_its_folder_replaced(self):
        self.install()
        a = self.adapter
        for call in ({"file_path": str(a)}, {"command": f"echo x > {a}"}, {"command": f"sed -i s/a/b/ {a}"},
                     {"command": f"rm -rf {a.parent}"}, {"command": f"mv {a.parent} {a.parent}.bak"},
                     {"command": f"rm {a}"}, {"command": f"cd {a.parent} && rm hooks.json"},
                     {"command": f"cp {self.base}/evil.json {a}"}):
            self.assertEqual(self.call(**call), "Protected path", call)

    def test_the_record_and_the_personal_controls_are_covered_too(self):
        self.install()
        registry = self.home / "config" / "hooks-installed.json"
        controls = self.home / "rules" / "controls.toml"
        for path in (registry, controls):
            for call in ({"file_path": str(path)}, {"command": f"rm {path}"}, {"command": f"echo > {path}"}):
                self.assertEqual(self.call(**call), "Protected path", (path, call))
        self.assertEqual(self.call(command=f"rm -rf {self.home}"), "Protected path")

    def test_a_folder_with_the_same_name_somewhere_else_is_a_different_place(self):
        self.install()
        for call in ({"file_path": str(self.look_alike)}, {"command": f"echo x > {self.look_alike}"},
                     {"command": f"rm -rf {self.look_alike.parent}"}, {"file_path": str(self.work / "hooks.json")}):
            self.assertIsNone(self.call(**call), call)

    def test_the_read_tool_works_but_a_shell_that_names_the_file_is_refused(self):
        import unittest.mock as mock
        self.install()
        with mock.patch.dict(os.environ, self.env):
            read = decide({"tool_name": "Read", "tool_input": {"file_path": str(self.adapter)}}, self.work, self.state)
        self.assertIsNone(read)
        self.assertEqual(self.call(command=f"cat {self.adapter}"), "Protected path")  # the guard is conservative

    def test_nothing_is_protected_before_anything_was_installed(self):
        self.assertIsNone(self.call(file_path=str(self.adapter)))
        self.assertIsNone(self.call(command=f"rm -rf {self.adapter.parent}"))

    def test_removal_by_the_person_releases_it(self):
        self.install()
        remove = subprocess.run([sys.executable, str(ROOT / "tools/bin/wayslate"), "hooks", "remove", "--client", "claude",
                                 "--config", str(self.adapter), "--yes"], capture_output=True, text=True, env=self.env)
        self.assertEqual(remove.returncode, 0, remove.stderr)
        self.assertIsNone(self.call(file_path=str(self.adapter)))


class Portable(Base):
    def test_the_archive_guards_the_installed_file(self):
        pyz = cached_zipapp(self.base / "wayslate.pyz")
        env = {**self.env, "PATH": "/nonexistent"}
        self.env = env
        self.install([sys.executable, "-I", str(pyz)])
        payload = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(self.adapter)}})
        run = subprocess.run([sys.executable, "-I", str(pyz), "gate", "guard", "--root", str(self.work), "--state",
                              str(self.state)], input=payload, text=True, capture_output=True, env=env, cwd=self.work)
        self.assertEqual(run.returncode, 2, run.stderr)
        other = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(self.look_alike)}})
        free = subprocess.run([sys.executable, "-I", str(pyz), "gate", "guard", "--root", str(self.work), "--state",
                               str(self.state)], input=other, text=True, capture_output=True, env=env, cwd=self.work)
        self.assertEqual(free.returncode, 0, free.stderr)


if __name__ == "__main__":
    unittest.main()
