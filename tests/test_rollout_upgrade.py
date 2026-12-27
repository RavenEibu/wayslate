import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import rollout_upgrade  # noqa: E402

# Rollouts only install the version of the kit they run from.
KIT_VERSION = rollout_upgrade.resolve_target_release(ROOT)["version"]


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )


def _init_git_repo(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-b", "main")
    _git(path, "config", "user.email", "test@example.invalid")
    _git(path, "config", "user.name", "Test User")


def _make_consumer_repo(
    path: Path,
    *,
    version: str = "0.12.0",
    commit: str = "01cd973939fe5d85b989630f13561fb7cd3d7ef4",
    managed_blob: tuple[str, str, str] | None = None,
) -> None:
    _init_git_repo(path)
    (path / "AI_BOOTSTRAP.md").write_text(f"# Bootstrap\n\nUses Wayslate {version}.\n", encoding="utf-8")
    (path / "context.md").write_text("# Context\n\nConsumer-owned memory.\n", encoding="utf-8")
    (path / "decisions.md").write_text("# Decisions\n\nD-001: Keep local rules.\n", encoding="utf-8")
    (path / "CONTEXT.toml").write_text(
        f"""version = 1

[framework]
name = "wayslate"
version = "{version}"
upstream_ref = "{commit[:7]}"
upstream_commit = "{commit}"
license_note = "Pre-release."

[[topics]]
id = "notes"
label = "Personal notes"
""",
        encoding="utf-8",
    )
    lock = {
        "version": 1,
        "framework": "wayslate",
        "framework_version": version,
        "upstream_repository": "example-org/wayslate",
        "upstream_branch": "main",
        "upstream_ref": commit[:7],
        "upstream_commit": commit,
        "license_status": "PRE_RELEASE",
        "adoption": {
            "status": "ADOPTED_PILOT",
            "adopted_on": "2026-12-17",
            "framework_version": version,
            "framework_ref": commit[:7],
        },
    }
    if managed_blob is not None:
        rel, content, recorded_sha = managed_blob
        dst = path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(content, encoding="utf-8")
        lock["blobs"] = [{"path": rel, "sha256": recorded_sha}]

    lock_path = path / "framework" / "upstream.lock.json"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    _git(path, "add", ".")
    _git(path, "commit", "-m", "initial consumer state")


def _make_registry(adoptions: list[dict], *, policy: dict | None = None) -> dict:
    return {
        "version": 1,
        "framework": "wayslate",
        "updated_at": "2026-12-18",
        "upstream": {
            "repository": "example-org/wayslate",
            "branch": "main",
            "latest_version": KIT_VERSION,
            "published_tag": "v" + KIT_VERSION,
            "published_at": "2025-01-01T00:00:00Z",
            "latest_commit": "abcdef1234567890abcdef1234567890abcdef12",
            "license": "APACHE-2.0",
        },
        "policy": policy or {
            "exclude_scopes": ["work", "corporate"],
            "exclude_patterns": ["^corp-", "secret-ops"],
            "default_merge_policy": "pr_only",
        },
        "adoptions": adoptions,
    }


@patch.object(rollout_upgrade, "verify_release_checkout", new=lambda *_: None)
class TestRolloutUpgrade(unittest.TestCase):
    def test_changelog_multi_version_jump_ordered(self):
        with tempfile.TemporaryDirectory() as tmp:
            cl = Path(tmp) / "CHANGELOG.md"
            cl.write_text(
                """# Changelog

## 0.15.0

- **Upgrade notes**
  - Run migration 0.15.

## 0.14.0

- **Upgrade notes**
  - Rebuild knowledge index.
  - Use --yes for unattended apply.

## 0.13.0

- Add fleet and team-status commands.

## 0.12.0

- Initial pilot release.
""",
                encoding="utf-8",
            )
            steps = rollout_upgrade.parse_changelog_upgrades(cl, "0.12.0", "0.14.0")
            self.assertEqual([s["version"] for s in steps], ["0.13.0", "0.14.0"])
            self.assertEqual(len(steps[1]["upgrade_notes"]), 2)
            self.assertIn("Rebuild knowledge index.", steps[1]["upgrade_notes"])
            self.assertTrue(steps[0]["highlights"])

    def test_the_upgrade_notes_of_the_real_changelog_reach_a_consumer(self):
        changelog = Path(__file__).resolve().parents[1] / "CHANGELOG.md"
        steps = {s["version"]: s for s in rollout_upgrade.parse_changelog_upgrades(changelog, "0.17.0", KIT_VERSION)}
        for version in ("0.18.0", "0.20.0", "0.21.0", "0.24.0", KIT_VERSION):  # one note on the heading's line, or a list below it
            section = changelog.read_text(encoding="utf-8").split(f"\n## {version}", 1)[1].split("\n## ", 1)[0]
            self.assertEqual(bool(steps[version]["upgrade_notes"]), "**Upgrade notes" in section, version)
        self.assertTrue(steps["0.18.0"]["upgrade_notes"][0].startswith("`core/AI_BOOTSTRAP.template.md`"))
        self.assertGreater(len(steps["0.24.0"]["upgrade_notes"]), 3)

    def test_allowlist_and_exclusions(self):
        policy = {
            "exclude_scopes": ["work"],
            "exclude_patterns": ["^corp-"],
            "default_merge_policy": "pr_only",
        }
        cases = [
            ({"repository_id": "a", "repository": "u/a", "status": "archived", "scope": "personal", "excluded": False, "merge_policy": "pr_only"}, False, "SKIPPED_INACTIVE"),
            ({"repository_id": "b", "repository": "u/b", "status": "paused", "scope": "personal", "excluded": False, "merge_policy": "pr_only"}, False, "SKIPPED_INACTIVE"),
            ({"repository_id": "c", "repository": "u/c", "status": "active", "scope": "team", "excluded": True, "merge_policy": "pr_only"}, False, "SKIPPED_EXCLUDED"),
            ({"repository_id": "d", "repository": "u/d", "status": "active", "scope": "work", "excluded": False, "merge_policy": "pr_only"}, False, "SKIPPED_EXCLUDED_SCOPE"),
            ({"repository_id": "corp-ctx", "repository": "u/corp-ctx", "status": "active", "scope": "personal", "excluded": False, "merge_policy": "pr_only"}, False, "SKIPPED_EXCLUDED_PATTERN"),
            ({"repository_id": "ok", "repository": "u/ok", "status": "active", "scope": "personal", "excluded": False, "merge_policy": "auto_merge"}, True, "ELIGIBLE"),
        ]
        for entry, expected_ok, expected_status in cases:
            ok, status, _ = rollout_upgrade.evaluate_eligibility(entry, policy)
            self.assertEqual((ok, status), (expected_ok, expected_status))

    def test_apply_preserves_consumer_content_and_flags_conflicts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Kit-managed file with local modification in consumer
            kit_file = ROOT / "core" / "CONVENTIONS.md"
            original_sha = hashlib.sha256(b"old-upstream-content").hexdigest()

            consumer_ok = root / "consumer-ok"
            _make_consumer_repo(consumer_ok, version="0.12.0")

            consumer_conflict = root / "consumer-conflict"
            _make_consumer_repo(
                consumer_conflict,
                version="0.12.0",
                managed_blob=("core/CONVENTIONS.md", "locally edited conventions\n", original_sha),
            )

            consumer_dirty = root / "consumer-dirty"
            _make_consumer_repo(consumer_dirty, version="0.12.0")
            (consumer_dirty / "context.md").write_text("uncommitted edit\n", encoding="utf-8")

            unlisted = root / "unlisted-repo"
            _make_consumer_repo(unlisted, version="0.12.0")

            reg_path = root / "adoptions.json"
            reg_data = _make_registry([
                {
                    "repository_id": "consumer-ok",
                    "repository": "example/consumer-ok",
                    "local_path": str(consumer_ok),
                    "default_branch": "main",
                    "status": "active",
                    "scope": "personal",
                    "excluded": False,
                    "merge_policy": "auto_merge",
                    "adopted_version": "0.12.0",
                },
                {
                    "repository_id": "consumer-conflict",
                    "repository": "example/consumer-conflict",
                    "local_path": str(consumer_conflict),
                    "default_branch": "main",
                    "status": "active",
                    "scope": "creative",
                    "excluded": False,
                    "merge_policy": "pr_only",
                    "adopted_version": "0.12.0",
                },
                {
                    "repository_id": "consumer-dirty",
                    "repository": "example/consumer-dirty",
                    "local_path": str(consumer_dirty),
                    "default_branch": "main",
                    "status": "active",
                    "scope": "personal",
                    "excluded": False,
                    "merge_policy": "pr_only",
                    "adopted_version": "0.12.0",
                },
            ])
            reg_path.write_text(json.dumps(reg_data, indent=2) + "\n", encoding="utf-8")

            report = rollout_upgrade.run_rollout(
                reg_path,
                kit_root=ROOT,
                target_version=KIT_VERSION,
                target_commit="abcdef1234567890abcdef1234567890abcdef12",
                dry_run=False,
                no_push=True,
                update_registry=True,
            )
            by_id = {r["repository_id"]: r for r in report["results"]}

            # consumer-ok updated cleanly on upgrade branch; consumer-owned files untouched
            self.assertEqual(by_id["consumer-ok"]["status"], "COMMITTED_LOCAL")
            self.assertEqual(by_id["consumer-ok"]["branch"], "wayslate/upgrade-" + KIT_VERSION)
            self.assertEqual((consumer_ok / "context.md").read_text(encoding="utf-8"), "# Context\n\nConsumer-owned memory.\n")
            self.assertEqual((consumer_ok / "decisions.md").read_text(encoding="utf-8"), "# Decisions\n\nD-001: Keep local rules.\n")
            updated_lock = json.loads((consumer_ok / "framework" / "upstream.lock.json").read_text(encoding="utf-8"))
            self.assertEqual(updated_lock["framework_version"], KIT_VERSION)
            self.assertIn(f'version = "{KIT_VERSION}"', (consumer_ok / "CONTEXT.toml").read_text(encoding="utf-8"))
            self.assertIn('id = "notes"', (consumer_ok / "CONTEXT.toml").read_text(encoding="utf-8"))

            # consumer-conflict failed closed: local edits preserved, status PENDING_CONFLICT, lock untouched
            self.assertEqual(by_id["consumer-conflict"]["status"], "PENDING_CONFLICT")
            self.assertTrue(by_id["consumer-conflict"]["conflicts"])
            self.assertEqual(
                (consumer_conflict / "core" / "CONVENTIONS.md").read_text(encoding="utf-8"),
                "locally edited conventions\n",
            )
            conflict_lock = json.loads((consumer_conflict / "framework" / "upstream.lock.json").read_text(encoding="utf-8"))
            self.assertEqual(conflict_lock["framework_version"], "0.12.0")
            self.assertTrue(kit_file.is_file())

            # consumer-dirty skipped untouched
            self.assertEqual(by_id["consumer-dirty"]["status"], "SKIPPED_DIRTY")

            # unlisted repo was never touched (still at 0.12.0 on main)
            unlisted_lock = json.loads((unlisted / "framework" / "upstream.lock.json").read_text(encoding="utf-8"))
            self.assertEqual(unlisted_lock["framework_version"], "0.12.0")

            # registry updated and still schema-valid; COMMITTED_LOCAL must NEVER advance adopted_version
            reloaded = json.loads(reg_path.read_text(encoding="utf-8"))
            rollout_upgrade.validate_registry(reloaded, kit_root=ROOT)
            ok_entry = next(e for e in reloaded["adoptions"] if e["repository_id"] == "consumer-ok")
            self.assertEqual(ok_entry["last_status"], "COMMITTED_LOCAL")
            self.assertEqual(ok_entry["adopted_version"], "0.12.0")

    def test_temp_clone_fallback_and_pending_no_clone(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Create a source repo and bare remote to simulate missing local clone
            src = root / "remote-src"
            _make_consumer_repo(src, version="0.12.0")
            bare = root / "remote.git"
            _git(root, "clone", "--bare", str(src), str(bare))

            reg_path = root / "adoptions.json"
            reg_data = _make_registry([
                {
                    "repository_id": "remote-only",
                    "repository": "example/remote-only",
                    "clone_url": str(bare),
                    "default_branch": "main",
                    "status": "active",
                    "scope": "personal",
                    "excluded": False,
                    "merge_policy": "pr_only",
                    "adopted_version": "0.12.0",
                },
                {
                    "repository_id": "unreachable-repo",
                    "repository": "example/unreachable-repo",
                    "clone_url": str(root / "does-not-exist.git"),
                    "default_branch": "main",
                    "status": "active",
                    "scope": "personal",
                    "excluded": False,
                    "merge_policy": "pr_only",
                    "adopted_version": "0.12.0",
                },
            ])
            reg_path.write_text(json.dumps(reg_data, indent=2) + "\n", encoding="utf-8")

            report = rollout_upgrade.run_rollout(
                reg_path,
                kit_root=ROOT,
                target_version=KIT_VERSION,
                target_commit="abcdef1234567890abcdef1234567890abcdef12",
                dry_run=True,
            )
            by_id = {r["repository_id"]: r for r in report["results"]}
            self.assertEqual(by_id["remote-only"]["status"], "WOULD_OPEN_PR")
            self.assertTrue(by_id["remote-only"]["used_temp_clone"])
            self.assertEqual(by_id["remote-only"]["previous_version"], "0.12.0")
            self.assertEqual(by_id["unreachable-repo"]["status"], "PENDING_NO_CLONE")

    def test_markdown_report_contains_required_columns(self):
        report = {
            "dry_run": True,
            "registry": "/tmp/adoptions.json",
            "target": {"version": "0.14.0", "ref": "abcdef1", "commit": "abcdef1234567"},
            "results": [
                {
                    "repository_id": "demo",
                    "previous_version": "0.12.0",
                    "target_version": "0.14.0",
                    "merge_policy": "pr_only",
                    "status": "WOULD_OPEN_PR",
                    "pr": "",
                    "pending": ["Review README.md"],
                    "upgrade_notes": [{"version": "0.14.0", "upgrade_notes": ["Rebuild index."], "highlights": []}],
                }
            ],
        }
        md = rollout_upgrade.format_markdown_report(report)
        self.assertIn("| Repo | Previous | Target | Merge Policy | Status / PR | Pending / Conflicts |", md)
        self.assertIn("`demo`", md)
        self.assertIn("Rebuild index.", md)

    def test_passive_workspace_update_check_detects_older_and_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old_repo = root / "old-consumer"
            _make_consumer_repo(old_repo, version="0.12.0")
            info_old = rollout_upgrade.check_workspace_update(old_repo, kit_root=ROOT, online=False)
            self.assertEqual(info_old["status"], "UPDATE_AVAILABLE")
            self.assertTrue(info_old["update_available"])
            self.assertIn("notice", info_old)

            current_ver = rollout_upgrade.resolve_target_release(ROOT)["version"]
            new_repo = root / "current-consumer"
            _make_consumer_repo(new_repo, version=current_ver)
            info_new = rollout_upgrade.check_workspace_update(new_repo, kit_root=ROOT, online=False)
            self.assertEqual(info_new["status"], "UP_TO_DATE")
            self.assertFalse(info_new["update_available"])

            empty_repo = root / "no-lock"
            empty_repo.mkdir()
            info_none = rollout_upgrade.check_workspace_update(empty_repo, kit_root=ROOT, online=False)
            self.assertEqual(info_none["status"], "NO_FRAMEWORK_LOCK")
            self.assertFalse(info_none["update_available"])


if __name__ == "__main__":
    unittest.main()


class RestrictedScopeTests(unittest.TestCase):
    def test_work_requires_separate_internal_import(self):
        for scope in ("work", "work-team", "work-private-seat", "corporate"):
            self.assertFalse(rollout_upgrade.evaluate_eligibility(
                {"scope": scope, "status": "active", "excluded": False}, {})[0])

    def test_remove_retired_development_pointer(self):
        old = {"framework": "wayslate", "development_repository": "example-org/retired-workspace"}
        new = rollout_upgrade._update_lock_data(old, target=dict(
            version="1.0.0", ref="v1.0.0", commit="a"*40, license=""), today="2026-01-01")
        self.assertNotIn("development_repository", new)
        self.assertEqual(new["upstream_repository"], "RavenEibu/wayslate")


class EmbeddedKitPaths(unittest.TestCase):
    def test_preview_and_apply_use_the_distributed_kit_layout(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            kit, repo = root / "kit", root / "consumer"
            paths = {"core/AUTHORITY.md": "core/AUTHORITY.md",
                     "templates/task-context.md": "templates/task-context.md",
                     "SKILLS_INDEX.md": "SKILLS_INDEX.md",
                     "skills/example/SKILL.md": "modules/team/skills/example/SKILL.md"}
            blobs = []
            for name, src in paths.items():
                rel = "framework/" + name
                for file, content in ((kit / src, b"new"), (repo / rel, b"old")):
                    file.parent.mkdir(parents=True, exist_ok=True)
                    file.write_bytes(content)
                blobs.append({"path": rel, "sha256": hashlib.sha256(b"old").hexdigest()})
            for preview in (True, False):
                updates, conflicts = rollout_upgrade._check_managed_surfaces(
                    repo, {"blobs": blobs}, kit, dry_run=preview)
                self.assertEqual(conflicts, [])
                self.assertCountEqual(updates, [item["path"] for item in blobs])
                for item in blobs:
                    data = (repo / item["path"]).read_bytes()
                    self.assertEqual(data, b"old" if preview else b"new")
                    self.assertEqual(hashlib.sha256(data).hexdigest(), item["sha256"])


@patch.object(rollout_upgrade, "verify_release_checkout", new=lambda *_: None)
class Wave5RolloutAndLockSafetyTests(unittest.TestCase):
    def test_prerelease_semver_sorts_numeric_identifiers_correctly(self):
        ordered = [
            "0.20.0-alpha.1",
            "0.20.0-alpha.2",
            "0.20.0-alpha.10",
            "0.20.0-rc.1",
            "0.20.0-rc.2",
            "0.20.0-rc.10",
            "0.20.0",
        ]
        parsed = [rollout_upgrade.parse_semver(v) for v in ordered]
        self.assertTrue(all(p is not None for p in parsed))
        self.assertEqual(parsed, sorted(parsed))
        self.assertLess(
            rollout_upgrade.parse_semver("0.20.0-rc.2"),
            rollout_upgrade.parse_semver("0.20.0-rc.10"),
        )
        self.assertLess(
            rollout_upgrade.parse_semver("0.20.0-1"),
            rollout_upgrade.parse_semver("0.20.0-alpha"),
        )

    def test_no_push_temp_clone_with_update_registry_rejected_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "remote-src"
            _make_consumer_repo(src, version="0.12.0")
            bare = root / "remote.git"
            _git(root, "clone", "--bare", str(src), str(bare))

            reg_path = root / "adoptions.json"
            reg_data = _make_registry([
                {
                    "repository_id": "remote-only",
                    "repository": "example/remote-only",
                    "clone_url": str(bare),
                    "default_branch": "main",
                    "status": "active",
                    "scope": "personal",
                    "excluded": False,
                    "merge_policy": "pr_only",
                    "adopted_version": "0.12.0",
                }
            ])
            original_text = json.dumps(reg_data, indent=2) + "\n"
            reg_path.write_text(original_text, encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "temporary clones"):
                rollout_upgrade.run_rollout(
                    reg_path,
                    kit_root=ROOT,
                    target_version=KIT_VERSION,
                    target_commit="abcdef1234567890abcdef1234567890abcdef12",
                    dry_run=False,
                    no_push=True,
                    update_registry=True,
                )
            self.assertEqual(reg_path.read_text(encoding="utf-8"), original_text)

    def test_dry_run_checks_out_default_branch_for_planning_and_restores_current_branch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "consumer"
            _make_consumer_repo(repo, version="0.12.0")
            # Create a feature branch that already claims 0.14.0 while main is still 0.12.0
            _git(repo, "checkout", "-b", "feat/work-in-progress")
            lock_path = repo / "framework" / "upstream.lock.json"
            lock_data = json.loads(lock_path.read_text(encoding="utf-8"))
            lock_data["framework_version"] = KIT_VERSION
            lock_path.write_text(json.dumps(lock_data, indent=2) + "\n", encoding="utf-8")
            _git(repo, "add", "framework/upstream.lock.json")
            _git(repo, "commit", "-m", "feature branch edits lock")

            reg_path = root / "adoptions.json"
            reg_path.write_text(
                json.dumps(_make_registry([{
                    "repository_id": "consumer",
                    "repository": "example/consumer",
                    "local_path": str(repo),
                    "default_branch": "main",
                    "status": "active",
                    "scope": "personal",
                    "excluded": False,
                    "merge_policy": "pr_only",
                    "adopted_version": "0.12.0",
                }]), indent=2) + "\n",
                encoding="utf-8",
            )

            report = rollout_upgrade.run_rollout(
                reg_path,
                kit_root=ROOT,
                target_version=KIT_VERSION,
                target_commit="abcdef1234567890abcdef1234567890abcdef12",
                dry_run=True,
            )
            row = report["results"][0]
            # Must have planned against `main` (0.12.0), NOT the feature branch (0.14.0)
            self.assertEqual(row["previous_version"], "0.12.0")
            self.assertEqual(row["status"], "WOULD_OPEN_PR")
            # Current branch must be preserved after --dry-run
            current = subprocess.run(
                ["git", "-C", str(repo), "symbolic-ref", "--short", "HEAD"],
                check=True, capture_output=True, text=True,
            ).stdout.strip()
            self.assertEqual(current, "feat/work-in-progress")

    def test_missing_kit_source_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "consumer"
            _make_consumer_repo(
                repo,
                version="0.12.0",
                managed_blob=("core/DOES_NOT_EXIST_IN_KIT.md", "content\n", hashlib.sha256(b"content\n").hexdigest()),
            )
            reg_path = root / "adoptions.json"
            reg_path.write_text(
                json.dumps(_make_registry([{
                    "repository_id": "consumer",
                    "repository": "example/consumer",
                    "local_path": str(repo),
                    "default_branch": "main",
                    "status": "active",
                    "scope": "personal",
                    "excluded": False,
                    "merge_policy": "auto_merge",
                    "adopted_version": "0.12.0",
                }]), indent=2) + "\n",
                encoding="utf-8",
            )
            report = rollout_upgrade.run_rollout(
                reg_path,
                kit_root=ROOT,
                target_version=KIT_VERSION,
                target_commit="abcdef1234567890abcdef1234567890abcdef12",
                dry_run=False,
                no_push=True,
            )
            row = report["results"][0]
            self.assertEqual(row["status"], "PENDING_CONFLICT")
            self.assertTrue(any("source missing" in c for c in row["conflicts"]))
            self.assertTrue(rollout_upgrade.has_failures(report))

    def test_cli_rollout_returns_nonzero_on_failure(self):
        from tests._env import isolated_env

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            env = isolated_env(base)
            reg_path = base / "adoptions.json"
            reg_path.write_text(
                json.dumps(_make_registry([{
                    "repository_id": "missing-repo",
                    "repository": "example/missing-repo",
                    "clone_url": str(base / "nonexistent.git"),
                    "default_branch": "main",
                    "status": "active",
                    "scope": "personal",
                    "excluded": False,
                    "merge_policy": "pr_only",
                    "adopted_version": "0.12.0",
                }]), indent=2) + "\n",
                encoding="utf-8",
            )
            proc = subprocess.run(
                [sys.executable, "-m", "tools.wayslate", "rollout", "--registry", str(reg_path), "--dry-run", "--json"],
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["results"][0]["status"], "PENDING_NO_CLONE")

    def test_anonymized_0_18_0_consumer_lockfile_backward_compat_and_unknown_fields_preserved(self):
        import context_doctor
        import upstream_lock
        from wayslate.contracts import validate

        fixture_path = ROOT / "tests" / "framework" / "fixtures" / "consumer_0_18_0_upstream.lock.json"
        fixture_data = json.loads(fixture_path.read_text(encoding="utf-8"))
        # True 0.18.0 consumer lockfile: no `source` field, real `framework/core/...` paths
        for blob in fixture_data["blobs"]:
            self.assertNotIn("source", blob)
            self.assertTrue(blob["path"].startswith("framework/core/"))
        validate("upstream-lock", fixture_data)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "consumer-018"
            _init_git_repo(repo)
            for rel, kit_rel in (
                ("framework/core/AUTHORITY.md", "core/AUTHORITY.md"),
                ("framework/core/CONVENTIONS.md", "core/CONVENTIONS.md"),
            ):
                dst = repo / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                content = (ROOT / kit_rel).read_bytes()
                dst.write_bytes(content)
            for idx, kit_rel in enumerate(("core/AUTHORITY.md", "core/CONVENTIONS.md")):
                fixture_data["blobs"][idx]["sha256"] = hashlib.sha256((ROOT / kit_rel).read_bytes()).hexdigest()
            lock_path = repo / "framework" / "upstream.lock.json"
            lock_path.parent.mkdir(parents=True, exist_ok=True)
            lock_path.write_text(json.dumps(fixture_data, indent=2) + "\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "0.18.0 consumer baseline")

            # Doctor validates canonical 0.18.0 lockfile cleanly
            self.assertEqual(context_doctor.diagnose(repo), [])

            # Rollout upgrades cleanly while preserving unknown consumer fields
            reg_path = root / "adoptions.json"
            reg_path.write_text(
                json.dumps(_make_registry([{
                    "repository_id": "consumer-018",
                    "repository": "example/consumer-018",
                    "local_path": str(repo),
                    "default_branch": "main",
                    "status": "active",
                    "scope": "personal",
                    "excluded": False,
                    "merge_policy": "pr_only",
                    "adopted_version": "0.18.0",
                }]), indent=2) + "\n",
                encoding="utf-8",
            )
            report = rollout_upgrade.run_rollout(
                reg_path,
                kit_root=ROOT,
                target_version=KIT_VERSION,
                target_commit="abcdef1234567890abcdef1234567890abcdef12",
                dry_run=False,
                no_push=True,
            )
            self.assertEqual(report["results"][0]["status"], "COMMITTED_LOCAL")
            self.assertEqual(report["results"][0]["conflicts"], [])
            loaded = upstream_lock.load_lock(repo, check_files=True)
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.data["framework_version"], KIT_VERSION)
            self.assertEqual(loaded.data["custom_consumer_metadata"], fixture_data["custom_consumer_metadata"])
            self.assertEqual(loaded.data["adoption"]["consumer_note"], "anonymized 0.18.0 pilot baseline")
            self.assertEqual(loaded.data["blobs"][0]["managed_by"], "wayslate-init")

    def test_legacy_onboarding_lockfile_and_duplicate_lock_conflict(self):
        import context_doctor
        import upstream_lock

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "legacy-onboarded"
            _init_git_repo(repo)
            (repo / "tasks").mkdir()
            template_bytes = (ROOT / "templates" / "task-context.md").read_bytes()
            (repo / "tasks" / "task-context.md").write_bytes(template_bytes)
            legacy_lock = {
                "version": 1,
                "generation": "0.18.0",
                "blobs": [{"path": "templates/task-context.md", "sha256": hashlib.sha256(template_bytes).hexdigest()}],
            }
            (repo / "upstream.lock").write_text(json.dumps(legacy_lock, indent=2) + "\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "legacy onboarding")

            # Doctor and rollout both read legacy offline upstream.lock without false missing-file errors
            self.assertEqual(context_doctor.diagnose(repo), [])
            updates, conflicts = rollout_upgrade._check_managed_surfaces(repo, legacy_lock, ROOT, dry_run=True)
            self.assertEqual(conflicts, [])
            self.assertEqual(updates, [])

            # Creating a conflicting canonical lockfile triggers duplicate lockfile conflict detection
            canonical = repo / "framework" / "upstream.lock.json"
            canonical.parent.mkdir(parents=True, exist_ok=True)
            canonical.write_text(json.dumps({"version": 1, "framework_version": "0.17.0"}) + "\n", encoding="utf-8")
            with self.assertRaises(upstream_lock.UpstreamLockConflictError):
                upstream_lock.load_lock(repo)
            doctor_ids = {f["id"] for f in context_doctor.diagnose(repo)}
            self.assertIn("BROKEN_UPSTREAM_LOCK", doctor_ids)
            info = rollout_upgrade.check_workspace_update(repo, kit_root=ROOT, online=False)
            self.assertEqual(info["status"], "LOCK_CONFLICT")

    def test_genealogy_legacy_commit_identical_duplicates_and_short_target_commit(self):
        import context_doctor
        import upstream_lock

        old_sha = "a" * 40
        new_sha = "abcdef1234567890abcdef1234567890abcdef12"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "consumer-genealogy"
            _init_git_repo(repo)
            lock = {
                "version": 1,
                "framework": "wayslate",
                "framework_version": "0.12.0",
                "commit": old_sha,
                "upstream_commit": old_sha,
                "genealogy": [old_sha],
                "upstream_ref": old_sha[:7],
                "notes": None,
            }
            # Identical duplicate lockfiles in both canonical and root paths
            (repo / "framework").mkdir(parents=True)
            lock_json = json.dumps(lock, indent=2) + "\n"
            (repo / "framework" / "upstream.lock.json").write_text(lock_json, encoding="utf-8")
            (repo / "upstream.lock.json").write_text(lock_json, encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "genealogy + identical duplicates")

            reg_path = root / "adoptions.json"
            reg_path.write_text(
                json.dumps(_make_registry([{
                    "repository_id": "consumer-genealogy",
                    "repository": "example/consumer-genealogy",
                    "local_path": str(repo),
                    "default_branch": "main",
                    "status": "active",
                    "scope": "personal",
                    "excluded": False,
                    "merge_policy": "pr_only",
                    "adopted_version": "0.12.0",
                }]), indent=2) + "\n",
                encoding="utf-8",
            )
            report = rollout_upgrade.run_rollout(
                reg_path,
                kit_root=ROOT,
                target_version=KIT_VERSION,
                target_commit=new_sha,
                dry_run=False,
                no_push=True,
            )
            self.assertEqual(report["results"][0]["status"], "COMMITTED_LOCAL")
            self.assertEqual(context_doctor.diagnose(repo), [])
            loaded = upstream_lock.load_lock(repo, check_files=True)
            self.assertEqual(loaded.data["commit"], new_sha)
            self.assertEqual(loaded.data["upstream_commit"], new_sha)
            self.assertEqual(loaded.data["genealogy"], [old_sha, new_sha])
            # Both identical duplicates updated in sync
            self.assertEqual(
                json.loads((repo / "framework" / "upstream.lock.json").read_text(encoding="utf-8")),
                json.loads((repo / "upstream.lock.json").read_text(encoding="utf-8")),
            )

            # Short --target-commit accepted and expanded when present in kit git repo
            head_short = subprocess.run(
                ["git", "-C", str(ROOT), "rev-parse", "--short=7", "HEAD"],
                check=True, capture_output=True, text=True,
            ).stdout.strip()
            resolved = rollout_upgrade.resolve_target_release(ROOT, version="0.18.0", commit=head_short)
            self.assertEqual(len(resolved["commit"]), 40)
            self.assertTrue(resolved["commit"].startswith(head_short))
            # Synthetic 7-char commit also accepted cleanly
            synth = rollout_upgrade.resolve_target_release(ROOT, version="0.18.0", commit="1234abc")
            self.assertEqual(synth["commit"], "1234abc")
            with self.assertRaises(ValueError):
                rollout_upgrade.resolve_target_release(ROOT, version="0.18.0", commit="not-a-sha!")

    def test_onboarded_repo_edited_task_context_passes_doctor_check_and_reaches_up_to_date(self):
        import context_doctor
        import onboarding
        from tests._env import isolated_env

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            env = isolated_env(base)
            repo = base / "onboarded"
            _init_git_repo(repo)
            vals = dict(
                project="demo", user_id="sam", language="en", mode="INDIVIDUAL_WORK",
                source="docs", methodology="incremental", verification="tests",
                collaboration="review", specialist="editor", calibration="concise",
                generation="0.12.0",
            )
            onboarding.scaffold(repo, vals)
            # User edits starter tasks/task-context.md
            (repo / "tasks" / "task-context.md").write_text("# My active task notes\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "onboarded + user edited task-context")

            # Doctor and wayslate check must both exit 0 (no ERROR on user-editable blob)
            findings = context_doctor.diagnose(repo)
            self.assertFalse(any(f["severity"] == "ERROR" for f in findings), findings)
            check_proc = subprocess.run(
                [sys.executable, "-m", "tools.wayslate", "check", str(repo)],
                cwd=ROOT, env=env, capture_output=True, text=True, check=False,
            )
            self.assertEqual(check_proc.returncode, 0, check_proc.stdout + check_proc.stderr)

            # Rollout upgrades generation lock without clobbering edited task-context.md
            reg_path = base / "adoptions.json"
            reg_path.write_text(
                json.dumps(_make_registry([{
                    "repository_id": "onboarded",
                    "repository": "example/onboarded",
                    "local_path": str(repo),
                    "default_branch": "main",
                    "status": "active",
                    "scope": "personal",
                    "excluded": False,
                    "merge_policy": "pr_only",
                    "adopted_version": "0.12.0",
                }]), indent=2) + "\n",
                encoding="utf-8",
            )
            target_sha = "abcdef1234567890abcdef1234567890abcdef12"
            r1 = rollout_upgrade.run_rollout(
                reg_path, kit_root=ROOT, target_version=KIT_VERSION, target_commit=target_sha,
                dry_run=False, no_push=True,
            )
            self.assertEqual(r1["results"][0]["status"], "COMMITTED_LOCAL")
            self.assertEqual((repo / "tasks" / "task-context.md").read_text(encoding="utf-8"), "# My active task notes\n")

            # Merge upgrade into main, then re-run rollout -> must reach UP_TO_DATE cleanly (not PENDING_COMMIT_ERROR)
            _git(repo, "checkout", "main")
            _git(repo, "merge", "--ff-only", "wayslate/upgrade-" + KIT_VERSION)
            r2 = rollout_upgrade.run_rollout(
                reg_path, kit_root=ROOT, target_version=KIT_VERSION, target_commit=target_sha,
                dry_run=False, no_push=True,
            )
            self.assertEqual(r2["results"][0]["status"], "UP_TO_DATE")
            self.assertEqual(r2["results"][0]["pending"], [])

    def test_failing_post_checkout_hook_and_origin_only_default_branch_in_dry_run(self):
        import os

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "remote-src"
            _make_consumer_repo(src, version="0.12.0")
            bare = root / "remote.git"
            _git(root, "clone", "--bare", str(src), str(bare))

            # Clone onto a feature branch and delete local main so only origin/main exists
            repo = root / "consumer-hook"
            _git(root, "clone", str(bare), str(repo))
            _git(repo, "config", "user.email", "test@example.invalid")
            _git(repo, "config", "user.name", "Test User")
            _git(repo, "checkout", "-b", "feat/local-work")
            _git(repo, "branch", "-D", "main")

            # Install a failing post-checkout hook
            hook = repo / ".git" / "hooks" / "post-checkout"
            hook.write_text("#!/bin/sh\necho hook failed >&2\nexit 1\n", encoding="utf-8")
            os.chmod(hook, 0o755)

            reg_path = root / "adoptions.json"
            reg_path.write_text(
                json.dumps(_make_registry([{
                    "repository_id": "consumer-hook",
                    "repository": "example/consumer-hook",
                    "local_path": str(repo),
                    # default_branch intentionally omitted to test origin/HEAD resolution
                    "status": "active",
                    "scope": "personal",
                    "excluded": False,
                    "merge_policy": "pr_only",
                    "adopted_version": "0.12.0",
                }]), indent=2) + "\n",
                encoding="utf-8",
            )
            report = rollout_upgrade.run_rollout(
                reg_path, kit_root=ROOT, target_version=KIT_VERSION,
                target_commit="d" * 40, dry_run=True,
            )
            self.assertEqual(report["results"][0]["status"], "WOULD_OPEN_PR")
            # Restored to feat/local-work and no local main branch was created during --dry-run
            cur = subprocess.run(["git", "-C", str(repo), "symbolic-ref", "--short", "HEAD"],
                                 check=True, capture_output=True, text=True).stdout.strip()
            self.assertEqual(cur, "feat/local-work")
            branches = subprocess.run(["git", "-C", str(repo), "branch", "--list", "main"],
                                      check=True, capture_output=True, text=True).stdout.strip()
            self.assertEqual(branches, "")

    def test_no_lock_never_false_up_to_date_and_upgrade_branch_refused_and_conflict_restores_branch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. Repo with NO lockfile but registry claims adopted_version == target_version -> PENDING_NO_LOCK
            nolock = root / "nolock"
            _init_git_repo(nolock)
            (nolock / "README.md").write_text("# No lock\n", encoding="utf-8")
            _git(nolock, "add", ".")
            _git(nolock, "commit", "-m", "init")

            # 2. Repo currently checked out on wayslate/upgrade-0.13.0 -> refused cleanly
            on_upgrade = root / "on-upgrade"
            _make_consumer_repo(on_upgrade, version="0.12.0")
            _git(on_upgrade, "checkout", "-b", "wayslate/upgrade-0.13.0")

            # 3. Repo on feat/other with a managed conflict -> PENDING_CONFLICT and restores feat/other (S6)
            conflict_repo = root / "conflict-restore"
            _make_consumer_repo(
                conflict_repo,
                version="0.12.0",
                managed_blob=("core/CONVENTIONS.md", "edited\n", hashlib.sha256(b"orig").hexdigest()),
            )
            _git(conflict_repo, "checkout", "-b", "feat/other")

            reg_path = root / "adoptions.json"
            reg_path.write_text(
                json.dumps(_make_registry([
                    {
                        "repository_id": "nolock",
                        "repository": "example/nolock",
                        "local_path": str(nolock),
                        "status": "active",
                        "scope": "personal",
                        "excluded": False,
                        "merge_policy": "pr_only",
                        "adopted_version": KIT_VERSION,
                    },
                    {
                        "repository_id": "on-upgrade",
                        "repository": "example/on-upgrade",
                        "local_path": str(on_upgrade),
                        "status": "active",
                        "scope": "personal",
                        "excluded": False,
                        "merge_policy": "pr_only",
                        "adopted_version": "0.12.0",
                    },
                    {
                        "repository_id": "conflict-restore",
                        "repository": "example/conflict-restore",
                        "local_path": str(conflict_repo),
                        "default_branch": "main",
                        "status": "active",
                        "scope": "personal",
                        "excluded": False,
                        "merge_policy": "pr_only",
                        "adopted_version": "0.12.0",
                    },
                ]), indent=2) + "\n",
                encoding="utf-8",
            )
            report = rollout_upgrade.run_rollout(
                reg_path, kit_root=ROOT, target_version=KIT_VERSION,
                target_commit="abcdef1234567890abcdef1234567890abcdef12", dry_run=False, no_push=True,
            )
            by_id = {r["repository_id"]: r for r in report["results"]}
            self.assertEqual(by_id["nolock"]["status"], "PENDING_NO_LOCK")
            self.assertEqual(by_id["on-upgrade"]["status"], "PENDING_BRANCH_ERROR")
            self.assertEqual(by_id["conflict-restore"]["status"], "PENDING_CONFLICT")
            cur = subprocess.run(["git", "-C", str(conflict_repo), "symbolic-ref", "--short", "HEAD"],
                                 check=True, capture_output=True, text=True).stdout.strip()
            self.assertEqual(cur, "feat/other")

    def test_fleet_isolation_unknown_future_lock_warn_and_standalone_main_error(self):
        import context_doctor
        import io
        from contextlib import redirect_stderr
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Newer lock version -> WARN (not ERROR) in doctor
            future_repo = root / "future-lock"
            future_repo.mkdir()
            (future_repo / "framework").mkdir()
            (future_repo / "framework" / "upstream.lock.json").write_text(
                json.dumps({"version": 2, "framework_version": "1.0.0", "upstream_commit": None}) + "\n",
                encoding="utf-8",
            )
            findings = context_doctor.diagnose(future_repo)
            self.assertEqual([f["id"] for f in findings], ["UPSTREAM_LOCK_VERSION"])
            self.assertEqual(findings[0]["severity"], "WARN")

            # Per-repo exception isolation in run_rollout
            repo_a = root / "repo-a"
            repo_b = root / "repo-b"
            _make_consumer_repo(repo_a, version="0.12.0")
            _make_consumer_repo(repo_b, version="0.12.0")
            reg_path = root / "adoptions.json"
            reg_path.write_text(
                json.dumps(_make_registry([
                    {
                        "repository_id": "repo-a",
                        "repository": "example/repo-a",
                        "local_path": str(repo_a),
                        "default_branch": "main",
                        "status": "active",
                        "scope": "personal",
                        "excluded": False,
                        "merge_policy": "pr_only",
                        "adopted_version": "0.12.0",
                    },
                    {
                        "repository_id": "repo-b",
                        "repository": "example/repo-b",
                        "local_path": str(repo_b),
                        "default_branch": "main",
                        "status": "active",
                        "scope": "personal",
                        "excluded": False,
                        "merge_policy": "pr_only",
                        "adopted_version": "0.12.0",
                    },
                ]), indent=2) + "\n",
                encoding="utf-8",
            )
            real_proc = rollout_upgrade._process_checkout

            def flaky(entry, *args, **kwargs):
                if entry["repository_id"] == "repo-a":
                    raise OSError("simulated disk error")
                return real_proc(entry, *args, **kwargs)

            with patch.object(rollout_upgrade, "_process_checkout", side_effect=flaky):
                report = rollout_upgrade.run_rollout(
                    reg_path, kit_root=ROOT, target_version=KIT_VERSION,
                    target_commit="f" * 40, dry_run=True,
                )
            by_id = {r["repository_id"]: r for r in report["results"]}
            self.assertEqual(by_id["repo-a"]["status"], "PENDING_ERROR")
            self.assertEqual(by_id["repo-b"]["status"], "WOULD_OPEN_PR")

            # Standalone rollout_upgrade.main() catches ValueError cleanly without traceback
            err_buf = io.StringIO()
            with redirect_stderr(err_buf):
                rc = rollout_upgrade.main(["--registry", str(reg_path), "--target-version", "not-semver"])
            self.assertEqual(rc, 1)
            self.assertIn("invalid or missing target version", err_buf.getvalue())
