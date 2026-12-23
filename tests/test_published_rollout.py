"""An offline registry is an input to release selection, never an output of it."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_zipapp
import rollout_upgrade as rollout
from wayslate._version import __version__


def registry():
    return {"version": 1, "framework": "wayslate", "updated_at": "2025-01-01", "adoptions": [],
            "upstream": {"repository": "example/wayslate", "branch": "main", "latest_version": __version__,
                         "latest_commit": "b" * 40, "published_tag": f"v{__version__}",
                         "published_at": "2025-01-01T00:00:00Z"}}


class PublishedRolloutTests(unittest.TestCase):
    def test_unpublished_target_cannot_open_consumer_or_write_registry(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "registry.json"
            for field, value in (("published_at", None), ("published_at", "2099-01-01T00:00:00Z"),
                                 ("published_at", "2025-14-31T00:00:00Z"), ("published_tag", "v0.0.1"),
                                 ("latest_version", "0.0.1"), ("latest_commit", "b" * 7),
                                 ("latest_commit", "c" * 40)):
                with self.subTest(field=field, value=value):
                    data = registry()
                    data["adoptions"].append({"repository_id": "demo", "repository": "example/demo",
                        "default_branch": "main", "status": "active", "scope": "personal", "excluded": False,
                        "merge_policy": "pr_only", "adopted_version": "0.1.0"})
                    if value is None:
                        del data["upstream"][field]
                    else:
                        data["upstream"][field] = value
                    path.write_text(json.dumps(data), encoding="utf-8")
                    before = path.read_bytes()
                    with patch.object(rollout, "resolve_local_path") as process, self.assertRaisesRegex(
                            ValueError, "published release"):
                        rollout.run_rollout(path, kit_root=ROOT, target_commit="b" * 40,
                                            update_registry=True, no_push=True, no_clone=True)
                    process.assert_not_called()
                    self.assertEqual(before, path.read_bytes())

    def test_checkout_needs_a_clean_matching_tag_and_head(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            env = isolated_env(root)
            repo = root / "repo"
            repo.mkdir()

            def git(*args):
                return subprocess.check_output(["git", *args], cwd=repo, env=env, text=True).strip()

            git("init", "-q")
            git("commit", "--allow-empty", "-qm", "fixture")
            sha = git("rev-parse", "HEAD")
            with self.assertRaisesRegex(ValueError, "refs/tags"):
                rollout.verify_release_checkout(repo, "v1.0.0", sha)
            git("tag", "-a", "v1.0.0", "-m", "fixture")
            rollout.verify_release_checkout(repo, "v1.0.0", sha)
            (repo / "extra.txt").write_text("changed", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "clean"):
                rollout.verify_release_checkout(repo, "v1.0.0", sha)
            git("add", "extra.txt")
            git("commit", "-qm", "ahead")
            with self.assertRaisesRegex(ValueError, "HEAD"):
                rollout.verify_release_checkout(repo, "v1.0.0", sha)
            with self.assertRaisesRegex(ValueError, "refs/tags"):
                rollout.verify_release_checkout(repo, "v1.0.0", git("rev-parse", "HEAD"))

    def test_portable_uses_reviewed_pin_and_keeps_preview_available(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            env = isolated_env(root)
            app = build_zipapp.build_zipapp(root / "wayslate.pyz")
            path = root / "registry.json"

            def run(*flags):
                return subprocess.run([sys.executable, "-I", str(app), "rollout", "--registry", str(path),
                                       "--no-clone", "--no-push", "--update-registry", "--json", *flags],
                                      env=env, cwd=root, capture_output=True, text=True, timeout=45)

            data = registry()
            path.write_text(json.dumps(data), encoding="utf-8")
            result = run()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["target"]["commit"], "b" * 40)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["upstream"], data["upstream"])
            del data["upstream"]["published_tag"]
            path.write_text(json.dumps(data), encoding="utf-8")
            before = path.read_bytes()
            self.assertEqual(run("--dry-run").returncode, 0)
            self.assertNotEqual(run("--target-commit", "b" * 40).returncode, 0)
            self.assertEqual(path.read_bytes(), before)

    def test_online_discovery_ignores_development_and_draft_versions(self):
        for changes, expected in (({}, "1.2.3"), ({"draft": True}, None), ({"prerelease": True}, None),
                                  ({"published_at": None}, None), ({"tag_name": "main"}, None)):
            data = {"tag_name": "v1.2.3", "draft": False, "prerelease": False,
                    "published_at": "2025-01-01T00:00:00Z", **changes}
            with patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(data).encode())) as get:
                self.assertEqual(rollout.fetch_upstream_version(), expected)
                self.assertTrue(get.call_args.args[0].full_url.endswith("/releases/latest"))
