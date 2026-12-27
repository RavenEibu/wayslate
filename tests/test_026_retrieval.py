"""Search in 0.26: vectors without a ceiling, `wayslate index embed`, notes that link like Obsidian, word stems and `--since`."""
import contextlib
import http.server
import io
import json
import os
from array import array
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import context_doctor  # noqa: E402
from modules.knowledge import embeddings, query, relations, store  # noqa: E402
from tools import wayslate_http  # noqa: E402
from wayslate import ask, index, mcp_server  # noqa: E402
from wayslate.__main__ import main  # noqa: E402

OWNER = json.dumps(index.login())
SHARED = '[roots.garden]\npath = "../garden"\nvisibility = "shared"\n'
VAULT = f'[roots.vault]\npath = "../vault"\nowner = {OWNER}\n'
TOPICS = ("rose", "tulip", "harbour")


def vector(text):
    """A model that knows three topics. Its vectors do not have length one, like those of many real models."""
    return [5.0 * (topic in text.lower()) for topic in TOPICS] + [0.5]


class Model:
    """Counts what it is asked. ``slow`` names a word that makes a request outlast every deadline here."""
    endpoint, model = "http://127.0.0.1:9", "topics"

    def __init__(self, slow=None):
        self.asked, self.slow, self.release = [], slow, threading.Event()

    def embed(self, texts):
        self.asked.append(list(texts))
        if self.slow and any(self.slow in text for text in texts):
            self.release.wait(20)
        return [vector(text) for text in texts]


class Fixture(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = isolated_env(self.base)
        self.enterContext(mock.patch.dict(os.environ, self.env, clear=True))
        self.home, self.db = self.base / "home", self.base / "home/.wayslate-state/index.sqlite"
        self.enterContext(contextlib.chdir(self.base))

    def write(self, files):
        for name, text in files.items():
            path = self.base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))

    def configure(self, text):
        self.write({"home/config/knowledge.toml": text})

    def cli(self, *argv, code=0):
        """Return (standard output, standard error) of one command, run in this process because that is much faster."""
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", ["wayslate", *map(str, argv)]), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            try:
                result = main()
            except SystemExit as stop:
                result = stop.code
        self.assertEqual(result or 0, code, out.getvalue() + err.getvalue())
        return out.getvalue(), err.getvalue()

    def ask(self, question, *args):
        return json.loads(self.cli("ask", question, "--json", *args)[0])

    def found(self, question, *args):
        return [f"{chunk['repo']}:{chunk['path']}" for chunk in self.ask(question, *args)["chunks"]]

    def rows(self, sql, *values):
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            return db.execute(sql, values).fetchall()

    def serve(self):
        """A real endpoint on this machine. Returns the list of the texts of each request."""
        seen, case = [], self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                texts = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["input"]
                seen.append(texts)
                case.key = self.headers.get("Authorization")
                case.during_request()
                refused = any("poison" in text for text in texts)
                body = json.dumps({"data": [{"index": n, "embedding": vector(t)} for n, t in enumerate(texts)]}).encode()
                self.send_response(400 if refused else 200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"
        self.key, self.during_request = None, lambda: None
        return seen


class Settings(Fixture):
    def adapter(self, **table):
        return embeddings.from_config({"embeddings": {"url": "http://127.0.0.1:1", **table}})

    def test_the_file_and_then_the_environment(self):
        self.assertIsNone(embeddings.from_config({}))
        self.assertIsNone(embeddings.from_config({"embeddings": {"model": "m"}}))
        plain = self.adapter()
        self.assertEqual((plain.model, plain.api_key, plain.timeout, plain.max_uncached, plain.warning),
                         ("nomic-embed-text", None, 5.0, 64, None))
        os.environ["GARDEN_KEY"] = "from-the-named-variable"
        full = self.adapter(model="m", api_key_env="GARDEN_KEY", timeout=9, max_uncached=0)
        self.assertEqual((full.model, full.api_key, full.timeout, full.max_uncached), ("m", "from-the-named-variable", 9.0, 0))
        os.environ.update(WAYSLATE_EMBED_URL="http://[::1]:2/", WAYSLATE_EMBED_MODEL="other", WAYSLATE_EMBED_API_KEY="direct",
                          WAYSLATE_EMBED_TIMEOUT="1.5", WAYSLATE_EMBED_MAX_UNCACHED="7")
        over = self.adapter(model="m", api_key_env="GARDEN_KEY", timeout=9)
        self.assertEqual((over.endpoint, over.model, over.api_key, over.timeout, over.max_uncached),
                         ("http://[::1]:2", "other", "direct", 1.5, 7))

    def test_a_literal_key_stops_everything_and_is_never_repeated(self):
        message = "use api_key_env instead of storing an API key in config/knowledge.toml"
        with self.assertRaises(ValueError) as caught:
            self.adapter(api_key="do-not-show")
        self.assertEqual(str(caught.exception), message)
        self.write({"garden/a.md": "Rose.\n"})
        self.configure('[embeddings]\napi_key = "do-not-show"\n' + SHARED)  # also without an address
        shown = "".join(self.cli("ask", "rose", code=1))
        self.assertIn(message, shown)
        self.assertNotIn("do-not-show", shown)

    def test_wrong_types_ranges_and_names(self):
        for table in ({"timeout": 0}, {"timeout": -1}, {"timeout": True}, {"timeout": "5"}, {"timeout": float("nan")},
                      {"timeout": float("inf")}, {"max_uncached": -1}, {"max_uncached": 1.5}, {"max_uncached": True},
                      {"url": 3}, {"url": "localhost:11434"}, {"model": ""}, {"model": ["m"]}, {"api_key_env": 1},
                      {"api_key_env": "not-a-name"}, {"modle": "m"}):
            with self.subTest(table), self.assertRaises(ValueError) as caught:
                self.adapter(**table)
            self.assertIn(next(iter(table)), str(caught.exception))
            self.assertNotIn("not-a-name", str(caught.exception))
        with self.assertRaises(ValueError):
            embeddings.from_config({"embeddings": "http://127.0.0.1"})
        for name, value in (("TIMEOUT", "soon"), ("TIMEOUT", "0"), ("MAX_UNCACHED", "1.5")):
            with mock.patch.dict(os.environ, {f"WAYSLATE_EMBED_{name}": value}), self.assertRaises(ValueError) as caught:
                self.adapter()
            self.assertIn(f"WAYSLATE_EMBED_{name}", str(caught.exception))

    def test_the_warning_is_data_and_the_loopback_rule_is_the_shared_one(self):
        self.assertIs(embeddings.is_loopback, wayslate_http.is_loopback)
        self.assertFalse(hasattr(embeddings, "_is_loopback"))
        for url, host in (("http://192.0.2.7:1", "192.0.2.7"), ("https://sam:pw@models.example.invalid/v1", "models.example.invalid"),
                          ("http://localhost:1", None), ("http://127.8.8.8", None)):
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                warning = self.adapter(url=url).warning
            self.assertEqual(err.getvalue(), "")
            self.assertEqual(warning is None, host is None, url)
            if host:
                self.assertIn(host, warning)
                self.assertNotIn("pw", warning)

    def test_ask_names_the_host_only_when_the_answer_stays_here(self):
        self.write({"garden/a.md": "Rose.\n"})
        self.configure('[embeddings]\nurl = "http://models.example.invalid"\ntimeout = 1\n' + SHARED)
        with mock.patch.object(embeddings.OpenAICompatibleEmbeddings, "embed", side_effect=OSError):
            private, shared = self.cli("ask", "rose")[1], self.cli("ask", "rose", "--shared")[1]
        self.assertIn("models.example.invalid", private)
        self.assertNotIn("models.example.invalid", shared)
        self.assertIn("warning: the embedding endpoint is outside this machine", shared)
        for text in (private, shared):
            self.assertIn("used word search only", text)

    def test_doctor_checks_the_table(self):
        self.write({"home/rules/core.md": "Core.\n"})
        for table, words in (('api_key = "do-not-show"\ntimeout = 0\ncolour = "red"', ("use api_key_env", "timeout in", "'colour'")),
                             ('url = "http://127.0.0.1:1"\ntimeout = 3', ())):
            self.configure(f"[embeddings]\n{table}\n" + SHARED)
            found = [item for item in context_doctor.diagnose_home(self.home) if item["id"] == "HOME_EMBEDDINGS_INVALID"]
            self.assertEqual([item["severity"] for item in found], ["ERROR"] * len(words))
            for word in words:
                self.assertEqual(sum(word in item["evidence"] for item in found), 1, word)
            self.assertNotIn("do-not-show", json.dumps(found))
        self.configure("embeddings = 3\n" + SHARED)
        self.assertIn("must be a table", self.cli("doctor", "--home", code=1)[0])


class Vectors(Fixture):
    def build(self, files, extra=""):
        self.write(files)
        self.configure(extra + SHARED)
        self.cli("index", "build")

    def cache(self, model, db, texts, scale=1.0, **options):
        """Store vectors the way 0.25 did: in single precision, with the length that the model gave them."""
        cache = embeddings.CachedEmbeddings(model, db, **options)
        db.executemany("INSERT INTO vectors VALUES(?,?,?)", (
            (embeddings.text_key(text), cache.space, array("f", [scale * x for x in vector(text)]).tobytes()) for text in texts))
        return cache

    def pack(self, db, question, embedder, **options):
        return query.pack(db, index.sources(), index.login(), question, 4096, embedder=embedder, **options)["chunks"]

    def test_every_stored_vector_competes(self):
        self.build({f"garden/n{n:03}.md": f"Filler tulip {n}.\n" if n != 250 else "The harbour opens at dawn.\n" for n in range(300)})
        with store.database(self.home, readonly=True) as db:
            texts = [row[0] for row in db.execute("SELECT text FROM chunks")]
            self.assertEqual(len(texts), 300)
            cache = self.cache(Model(), db, texts)
            chunks = self.pack(db, "Harbours?", cache)
        self.assertEqual(chunks[0]["path"], "n250.md")
        self.assertEqual(cache.inner.asked, [["Harbours?"]])  # nothing else had to be sent
        self.assertEqual((cache.failed, cache.partial, cache.new), (False, False, {}))

    def test_vectors_of_any_length_stay_valid(self):
        self.build({"garden/a.md": "A rose.\n", "garden/b.md": "Rose and tulip.\n"})
        with store.database(self.home, readonly=True) as db:
            cache = self.cache(Model(), db, ["A rose."], scale=0.01)
            self.cache(Model(), db, ["Rose and tulip."], scale=1000)
            for stored in cache.load_cached().values():
                self.assertAlmostEqual(embeddings.dot(stored, stored), 1.0, places=5)
            self.assertEqual(len(cache.load_cached({embeddings.text_key("A rose.")})), 1)
            self.assertEqual([chunk["path"] for chunk in self.pack(db, "rose", cache)], ["a.md", "b.md"])
            self.assertEqual(cache.new, {})

    def test_a_vector_of_another_size_is_made_again(self):
        self.build({"garden/a.md": "A rose.\n"})
        with store.database(self.home, readonly=True) as db:
            cache = embeddings.CachedEmbeddings(Model(), db)
            db.execute("INSERT INTO vectors VALUES(?,?,?)", (embeddings.text_key("A rose."), cache.space, array("f", [1.0]).tobytes()))
            asked, known = cache.score_all("rose", [(1, "A rose.")], uncached_order=[1])
        self.assertAlmostEqual(embeddings.dot(asked, known[1]), 1.0, places=5)
        self.assertEqual(list(cache.new), [embeddings.text_key("A rose.")])

    def test_new_passages_come_in_order_and_within_the_limit(self):
        self.build({"home/skills/a/SKILL.md": "Home rose.\n", **{f"garden/n{n}.md": f"Note {n} tulip.\n" for n in range(6)}})
        with store.database(self.home, readonly=True) as db:
            rows, _ = query.projection(db, index.sources(), index.login())
            path = {row["path"]: i for i, row in rows.items()}
            self.cache(Model(), db, ["Note 5 tulip."])
            for limit, expected in ((0, []), (2, ["Note 4 tulip.", "Note 0 tulip."]),
                                    (64, ["Note 4 tulip.", *(f"Note {n} tulip." for n in range(4)), "Home rose."])):
                cache = embeddings.CachedEmbeddings(Model(), db, max_uncached=limit)
                query._semantic_rank(rows, "tulip", cache, lexical=[path["n5.md"], path["n4.md"]])  # n5 has one
                self.assertEqual(sum(cache.inner.asked[1:], []), expected)
            cache = embeddings.CachedEmbeddings(Model(), db)
            ranked = query._semantic_rank(rows, "tulip", cache, max_uncached=1)
            self.assertEqual([rows[i]["path"] for i in ranked], ["n0.md", "n5.md"])  # equal scores go by name

    def test_a_deadline_keeps_what_is_known(self):
        self.build({"garden/a.md": "A rose.\n", "garden/b.md": "Rose bush.\n", "garden/c.md": "Slow rose.\n"})
        with store.database(self.home, readonly=True) as db:
            model = Model(slow="Slow")
            self.addCleanup(model.release.set)
            cache = self.cache(model, db, ["A rose."], deadline=0.5, batch=1)
            started = time.monotonic()
            asked, known = cache.score_all("rose", [(1, "A rose."), (2, "Rose bush."), (3, "Slow rose.")], uncached_order=[2, 3])
            self.assertLess(time.monotonic() - started, 5)
            self.assertEqual((sorted(known), cache.partial, cache.failed), ([1, 2], True, False))
            self.assertIsNotNone(asked)
            self.assertEqual(list(cache.new), [embeddings.text_key("Rose bush.")])  # paid for, so it is kept
            silent = Model(slow="rose")
            self.addCleanup(silent.release.set)
            cache = embeddings.CachedEmbeddings(silent, db, deadline=0.2)
            self.assertEqual(cache.score_all("rose", [(1, "A rose.")], uncached_order=[1]), (None, {}))
            self.assertEqual((cache.partial, cache.failed), (False, True))

    def test_ask_says_when_the_ranking_is_partial(self):
        seen = self.serve()
        self.build({"garden/a.md": "A rose.\n", "garden/b.md": "Tulip poison.\n"}, f'[embeddings]\nurl = "{self.url}"\n')
        self.assertIn("warning: embedding incomplete (deadline or endpoint error); ranked cached passages only "
                      "(run wayslate index embed to pre-warm)", self.cli("ask", "rose")[1])
        self.assertEqual(seen[0], ["rose"])

    def test_embedders_without_a_cache_still_work(self):
        self.build({f"garden/n{n:03}.md": f"Tulip {n}.\n" for n in range(140)})

        class Plain:
            asked = []

            def embed(self, texts):
                self.asked.append(len(texts))
                return [vector(text) for text in texts]

        with store.database(self.home, readonly=True) as db:
            self.assertEqual(self.pack(db, "tulips", Plain())[0]["path"], "n000.md")
        self.assertEqual(Plain.asked, [129])

    def test_an_offline_folder_keeps_its_vectors_through_a_rebuild(self):
        self.write({"garden/a.md": "A rose.\n", "vault/v.md": "Vault tulip.\n"})
        self.configure(SHARED + VAULT)
        self.cli("index", "build")
        with store.database(self.home) as db:
            self.cache(Model(), db, ["A rose.", "Vault tulip.", "Text that is gone."])
        keys = {embeddings.text_key(text) for text in ("A rose.", "Vault tulip.")}
        shutil.move(self.base / "vault", self.base / "away")
        with mock.patch.object(store, "INDEX_POLICY", store.INDEX_POLICY + 1):
            self.assertIn("garden:a.md", self.found("rose"))
            self.assertEqual(self.rows("SELECT count(*) FROM chunks WHERE repo='vault'"), [(0,)])
            self.assertLessEqual(keys, {key for key, in self.rows("SELECT key FROM vectors")})
            shutil.move(self.base / "away", self.base / "vault")
            self.assertIn("vault:v.md", self.found("tulip"))
            self.assertEqual({key for key, in self.rows("SELECT key FROM vectors")}, keys)  # and now the rest can go


class Embed(Fixture):
    def setUp(self):
        super().setUp()
        self.seen = self.serve()
        self.write({"garden/a.md": "A rose.\n\nA tulip.\n\nThe harbour.\n", "vault/v.md": "Private rose.\n",
                    "vault/keys.md": "password=" + "hunter2222\n", "other/o.md": "Of somebody else.\n"})
        self.configure(f'[embeddings]\nurl = "{self.url}"\napi_key_env = "GARDEN_KEY"\n' + SHARED + VAULT
                       + '[roots.other]\npath = "../other"\nowner = "another-seat"\n')

    def test_batches_progress_counts_and_a_second_run(self):
        os.environ["GARDEN_KEY"] = "k"
        out, err = self.cli("index", "embed", "--root", "garden", "--batch", "2", "--timeout", "20")
        self.assertEqual(json.loads(out), {"embedded": 3, "cached": 0, "missing": 0})
        self.assertEqual(self.seen, [["A rose.", "A tulip."], ["The harbour."]])
        self.assertEqual(self.key, "Bearer k")
        self.assertIn("embedded 2 of 3 passages", err)
        self.assertIn("embedded 3 of 3 passages", err)
        self.assertEqual(json.loads(self.cli("index", "stats")[0])["vectors"], 3)
        out, _ = self.cli("index", "embed")
        self.assertEqual(json.loads(out), {"embedded": 1, "cached": 3, "missing": 0})
        self.assertEqual(self.seen[2:], [["Private rose."]])  # neither the secret nor the other seat's folder
        self.seen.clear()
        self.cli("index", "embed")
        self.assertEqual(self.found("ship harbour")[0], "garden:a.md")
        self.assertEqual(self.seen, [["ship harbour"]])
        self.configure(SHARED + VAULT)
        self.cli("index", "update")
        self.assertEqual(json.loads(self.cli("index", "stats")[0])["vectors"], 0)

    def test_the_index_is_free_while_the_model_works(self):
        def write():
            with contextlib.closing(sqlite3.connect(self.db, timeout=0)) as db, db:
                db.execute("BEGIN EXCLUSIVE")
                locked.append(True)

        locked, self.during_request = [], write
        self.cli("index", "embed", "--batch", "1")
        self.assertEqual(len(locked), 4)

    def test_vectors_wait_while_another_process_holds_the_index(self):
        self.cli("index", "build")
        holder = sqlite3.connect(self.db, timeout=0, check_same_thread=False)
        self.addCleanup(holder.close)

        def hold():
            holder.execute("BEGIN IMMEDIATE") if len(self.seen) == 1 else holder.rollback()

        self.during_request = hold
        with mock.patch.object(index, "LOCK_WAIT", 0.1):
            out, err = self.cli("index", "embed", "--batch", "2")
        self.assertIn("could not be saved yet", err)
        self.assertEqual(json.loads(out)["embedded"], 4)

    def test_one_bad_passage_does_not_stop_the_others(self):
        self.write({"garden/a.md": "A poison.\n\nA tulip.\n\nThe harbour.\n"})
        out, err = self.cli("index", "embed", "--batch", "1", "--root", "garden", code=1)
        self.assertEqual(json.loads(out), {"embedded": 2, "cached": 0, "missing": 1})
        self.assertIn("HTTPError 400", err)

    def test_an_endpoint_that_is_down_stops_the_run(self):
        os.environ["WAYSLATE_EMBED_URL"] = "http://sam:" + "hunter2222@127.0.0.1:9"
        out, err = self.cli("index", "embed", "--batch", "1", code=1)
        self.assertEqual(json.loads(out)["embedded"], 0)
        self.assertEqual(err.count("could not be embedded"), 2)
        self.assertNotIn("hunter", err)

    def test_options_belong_to_embed(self):
        for option in (("--root", "garden"), ("--batch", "2"), ("--timeout", "3")):
            for action in ("build", "rebuild", "update", "stats"):
                self.assertIn(f"{option[0]} goes with `wayslate index embed`", self.cli("index", action, *option, code=1)[1])
        self.assertFalse(self.db.exists())
        for option in (("--batch", "0"), ("--timeout", "0"), ("--timeout", "nan")):
            self.cli("index", "embed", *option, code=2)
        self.assertIn("Known roots: home, garden", self.cli("index", "embed", "--root", "gardne", code=1)[1])
        self.configure(SHARED)
        self.assertIn("no embedding endpoint is configured", self.cli("index", "embed", code=1)[1])


class Wikilinks(Fixture):
    def edges(self):
        """{source file: [target file and first words]} for every link in the index."""
        found = {}
        for src, dst, text in self.rows("""SELECT a.path, b.repo || ':' || b.path, b.text FROM edges
                JOIN chunks a ON a.id=src JOIN chunks b ON b.id=dst ORDER BY a.path, b.path, b.start"""):
            found.setdefault(src, []).append((dst, text.splitlines()[0]))
        return found

    def link(self, *targets, files=None, config=SHARED):
        """Index one note for each target, and return what each of them links to."""
        self.write({**(files or {}), **{f"garden/links/{n:02}.md": f"See {target} there.\n" for n, target in enumerate(targets)}})
        self.configure(config)
        self.cli("index", "build")
        edges = self.edges()
        return [edges.get(f"links/{n:02}.md", []) for n in range(len(targets))]

    def test_the_inside_of_the_brackets(self):
        for raw, expected in {"Note": ("Note", None), " Note.md ": ("Note.md", None), "Note|Shown": ("Note", None),
                              "Note\\|Shown": ("Note", None), "a/Note# Part ": ("a/Note", "Part"), "Note#^b1": ("Note", "^b1"),
                              "Note#A#B|x": ("Note", "A#B"), "": None, "#Part": None, "|x": None, "https://example.invalid": None,
                              "/etc/hosts": None, "../a": None, "a/../../b": None, "a..b": ("a..b", None)}.items():
            self.assertEqual(relations.parse_wikilink(raw), expected, raw)
        self.assertEqual(list(relations.extract("[[Note.md]] ![[Pic#x]] [a](b.md) c.md")),
                         [("wikilink", "Note.md"), ("wikilink", "Pic#x"), ("link", "b.md"), ("file", "c.md")])

    def test_paths_names_aliases_and_headings(self):
        files = {"garden/plants/Rose Bush.md": "---\naliases: [Queen of June, \"Rosa, wild\"]\n---\n# Rose Bush\nIntro.\n\n"
                                               "## Pruning: when\nIn March.\n\n# Top\n\n## Winter\nCover it.\n",
                 "garden/plants/tulip.md": "Tulip.\n", "garden/caf\u00e9.md": "Coffee.\n"}
        rose = "garden:plants/Rose Bush.md"
        for target, found in zip(cases := {
                "[[Rose Bush]]": (rose, "# Rose Bush"), "[[rose bush.md|the queen]]": (rose, "# Rose Bush"),
                "[[plants/Rose Bush]]": (rose, "# Rose Bush"), "[[./plants//rose bush]]": (rose, "# Rose Bush"),
                "![[Rose Bush]]": (rose, "# Rose Bush"), "[[queen of june]]": (rose, "# Rose Bush"),
                "[[Rosa, wild]]": (rose, "# Rose Bush"), "[[Rose Bush#pruning when]]": (rose, "## Pruning: when"),
                "[[Rose Bush#Top#Winter]]": (rose, "# Top"), "[[Rose Bush#winter]]": (rose, "# Top"),
                "[[Rose Bush#No such part]]": (rose, "# Rose Bush"), "[[TULIP]]": ("garden:plants/tulip.md", "Tulip."),
                "[[cafe\u0301]]": ("garden:caf\u00e9.md", "Coffee."),
                "[[old/tulip]]": None, "[[nothing]]": None, "[[../garden/plants/tulip]]": None, "[[/plants/tulip]]": None,
                }, self.link(*cases, files=files)):
            self.assertEqual(found, [cases[target]] if cases[target] else [], target)

    def test_a_path_from_the_folder_of_the_note(self):
        files = {"garden/b/note.md": "Note b.\n\n# Part\nText.\n", "garden/c/b/note.md": "Another note.\n", "garden/links/sibling.md": "Sibling.\n",
                 "garden/sibling.md": "Not this one.\n", "garden/top.md": "Top.\n", "outside.md": "Outside.\n", "b/note.md": "Outside too.\n"}
        for target, found in zip(cases := {
                "[[../b/note]]": ("garden:b/note.md", "Note b."), "[[../b/note.md|shown]]": ("garden:b/note.md", "Note b."),
                "[[../b/note#Part]]": ("garden:b/note.md", "# Part"), "[[./sibling]]": ("garden:links/sibling.md", "Sibling."),
                "[[../sibling]]": ("garden:sibling.md", "Not this one."), "[[x/../../top]]": ("garden:top.md", "Top."),
                "[[../B/NOTE]]": ("garden:b/note.md", "Note b."), "[[../d/note]]": None, "[[../note]]": None, "[[../../outside]]": None,
                "[[../../garden/b/note]]": None, "[[../../b/note]]": None, "[[..]]": None, "[[../../../../etc/hosts]]": None,
                }, self.link(*cases, files=files)):
            self.assertEqual(found, [cases[target]] if cases[target] else [], target)
        self.assertEqual(relations.parse_wikilink("../a", "x"), ("../a", None))
        self.assertIsNone(relations.parse_wikilink("../../a", "x"))

    def test_a_path_that_climbs_follows_the_rule_of_other_paths(self):
        self.write({"garden/private-sub/secret.md": "Zebra secret.\n", "garden/a/in.md": "Zebra by [[../b/open]].\n",
                    "garden/b/open.md": "Zebra in the open.\n", "garden/a/secret.md": "Zebra by [[../private-sub/secret]].\n",
                    "garden/a/shown.md": "Zebra by [[../Private-Sub/secret#Part|shown]].\n",
                    "garden/a/out.md": "Zebra by [[../../outside]].\n", "garden/a/plain.md": "Zebra by [x](../../outside.md).\n"})
        self.configure(SHARED + f'[roots.sub]\npath = "../garden/private-sub"\nowner = {OWNER}\n')
        self.cli("index", "build")
        self.assertEqual(self.edges(), {"a/in.md": [("garden:b/open.md", "Zebra in the open.")]})
        self.assertEqual(set(self.found("zebra", "--shared")), {"garden:a/in.md", "garden:b/open.md"})
        self.assertEqual(set(self.found("zebra")), {"garden:a/in.md", "garden:b/open.md", "garden:a/secret.md", "garden:a/shown.md",
                                                    "sub:secret.md"})
        self.configure(SHARED)  # with no folder that anybody has to keep out
        self.cli("index", "update")
        self.assertNotIn("garden:a/out.md", self.found("zebra", "--shared"))

    def test_two_candidates_are_none_and_a_change_is_followed(self):
        files = {"garden/a/Plan.md": "First.\n", "garden/b/plan.md": "Second.\n", "garden/Top.md": "Top.\n",
                 "garden/c/Top.md": "Other top.\n", "garden/x.md": "---\naliases: Twin\n---\nX.\n",
                 "garden/y.md": "---\naliases:\n  - twin\n---\nY.\n"}
        plan, exact, folder, twin = self.link("[[Plan]]", "[[Top]]", "[[b/Plan]]", "[[Twin]]", files=files)
        self.assertEqual((plan, twin), ([], []))
        self.assertEqual((exact, folder), ([("garden:Top.md", "Top.")], [("garden:b/plan.md", "Second.")]))
        (self.base / "garden/a/Plan.md").unlink()
        self.write({"garden/y.md": "---\naliases: other\n---\nY.\n"})
        self.cli("index", "update")
        self.assertEqual(self.edges()["links/00.md"], [("garden:b/plan.md", "Second.")])
        self.assertEqual(self.edges()["links/03.md"][0][0], "garden:x.md")
        self.assertEqual(self.rows("SELECT path, value FROM file_meta ORDER BY path"), [("x.md", "twin"), ("y.md", "other")])

    def test_a_link_never_leaves_its_repository(self):
        found, = self.link("[[Only there]]", files={"vault/Only there.md": "Private.\n"}, config=SHARED + VAULT)
        self.assertEqual(found, [])

    def test_a_link_into_a_private_folder_never_reaches_a_shared_answer(self):
        self.write({"garden/private-sub/Secret.md": "Zebra secret.\n", "garden/open.md": "Zebra in the [[open]].\n"})
        closed = ("[[private-sub/Secret.md]]", "[[private-sub/Secret]]", "![[Private-Sub/secret#Part|shown]]",
                  "[[../garden/private-sub/Secret]]", "[[/private-sub/Secret]]", "[[ -f private-sub/Secret.md ]]",
                  "[x](PRIVATE-SUB/Secret.md)", f"[[{(self.base / 'garden/private-sub/Secret').as_posix()}]]")
        self.write({f"garden/n{n}.md": f"Zebra, see {target}.\n" for n, target in enumerate(closed)})
        self.configure(SHARED + f'[roots.sub]\npath = "../garden/private-sub"\nowner = {OWNER}\n')
        self.cli("index", "build")
        self.assertEqual(self.found("zebra", "--shared"), ["garden:open.md"])
        self.assertEqual(len(self.found("zebra", "--budget", "99999")), len(closed) + 2)

    def test_backlinks_come_last_and_stay_few(self):
        self.write({"garden/hub.md": "Zebra care. Read [[feed]].\n", "garden/feed.md": "Hay.\n",
                    **{f"garden/b{n}.md": f"Note {n} on the [[hub]].\n" for n in range(4)}})
        self.configure(SHARED)
        chunks = self.ask("zebra")["chunks"]
        self.assertEqual([(c["path"], c.get("relation")) for c in chunks],
                         [("hub.md", None), ("feed.md", "EXPLICIT"), ("b0.md", "BACKLINK"), ("b1.md", "BACKLINK")])
        self.assertEqual({c["via"] for c in chunks[1:]}, {chunks[0]["citation"]})
        shown = self.cli("ask", "zebra")[0]
        self.assertIn(f"\nEXPLICIT link from [{chunks[0]['citation']}]\nHay.", shown)
        self.assertIn(f"\nBACKLINK from [{chunks[0]['citation']}]\nNote 0", shown)
        tight = self.ask("zebra", "--budget", str(len(json.dumps(chunks[0], ensure_ascii=False).encode()) + 5))
        self.assertEqual([c["path"] for c in tight["chunks"]], ["hub.md"])
        self.assertEqual([item["path"] for item in tight["omitted"]], ["feed.md"])  # a backlink is no missing match
        plan = self.rows("EXPLAIN QUERY PLAN SELECT src FROM edges WHERE dst=1")
        self.assertIn("edges_dst", str(plan))

    def test_private_notes_neither_show_nor_use_up_the_backlinks(self):
        self.write({"garden/z.md": "Zebra care.\n", "garden/c.md": "On the [[z]].\n",
                    **{f"garden/a{n}.md": "On the [[z]] and vault:x.md.\n" for n in range(3)}, "vault/x.md": "X.\n"})
        self.configure(SHARED + VAULT)
        self.assertEqual(self.found("zebra", "--shared"), ["garden:z.md", "garden:c.md"])


class Tags(Fixture):
    NOTE = "---\ntags: [Diary/2026, garden]\naliases: Hidden name\n---\nZebra diary.\n"

    def indexed(self):
        return [path for path, in self.rows("SELECT DISTINCT path FROM chunks ORDER BY path")]

    def test_every_way_to_write_a_tag(self):
        notes = {"list": self.NOTE, "block": "---\nTags:\n  - '#diary'\n---\nZebra.\n", "one": "---\ntags: garden diary\n---\nZebra.\n",
                 "bom": "\ufeff---\r\ntag: DIARY\r\n---\r\nZebra.\r\n", "other": "---\ntags: diaryland\n---\nZebra.\n",
                 "text": "Zebra, no frontmatter, tags: diary\n"}
        self.write({f"garden/{name}.md": text for name, text in notes.items()} | {"garden/link.md": "See [[Hidden name]].\n"})
        self.configure(SHARED + 'exclude_tags = ["#Diary"]\n')
        self.cli("index", "build")
        self.assertEqual(self.indexed(), ["link.md", "other.md", "text.md"])
        self.assertEqual(self.rows("SELECT * FROM edges"), [])
        self.assertEqual(self.rows("SELECT path, kind, value FROM file_meta"), [("other.md", "tag", "diaryland")])
        for wrong in ('"diary"', '["#"]', "[1]"):
            self.configure(SHARED + f"exclude_tags = {wrong}\n")
            self.assertIn("exclude_tags in [roots.garden]", self.cli("index", "update", code=1)[1])

    # Each one has the tag `private`, or could have it: the layouts that a line by line reader missed.
    HIDDEN = {name: f"---\n{text}\n---\nZebra.\n" for name, text in {
        "lines": "tags: [\n  private,\n  diary\n]", "below": "tags:\n  [private, diary]", "wrapped": "tags: [garden,\nprivate, diary]\ntitle: x",
        "closed-late": "tags: [private\n]", "unclosed": "tags: [private, diary", "anchor": "tags: &anchor [private]",
        "alias": "x: &a [private]\ntags: *a", "json": '{"tags": ["private"]}', "json-lines": '{\n  "title": "x",\n  "tags": [\n    "private"\n  ]\n}',
        "json-unclosed": '{"tags": ["private"]', "pairs": "tags: {private: true}", "merge": "x: &a {tags: [private]}\n<<: *a",
        "indented": "  tags: [private]", "nested": "tags:\n  - [private, diary]", "next-line": "tags:\n  -\n    private", "hashtag": "tags: #private",
        "commas": "tags: garden, private", "quotes": 'tags: "garden", "private"', "twice": "tags: [private]\ntags: [garden]",
        "in-title": "title: x\n  tags: [private]", "comment": "tags: [garden, # and\n  private]", "escape": 'tags: ["pri\\x76ate"]'}.items()}
    HIDDEN |= {"never-closed": "---\ntags: [private]\n\nZebra.\n", "blank-line": "\n---\ntags: [private]\n---\nZebra.\n",
               "toml": "+++\ntags = ['private']\n+++\nZebra.\n"}
    OPEN = {"plain": "Zebra.\n", "listed": "---\ntags: [\n  garden,\n]\nrelated: [[Note]]\nauthors:\n  - name: Sam\n    role: x\n---\nZebra.\n",
            "json-open": '---\n{"tags": ["garden"], "a": {"private": 1}}\n---\nZebra.\n', "rule": "Zebra.\n\n---\ntags: private\n"}

    def test_no_layout_hides_an_excluded_tag(self):
        self.write({f"garden/{name}.md": text for name, text in (self.HIDDEN | self.OPEN).items()})
        self.configure(SHARED + 'exclude_tags = ["private"]\n')
        _, err = self.cli("index", "build")
        self.assertIn("exclude_tags is set and the frontmatter could not be read in full: garden:alias.md, garden:anchor.md", err)
        self.assertEqual(self.indexed(), sorted(f"{name}.md" for name in self.OPEN))
        self.assertEqual(set(self.found("zebra", "--shared", "--budget", "99999")), {f"garden:{name}.md" for name in self.OPEN})
        self.addCleanup(mcp_server.set_policy)
        mcp_server.set_policy(shared_only=True)
        for name in (self.HIDDEN | self.OPEN):
            result = mcp_server.call_tool("wayslate_slice", {"path": str(self.base / f"garden/{name}.md"), "lines": "1:1"})
            self.assertEqual(bool(result.get("isError")), name in self.HIDDEN, (name, result))
            self.assertEqual("outside allowed workspace roots" in json.dumps(result), name in self.HIDDEN, (name, result))

    def test_without_excluded_tags_nothing_is_kept_out(self):
        self.write({f"garden/{name}.md": text for name, text in self.HIDDEN.items()})
        self.configure(SHARED)
        self.assertNotIn("frontmatter", self.cli("index", "build")[1])
        self.assertEqual(self.indexed(), sorted(f"{name}.md" for name in self.HIDDEN))

    def test_tags_in_one_line_are_clean(self):
        for text, tags in (("garden, diary", {"garden", "diary"}), ("garden,diary", {"garden", "diary"}), ("[garden, diary]", {"garden", "diary"}),
                           ("garden diary", {"garden", "diary", "garden diary"}), ("#garden, #diary/x", {"garden", "diary/x"})):
            self.assertEqual(store.file_meta(f"---\ntags: {text}\n---\n"), ({("tag", tag) for tag in tags}, True), text)

    def test_an_excluded_file_is_read_once(self):
        self.write({"garden/a.md": self.NOTE, "garden/b.md": "Zebra.\n"})
        self.configure(SHARED + 'exclude_tags = ["diary"]\n')
        self.cli("index", "build")
        with mock.patch.object(store, "_read", wraps=store._read) as read:
            self.assertEqual(self.found("zebra"), ["garden:b.md"])
        self.assertEqual({call.args[1] for call in read.call_args_list}, set())
        self.write({"garden/a.md": "Zebra, open now.\n"})
        self.assertEqual(sorted(self.found("zebra")), ["garden:a.md", "garden:b.md"])
        self.write({"garden/a.md": self.NOTE})
        self.assertEqual(self.found("zebra"), ["garden:b.md"])
        self.assertEqual(self.rows("SELECT count(*) FROM file_meta"), [(0,)])

    def test_a_new_list_waits_for_the_owner_and_an_upgrade_does_not(self):
        self.write({"garden/a.md": self.NOTE, "garden/b.md": "Zebra.\n"})
        self.configure(SHARED)
        self.cli("index", "build")
        self.assertEqual(self.rows("SELECT value FROM file_meta WHERE kind='tag' ORDER BY value"), [("diary/2026",), ("garden",)])
        self.configure(SHARED + 'exclude_tags = ["diary"]\n')
        with store.database(self.home) as db:
            self.assertFalse(store.policy_outdated(db, index.sources()))
        self.assertIn("source configuration changed", self.cli("ask", "zebra", code=1)[1])
        self.cli("index", "update")
        self.assertEqual(self.found("zebra"), ["garden:b.md"])
        self.assertEqual(self.rows("SELECT count(*) FROM file_meta"), [(0,)])
        self.configure(SHARED + 'exclude_tags = [" #DIARY", "diary"]\n')
        self.assertEqual(self.found("zebra"), ["garden:b.md"])  # the same list, written in another way
        self.configure(SHARED)
        self.cli("index", "update")
        with contextlib.closing(sqlite3.connect(self.db)) as db, db:
            saved = json.loads(db.execute("SELECT signature FROM settings").fetchone()[0])
            for root in saved["roots"]:
                del root["exclude_tags"]
            db.execute("UPDATE settings SET signature=?", (json.dumps({**saved, "index_policy": 6}, sort_keys=True),))
            for table in ("file_meta", "lexical_stem"):
                db.execute(f"DROP TABLE {table}")
        out, err = self.cli("ask", "zebra", "--json")  # an index of 0.25
        self.assertIn("rebuilt for the current retrieval policy", err)
        self.assertEqual(len(json.loads(out)["chunks"]), 2)

    def test_a_shared_server_does_not_read_what_a_tag_keeps_out(self):
        self.write({"garden/a.md": self.NOTE, "garden/b.md": "Zebra.\n", "garden/c.md": b"\xff"})
        self.addCleanup(mcp_server.set_policy)
        mcp_server.set_policy(shared_only=True)
        for extra, expected in ("", [True, True, True]), ('exclude_tags = ["diary"]\n', [False, True, False]):
            self.configure(SHARED + extra)
            self.assertEqual([mcp_server._is_shared(self.base / f"garden/{name}.md") for name in "abc"], expected)

    def test_a_byte_order_mark_does_not_hide_a_heading(self):
        self.write({"garden/a.md": "\ufeff# Zebra\n\nText.\n"})
        self.configure(SHARED)
        self.assertEqual([chunk["text"] for chunk in self.ask("zebra")["chunks"]], ["# Zebra\n\nText."])


class Words(Fixture):
    def test_english_word_forms_find_each_other(self):
        self.write({"garden/a.md": "Every commit needs a ticket.\n", "garden/b.md": "Commits need tickets.\n", "garden/c.md": "Hay.\n"})
        self.configure(SHARED)
        self.assertEqual(self.found("commits"), ["garden:b.md", "garden:a.md"])  # the word itself first
        self.assertEqual(sorted(self.found("committing")), ["garden:a.md", "garden:b.md"])
        for path in ("a.md", "b.md"):
            (self.base / "garden" / path).unlink()
        self.assertEqual(self.found("commits"), [])
        self.assertEqual(self.rows("SELECT count(*) FROM lexical"), self.rows("SELECT count(*) FROM lexical_stem"))
        self.assertEqual(self.rows("PRAGMA journal_mode"), [("delete",)])

    def test_other_languages_and_identifiers_keep_their_exact_match_first(self):
        pairs = {"es": ("Las canciones suenan", "La canci\u00f3n suena", "canciones"),
                 "de": ("Die H\u00e4user stehen", "Das Haus steht", "H\u00e4user"),
                 "ar": ("\u0627\u0644\u0643\u062a\u0627\u0628 \u0647\u0646\u0627", "\u0643\u062a\u0628 \u0647\u0646\u0627\u0643",
                        "\u0627\u0644\u0643\u062a\u0627\u0628"),
                 "zh": ("\u8a2d\u5b9a\u6587\u4ef6\u5728\u9019\u88e1", "\u6587\u4ef6\u5728\u90a3\u88e1", "\u8a2d\u5b9a\u6587\u4ef6"),
                 "id": ("Set max_retries here", "Set max_retry here", "max_retries")}
        self.write({f"garden/{name}-{kind}.md": text + ".\n" for name, (right, near, _) in pairs.items()
                    for kind, text in (("1near", near), ("2right", right))})
        self.configure(SHARED)
        for name, (_, _, word) in pairs.items():
            self.assertEqual(self.found(word)[0], f"garden:{name}-2right.md", name)

    def test_private_text_does_not_move_a_shared_ranking(self):
        self.write({"garden/a.md": "Committing roses, tulips tulips.\n", "garden/b.md": "Commits and a tulip.\n",
                    **{f"vault/v{n}.md": "Committed roses.\n" for n in range(30)}})
        self.configure(SHARED + VAULT)
        self.cli("index", "build")
        before = {**self.ask("commit rose tulip", "--shared"), "pack_id": None}  # each answer has an ID of its own
        self.assertEqual(len(before["chunks"]), 2)
        shutil.rmtree(self.base / "vault")
        self.configure(SHARED)
        self.cli("index", "update")
        self.assertEqual({**self.ask("commit rose tulip", "--shared"), "pack_id": None}, before)
        statements = []
        with store.database(self.home, readonly=True) as db:
            db.execute("INSERT INTO chunks SELECT NULL,'home',path,start,end,'Committed',revision,head,mtime,digest,class,'private',blob "
                       "FROM chunks LIMIT 1")
            db.set_trace_callback(statements.append)
            query.pack(db, index.sources(), None, "commit", 4096)
        searched = [line for line in statements if line.startswith("SELECT") and "bm25" in line]
        self.assertEqual([line.split()[1] for line in searched], ["visible.rowid", "visible_stem.rowid"])

    def test_without_the_stemmer_the_exact_search_goes_on(self):
        class NoPorter(sqlite3.Connection):
            def execute(self, sql, *args):
                if "porter" in sql.lower():
                    raise sqlite3.OperationalError("no such tokenizer: porter")
                return super().execute(sql, *args)

        self.write({"garden/a.md": "A commit.\n", "garden/b.md": "Commits.\n"})
        self.configure(SHARED)
        old, new = (self.enterContext(contextlib.closing(sqlite3.connect(self.base / "x.sqlite", factory=kind)))
                    for kind in (NoPorter, sqlite3.Connection))
        for db, tables, expected in ((old, ["lexical"], 1), (new, ["lexical", "lexical_stem"], 2), (old, ["lexical"], 1)):
            db.row_factory = sqlite3.Row
            with db:
                self.assertEqual(store.update(db, index.sources())["backend"], "fts5")
            self.assertEqual(store.word_tables(db), tables)
            self.assertEqual(len(query.pack(db, index.sources(), None, "commits", 4096)["chunks"]), expected)
            db.rollback()

    def test_an_archived_copy_comes_after_the_live_text(self):
        same = "Zebra feeding plan: hay at dawn.\n"
        self.write({"garden/archive/plan.md": same, "garden/generated/plan.md": same, "garden/handoffs/plan.md": same,
                    "garden/live/plan.md": same, "garden/history/census.md": "Quokka census of the north.\n",
                    **{f"garden/z{n}.md": f"The plan {n} at dawn has nothing on animals.\n" for n in range(30)}})
        self.configure(SHARED)
        self.assertEqual(self.found("zebra plan at dawn")[0], "garden:live/plan.md")
        # The weight is for ties. A note that is much better still beats thirty live files with two common words.
        self.assertEqual(self.found("quokka at dawn")[0], "garden:history/census.md")
        self.write({"garden/archive/zh.md": "\u8a2d\u5b9a\u6587\u4ef6\n", "garden/zh.md": "\u8a2d\u5b9a\u6587\u4ef6\n"})
        self.assertEqual(self.found("\u8a2d\u5b9a")[0], "garden:zh.md")
        with store.database(self.home, readonly=True) as db:
            rows, _ = query.projection(db, index.sources(), None)
            self.assertEqual(rows[query.python_rank(rows, ["zebra", "plan"])[0]]["path"], "live/plan.md")


class Since(Fixture):
    def aged(self, files):
        for name, (days, text) in files.items():
            self.write({name: text})
            moment = time.time() - days * 86400
            os.utime(self.base / name, (moment, moment))
        self.configure(SHARED)

    def test_values(self):
        now = time.time_ns()
        for value, hours in (("24h", 24), ("7d", 168), ("4w", 672), ("3m", 2160)):
            self.assertAlmostEqual((now - ask.since(value)) / 3.6e12, hours, places=2)
        self.assertEqual(ask.since("2026-12-01T00:00:00Z"), 1796083200 * 10**9)
        self.assertEqual(ask.since("2026-12-01T01:30:00.000001+01:30"), 1796083200 * 10**9 + 1000)
        self.assertEqual(ask.since("2026-12-01"), int(time.mktime((2026, 12, 1, 0, 0, 0, 0, 0, -1))) * 10**9)
        self.configure(SHARED)
        for wrong in ("yesterday", "7", "0d", "-1d", "7D", "7 d", "2026-13-01", "2026-12", "", "9999999d", "\u0667d"):
            self.assertIn("is not a date", self.cli("ask", "zebra", f"--since={wrong}", code=2)[1], wrong)
        self.assertIn("--since goes with a question", self.cli("ask", "--check", "a.txt", "--since", "7d", code=1)[1])

    def test_old_notes_go_and_rules_stay(self):
        self.aged({"garden/RULES.md": (400, "- Zebra rule: ask first.\n"), "home/rules/user.md": (400, "- Zebra mine.\n"),
                   "garden/old.md": (30, "Zebra of old.\n"), "garden/new.md": (2, "Zebra now, see [old](old.md) and [b](b.md).\n"),
                   "garden/b.md": (3, "Hay.\n"), "garden/back.md": (30, "Old words on [[new]].\n")})
        everything = {"home:rules/user.md", "garden:RULES.md", "garden:new.md", "garden:old.md", "garden:b.md", "garden:back.md"}
        self.assertEqual(set(self.found("zebra")), everything)
        day = time.strftime("%Y-%m-%d", time.localtime(time.time() - 7 * 86400))
        for value in ("7d", "1w", day):
            pack = self.ask("zebra", "--since", value)
            self.assertEqual({f"{c['repo']}:{c['path']}" for c in pack["chunks"]},
                             everything - {"garden:old.md", "garden:back.md"}, value)
            self.assertIn("garden:RULES.md", pack["rules_floor"])
        self.assertEqual(set(self.found("zebra", "--since", "2100-01-01")), {"home:rules/user.md", "garden:RULES.md"})


class Handoffs(Fixture):
    def test_they_are_found_and_stay_private(self):
        self.write({"home/rules/core.md": "Core.\n", "home/handoffs/skills/20261201-zebra.md": "Zebra handoff.\n",
                    "garden/a.md": "Zebra.\n", "home/other/x.md": "Zebra elsewhere.\n"})
        self.configure(SHARED)
        chunks = self.ask("zebra")["chunks"]
        self.assertEqual([(c["repo"], c["path"], c["evidence_class"], c["visibility"]) for c in chunks],
                         [("garden", "a.md", "canonical doc", "shared"),
                          ("home", "handoffs/skills/20261201-zebra.md", "handoff", "private")])
        shared = self.cli("ask", "zebra", "--shared")[0]
        self.assertIn("garden:a.md", shared)
        self.assertNotIn("handoff", shared)
        self.addCleanup(mcp_server.set_policy)
        mcp_server.set_policy(shared_only=True)
        self.assertFalse(mcp_server._is_shared(self.home / "handoffs/skills/20261201-zebra.md"))
        self.write({"home/handoffs/garden/later.md": "Later.\n"})
        self.assertIn("handoffs/garden/later.md", context_doctor.indexed_home_files(self.home))
        stale = [item for item in context_doctor.diagnose_home(self.home) if item["id"] == "STALE_INDEX"]
        self.assertEqual([item["evidence"] for item in stale], ["handoffs/garden/later.md"])


class Companion(Fixture):
    def setUp(self):
        super().setUp()
        self.write({"app/package.json": "{}", "app/docs.md": "Zebra in the code.\n", "vault/v.md": "Zebra and quokka in the vault.\n",
                    "elsewhere/e.md": "Zebra and quokkas elsewhere.\n", "nowhere/n.md": "Zebra, not registered.\n"})
        self.cli("start", self.base / "app", "--owner", "sam", "--name", "App", "--mode", "solo", "--yes", "--no-sync")
        self.context = self.base / "app-context"
        config = self.home / "config/knowledge.toml"
        self.configure(config.read_text(encoding="utf-8") + '\n[roots.code]\npath = "../app"\nvisibility = "shared"\n' + VAULT
                       + '[roots.elsewhere]\npath = "../elsewhere"\nvisibility = "shared"\n')
        self.cli("index", "update")

    def declare(self, *paths):
        text = (self.context / "CONTEXT.toml").read_text(encoding="utf-8")
        self.write({"app-context/CONTEXT.toml": text + "".join(
            f'\n[[sources]]\nid = "s{n}"\nproject = "app"\npath = "{path}"\n' for n, path in enumerate(paths))})

    def test_the_sources_of_a_companion_are_searched_with_it(self):
        self.declare("../vault", "../nowhere", "../missing")
        for folder in ("app", "app-context"):
            os.chdir(self.base / folder)
            self.assertEqual(set(self.found("zebra")), {"code:docs.md", "vault:v.md"})
            self.assertEqual(self.found("quokkas"), ["vault:v.md"])  # by its stem, and not from `elsewhere`
            self.assertEqual(set(self.found("zebra", "--shared")), {"code:docs.md", "elsewhere:e.md"})
        self.write({"vault/new.md": "Okapi.\n"})
        self.assertEqual(self.found("okapi"), ["vault:new.md"])  # the refresh covers them too
        citation = self.ask("okapi")["chunks"][0]["citation"]
        self.write({"answer.txt": f"An okapi [{citation}].\n"})
        self.assertTrue(json.loads(self.cli("ask", "--check", self.base / "answer.txt")[0])["citations_valid"])

    def test_handoffs_of_other_projects_stay_out(self):
        self.write({"home/handoffs/clientb/2026-12-20.md": "Okapi plan of client B.\n", "home/handoffs/app/2026-12-20.md": "Okapi plan of the app.\n",
                    "home/handoffs/App-Context/2026-12-21.md": "Okapi, later.\n", "home/handoffs/loose.md": "Okapi of nobody.\n",
                    "home/handoffs/app2/x.md": "Okapi of app2.\n", "home/library.md": "Okapi in the library.\n",
                    "home/learning/applied/handoffs/clientb/x.md": "Okapi lesson.\n", "home/skills/clientb/SKILL.md": "Okapi skill.\n"})
        own = {"home:handoffs/app/2026-12-20.md", "home:handoffs/App-Context/2026-12-21.md", "home:library.md",
               "home:learning/applied/handoffs/clientb/x.md", "home:skills/clientb/SKILL.md"}
        for folder in ("app", "app-context"):
            os.chdir(self.base / folder)
            found = set(self.found("okapi", "--budget", "99999"))
            self.assertEqual((own - found, {path for path in found if path.startswith("home:handoffs/")} - own), (set(), set()), folder)
            self.assertNotIn("handoffs/clientb/2026", self.cli("ask", "okapi plan of client B", "--budget", "99999")[0])
        os.chdir(self.base)
        everywhere = self.ask("okapi", "--budget", "99999")["chunks"]
        self.assertEqual(sum(chunk["path"].startswith("handoffs/") for chunk in everywhere), 5)
        foreign, = (chunk["citation"] for chunk in everywhere if "clientb/2026" in chunk["path"])
        self.write({"answer.txt": f"A plan [{foreign}].\n", "pack.json": json.dumps({"question": "q", "citations": [foreign]})})
        check = ("ask", "--check", self.base / "answer.txt", "--pack", self.base / "pack.json")
        self.assertTrue(json.loads(self.cli(*check)[0])["citations_valid"])
        os.chdir(self.base / "app")
        self.assertFalse(json.loads(self.cli(*check, code=1)[0])["citations_valid"])

    def test_only_declared_and_shared_roots(self):
        os.chdir(self.base / "app")
        self.assertEqual(self.found("zebra"), ["code:docs.md"])  # `start` declared the code itself
        self.declare("../vault")
        names = ask.scoped_roots(self.context, index.sources()), ask.scoped_roots(self.context, index.sources(), shared=True)
        self.assertEqual([sorted(found) for found in names], [["app", "code", "vault"], ["code"]])


if __name__ == "__main__":
    unittest.main()
