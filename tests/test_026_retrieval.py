"""Search in 0.26: vectors without a ceiling, an [embeddings] table and `wayslate index embed`."""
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
from modules.knowledge import embeddings, query, store  # noqa: E402
from tools import wayslate_http  # noqa: E402
from wayslate import index  # noqa: E402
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
                query._semantic_rank(rows, "tulip", cache, lexical=[path["n4.md"], path["n5.md"]][:max(1, limit // 2)])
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
        self.assertIn("warning: embedding deadline reached; ranked cached passages only (run wayslate index embed to pre-warm)",
                      self.cli("ask", "rose")[1])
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
        os.environ["WAYSLATE_EMBED_URL"] = "http://sam:hunter2222@127.0.0.1:9"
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


if __name__ == "__main__":
    unittest.main()
