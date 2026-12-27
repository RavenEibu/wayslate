"""Exercise the team workflow with disposable Git repos and synthetic API responses."""

import contextlib
from dataclasses import replace
import hashlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import quote


MODULE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULE / "tools"))

import cooperative_branch_guard
import cooperative_mr
import install_cooperative_hooks
from cooperative_branch_guard import MAINTAINER_AI, SMALLER_TOKEN, authorize_push, verify_live_context
from forge import Forge
import pre_push_check
from pre_push_check import collect_coordination_advisories
from single_checkout import require_single_checkout
import team_common
from team_common import Blocked, canonical, load_config
from team_receipt import update, verify_receipt
from write_authorization_check import evaluate_intent


class RepoCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "repo with spaces"
        self.root.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "contributor@example.test")
        self.git("config", "user.name", "Contributor")
        self.git("config", "core.hooksPath", ".git/test-hooks")
        self.git("commit", "--allow-empty", "-qm", "Base")
        self.base = self.git("rev-parse", "HEAD")
        self.config_file = self.root / ".git" / "wayslate-team.toml"
        shutil.copyfile(MODULE / "config.example.toml", self.config_file)
        self.config = load_config(self.root)
        self.git("remote", "add", self.config.remote, self.config.fetch_url)
        self.git("update-ref", "refs/remotes/origin/main", self.base)
        self.git("switch", "-qc", "user/contributor")
        self.git("commit", "--allow-empty", "-qm", "Work")
        self.head = self.git("rev-parse", "HEAD")
        self.git("config", "--unset", "core.hooksPath")
        self.forge = Forge(self.config)
        self.api = self.github_api()
        self.forge.api = self.request

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    def cli(self, script, *args):
        return subprocess.run([sys.executable, "-B", str(MODULE / "tools" / script), *args],
                              cwd=self.root, capture_output=True, text=True, check=False)

    def github_api(self):
        project = self.forge.project
        user = {"id": 5, "login": "contributor", "type": "User"}
        request = {"number": 7, "state": "open", "draft": True, "user": user,
                   "head": {"ref": "user/contributor", "sha": self.head, "repo": {"id": 12}},
                   "base": {"ref": "main", "sha": self.base, "repo": {"id": 12}}}
        return {
            "/user": user,
            project: {"id": 12, "full_name": self.config.repository, "archived": False,
                      "clone_url": self.config.fetch_url, "permissions": {"push": True}},
            project + "/branches/user%2Fcontributor": {"name": "user/contributor", "commit": {"sha": self.head}},
            project + "/branches/main": {"name": "main", "commit": {"sha": self.base}},
            self.forge.requests + "/7": request,
        }

    def request(self, endpoint, body=None):
        return self.api[endpoint]

    def context(self):
        return verify_live_context(self.root, self.config, self.forge)


class CheckoutAndPushTests(RepoCase):
    def push(self, lines, name="origin", url=None):
        return authorize_push(self.root, self.config, self.context(),
                              name, url or self.config.push_url, lines)

    def push_line(self, old=None):
        ref = "refs/heads/user/contributor"
        return f"{ref} {self.head} {ref} {old or '0' * 40}\n"

    def test_primary_and_live_owner_pass(self):
        self.assertEqual(require_single_checkout(self.root)["worktrees"], 1)
        self.assertEqual(self.context()["branch"], "user/contributor")

    def test_linked_or_stale_checkout_fails_closed(self):
        extra = self.root.parent / "extra"
        self.git("worktree", "add", "--detach", str(extra), "HEAD")
        with self.assertRaises(Blocked):
            self.context()
        with self.assertRaises(Blocked):
            require_single_checkout(extra)
        shutil.rmtree(extra)
        with self.assertRaises(Blocked):
            require_single_checkout(self.root)

    def test_checkout_inspection_failure_denies(self):
        with patch("single_checkout.git", return_value="broken"), self.assertRaises(Blocked):
            require_single_checkout(self.root)

    def test_foreign_branch_and_detached_head_denied(self):
        self.git("switch", "-qc", "user/other")
        with self.assertRaises(Blocked):
            self.context()
        self.git("switch", "-q", "--detach")
        with self.assertRaises(Blocked):
            self.context()

    def test_wrong_effective_remote_and_missing_permission_denied(self):
        self.git("remote", "set-url", "--add", "--push", "origin", "https://other.example/group/project")
        with self.assertRaises(Blocked):
            self.context()
        self.git("config", "--unset-all", "remote.origin.pushurl")
        self.api[self.forge.project]["permissions"]["push"] = False
        with self.assertRaises(Blocked):
            self.context()

    def test_owner_may_create_ref_and_fast_forward(self):
        self.assertEqual(self.push(self.push_line()), self.head)
        self.assertEqual(self.push(self.push_line(self.base)), self.head)

    def test_rejects_deletion_main_multiple_refs_non_fast_forward_and_ambiguous_remote(self):
        line = self.push_line()
        for payload in (line.replace(self.head, "0" * 40), line.replace("user/contributor", "main"),
                        line + line, self.push_line("f" * 40), "", line.replace(self.head, self.base)):
            with self.subTest(payload=payload), self.assertRaises(Blocked):
                self.push(payload)
        with self.assertRaises(Blocked):
            self.push(line, name=self.config.push_url)
        with self.assertRaises(Blocked):
            self.push(line, url="https://other.example/group/project")

    def test_a_push_with_nothing_to_send_passes_once_the_identity_is_known(self):
        # Git runs pre-push without refs when the remote has everything already.
        for module, argv in ((pre_push_check, ["origin", self.config.push_url]), (cooperative_branch_guard, ["--action", "push"])):
            for forge, code in ((self.forge, 0), (Blocked("No identity"), 2)):
                shown = io.StringIO()
                with patch.object(module, "Forge", **({"return_value": forge} if code == 0 else {"side_effect": forge})), \
                        patch.object(module, "load_config", return_value=self.config), \
                        patch.object(sys, "argv", ["hook", "--root", str(self.root), *argv]), \
                        patch.object(sys, "stdin", io.StringIO("")), contextlib.redirect_stdout(shown), \
                        contextlib.redirect_stderr(shown):
                    self.assertEqual(module.main(), code, (module.__name__, shown.getvalue()))

    def test_config_rejects_weak_or_malformed_inputs(self):
        source = self.config_file.read_text()
        for variant in ('provider = "unknown"', 'api_url = "http://forge.example"',
                        'branch_prefix = "main"', 'reviewers = []',
                        'receipt_dir = "../elsewhere"', 'remote = ["origin"]'):
            key = variant.split(" = ")[0]
            invalid = "\n".join(variant if line.startswith(key + " = ") else line
                                for line in source.splitlines())
            self.config_file.write_text(invalid)
            with self.subTest(variant=variant), self.assertRaises(Blocked):
                load_config(self.root)


class RoleTests(RepoCase):
    """What the account may do on the forge, and a warning when an AI session has all of it."""

    def role(self, forge):
        account = forge.contributor()
        return account["role"], account["provider_role"]

    def test_github_permissions(self):
        permissions = self.api[self.forge.project]["permissions"]
        for extra, expected in (({}, ("developer", "write")), ({"maintain": True}, ("maintainer", "maintain")),
                                ({"maintain": True, "admin": True}, ("maintainer", "admin")),
                                ({"admin": "yes"}, ("developer", "write"))):
            permissions.clear()
            permissions.update({"push": True, **extra})
            self.assertEqual(self.role(self.forge), expected, extra)
        permissions["push"] = False
        with self.assertRaises(Blocked):
            self.role(self.forge)

    def test_gitlab_access_levels(self):
        config = replace(self.config, provider="gitlab", repository="group/project")
        forge = Forge(config)
        member = {"id": 5, "state": "active"}
        data = {"/user": {"id": 5, "username": "contributor", "state": "active"}, forge.project + "/members/all/5": member,
                forge.project: {"id": 12, "path_with_namespace": config.repository, "http_url_to_repo": config.fetch_url,
                                "archived": False}}
        forge.api = lambda endpoint, body=None: data[endpoint]
        for level, expected in ((30, ("developer", "developer")), (40, ("maintainer", "maintainer")), (50, ("maintainer", "owner"))):
            member["access_level"] = level
            self.assertEqual(self.role(forge), expected, level)
        member["access_level"] = 20
        with self.assertRaises(Blocked):
            self.role(forge)

    def test_only_an_ai_session_with_a_maintainer_account_is_warned(self):
        permissions = self.api[self.forge.project]["permissions"]
        for environment, maintains, warned in (({}, True, False), ({"CLAUDECODE": "1"}, False, False),
                                               ({"CLAUDECODE": "1"}, True, True), ({"CODEX_HOME": "/x"}, True, False)):
            permissions["maintain"] = maintains
            with patch.dict(os.environ, {"PATH": os.environ["PATH"], **environment}, clear=True):
                context = self.context()
            self.assertEqual(context["decision"], "ALLOW")
            self.assertEqual(context.get("warnings", []), [MAINTAINER_AI.format(SMALLER_TOKEN[True])] if warned else [], environment)
        # What core/AUTHORITY.md says: pushing includes merging on GitHub, and GitLab has a right of its own for it.
        self.assertIn("It can still merge", SMALLER_TOKEN[True])
        self.assertIn("without the rights to merge", SMALLER_TOKEN[False])

    def test_an_ai_session_is_recognized_as_in_the_command_line_tools(self):
        source = MODULE.parents[1] / "tools" / "wayslate" / "hook_clients.py"
        if not source.is_file():
            self.skipTest("the module was copied without the command line tools")
        tables = {}
        exec(compile(source.read_text(encoding="utf-8"), str(source), "exec"), tables)
        markers = tables["MARKERS"].values()
        self.assertEqual(team_common.AGENT_ENV, {name for marker in markers for name in marker.get("env", ())})
        self.assertCountEqual(team_common.AGENT_PREFIXES, [name for marker in markers for name in marker.get("env_prefixes", ())])
        self.assertEqual(team_common.NOT_A_SESSION, {name for marker in markers for name in marker.get("static_env", ())})


class DraftAndReviewTests(RepoCase):
    def test_github_preview_uses_live_refs_and_submit_creates_only_draft(self):
        writes = []

        def respond(endpoint, body=None):
            if body is not None:
                writes.append((endpoint, body))
                return self.api[self.forge.requests + "/7"]
            return self.api[endpoint]

        self.forge.api = respond
        plan = cooperative_mr.draft(self.root, self.forge, self.context(), "Title", "Body")
        self.assertEqual((plan["head"], plan["base"]), (self.head, self.base))
        self.assertEqual(writes, [])
        result = cooperative_mr.draft(self.root, self.forge, self.context(), "Title", "Body",
                                      (plan["head"], plan["base"]))
        self.assertEqual(result["decision"], "DRAFT_CREATED")
        self.assertEqual(writes, [(self.forge.requests, {
            "head": "user/contributor", "base": "main", "title": "Title", "body": "Body", "draft": True,
        })])

    def test_stale_preview_never_creates_draft(self):
        self.api[self.forge.project + "/branches/main"]["commit"]["sha"] = "c" * 40
        with patch.object(self.forge, "create_draft") as create:
            with self.assertRaisesRegex(Blocked, "moved"):
                cooperative_mr.draft(self.root, self.forge, self.context(), "Title", "Body",
                                     (self.head, self.base))
            create.assert_not_called()

    def test_reports_created_draft_if_target_moves_during_creation(self):
        def create(*args):
            self.api[self.forge.project + "/branches/main"]["commit"]["sha"] = "c" * 40
            return {"number": 7}

        with patch.object(self.forge, "create_draft", side_effect=create):
            with self.assertRaisesRegex(Blocked, "Request #7 was created"):
                cooperative_mr.draft(self.root, self.forge, self.context(), "Title", "Body",
                                     (self.head, self.base))

    def add_github_comment(self):
        template = cooperative_mr.review(self.forge, 12, 7)["approval_comment"]
        comment = {"id": 8, "body": template, "user": {"id": 9, "login": "reviewer", "type": "User"},
                   "issue_url": self.config.api_url + self.forge.project + "/issues/7"}
        self.api[self.forge.project + "/issues/comments/8"] = comment
        return comment

    def test_github_review_is_exact_and_distinct_from_contributor(self):
        comment = self.add_github_comment()
        self.assertEqual(cooperative_mr.review(self.forge, 12, 7, 8)["decision"], "APPROVAL_VERIFIED")
        comment["user"]["login"] = "other"
        with self.assertRaises(Blocked):
            cooperative_mr.review(self.forge, 12, 7, 8)
        comment["user"]["login"] = "contributor"
        self.forge.config = replace(self.config, reviewers=("contributor",))
        with self.assertRaises(Blocked):
            cooperative_mr.review(self.forge, 12, 7, 8)

    def test_wrong_request_and_wrong_repository_denied(self):
        comment = self.add_github_comment()
        comment["issue_url"] = comment["issue_url"].replace("/7", "/6")
        with self.assertRaises(Blocked):
            cooperative_mr.review(self.forge, 12, 7, 8)
        self.api[self.forge.requests + "/7"]["head"]["repo"]["id"] = 13
        with self.assertRaises(Blocked):
            cooperative_mr.review(self.forge, 12, 7)

    def test_approval_invalid_after_target_or_source_changes(self):
        self.add_github_comment()
        self.api[self.forge.project + "/branches/main"]["commit"]["sha"] = "c" * 40
        with self.assertRaises(Blocked):
            cooperative_mr.review(self.forge, 12, 7, 8)
        self.api[self.forge.project + "/branches/main"]["commit"]["sha"] = self.base
        self.api[self.forge.project + "/branches/user%2Fcontributor"]["commit"]["sha"] = "c" * 40
        self.api[self.forge.requests + "/7"]["head"]["sha"] = "c" * 40
        with self.assertRaises(Blocked):
            cooperative_mr.review(self.forge, 12, 7, 8)

    def test_gitlab_nested_project_draft_and_note(self):
        config = replace(self.config, provider="gitlab", repository="group/subgroup/project")
        forge = Forge(config)
        author = {"id": 5, "username": "contributor", "state": "active"}
        request = {"iid": 7, "source_project_id": 12, "target_project_id": 12, "author": author,
                   "state": "opened", "source_branch": "user/contributor", "target_branch": "main",
                   "sha": self.head, "draft": True}
        self.assertEqual(forge.project, "/projects/" + quote(config.repository, safe=""))
        data = {
            "/user": author,
            forge.project: {"id": 12, "path_with_namespace": config.repository,
                            "http_url_to_repo": config.fetch_url, "archived": False},
            forge.project + "/members/all/5": {"id": 5, "state": "active", "access_level": 30},
            forge.project + "/repository/branches/user%2Fcontributor":
                {"name": "user/contributor", "commit": {"id": self.head}},
            forge.project + "/repository/branches/main": {"name": "main", "commit": {"id": self.base}},
            forge.requests + "/7": request,
        }
        writes = []

        def respond(endpoint, body=None):
            if body is not None:
                writes.append((endpoint, body))
                return request
            return data[endpoint]

        forge.api = respond
        context = verify_live_context(self.root, config, forge)
        result = cooperative_mr.draft(self.root, forge, context, "Title", "Body", (self.head, self.base))
        self.assertEqual(result["decision"], "DRAFT_CREATED")
        self.assertEqual(writes, [(forge.requests, {"title": "Draft: Title", "description": "Body",
                                                    "source_branch": "user/contributor", "target_branch": "main"})])
        template = cooperative_mr.review(forge, 12, 7)["approval_comment"]
        data[forge.requests + "/7/notes/8"] = {"id": 8, "noteable_iid": 7, "system": False, "body": template,
                                              "author": {"id": 9, "username": "reviewer", "state": "active"}}
        self.assertEqual(cooperative_mr.review(forge, 12, 7, 8)["decision"], "APPROVAL_VERIFIED")
        data[forge.project + "/members/all/5"]["access_level"] = 20
        with self.assertRaises(Blocked):
            verify_live_context(self.root, config, forge)


class ReceiptTests(RepoCase):
    def test_create_update_verify_and_preserve_on_invalid_update(self):
        result = update(self.root, self.config, "contributor", init=True)
        path = self.root / result["path"]
        original = path.read_bytes()
        verified = verify_receipt(original, self.config, "contributor")
        self.assertEqual(verified["schema"], "wayslate-user-receipt/v1")
        self.assertEqual(verified["epoch"], 1)
        with self.assertRaises(Blocked):
            update(self.root, self.config, "contributor", init=True)
        with self.assertRaises(Blocked):
            update(self.root, self.config, "contributor", tasks=["duplicate", "duplicate"])
        self.assertEqual(path.read_bytes(), original)
        update(self.root, self.config, "contributor", tasks=["sample-task"],
               blockers=["waiting-review"], next_action="Verify patch")
        updated = verify_receipt(path.read_bytes(), self.config, "contributor")
        self.assertEqual(updated["epoch"], 2)
        self.assertEqual(updated["tasks"], ["sample-task"])
        self.assertEqual(updated["blockers"], ["waiting-review"])
        self.assertEqual(updated["next_action"], "Verify patch")
        self.assertEqual(updated["active_task"], "sample-task")

    def test_mismatched_corrupt_and_duplicate_receipts_denied(self):
        result = update(self.root, self.config, "contributor")
        path = self.root / result["path"]
        with self.assertRaises(Blocked):
            verify_receipt(path.read_bytes(), self.config, "different-user")
        path.write_bytes(path.read_bytes().replace(b'"epoch": 1', b'"epoch": 2'))
        with self.assertRaises(Blocked):
            update(self.root, self.config, "contributor")
        with self.assertRaises(Blocked):
            verify_receipt(b'{"schema": "wayslate-user-receipt/v1", "schema": "wayslate-user-receipt/v1"}',
                           self.config, "contributor")
        with self.assertRaises(Blocked):
            verify_receipt(b'{"activity": {}, "activity": {}}', self.config, "contributor")

    def test_unified_schema_matches_contract_and_git_coordination(self):
        import json
        from jsonschema import Draft202012Validator, FormatChecker

        repo_root = MODULE.parents[1]
        sys.path.insert(0, str(repo_root / "tools"))
        sys.path.insert(0, str(repo_root))
        from modules.team import git_coordination

        schema = json.loads((repo_root / "contracts" / "user-receipt.schema.json").read_text(encoding="utf-8"))
        update(self.root, self.config, "contributor", tasks=["task-a", "task-b"],
               blockers=["blocker-1"], next_action="Run integration tests")
        rel = f"{self.config.receipt_dir}/contributor.json"
        data = json.loads((self.root / rel).read_text(encoding="utf-8"))
        Draft202012Validator(schema, format_checker=FormatChecker()).validate(data)
        git_coordination.validate_receipt(data)

        # Preserve learning_scopes non-lossily when team_receipt updates a receipt written by team-status
        enriched = git_coordination.make_receipt(
            user_id="contributor",
            epoch=2,
            updated_at="2026-12-20T00:00:00Z",
            active_task="task-a",
            branch="user/contributor",
            learning_scopes=git_coordination.learning_checkpoint(domain=["ref:d1"], framework=["ref:f1"]),
            tasks=["task-a"],
            blockers=["blocker-1"],
            next_action="Original next action",
            previous=data,
        )
        (self.root / rel).write_text(json.dumps(enriched, indent=2) + "\n", encoding="utf-8")
        update(self.root, self.config, "contributor", next_action="Updated next action")
        after = json.loads((self.root / rel).read_text(encoding="utf-8"))
        self.assertEqual(after["epoch"], 3)
        self.assertEqual(after["learning_scopes"], enriched["learning_scopes"])
        self.assertEqual(after["tasks"], ["task-a"])
        self.assertEqual(after["blockers"], ["blocker-1"])
        self.assertEqual(after["next_action"], "Updated next action")
        Draft202012Validator(schema, format_checker=FormatChecker()).validate(after)

    def test_historical_legacy_receipt_read_and_upgrade_compatibility(self):
        import json

        rel = f"{self.config.receipt_dir}/contributor.json"
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        legacy_state = {
            "schema": 1,
            "login": "contributor",
            "branch": "user/contributor",
            "revision": 4,
            "tasks": ["legacy-task"],
            "blockers": ["legacy-blocker"],
            "next_action": "Finish legacy work",
        }
        legacy_envelope = {
            "activity": legacy_state,
            "sha256": hashlib.sha256(canonical(legacy_state)).hexdigest(),
        }
        path.write_bytes(canonical(legacy_envelope))
        self.git("add", rel)
        self.git("commit", "-qm", "Historical legacy receipt")
        head = self.git("rev-parse", "HEAD")

        # verify_receipt and pre_push_check read historical legacy receipt cleanly
        parsed = verify_receipt(path.read_bytes(), self.config, "contributor")
        self.assertEqual(parsed["epoch"], 4)
        self.assertEqual(parsed["tasks"], ["legacy-task"])
        self.assertEqual(parsed["blockers"], ["legacy-blocker"])
        self.assertEqual(parsed["next_action"], "Finish legacy work")

        task = self.root / "tasks" / "legacy-task"
        task.mkdir(parents=True)
        (task / self.config.task_status_file).write_text("Done\n", encoding="utf-8")
        self.git("add", "tasks")
        self.git("commit", "-qm", "Legacy task update")
        advisories = collect_coordination_advisories(self.root, self.config, "contributor", self.git("rev-parse", "HEAD"))
        self.assertEqual(advisories, [])

        # Updating migrates legacy receipt to unified v1 with monotonic epoch = 5 and preserves fields
        update(self.root, self.config, "contributor", next_action="Continue unified")
        upgraded = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(upgraded["schema"], "wayslate-user-receipt/v1")
        self.assertEqual(upgraded["epoch"], 5)
        self.assertEqual(upgraded["tasks"], ["legacy-task"])
        self.assertEqual(upgraded["blockers"], ["legacy-blocker"])
        self.assertEqual(upgraded["next_action"], "Continue unified")
        self.assertNotEqual(head, "")

    def test_epoch_verification_before_writing_rejects_stale_and_survives_delete_readd(self):
        import json
        from receipt_schema import make_unified_receipt

        rel = f"{self.config.receipt_dir}/contributor.json"
        path = self.root / rel
        update(self.root, self.config, "contributor", tasks=["t1"])
        update(self.root, self.config, "contributor", tasks=["t2"])
        self.git("add", rel)
        self.git("commit", "-qm", "Committed epoch 2")

        # Tamper local file to a valid-checksum stale epoch 1 -> refused before writing
        stale = make_unified_receipt(
            user_id="contributor",
            epoch=1,
            updated_at="2026-12-20T00:00:00Z",
            active_task="stale",
            branch="user/contributor",
            tasks=["stale"],
            blockers=[],
            next_action="",
        )
        path.write_text(json.dumps(stale, indent=2) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(Blocked, "stale"):
            update(self.root, self.config, "contributor", tasks=["t3"])

        # Delete receipt in a commit, then re-create -> epoch must continue monotonically at 3
        path.unlink()
        self.git("rm", rel)
        self.git("commit", "-qm", "Delete receipt")
        recreated = update(self.root, self.config, "contributor", tasks=["t3"])
        self.assertEqual(recreated["epoch"], 3)
        verified = verify_receipt(path.read_bytes(), self.config, "contributor")
        self.assertEqual(verified["epoch"], 3)

    def test_malformed_historical_receipt_and_renamed_branch_do_not_permanently_block(self):
        import json
        from receipt_schema import make_unified_receipt

        rel = f"{self.config.receipt_dir}/contributor.json"
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        # Historical commit 1: valid receipt under an older branch name at epoch 4
        renamed = make_unified_receipt(
            user_id="contributor",
            epoch=4,
            updated_at="2026-12-19T00:00:00Z",
            active_task="old-work",
            branch="user/contributor/old-topic",
            tasks=["old-work"],
            blockers=[],
            next_action="",
        )
        path.write_text(json.dumps(renamed, indent=2) + "\n", encoding="utf-8")
        self.git("add", rel)
        self.git("commit", "-qm", "Historical renamed branch receipt")

        # Historical commit 2: malformed/corrupted JSON receipt
        path.write_text("{corrupt historical json\n", encoding="utf-8")
        self.git("add", rel)
        self.git("commit", "-qm", "Corrupt historical receipt")

        # Remove local corrupt file and recreate -> skips corrupt commit with warning, continues above epoch 4
        path.unlink()
        res = update(self.root, self.config, "contributor", tasks=["recovered-task"])
        self.assertEqual(res["epoch"], 5)
        self.assertTrue(res.get("warnings"))
        self.assertTrue(any("unparseable historical receipt" in w for w in res["warnings"]))

    def test_receipt_writes_refuse_symlinked_paths(self):
        outside = self.root.parent / "outside"
        outside.mkdir()
        (self.root / self.config.receipt_dir).symlink_to(outside, target_is_directory=True)
        with self.assertRaises(Blocked):
            update(self.root, self.config, "contributor")
        self.assertEqual(list(outside.iterdir()), [])

    def test_pre_push_reads_committed_receipt_and_task_paths(self):
        update(self.root, self.config, "contributor", tasks=["different-task"])
        task = self.root / "tasks" / "sample-task"
        task.mkdir(parents=True)
        (task / "note.md").write_text("Work\n")
        self.git("add", "tasks", self.config.receipt_dir)
        self.git("commit", "-qm", "Task notes and receipt")
        head = self.git("rev-parse", "HEAD")
        update(self.root, self.config, "contributor", tasks=["sample-task"])
        messages = collect_coordination_advisories(self.root, self.config, "contributor", head)
        self.assertEqual(len(messages), 2)
        self.assertTrue(all("sample-task" in message for message in messages))


class WriteIntentTests(RepoCase):
    def evaluate(self, *targets, kind="write", reviewer="contributor", mode="apply", approved=True):
        intent = canonical({"schema": 1, "mode": mode, "purpose": "Update task evidence",
                            "operations": [{"action": "update", "target": target} for target in targets]})
        approval = {"intent_sha256": hashlib.sha256(intent).hexdigest(), "kind": kind, "reviewer": reviewer}
        return evaluate_intent(self.root, self.config, intent, approval if approved else None)

    def test_allows_exact_approved_scope_and_denies_draft_and_unapproved(self):
        self.assertEqual(self.evaluate("src/work.py")["decision"], "ALLOW")
        self.assertEqual(self.evaluate("src/work.py", approved=False)["decision"], "DENY")
        self.assertEqual(self.evaluate("src/work.py", mode="draft")["decision"], "DENY")

    def test_batch_fails_closed_for_invalid_unknown_and_protected_paths(self):
        for target in ("src/../private-inputs/key", "src//file", "unknown/file",
                       "private-inputs/key", "src/.git/config", "external:artifact", "C:/other"):
            with self.subTest(target=target):
                result = self.evaluate("src/work.py", target)
                self.assertEqual(result["decision"], "DENY")
                self.assertEqual([op["decision"] for op in result["operations"]], ["ALLOW", "DENY"])

    def test_governance_requires_special_approval(self):
        self.assertEqual(self.evaluate("policy/guide.md")["decision"], "DENY")
        self.assertEqual(self.evaluate("policy/guide.md", kind="governance")["decision"], "DENY")
        self.assertEqual(self.evaluate("policy/guide.md", kind="governance", reviewer="reviewer")["decision"], "ALLOW")

    def test_own_task_passes_without_approval_and_governance_still_needs_it(self):
        result = self.evaluate("tasks/own/current.md", approved=False)
        self.assertEqual(result["decision"], "ALLOW")
        self.assertEqual(result["operations"][0]["class"], "own-task")
        self.assertEqual(self.evaluate("tasks/other/current.md", approved=False)["decision"], "DENY")
        self.assertEqual(self.evaluate("src/work.py")["operations"][0]["class"], "write")
        self.assertEqual(self.evaluate("policy/guide.md", approved=False)["decision"], "DENY")
        self.assertEqual(self.evaluate("policy/guide.md", approved=False)["operations"][0]["class"], "governance")
        self.assertEqual(self.evaluate("policy/guide.md", kind="governance", reviewer="reviewer")["decision"], "ALLOW")

    def test_own_task_never_covers_delete_draft_or_mixed_batches(self):
        def run(action, mode="apply", targets=("tasks/own/current.md",)):
            intent = canonical({"schema": 1, "mode": mode, "purpose": "Keep my task current",
                                "operations": [{"action": action, "target": t} for t in targets]})
            return evaluate_intent(self.root, self.config, intent, None)
        self.assertEqual(run("create")["decision"], "ALLOW")
        self.assertEqual(run("delete")["decision"], "DENY")
        self.assertEqual(run("update", mode="draft")["decision"], "DENY")
        self.assertEqual(run("update", targets=("tasks/own/current.md", "src/work.py"))["decision"], "DENY")

    def test_checker_runs_from_a_plain_python_without_any_installation(self):
        intent = self.root / "intent.json"
        intent.write_bytes(canonical({"schema": 1, "mode": "apply", "purpose": "Keep my task current",
                                      "operations": [{"action": "update", "target": "tasks/own/current.md"}]}))
        env = {"PATH": os.environ["PATH"], "HOME": str(self.root)}
        run = subprocess.run([sys.executable, "-E", "-s", str(MODULE / "tools" / "write_authorization_check.py"),
                              "--root", str(self.root), str(intent)], capture_output=True, text=True, env=env)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn('"ALLOW"', run.stdout)
        self.assertIn('"own-task"', run.stdout)

    def test_own_task_paths_cannot_reach_protected_or_governance_paths(self):
        for bad in ('own_task_paths = ["policy/mine"]', 'own_task_paths = ["private-inputs/mine"]',
                    'own_task_paths = ["elsewhere/mine"]', 'own_task_paths = ["policy"]'):
            text = self.config_file.read_text().replace('own_task_paths = ["tasks/own"]', bad)
            other = self.root / ".git" / "other.toml"
            other.write_text(text)
            with self.assertRaises(Blocked, msg=bad):
                load_config(self.root, other)

    def test_symlink_alias_cannot_write_protected_file(self):
        (self.root / "private-inputs").mkdir()
        (self.root / "src").symlink_to(self.root / "private-inputs", target_is_directory=True)
        self.assertEqual(self.evaluate("src/data")["decision"], "DENY")


class GoalTests(RepoCase):
    def test_goal_runs_until_met_and_output_is_never_persisted(self):
        self.assertEqual(self.cli("goal_check.py", "check").returncode, 2)
        self.assertEqual(self.cli("goal_check.py", "set", "--condition", "Evidence exists",
                                  "contains", "result.txt", "ready").returncode, 0)
        (self.root / "result.txt").write_text("unrelated diagnostic\n")
        result = self.cli("goal_check.py", "check")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("unrelated diagnostic", result.stdout)
        (self.root / "result.txt").write_text("ready\nunrelated diagnostic\n")
        self.assertEqual(self.cli("goal_check.py", "check").returncode, 0)
        state = self.root / ".git" / "wayslate-team-goal.json"
        self.assertNotIn("unrelated diagnostic", state.read_text())
        self.assertEqual(self.cli("goal_check.py", "clear").returncode, 0)
        self.assertFalse(state.exists())

    def test_never_runs_remote_and_side_effect_commands(self):
        for command in ("ssh", "curl", "rm", "python3", "git", "sh"):
            result = self.cli("goal_check.py", "set", "--condition", "Check", command, "result.txt")
            self.assertEqual(result.returncode, 2)
        self.assertFalse((self.root / ".git" / "wayslate-team-goal.json").exists())

    def test_budget_and_symlink_path(self):
        result = self.cli("goal_check.py", "set", "--condition", "Check", "--max-attempts", "1",
                          "exists", "result.txt")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.cli("goal_check.py", "check").returncode, 1)
        self.assertEqual(self.cli("goal_check.py", "check").returncode, 2)
        (self.root / "other").symlink_to(self.root.parent / "elsewhere")
        self.assertEqual(self.cli("goal_check.py", "set", "--condition", "Check",
                                  "exists", "other").returncode, 2)


class HookTests(RepoCase):
    def setUp(self):
        super().setUp()
        tools = self.root / "team" / "tools"
        shutil.copytree(MODULE / "tools", tools, ignore=shutil.ignore_patterns("__pycache__"))
        self.git("add", "team")
        self.git("commit", "-qm", "Team tools")
        patch_file = patch.object(install_cooperative_hooks, "__file__", str(tools / "install_cooperative_hooks.py"))
        patch_forge = patch.object(install_cooperative_hooks, "Forge", return_value=self.forge)
        for patcher in (patch_file, patch_forge):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.hooks = self.root / ".git" / "hooks"
        self.tools = tools

    def install(self, dry_run=False):
        return install_cooperative_hooks.install(self.root, None, dry_run=dry_run)

    def test_preview_and_idempotent_install_use_committed_sources(self):
        script = self.tools / "team_common.py"
        committed = script.read_bytes()
        script.write_text("working copy edit\n")
        self.assertEqual(self.install(dry_run=True)["decision"], "PREVIEW")
        self.assertFalse((self.hooks / "pre-push").exists())
        self.assertEqual(self.install()["decision"], "INSTALLED")
        self.assertEqual(self.install()["decision"], "INSTALLED")
        snapshot = next(self.hooks.glob("wayslate-team-*"))
        self.assertEqual((snapshot / script.name).read_bytes(), committed)

    def test_installed_hook_runs_from_git_after_working_tools_removed(self):
        self.install()
        shutil.rmtree(self.tools)
        snapshot = next(self.hooks.glob("wayslate-team-*"))
        self.assertTrue((snapshot / "receipt_schema.py").is_file())
        with patch.dict("os.environ", {self.config.token_env: ""}):
            result = subprocess.run(["git", "commit", "--allow-empty", "-m", "Denied"], cwd=self.root,
                                    capture_output=True, text=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(self.config.token_env, result.stdout + result.stderr)
        # Verify installed pre-push hook script imports receipt_schema standalone from snapshot
        hook_cmd = [str(self.hooks / "pre-push"), "origin", self.config.push_url]
        if os.name == "nt":
            sh = shutil.which("sh")
            if not sh:
                git_exe = shutil.which("git")
                if git_exe:
                    candidate = Path(git_exe).resolve().parents[1] / "bin" / "sh.exe"
                    if candidate.is_file():
                        sh = str(candidate)
            if sh:
                hook_cmd = [sh, *hook_cmd]
            else:
                hook_cmd = ["git", "hook", "run", "pre-push", "--", "origin", self.config.push_url]
        with patch.dict("os.environ", {self.config.token_env: ""}):
            pre_push = subprocess.run(
                hook_cmd,
                cwd=self.root, input="", capture_output=True, text=True, check=False,
            )
        self.assertNotEqual(pre_push.returncode, 0)
        self.assertNotIn("ModuleNotFoundError", pre_push.stdout + pre_push.stderr)
        self.assertIn(self.config.token_env, pre_push.stdout + pre_push.stderr)

    def test_existing_hook_and_custom_hooks_path_are_preserved(self):
        pre_push = self.hooks / "pre-push"
        pre_push.write_text("# existing hook\n")
        with self.assertRaises(Blocked):
            self.install()
        self.assertFalse((self.hooks / "pre-commit").exists())
        self.assertEqual(pre_push.read_text(), "# existing hook\n")
        self.git("config", "core.hooksPath", "other-hooks")
        with self.assertRaisesRegex(Blocked, "core.hooksPath"):
            self.install()

    def test_refuses_to_install_when_identity_is_unavailable(self):
        with patch.object(self.forge, "contributor", side_effect=Blocked("Unavailable")):
            with self.assertRaises(Blocked):
                self.install()
        self.assertFalse((self.hooks / "pre-commit").exists())


if __name__ == "__main__":
    unittest.main()
