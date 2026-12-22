"""What may enter the index, who may see it, and which source leads an answer."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "tools/bin/wayslate"
sys.path.insert(0, str(ROOT / "tools"))

import context_doctor
from modules.knowledge import embeddings, query, relations, store
from wayslate import index, start


class ReferenceTests(unittest.TestCase):
    def test_only_configured_roots_and_file_targets_cross_roots(self):
        names = {"vault", "manual"}
        for prose in ("17:00", "80:20", "python:3.12", "python:3.x", "Regla:siempre", "Regla:siempre.", "mailto:a",
                      "tel:123", "http:x", "https:x.md", "C:/Users/a.md", "https://example.invalid/a.md",
                      "localhost:8080/index.html", "node:20.1-alpine"):
            self.assertIsNone(relations.parse_reference(prose, names), prose)
        for raw, expected in {
            "vault:hidden": ("vault", "hidden"), "Vault:hidden": ("vault", "hidden"),
            "vault:17": ("vault", "17"), "unknown:notes.md": ("unknown", "notes.md"),
            "unknown:notes:L3-L4@abc": ("unknown", "notes", 3, 4, "abc"),
            "manual:a%20b.md#part": ("manual", "a b.md"), "../other/a.md": (None, "../other/a.md"),
        }.items():
            found = relations.parse_reference(raw, names)
            self.assertEqual(tuple(found)[:len(expected)], expected, raw)


class Fixture(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = isolated_env(self.base)
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        self.home = self.base / "home"
        self.project = self.base / "project"
        self.project.mkdir()

    def write(self, base, files):
        for name, text in files.items():
            (base / name).parent.mkdir(parents=True, exist_ok=True)
            (base / name).write_text(text, encoding="utf-8")

    def configure(self, text=None):
        self.write(self.home, {"config/knowledge.toml": text or '[roots.project]\npath="../project"\nvisibility="shared"\n'})

    def cli(self, *args, code=0):
        result = subprocess.run([sys.executable, str(BIN), *args], env=self.env, cwd=self.base,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    def ask(self, *args):
        return json.loads(self.cli("ask", "--json", *args).stdout)["chunks"]

    def paths(self):
        with store.database(self.home, readonly=True) as db:
            return {f"{r[0]}:{r[1]}" for r in db.execute("SELECT DISTINCT repo,path FROM chunks")}


class SelectionTests(Fixture):
    HOME = {"rules/core.md": "Core.", "rules/user.md": "Mine.", "rules/AGENTS.md": "Entry.", "library.md": "Shelf.",
            "skills/a/SKILL.md": "Skill.", "learning/applied/a.md": "Lesson.", "learning/applied/a.patch": "+old",
            "learning/Inbox/a.md": "Raw.", "learning/proposals/a.md": "Draft.", "learning/decisions/a.md": "Record."}
    PROJECT = {"context.md": "State.", "decisions/001.md": "Accepted.", "PROPOSALS.md": "Draft.",
               "docs/PROPOSALS.md": "How proposals work.", "Proposals/a.md": "Draft.", "tasks/x/Candidates/a.md": "Draft.",
               "fix.PATCH": "+x", "docs/candidates-guide.md": "Guide."}
    INDEXED = {"home:rules/core.md", "home:rules/user.md", "home:library.md", "home:skills/a/SKILL.md",
               "home:learning/applied/a.md", "project:context.md", "project:decisions/001.md",
               "project:docs/PROPOSALS.md", "project:docs/candidates-guide.md"}

    def test_full_and_incremental_indexing_apply_the_same_exclusions(self):
        self.configure('[roots.project]\npath="../project"\nvisibility="shared"\ninclude=["*"]\n')
        self.write(self.home, self.HOME)
        self.write(self.project, self.PROJECT)
        with store.database(self.home) as db:
            store.update(db, index.sources())
        self.assertEqual(self.paths(), self.INDEXED)
        with store.database(self.home) as db:
            store.update(db, index.sources(), home_paths=list(self.HOME))
        self.assertEqual(self.paths(), self.INDEXED)
        findings = context_doctor.diagnose_home(self.home)
        self.assertNotIn("STALE_INDEX", {f["id"] for f in findings}, findings)
        self.write(self.home, {"rules/user.md": "Changed."})
        self.assertIn("STALE_INDEX", {f["id"] for f in context_doctor.diagnose_home(self.home)})

    def test_a_root_inside_the_home_cannot_reach_the_inbox(self):
        self.write(self.home, self.HOME)
        self.configure('[roots.learning]\npath="learning"\nvisibility="shared"\ninclude=["*"]\n')
        with store.database(self.home) as db:
            store.update(db, index.sources())
        self.assertEqual({p for p in self.paths() if p.startswith("learning:")}, {"learning:applied/a.md"})

    def test_example_decision_stays_searchable(self):
        root = store.Root("garden", ROOT / "examples/individual", "shared", "", ("*.md",), ())
        self.assertIn("decisions/001-drip-schedule.md", [path for path, _ in store.files(root, {root.path})])


class ProjectionTests(Fixture):
    def test_prose_and_declared_sources_stay_visible_but_other_paths_do_not(self):
        self.configure('[roots.project]\npath="../project"\nvisibility="shared"\n'
                       f'[roots.vault]\npath="../vault"\nowner={json.dumps(index.login())}\n')
        self.write(self.base / "vault", {"secret.md": "Restricted."})
        self.write(self.project, {
            "CONTEXT.toml": '[[sources]]\nid="code"\npath="../code"\n[[sources]]\nid="bad"\npath="../vault"\n',
            "times.md": "needle at 17:00, split 80:20, python:3.12, Regla:siempre, mailto:sam@example.invalid.",
            "docs/up.md": "needle, see [map](../times.md).",
            "code.md": "needle in [source](../code/app.py).",
            "stray.md": "needle in ../elsewhere/notes.md.",
            "climb.md": "needle in [notes](../vault/secret.md).",
            "root.md": "needle in vault:secret.",
            "unknown.md": "needle in attic:secret.md.",
        })
        self.cli("index", "build")
        shared = {c["path"] for c in self.ask("needle", "--shared", "--budget", "9000")}
        self.assertEqual(shared, {"times.md", "docs/up.md", "code.md"})
        own = {c["path"] for c in self.ask("needle", "--budget", "9000")}
        self.assertEqual(own, shared | {"climb.md", "root.md"} | ({"secret.md"} & own))

    def test_standing_rules_lead_matching_notes_only(self):
        self.configure()
        self.write(self.home, {"rules/user.md": "# Rules\n\n- Always write commit subjects in the imperative mood.\n"})
        self.write(self.project, {
            "notes.md": "How should commits read? Commits, commits, commits: the old commits style is past tense.",
            "archive/old.md": "How should I write commits? Write commits loudly. Commits write commits.",
            "goal.md": "The current goal is the lanternfish rehearsal.",
        })
        self.cli("index", "build")
        chunks = self.ask("How should I write commits?")
        self.assertEqual((chunks[0]["path"], chunks[0]["evidence_class"], chunks[0]["visibility"]),
                         ("rules/user.md", "standing rule", "private"))
        self.assertEqual(self.ask("What is the current goal?")[0]["path"], "goal.md")
        self.assertNotIn("rules/user.md", {c["path"] for c in self.ask("How should I write commits?", "--shared")})


class PolicyTests(Fixture):
    def setUp(self):
        super().setUp()
        self.configure()
        self.write(self.project, {"a.md": "needle", "proposals/b.md": "needle draft"})
        self.cli("index", "build")
        self.index = self.home / ".wayslate-state/index.sqlite"

    def age(self, **changes):
        """Rewrite the stored signature as an older kit would have left it."""
        with store.database(self.home) as db:
            data = json.loads(db.execute("SELECT signature FROM settings").fetchone()[0])
            data["index_policy"] = 2
            for root in data["roots"]:
                root.pop("inside_home", None)
                if root["name"] == "home":
                    root["include"] = ["library.md", "skills/*", "learning/applied/*"]
                else:
                    root.update(changes)
            db.execute("UPDATE settings SET signature=?", (json.dumps(data),))
            db.execute("INSERT INTO chunks SELECT NULL,repo,'proposals/b.md',start,end,'needle draft',revision,head,"
                       "mtime,digest,class,visibility,blob FROM chunks WHERE path='a.md'")

    def test_policy_only_mismatch_rebuilds_once(self):
        self.age()
        self.assertEqual([c["path"] for c in self.ask("needle")], ["a.md"])
        self.assertEqual(self.paths(), {"project:a.md"})
        self.assertNotIn("rebuilt", self.cli("ask", "needle").stderr)

    def test_read_only_and_owner_changes_fail_closed(self):
        self.age()
        before = self.index.read_bytes()
        self.assertIn("index update", self.cli("ask", "needle", "--read-only", code=1).stderr)
        self.assertEqual(self.index.read_bytes(), before)
        self.age(visibility="private", owner="someone")
        self.assertIn("source configuration changed", self.cli("ask", "needle", code=1).stderr)

    def test_upgrade_refreshes_replaced_files(self):
        self.cli("init-home")
        self.cli("index", "update")
        self.write(self.home, {"rules/core.md": "Outdated zebra."})
        self.cli("index", "update")
        self.assertTrue(self.ask("zebra"))
        self.cli("upgrade", "--no-sync")
        self.assertEqual(self.ask("zebra"), [])
        with store.database(self.home, readonly=True) as db:
            self.assertTrue(db.execute("SELECT 1 FROM chunks WHERE path='rules/core.md'").fetchone())


class StartTests(Fixture):
    def test_solo_is_private_to_the_os_login_and_team_is_shared(self):
        self.write(self.home, {"config/knowledge.toml": ""})
        with patch.object(start.index_cmd, "login", return_value="DOMAIN user"):
            start._register_knowledge_root(self.home, "solo", self.project)
        (self.base / "team").mkdir()
        start._register_knowledge_root(self.home, "team", self.base / "team", "team")
        saved = tomllib.loads((self.home / "config/knowledge.toml").read_text(encoding="utf-8"))["roots"]
        self.assertEqual((saved["solo"]["visibility"], saved["solo"]["owner"]), ("private", "DOMAIN user"))
        self.assertEqual(saved["team"]["visibility"], "shared")
        self.assertNotIn("owner", saved["team"])

    def test_display_name_never_becomes_the_owner(self):
        self.cli("start", str(self.project), "--name", "Demo", "--owner", "Sam Display", "--yes", "--no-sync")
        self.assertTrue(any(c["repo"] == "demo" for c in self.ask("Demo project context")))
        self.assertEqual(self.ask("Demo project context", "--shared"), [])


class Recorder:
    def __init__(self):
        self.sent = []

    def embed(self, texts):
        self.sent.extend(texts)
        return [[1.0, 0.0] if "diseño" in t or "architecture" in t else [0.0, 1.0] for t in texts]


class EmbeddingTests(Fixture):
    def test_only_visible_text_is_sent_and_no_lexical_overlap_is_needed(self):
        self.configure('[roots.project]\npath="../project"\nvisibility="shared"\n'
                       f'[roots.vault]\npath="../vault"\nowner={json.dumps(index.login())}\n')
        self.write(self.base / "vault", {"a.md": "PRIVATE architecture"})
        self.write(self.project, {"a.md": "The architecture.", "proposals/x.md": "DRAFT architecture"})
        # Enough home text to fill the whole batch if project text did not come first.
        self.write(self.home, {f"skills/s{n}/SKILL.md": f"Filler {n}." for n in range(140)})
        with store.database(self.home) as db:
            sources = index.sources()
            store.update(db, sources)
            shared, own = Recorder(), Recorder()
            found = query.pack(db, sources, None, "diseño", 4096, embedder=shared)
            query.pack(db, sources, index.login(), "diseño", 4096, embedder=own)
        self.assertEqual([c["path"] for c in found["chunks"]], ["a.md"])
        self.assertEqual(shared.sent, ["diseño", "The architecture."])
        self.assertIn("PRIVATE architecture", own.sent)
        self.assertNotIn("DRAFT architecture", own.sent)

    def test_lan_endpoint_warns_and_loopback_does_not(self):
        for url, warns in (("http://192.168.1.20:11434", True), ("http://user:pw@models.lan/v1", True),
                           ("http://127.0.0.1:11434", False), ("http://[::1]:1", False), ("http://localhost:1", False)):
            err = io.StringIO()
            with patch.dict(os.environ, WAYSLATE_EMBED_URL=url), contextlib.redirect_stderr(err):
                self.assertEqual(embeddings.from_env().endpoint, url)
            self.assertEqual("warning" in err.getvalue(), warns, url)
            self.assertNotIn("pw", err.getvalue())


if __name__ == "__main__":
    unittest.main()
