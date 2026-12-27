"""Regression cases for the 0.14 release review."""
import inspect
import io
import os
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "examples/storage-connector")]

from wayslate import client_config, common, init_home, mcp_server, skills, sync, team_status, upgrade
from wayslate._version import __version__
from modules.knowledge import embeddings, query, store
from modules.team.git_coordination import user_branches
from storage_connector_drivers import LocalFsConnector, StorageConnectorError, WebDavConnector, issue_approval_receipt
from wayslate_http import NoRedirect


class Response(io.BytesIO):
    headers = {"ETag": '"rev2"'}


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.home = self.base / "home"
        env = patch.dict(os.environ, isolated_env(self.base), clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.manifest = {
            "schema_version": "wayslate-storage-connector/v1", "connector_id": "demo",
            "backend_type": "local_fs", "root_locator": str(self.home),
            "approval_mode": "proposal_folder", "write_policy": "approved_apply",
            "capabilities": dict(versioning=False, atomic_cas=True, offline_cache=False,
                                 branch_review=False, binary_attachments=True),
            "auth": {"mode": "none"},
        }

    def test_runtime_version_matches_distribution_and_upgrade_defaults(self):
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        self.assertEqual(__version__, project["version"])
        self.assertEqual(mcp_server.SERVER_VERSION, __version__)
        self.assertEqual(inspect.signature(upgrade.record_seed_manifest).parameters["version"].default, __version__)
        self.assertEqual(inspect.signature(upgrade.upgrade_home).parameters["kit_version"].default, __version__)

    def test_parser_setup_error_is_reported_without_traceback(self):
        from wayslate import __main__ as cli

        with patch.object(cli, "_ensure_runtime_paths", side_effect=OSError("kit unavailable")), \
                patch.object(sys, "argv", ["wayslate", "doctor"]), patch.object(sys, "stderr", io.StringIO()) as err:
            self.assertEqual(cli.main(), 1)
        self.assertEqual(err.getvalue(), "wayslate: kit unavailable\n")

    def git(self, *args):
        return common.git(self.home, *args).stdout.decode().strip()

    def test_unborn_home_keeps_private_files_and_preexisting_skills(self):
        self.git("init", "-q")
        custom = self.home / "skills/learn/SKILL.md"
        custom.parent.mkdir(parents=True)
        custom.write_text("personal")
        (self.home / "private").write_text("unrelated")
        init_home.run(SimpleNamespace(no_seed=False))
        self.assertTrue(self.git("rev-parse", "--verify", "HEAD"))
        self.assertFalse(self.git("ls-files", "private", "skills/learn"))
        (self.home / "draft").write_text("unrelated")
        self.git("add", "private")
        (self.home / "library.md").unlink()
        report = upgrade.upgrade_home(self.home)
        self.assertIn("skills/learn", report["skipped_modified"])
        self.assertEqual(custom.read_text(), "personal")
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "private")
        self.assertFalse(self.git("ls-files", "draft"))

    def test_sync_preserves_modified_and_renamed_copies(self):
        source = self.home / "skills/example"
        source.mkdir(parents=True)
        (source / "SKILL.md").write_text("example")
        provider = self.base / "provider"
        with patch.object(sync, "providers", return_value={"test": SimpleNamespace(skills_dir=provider)}):
            sync.refresh(self.home, force_copy=True)
            dest = provider / "example"
            (dest / "notes").write_text("personal")
            self.assertEqual(sync.refresh(self.home), 1)
            sync.unsync(self.home)
            self.assertEqual((dest / "notes").read_text(), "personal")
            (dest / "notes").unlink()
            dest.rename(provider / "renamed")
            sync.unsync(self.home)
            self.assertTrue((provider / "renamed/SKILL.md").exists())

    def test_import_rejects_nested_links(self):
        src = self.base / "external"
        (src / "assets").mkdir(parents=True)
        (src / "SKILL.md").write_text("example")
        try:
            (src / "assets/link").symlink_to(src / "SKILL.md")
        except OSError as exc:
            self.skipTest(str(exc))
        with self.assertRaisesRegex(ValueError, "links"):
            skills.install_external(SimpleNamespace(source=src, name=None))

    def test_toml_subtables_comments_crlf_and_quoting(self):
        raw = ('[mcp_servers.wayslate] # old\r\ncommand="one"\r\n'
               '[mcp_servers.wayslate.env]\r\nX="test"\r\n  [other]\r\nx=1\r\n')
        command = 'C:\\My "App"\\tools'
        result = client_config.edit_toml(raw, command, False)
        self.assertIn("  [other]\r\nx=1\r\n", result)
        self.assertEqual(tomllib.loads(result)["mcp_servers"]["wayslate"]["command"], command)
        self.assertEqual(tomllib.loads(result)["mcp_servers"]["wayslate"]["env"], {"X": "test"})
        self.assertEqual(client_config.edit_toml(result, command, False), result)
        self.assertEqual(tomllib.loads(client_config.edit_toml(raw, "", True)), {"other": {"x": 1}})

    def test_jsonc_keeps_comments_and_other_servers(self):
        raw = '{// note\r\n"servers":{"other":{"url":"https://test.invalid/"},}, /* keep */ "x":1,}'
        added = client_config.edit_json(raw, "servers", {"command": "cmd"}, jsonc=True)
        self.assertIn('"wayslate"', added)
        self.assertEqual(client_config.edit_json(added, "servers", None, jsonc=True), raw)

    def test_stdio_null_and_malformed_frame_keep_session(self):
        data = b'null\nContent-Length: 1\r\n\r\n?{"jsonrpc":"2.0","id":1,"method":"ping"}\n'
        inp, out = io.BytesIO(data), io.BytesIO()
        with patch.object(sys, "stdin", SimpleNamespace(buffer=inp)), patch.object(sys, "stdout", SimpleNamespace(buffer=out)):
            mcp_server.serve_stdio()
        out.seek(0)
        self.assertEqual(mcp_server._read_stdio_message(out)[0]["error"]["code"], -32600)
        self.assertEqual(mcp_server._read_stdio_message(out)[1], "lsp")
        self.assertEqual(mcp_server._read_stdio_message(out)[0]["id"], 1)
        self.assertFalse(mcp_server._normalize_host_header("[::1]extra"))
        self.assertFalse(mcp_server._normalize_host_header("localhost:65536"))

    def test_partial_index_and_legacy_filter(self):
        src = self.home / "skills/demo"
        dep = src / "node_modules/pkg.md"
        dep.parent.mkdir(parents=True)
        dep.write_text("dependency")
        (src / "SKILL.md").write_text('password = "synthetic"\n\nSafe note')
        roots = store.roots(self.home, {}, "demo")
        with store.database(self.home) as db, patch.object(store, "has_secret", return_value=False):
            store.update(db, roots, full=True)
            db.execute("UPDATE settings SET signature='old-policy'")
        with store.database(self.home) as db:
            store.update(db, roots)
        with store.database(self.home) as db:
            store.update(db, roots, home_paths=["skills/demo/node_modules/pkg.md"])
            self.assertEqual([row[0] for row in db.execute("SELECT text FROM chunks")], ["Safe note"])

    def test_headings_and_fences(self):
        lines = ["# Topic\n", "## Detail\n", "\n", "Body\n"]
        self.assertEqual(list(store.sections(lines)), [(1, 4, "".join(lines).rstrip())])
        self.assertFalse(query.cited("Claim [ref].\n~~~\ncode", {"ref"}))
        self.assertTrue(query.cited("Claim [ref].\n~~~\ncode\n~~~", {"ref"}))

    def test_receipt_rejects_mismatched_branch_and_nonincreasing_epoch(self):
        self.git("init", "-q", "-b", "main")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "--allow-empty", "-qm", "first")
        args = SimpleNamespace(user="demo", task="first", epoch=1, write_receipt=Path("status.json"), json=False)
        with self.assertRaisesRegex(ValueError, "matching user branch"):
            team_status._write_branch_receipt(self.home, args)
        self.git("switch", "-qc", "user/demo")
        team_status._write_branch_receipt(self.home, args)
        args.task = "changed"
        with self.assertRaisesRegex(ValueError, "higher epoch"):
            team_status._write_branch_receipt(self.home, args)

    def test_remote_namesake_survives_divergence(self):
        self.git("init", "-q", "-b", "main")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "--allow-empty", "-qm", "first")
        self.git("branch", "user/demo/topic")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "--allow-empty", "-qm", "next")
        self.git("update-ref", "refs/remotes/team/user/demo/topic", "HEAD")
        self.assertEqual(user_branches(self.home, include_remote=True, remote="team"),
                         ["team/user/demo/topic", "user/demo/topic"])

    def test_storage_policy_and_preserving_archive(self):
        os.environ.pop("CODEX_HOME")  # the CODEX_ prefix marks an agent session
        with self.assertRaises(StorageConnectorError):
            LocalFsConnector(dict(self.manifest, storage_boundary="CLOUD_ONLY"))
        with self.assertRaises(StorageConnectorError):
            LocalFsConnector(dict(self.manifest, write_policy="read_only")).stage_proposal("p", "abc")
        conn = LocalFsConnector(self.manifest, approval_state=self.base / "approvals")
        conn.stage_proposal("p", "approved")
        with self.assertRaises(StorageConnectorError):
            conn.stage_proposal("p", "replacement")
        with self.assertRaises(StorageConnectorError):
            conn.commit_approved("p", "proposals/p")
        (self.home / ".doc.tmp").write_text("unrelated")
        with self.assertRaisesRegex(StorageConnectorError, "APPROVAL_REQUIRED"):
            conn.commit_approved("p", "doc")
        issue_approval_receipt(conn, "p", "doc", confirm=lambda request, preview: True)
        conn.commit_approved("p", "doc")
        self.assertEqual((self.home / ".doc.tmp").read_text(), "unrelated")
        with self.assertRaises(StorageConnectorError):
            conn.stage_proposal("p", "again")
        conn.stage_proposal("p2", "another")
        with self.assertRaises(StorageConnectorError):
            conn.commit_approved("p2", "doc")

    def test_webdav_paths_etag_and_errors(self):
        os.environ.pop("CODEX_HOME")  # the CODEX_ prefix marks an agent session
        conn = WebDavConnector(dict(self.manifest, backend_type="nextcloud_webdav",
                                    root_locator="https://example.invalid/dav/docs"),
                               approval_state=self.base / "approvals")
        xml = b'<d:multistatus xmlns:d="DAV:"><d:response><d:href>/dav/docs/A%20&amp;%20B.md</d:href></d:response></d:multistatus>'
        with patch.object(conn, "_request", return_value=Response(xml)):
            self.assertEqual(conn._url(conn.list()[0]["path"]), "https://example.invalid/dav/docs/A%20%26%20B.md")
        calls = []

        def server(method, path, data=None, extra_headers=None, *, timeout=None):
            calls.append((method, path, extra_headers or {}))
            if path == "applied/demo" and method == "HEAD":
                raise HTTPError("", 404, "", {}, None)
            response = Response(b"abc" if method == "GET" else b"")
            if path == "file" and not any(call[:2] == ("PUT", "file") for call in calls):
                response.headers = {"ETag": '"rev1"'}
            return response

        with patch.object(conn, "_request", side_effect=server):
            with self.assertRaisesRegex(StorageConnectorError, "APPROVAL_REQUIRED"):
                conn.commit_approved("demo", "file", expected_revision="rev1")
            self.assertNotIn("PUT", [call[0] for call in calls])
            issue_approval_receipt(conn, "demo", "file", expected_revision="rev1", confirm=lambda *_: True)
            result = conn.commit_approved("demo", "file", expected_revision="rev1")
        self.assertEqual(next(c[2]["If-Match"] for c in calls if c[:2] == ("PUT", "file")), '"rev1"')
        self.assertEqual(next(c[2]["If-Match"] for c in calls if c[0] == "DELETE"), '"rev2"')
        self.assertEqual(result["revision"], "rev2")
        with patch.object(conn, "_request", side_effect=TimeoutError), self.assertRaises(TimeoutError):
            conn.stat_revision("file")
        with patch.object(conn, "_request", side_effect=HTTPError("", 404, "", {}, None)):
            self.assertFalse(conn.stat_revision("file")["exists"])

    def test_no_redirect_and_embedding_endpoint(self):
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, "", {}, "https://other.invalid/"))
        with patch.object(embeddings, "open_direct", return_value=Response(b'{"data":[{"embedding":[1]}]}')) as send:
            embeddings.OpenAICompatibleEmbeddings("https://example.invalid/v1").embed(["ok"])
            self.assertEqual(send.call_args.args[0].full_url, "https://example.invalid/v1/embeddings")
