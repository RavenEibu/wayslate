import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from modules.team import git_coordination as team


def receipt(**values):
    return team.make_receipt(**{
        "user_id": "member-1", "epoch": 0, "updated_at": "2026-01-01T00:00:00Z",
        "active_task": "", "branch": "user/member-1", **values,
    })


class ReceiptTests(unittest.TestCase):
    def test_exact_digest_and_two_scope_checkpoint(self):
        scopes = team.learning_checkpoint(domain=["ref:résumé"], framework=["ref:procedure"])
        value = receipt(learning_scopes=scopes)
        digest = value.pop("content_sha256")
        expected = hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                             ensure_ascii=False).encode("utf-8")).hexdigest()
        self.assertEqual(expected, digest)
        self.assertEqual({"auto_accept": False, "candidate_refs": ["ref:résumé"]}, scopes["domain"])
        self.assertIs(scopes["framework"]["auto_accept"], False)

    def test_epoch_progression_and_retry(self):
        initial = receipt(epoch=9)
        team.validate_receipt(dict(initial), previous=initial)
        self.assertEqual(10, receipt(epoch=10, previous=initial)["epoch"])
        for epoch in (0, 9):
            with self.subTest(epoch=epoch), self.assertRaisesRegex(ValueError, "higher epoch"):
                receipt(epoch=epoch, active_task="ref:task", previous=initial)

    def test_nested_self_reference_and_tampering(self):
        commit = "a" * 40
        value = receipt(learning_scopes=team.learning_checkpoint(domain=[f"git:{commit.upper()}"]))
        with self.assertRaisesRegex(ValueError, "containing commit"):
            team.validate_receipt(value, containing_commit=commit)
        value["active_task"] = "changed"
        with self.assertRaisesRegex(ValueError, "content_sha256"):
            team.validate_receipt(value)

    def test_invalid_types_scopes_and_dates(self):
        for settings in ({"epoch": True}, {"epoch": -1}, {"branch": ""},
                         {"updated_at": "2026-01-01T00:00:00"},
                         {"updated_at": "2026-02-30T00:00:00Z"},
                         {"learning_scopes": {"domain": {"auto_accept": True}}},
                         {"learning_scopes": {"other": {"auto_accept": False}}},
                         {"learning_scopes": {"framework": {"auto_accept": False, "candidate_refs": ["x", "x"]}}}):
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                receipt(**settings)


@unittest.skipUnless(shutil.which("git"), "Git is required")
class BranchDriftTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.git("init", "-q", "-b", "main")
        (self.repo / "shared.txt").write_text("top\n\n\n\n\n\nbottom\n", encoding="utf-8")
        self.commit()
        self.git("branch", "user/member-1")

    def git(self, *args):
        return subprocess.run(
            [
                "git", "-C", str(self.repo),
                "-c", "user.name=Fixture",
                "-c", "user.email=fixture@example.invalid",
                "-c", "maintenance.auto=false",
                "-c", "gc.auto=0",
                *args,
            ],
            check=True, capture_output=True, text=True,
        ).stdout.strip()

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "Fixture transition")

    def status(self):
        return team.classify_drift(self.repo, "user/member-1")

    def test_ancestry_and_parallel_branches(self):
        self.assertEqual("CLEAN", self.status()["classification"])
        (self.repo / "main.txt").touch()
        self.commit()
        self.assertEqual("CLEAN", self.status()["classification"])
        self.git("switch", "user/member-1")
        (self.repo / "user.txt").touch()
        self.commit()
        self.assertEqual("COMPATIBLE_PARALLEL", self.status()["classification"])

    def test_material_overlap_and_conflict_without_repository_writes(self):
        shared = self.repo / "shared.txt"
        initial = shared.read_text(encoding="utf-8")
        shared.write_text(initial.replace("top", "main edit"), encoding="utf-8")
        self.commit()
        self.git("switch", "user/member-1")
        shared.write_text(initial.replace("bottom", "user edit"), encoding="utf-8")
        self.commit()
        result = self.status()
        self.assertEqual("MATERIAL_OVERLAP", result["classification"])
        self.assertEqual(["shared.txt"], result["overlap"])
        shared.write_text(initial.replace("top", "user edit"), encoding="utf-8")
        self.commit()
        meta = self.repo / ".git"
        snapshot = {file.relative_to(meta): file.read_bytes() for file in meta.rglob("*") if file.is_file()}
        self.assertEqual("CONFLICT", self.status()["classification"])
        self.assertEqual(snapshot, {file.relative_to(meta): file.read_bytes()
                                    for file in meta.rglob("*") if file.is_file()})

    def test_committed_receipt_provenance_and_stale_epoch(self):
        self.git("switch", "user/member-1")
        path = self.repo / "receipt.json"
        value = receipt()
        path.write_text(json.dumps(value), encoding="utf-8")
        self.commit()
        head = self.git("rev-parse", "HEAD")
        self.assertEqual({"containing_commit": head, "receipt": value},
                         team.branch_receipt(self.repo, head, "receipt.json"))
        path.write_text(json.dumps(receipt(active_task="task")), encoding="utf-8")
        self.commit()
        with self.assertRaisesRegex(ValueError, "higher epoch"):
            team.branch_receipt(self.repo, self.git("rev-parse", "HEAD"), "receipt.json")

    def test_epoch_rollback_via_delete_readd_and_oscillation_rejected(self):
        self.git("switch", "user/member-1")
        path = self.repo / "receipt.json"
        path.write_text(json.dumps(receipt(epoch=10)), encoding="utf-8")
        self.commit()
        path.unlink()
        self.commit()
        path.write_text(json.dumps(receipt(epoch=0)), encoding="utf-8")
        self.commit()
        with self.assertRaisesRegex(ValueError, "higher epoch"):
            team.branch_receipt(self.repo, self.git("rev-parse", "HEAD"), "receipt.json")
        path.write_text(json.dumps(receipt(epoch=4)), encoding="utf-8")
        self.commit()
        with self.assertRaisesRegex(ValueError, "higher epoch"):
            team.branch_receipt(self.repo, self.git("rev-parse", "HEAD"), "receipt.json")

    def test_multi_contributor_team_status_cli_receipt_placeholder_and_branch_check(self):
        import io
        from contextlib import redirect_stdout
        from types import SimpleNamespace
        from tools.wayslate import team_status

        self.git("switch", "user/member-1")
        rdir = self.repo / "receipts"
        rdir.mkdir()
        (rdir / "member-1.json").write_text(json.dumps(receipt(user_id="member-1", branch="user/member-1", epoch=1)), encoding="utf-8")
        self.commit()
        self.git("switch", "main")
        self.git("switch", "-c", "user/member-2")
        rdir.mkdir(exist_ok=True)
        (rdir / "member-2.json").write_text(json.dumps(receipt(user_id="member-2", branch="user/member-2", epoch=1)), encoding="utf-8")
        self.commit()
        self.git("switch", "main")
        self.git("switch", "-c", "user/member-3")
        (self.repo / "notes.txt").write_text("no receipt yet\n", encoding="utf-8")
        self.commit()

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = team_status.run(SimpleNamespace(repo=self.repo, main="main", branch=None,
                                                 receipt="receipts/{user}.json", json=True))
        self.assertEqual(0, rc)
        payload = {row["branch"]: row for row in json.loads(buf.getvalue())["branches"]}
        self.assertEqual("OK", payload["user/member-1"]["receipt_status"])
        self.assertEqual("OK", payload["user/member-2"]["receipt_status"])
        self.assertEqual("MISSING", payload["user/member-3"]["receipt_status"])

        # Mismatched branch inside receipt fails closed
        rdir.mkdir(exist_ok=True)
        (rdir / "member-3.json").write_text(json.dumps(receipt(user_id="member-1", branch="user/member-1", epoch=2)), encoding="utf-8")
        self.commit()
        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            rc2 = team_status.run(SimpleNamespace(repo=self.repo, main="main", branch=None,
                                                  receipt="receipts/{user}.json", json=True))
        self.assertEqual(1, rc2)
        payload2 = {row["branch"]: row for row in json.loads(buf2.getvalue())["branches"]}
        self.assertEqual("INVALID", payload2["user/member-3"]["receipt_status"])

    def test_unified_optional_fields_historical_legacy_read_and_write_history_epoch(self):
        import io
        from contextlib import redirect_stdout
        from types import SimpleNamespace
        from tools.wayslate import team_status

        self.git("switch", "user/member-1")
        rdir = self.repo / "receipts"
        rdir.mkdir()
        rfile = rdir / "member-1.json"

        # Commit a historical legacy activity envelope at revision 3
        legacy_state = {
            "schema": 1,
            "login": "member-1",
            "branch": "user/member-1",
            "revision": 3,
            "tasks": ["legacy-t1"],
            "blockers": ["legacy-b1"],
            "next_action": "Legacy handoff",
        }
        legacy_canonical = (json.dumps(legacy_state, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n").encode("utf-8")
        legacy_env = {"activity": legacy_state, "sha256": hashlib.sha256(legacy_canonical).hexdigest()}
        rfile.write_bytes(legacy_canonical if False else json.dumps(legacy_env).encode("utf-8"))
        self.commit()

        # branch_receipt reads the legacy receipt cleanly
        loaded = team.branch_receipt(self.repo, self.git("rev-parse", "HEAD"), "receipts/member-1.json",
                                     expected_branch="user/member-1")
        self.assertEqual(loaded["receipt"]["epoch"], 3)
        self.assertEqual(loaded["receipt"]["tasks"], ["legacy-t1"])

        # Delete receipt in a commit, then verify --write-receipt enforces epoch > 3 from Git history
        rfile.unlink()
        self.commit()
        with self.assertRaisesRegex(ValueError, "higher epoch"):
            team_status.run(SimpleNamespace(
                repo=self.repo, write_receipt=Path("receipts/member-1.json"),
                user="member-1", task="new-task", epoch=3, json=True,
                tasks=None, blockers=None, next_action=None,
            ))

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = team_status.run(SimpleNamespace(
                repo=self.repo, write_receipt=Path("receipts/member-1.json"),
                user="member-1", task="new-task", epoch=4, json=True,
                tasks=None, blockers=None, next_action="Next unified step",
            ))
        self.assertEqual(rc, 0)
        written = json.loads(buf.getvalue())
        self.assertEqual(written["epoch"], 4)
        self.assertEqual(written["tasks"], ["legacy-t1"])
        self.assertEqual(written["blockers"], ["legacy-b1"])
        self.assertEqual(written["next_action"], "Next unified step")

    def test_malformed_historical_receipt_skipped_with_warning_in_git_coordination(self):
        self.git("switch", "user/member-1")
        path = self.repo / "receipt.json"
        # Historical valid commit with different branch name at epoch 2
        path.write_text(json.dumps(receipt(epoch=2, branch="user/member-1/old-name")), encoding="utf-8")
        self.commit()
        # Corrupt historical commit
        path.write_text("{not valid json", encoding="utf-8")
        self.commit()
        # Current valid tip at epoch 3
        tip_val = receipt(epoch=3, branch="user/member-1")
        path.write_text(json.dumps(tip_val), encoding="utf-8")
        self.commit()
        result = team.branch_receipt(self.repo, self.git("rev-parse", "HEAD"), "receipt.json",
                                     expected_branch="user/member-1")
        self.assertEqual(result["receipt"], tip_val)
        self.assertTrue(result.get("receipt_warnings"))
        self.assertTrue(any("unparseable historical receipt" in w for w in result["receipt_warnings"]))
