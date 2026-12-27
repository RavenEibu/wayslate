"""Operator approvals and bounded WebDAV behavior against an in-process server."""
import hashlib
import json
import os
import sys
import tempfile
import threading
import unittest
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote, unquote

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "examples/storage-connector")]

import storage_connector_drivers as sc
from wayslate import common


def approve(request, preview):
    return True


class DavHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, body=b"", **headers):
        self.send_response(code)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def handle_dav(self):
        dav = self.server.dav
        path = unquote(self.path).removeprefix("/dav").strip("/")
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        dav["log"].append((self.command, path, self.headers.get("Depth")))
        files, folders = dav["files"], dav["folders"]
        etag = f'"{hashlib.md5(files[path]).hexdigest()}"' if path in files else None
        if self.command == "PROPFIND":
            if path not in folders:
                return self.reply(404)
            rows = [(path, True)] + [(p, p in folders) for p in sorted({*folders, *files})
                                     if p and p != path and p.rpartition("/")[0] == path]
            xml = "".join(
                f"<d:response><d:href>/dav/{escape(quote(p))}{'/' if is_dir else ''}</d:href><d:propstat><d:prop>"
                f"<d:resourcetype>{'<d:collection/>' if is_dir else ''}</d:resourcetype></d:prop></d:propstat></d:response>"
                for p, is_dir in rows) + dav.get("extra", "")
            return self.reply(207, f'<d:multistatus xmlns:d="DAV:">{xml}</d:multistatus>'.encode())
        if self.command == "MKCOL":
            if path in folders:
                return self.reply(405)
            folders.add(path)
            return self.reply(201)
        if self.command in ("GET", "HEAD"):
            return self.reply(200, files[path], ETag=etag) if etag else self.reply(404)
        matches, absent = self.headers.get("If-Match"), self.headers.get("If-None-Match")
        if (matches and matches != etag) or (absent == "*" and etag):
            return self.reply(412)
        if self.command == "PUT":
            if path.rpartition("/")[0] not in folders:
                return self.reply(409)
            files[path] = body
            if path in dav["drop_reply_for"]:
                dav["drop_reply_for"].remove(path)
                self.close_connection = True
                return None
            return self.reply(201)
        if etag is None:
            return self.reply(404)
        del files[path]
        return self.reply(204)

    do_GET = do_HEAD = do_PUT = do_DELETE = do_PROPFIND = do_MKCOL = handle_dav


class Base(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, isolated_env(self.base), clear=True))
        os.environ.pop("CODEX_HOME")  # the CODEX_ prefix marks an agent session
        self.state = self.base / "approvals"

    def manifest(self, backend, root, **changes):
        return {
            "schema_version": "wayslate-storage-connector/v1", "connector_id": "demo",
            "backend_type": backend, "root_locator": str(root),
            "approval_mode": "proposal_folder", "write_policy": "approved_apply",
            "capabilities": dict(versioning=False, atomic_cas=True, offline_cache=True,
                                 branch_review=False, binary_attachments=True),
            "auth": {"mode": "none"}, **changes}


class LocalApprovals(Base):
    def setUp(self):
        super().setUp()
        self.root = self.base / "vault"
        self.root.mkdir()
        (self.root / "doc.md").write_text("one")
        self.conn = sc.open_connector(self.manifest("local_fs", self.root), approval_state=self.state)
        self.rev = self.conn.read("doc.md")[1]

    def commit(self, name="p", target="doc.md", rev=None):
        return self.conn.commit_approved(name, target, expected_revision=rev or self.rev)

    def approve(self, name="p", target="doc.md", rev=None, **options):
        return sc.issue_approval_receipt(self.conn, name, target, expected_revision=rev or self.rev,
                                         **{"confirm": approve, **options})

    def test_receipt_binds_every_field_and_works_once(self):
        self.conn.stage_proposal("p", "two")
        request = self.approve()
        self.assertEqual((request["connector_id"], request["operation"], request["target_path"],
                          request["expected_target_revision"], request["proposal_sha256"], request["decision"]),
                         ("demo", "commit_approved", "doc.md", self.rev,
                          hashlib.sha256(b"two").hexdigest(), "APPROVE"))
        for attempt in (lambda: self.commit(target="other.md"), lambda: self.commit(rev="sha256:0")):
            with self.assertRaises(sc.StorageConnectorError):
                attempt()
        # Swapping the staged bytes after the approval invalidates it.
        (self.root / "proposals/p").write_text("evil")
        with self.assertRaisesRegex(sc.StorageConnectorError, "APPROVAL_REQUIRED"):
            self.commit()
        (self.root / "proposals/p").write_text("two")
        self.assertTrue(self.commit()["proposal_removed"])
        self.assertEqual((self.root / "applied/p").read_text(), "two")
        # Replaying the same content over the same revision needs a new decision.
        (self.root / "doc.md").write_text("one")
        self.conn.stage_proposal("again", "two")
        with self.assertRaisesRegex(sc.StorageConnectorError, "APPROVAL_REQUIRED"):
            self.commit("again")

    def test_another_connector_or_root_cannot_spend_the_receipt(self):
        self.conn.stage_proposal("p", "two")
        self.approve()
        twin = self.base / "twin"
        twin.mkdir()
        (twin / "doc.md").write_text("one")
        for changes in ({"root_locator": str(twin)}, {"connector_id": "elsewhere"}):
            other = sc.open_connector(self.manifest("local_fs", self.root, **changes), approval_state=self.state)
            if "root_locator" in changes:
                other.stage_proposal("p", "two")
            with self.assertRaisesRegex(sc.StorageConnectorError, "APPROVAL_REQUIRED"):
                other.commit_approved("p", "doc.md", expected_revision=self.rev)

    def test_rejection_expiry_and_cancellation(self):
        self.conn.stage_proposal("p", "two")
        self.approve()
        self.approve(decision="REJECT")
        with self.assertRaisesRegex(sc.StorageConnectorError, "did not approve"):
            self.commit()
        with self.assertRaisesRegex(sc.StorageConnectorError, "cancelled"):
            self.approve(confirm=lambda *_: False)
        self.approve()
        with patch.object(sc.time, "time", return_value=sc.time.time() + sc.APPROVAL_SECONDS + 1):
            with self.assertRaisesRegex(sc.StorageConnectorError, "expired"):
                self.commit()
        self.assertEqual((self.root / "doc.md").read_text(), "one")

    def test_issuer_needs_a_terminal_and_refuses_agent_sessions(self):
        self.conn.stage_proposal("p", "two")
        with patch.object(sys, "stdin") as stdin:
            stdin.isatty.return_value = False
            with self.assertRaisesRegex(sc.StorageConnectorError, "terminal"):
                self.approve(confirm=None)
            stdin.isatty.return_value = True
            with patch("builtins.input", side_effect=["doc.md", "no"]), patch("builtins.print"):
                with self.assertRaisesRegex(sc.StorageConnectorError, "cancelled"):
                    self.approve(confirm=None)
            with patch("builtins.input", side_effect=["doc.md", "APPROVE"]), patch("builtins.print") as shown:
                self.approve(confirm=None)
            self.assertIn("+two", shown.call_args_list[0].args[0])
        with patch.dict(os.environ, CLAUDECODE="1"), self.assertRaisesRegex(sc.StorageConnectorError, "agent"):
            self.approve()
        self.assertNotIn("\x1b", sc._printable("a\x1b[2Jb"))

    def test_state_directory_rules(self):
        self.conn.stage_proposal("p", "two")
        for unsafe in (self.root / "state", self.base):
            conn = sc.open_connector(self.conn.manifest, approval_state=unsafe)
            with self.assertRaisesRegex(sc.StorageConnectorError, "outside"):
                sc.issue_approval_receipt(conn, "p", "doc.md", expected_revision=self.rev, confirm=approve)
        if os.name != "nt":
            self.state.mkdir()
            self.state.chmod(0o777)
            with self.assertRaisesRegex(sc.StorageConnectorError, "deny group"):
                self.approve()

    def test_interrupted_archive_recovers_without_second_approval(self):
        self.conn.stage_proposal("p", "two")
        self.approve()
        real = common.atomic_write

        def fail_on_archive(path, contents, **options):
            if path.parent.name == "applied":
                raise OSError("disk full")
            real(path, contents, **options)

        with patch.object(common, "atomic_write", fail_on_archive), self.assertRaises(OSError):
            self.commit()
        self.assertEqual((self.root / "doc.md").read_text(), "two")
        self.assertFalse((self.root / "applied/p").exists())
        self.assertEqual(self.commit()["archived_proposal"], "applied/p")
        self.assertEqual((self.root / "applied/p").read_text(), "two")
        with self.assertRaises(sc.StorageConnectorError):
            self.commit()

    def test_cache_needs_capability_and_prunes_only_its_own_files(self):
        manifest = self.manifest("local_fs", self.root)
        manifest["capabilities"]["offline_cache"] = False
        cache = self.base / "cache"
        with self.assertRaisesRegex(sc.StorageConnectorError, "offline_cache"):
            sc.open_connector(manifest).sync_cache(cache)
        self.assertFalse(cache.exists())
        (self.root / "sub").mkdir()
        for name in ("sub/gone.md", "edited.md"):
            (self.root / name).write_text("x")
        self.conn.sync_cache(cache)
        (cache / "mine.md").write_text("unmanaged")
        (cache / "edited.md").write_text("local change")
        for name in ("sub/gone.md", "edited.md"):
            (self.root / name).unlink()
        report = self.conn.sync_cache(cache)
        self.assertEqual((report["pruned_files"], report["kept_modified"]), (1, ["edited.md"]))
        self.assertEqual(sorted(p.name for p in cache.iterdir()),
                         [".wayslate-cache.json", "doc.md", "edited.md", "mine.md"])
        record = json.loads((cache / ".wayslate-cache.json").read_text())
        record["files"]["../outside.md"] = "sha256:0"
        (cache / ".wayslate-cache.json").write_text(json.dumps(record))
        with self.assertRaises(sc.StorageConnectorError):
            self.conn.sync_cache(cache)
        other = sc.open_connector(self.manifest("local_fs", self.root, connector_id="other"))
        with self.assertRaisesRegex(sc.StorageConnectorError, "another connector"):
            other.sync_cache(cache)


class WebDav(Base):
    def setUp(self):
        super().setUp()
        server = ThreadingHTTPServer(("127.0.0.1", 0), DavHandler)
        self.dav = server.dav = {"files": {}, "folders": {""}, "log": [], "drop_reply_for": []}
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}/dav"
        self.conn = self.connect()

    def connect(self, **limits):
        return sc.WebDavConnector(self.manifest("nextcloud_webdav", self.url),
                                  approval_state=self.state, limits=limits)

    def approve(self, name, target, rev=None):
        return sc.issue_approval_receipt(self.conn, name, target, expected_revision=rev, confirm=approve)

    def test_commit_needs_a_receipt_and_archives_exact_bytes(self):
        self.dav["files"]["doc.md"] = b"one"
        rev = self.conn.read("doc.md")[1]
        self.conn.stage_proposal("p", "two")  # creates proposals/ on a fresh server
        with self.assertRaisesRegex(sc.StorageConnectorError, "already staged"):
            self.conn.stage_proposal("p", "three")
        with self.assertRaisesRegex(sc.StorageConnectorError, "APPROVAL_REQUIRED"):
            self.conn.commit_approved("p", "doc.md", expected_revision=rev)
        self.assertEqual(self.dav["files"]["doc.md"], b"one")
        self.approve("p", "doc.md", rev)
        result = self.conn.commit_approved("p", "doc.md", expected_revision=rev)
        self.assertTrue(result["proposal_removed"])
        self.assertEqual(self.dav["files"], {"doc.md": b"two", "applied/p": b"two"})
        with self.assertRaisesRegex(sc.StorageConnectorError, "already archived"):
            self.conn.stage_proposal("p", "again")
        self.conn.stage_proposal("new", "fresh")
        self.approve("new", "deep/er/file.md")
        self.conn.commit_approved("new", "deep/er/file.md")
        self.assertEqual(self.dav["files"]["deep/er/file.md"], b"fresh")

    def test_stale_target_does_not_spend_the_receipt(self):
        self.dav["files"]["doc.md"] = b"one"
        rev = self.conn.read("doc.md")[1]
        self.conn.stage_proposal("p", "two")
        self.approve("p", "doc.md", rev)
        self.dav["files"]["doc.md"] = b"changed"
        with self.assertRaisesRegex(sc.StorageConnectorError, "STALE_WRITE"):
            self.conn.commit_approved("p", "doc.md", expected_revision=rev)
        self.dav["files"]["doc.md"] = b"one"
        self.conn.commit_approved("p", "doc.md", expected_revision=rev)

    def test_lost_reply_recovers_and_changed_proposal_is_kept(self):
        self.conn.stage_proposal("p", "two")
        self.approve("p", "doc.md")
        self.dav["drop_reply_for"].append("doc.md")
        with self.assertRaises(OSError):
            self.conn.commit_approved("p", "doc.md")
        self.assertEqual(self.dav["files"]["doc.md"], b"two")
        writes = sum(entry[:2] == ("PUT", "doc.md") for entry in self.dav["log"])
        self.conn.commit_approved("p", "doc.md")
        self.assertEqual(writes, sum(entry[:2] == ("PUT", "doc.md") for entry in self.dav["log"]))
        self.assertEqual(self.dav["files"]["applied/p"], b"two")
        self.conn.stage_proposal("q", "three")
        self.approve("q", "q.md")
        real = self.conn._archive

        def edited_meanwhile(*args):
            self.dav["files"]["proposals/q"] = b"newer draft"
            return real(*args)

        with patch.object(self.conn, "_archive", edited_meanwhile):
            self.assertFalse(self.conn.commit_approved("q", "q.md")["proposal_removed"])
        self.assertEqual(self.dav["files"]["proposals/q"], b"newer draft")
        self.assertEqual(self.dav["files"]["applied/q"], b"three")

    def test_listing_is_breadth_first_and_bounded(self):
        self.dav["folders"].update({"a", "a/b", "a/b/c"})
        self.dav["files"].update({"top.md": b"", "a/one.md": b"", "a/b/c/deep & odd.md": b"", ".hidden": b""})
        self.assertEqual([i["path"] for i in self.conn.list()], ["a/b/c/deep & odd.md", "a/one.md", "top.md"])
        self.assertEqual([i["path"] for i in self.conn.list("a/b")], ["a/b/c/deep & odd.md"])
        self.assertEqual(self.conn.list("missing"), [])
        self.assertEqual({entry[2] for entry in self.dav["log"] if entry[0] == "PROPFIND"}, {"1"})
        for limits, message in (({"depth": 2}, "depth"), ({"collections": 2}, "collection"),
                                ({"bytes": 400}, "size"), ({"seconds": 0}, "time")):
            with self.assertRaisesRegex(sc.StorageConnectorError, message):
                self.connect(**limits).list()

    def test_hostile_hrefs_are_rejected(self):
        for href in ("https://other.invalid/dav/x", "/elsewhere/x", "/dav/../secret", "/dav/a/b", "/dav/a%2Fb",
                     "/dav/x?y=1", "/dav/%2e%2e", ""):
            self.dav["extra"] = f"<d:response><d:href>{href}</d:href></d:response>"
            with self.assertRaises(sc.StorageConnectorError, msg=href):
                self.conn.list()
        # A server that lists a collection as its own child cannot loop the walk.
        self.dav["extra"] = "<d:response><d:href>/dav/</d:href></d:response>"
        self.assertEqual(self.conn.list(), [])

    def test_cache_survives_an_incomplete_listing(self):
        self.dav["folders"].add("a")
        self.dav["files"].update({"a/x.md": b"x", "y.md": b"y"})
        cache = self.base / "cache"
        self.conn.sync_cache(cache)
        with self.assertRaises(sc.StorageConnectorError):
            self.connect(collections=1).sync_cache(cache)
        self.assertTrue((cache / "a/x.md").is_file())
        del self.dav["files"]["a/x.md"]
        self.assertEqual(self.conn.sync_cache(cache)["pruned_files"], 1)
        self.assertFalse((cache / "a").exists())


if __name__ == "__main__":
    unittest.main()
