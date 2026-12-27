import argparse
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from wayslate import onboard, preflight
from onboarding import STAGES, blueprint, scaffold

VALUES = dict(project="sample", user_id="owner", language="es-AR", mode="INDIVIDUAL_WORK",
              source="docs", methodology="incremental", verification="tests",
              collaboration="review", specialist="editor", calibration="concise")


class Onboarding(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.repo = root / "repo"
        self.home = root / "state"
        self.enterContext(patch.dict(os.environ, WAYSLATE_HOME=str(self.home)))
        self.parser = argparse.ArgumentParser()
        commands = self.parser.add_subparsers()
        onboard.register(commands)
        preflight.register(commands)

    def invoke(self, *argv):
        args = self.parser.parse_args(argv)
        with redirect_stdout(io.StringIO()) as output:
            status = args.run(args)
        return status, output.getvalue().strip()

    def start(self, **values):
        flags = [f"--{k.replace('_', '-')}={v}" for k, v in values.items()]
        return self.invoke("onboard", str(self.repo), *flags)[1]

    def check(self, branch):
        status, result = self.invoke("preflight", str(self.repo / "deployment.json"),
                                     "--user-id", "owner", "--branch", branch)
        self.assertEqual(json.loads(result)["ready"], status == 0)
        return status

    def test_interrupt_and_resume_each_stage(self):
        for stage in STAGES:
            self.assertEqual(self.start(**VALUES, stop_at=stage), stage)
            self.assertEqual(self.repo.exists(), stage == "READY")
        self.assertEqual(self.start(), "READY")

    def test_partial_inputs_and_private_adapter(self):
        self.assertEqual(self.start(), "WORK_PROFILE_PENDING")
        self.assertEqual(self.start(project="sample", user_id="owner", language="auto"), "ENVIRONMENT_SETUP")
        rest = {k: v for k, v in VALUES.items() if k not in ("project", "language", "user_id")}
        self.assertEqual(self.invoke("onboard", str(self.repo), "--private-state",
                                     *[f"--{k}={v}" for k, v in rest.items()]), (0, "READY"))
        profile = json.loads(next(self.home.rglob("work-profile.json")).read_bytes())
        self.assertTrue(profile["private_state"])
        seat = json.loads(next(self.home.rglob("seat-context.json")).read_bytes())
        self.assertEqual((seat["seat_id"], seat["deployment_id"]), ("owner", "sample"))
        schema = (ROOT / "modules/private-state/seat-context.schema.json").read_text(encoding="utf-8")
        Draft202012Validator(json.loads(schema)).validate(seat)
        self.assertFalse((self.repo / "work-profile.json").exists())
        self.assertEqual(self.check("main"), 0)

    def test_deterministic_scaffold(self):
        self.assertEqual(scaffold(self.repo, VALUES), len(blueprint(VALUES)))
        self.assertEqual(scaffold(self.repo, VALUES), 0)
        for name, body in blueprint(VALUES).items():
            self.assertEqual((self.repo / name).read_bytes(), body)
        lock = json.loads((self.repo / "framework/upstream.lock.json").read_text(encoding="utf-8"))
        self.assertEqual(lock["blobs"][0]["path"], "tasks/task-context.md")
        self.assertEqual(lock["blobs"][0]["source"], "templates/task-context.md")
        self.assertTrue(lock["blobs"][0]["editable"])
        from tools.context_doctor import diagnose
        self.assertEqual([f for f in diagnose(self.repo) if f["id"] == "BROKEN_UPSTREAM_LOCK"], [])

    def test_rerun_from_second_home_with_equivalent_legacy_lock_is_noop(self):
        import hashlib
        self.assertEqual(scaffold(self.repo, VALUES), len(blueprint(VALUES)))
        # Replace canonical lock with equivalent legacy upstream.lock (pre-0.20 layout)
        (self.repo / "framework/upstream.lock.json").unlink()
        sha = hashlib.sha256((self.repo / "tasks/task-context.md").read_bytes()).hexdigest()
        legacy = {"version": 1, "generation": "local", "blobs": [{"path": "templates/task-context.md", "sha256": sha}]}
        (self.repo / "upstream.lock").write_text(json.dumps(legacy, indent=2) + "\n", encoding="utf-8")
        # Re-running onboarding from a second home succeeds cleanly without duplicating or failing
        second_home = self.home.parent / "second-state"
        with patch.dict(os.environ, WAYSLATE_HOME=str(second_home)):
            self.assertEqual(self.start(**VALUES), "READY")
        self.assertFalse((self.repo / "framework/upstream.lock.json").exists())

    def test_no_partial_overwrite_or_redirect(self):
        self.repo.mkdir()
        path = self.repo / "upstream.lock"
        path.write_bytes(b"owned")
        with self.assertRaisesRegex(ValueError, "overwrite"):
            scaffold(self.repo, VALUES)
        self.assertEqual(list(self.repo.iterdir()), [path])
        self.assertEqual(path.read_bytes(), b"owned")
        (self.repo / "tasks").symlink_to(self.home)
        with self.assertRaisesRegex(ValueError, "unsafe"):
            scaffold(self.repo, VALUES)

    def test_individual_boundaries(self):
        self.start(**VALUES)
        self.assertEqual(self.check("main"), 0)
        path = self.repo / "deployment.json"
        for key, value in (("context_registry", "../other"), ("coordination", {}), ("users", [])):
            path.write_bytes(blueprint(VALUES)["deployment.json"])
            data = json.loads(path.read_bytes())
            data[key] = value
            path.write_text(json.dumps(data))
            self.assertEqual(self.check("main"), 1)

    def test_registry_cannot_escape_project(self):
        self.start(**VALUES)
        path = self.repo / "CONTEXT.toml"
        path.write_text(path.read_text().replace("context.md", "../outside.md"))
        (self.repo.parent / "outside.md").touch()
        self.assertEqual(self.check("main"), 1)

    def test_team(self):
        self.start(**(VALUES | dict(mode="GIT_REVIEWED_TEAM")))
        self.assertEqual(self.check("main"), 1)
        self.assertEqual(self.check("user/other"), 1)
        self.assertEqual(self.check("user/owner/task"), 0)
        path = self.repo / "deployment.json"
        data = json.loads(path.read_bytes())
        data["coordination"]["agent_merge_allowed"] = True
        path.write_text(json.dumps(data))
        self.assertEqual(self.check("user/owner"), 1)
