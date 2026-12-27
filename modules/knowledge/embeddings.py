"""Optional local or OpenAI-compatible embedding adapter. Lexical retrieval needs no provider."""
from __future__ import annotations

import hashlib
import json
import math
import os
import queue
import re
import sys
import threading
import time
import urllib.request
from array import array
from operator import mul
from typing import Protocol, Sequence
from urllib.parse import urlsplit

try:
    from tools.wayslate_http import is_loopback, open_direct
except ModuleNotFoundError:
    from wayslate_http import is_loopback, open_direct


EMBED_CHARS = 1000  # leading characters of a chunk that a provider sees
MAX_UNCACHED = 64  # new passages that one question may embed. `wayslate index embed` has no such limit
MAX_SECONDS = 3600


class LocalEmbeddings(Protocol):
    """Adapters own local endpoint transport and return one vector per input."""

    def embed(self, texts: Sequence[str]) -> Sequence[Sequence[float]]:
        ...


class OpenAICompatibleEmbeddings:
    """Zero-dependency stdlib adapter for Ollama, llama.cpp, vLLM, or OpenAI-compatible /v1/embeddings."""

    def __init__(
        self,
        endpoint: str,
        model: str = "nomic-embed-text",
        api_key: str | None = None,
        timeout: float = 10.0,
        max_uncached: int = MAX_UNCACHED,
        warning: str | None = None,
    ) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        self.max_uncached = max_uncached
        self.warning = warning  # it names a host, so whoever prints it decides who may read it

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        url = self.endpoint
        if not url.endswith("/embeddings"):
            url += "/embeddings" if url.endswith("/v1") else "/v1/embeddings"
        payload = json.dumps({"model": self.model, "input": list(texts)}).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
        with open_direct(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        items = sorted(data.get("data", []), key=lambda item: item.get("index", 0))
        vectors = [list(map(float, item["embedding"])) for item in items]
        if len(vectors) != len(texts):
            raise ValueError(f"embedding endpoint returned {len(vectors)} vectors for {len(texts)} texts")
        return vectors


def text_key(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def _call(function, argument, seconds: float):
    """Run one request with a real deadline. A socket timeout restarts with every byte a slow server sends."""
    outcome: queue.SimpleQueue = queue.SimpleQueue()

    def work():
        try:
            outcome.put((function(argument), None))
        except Exception as error:
            outcome.put((None, error))

    threading.Thread(target=work, daemon=True).start()
    try:
        value, error = outcome.get(timeout=max(0.0, seconds))
    except queue.Empty:
        raise TimeoutError("embedding deadline") from None
    if error is not None:
        raise error
    return value


def request(inner, texts: Sequence[str], seconds: float):
    """One vector for each text from the provider, within a real deadline."""
    if seconds <= 0:
        raise TimeoutError("embedding deadline")
    if hasattr(inner, "timeout"):
        inner.timeout = max(0.1, seconds)
    vectors = _call(inner.embed, list(texts), seconds)
    if len(vectors) != len(texts):
        raise ValueError(f"the embedding endpoint returned {len(vectors)} vectors for {len(texts)} texts")
    return vectors


def vector_space(inner) -> str:
    """Names the endpoint and the model that made a vector. Hashed, because an address can carry credentials."""
    return text_key(f"{getattr(inner, 'endpoint', '')} {getattr(inner, 'model', '')}")


def pack_vector(vector: Sequence[float]) -> bytes:
    """How the index stores a vector: as the model gave it, in single precision."""
    return array("f", vector).tobytes()


def dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(map(mul, a, b)) if len(a) == len(b) else 0.0


def unit(vector: Sequence[float]) -> list[float]:
    """The same direction at length one, so that `dot` of two of them is their cosine similarity."""
    length = math.sqrt(dot(vector, vector))
    return [value / length for value in vector] if length else list(vector)


class CachedEmbeddings:
    """Embed only text not seen before. ``db`` is the private snapshot of the index.

    The key is the text itself, so an edited chunk is simply a miss and nothing goes stale.
    The question is never stored. Finished batches survive a timeout and speed up the next ask.
    ``failed`` means that there is no semantic ranking. ``partial`` means that it covers only part of the passages.
    """

    def __init__(self, inner, db, deadline: float = 5.0, batch: int = 32, max_uncached: int = MAX_UNCACHED) -> None:
        self.inner, self.db, self.deadline, self.batch = inner, db, deadline, batch
        self.max_uncached = max_uncached
        self.space = vector_space(inner)
        self.new: dict[str, bytes] = {}
        self.failed = self.partial = False

    def _stored(self, key: str):
        row = self.db.execute("SELECT vector FROM vectors WHERE key=? AND space=?", (key, self.space)).fetchone()
        return array("f", row[0]) if row else None

    def _keep(self, key: str, vector):
        self.new[key] = pack_vector(vector)
        return array("f", self.new[key])

    def load_cached(self, keys=None) -> dict[str, list[float]]:
        """Every stored vector of this model at length one, or only those of ``keys``.

        The stored ones have the length that the model gave them, as in 0.25 and before, so older caches stay valid.
        """
        return {key: unit(array("f", vector))
                for key, vector in self.db.execute("SELECT key, vector FROM vectors WHERE space=?", (self.space,))
                if keys is None or key in keys}

    def uncached(self, passages: Sequence[tuple[int, str]]) -> set[int]:
        """The numbers of the passages that have no vector yet."""
        stored = {key for key, in self.db.execute("SELECT key FROM vectors WHERE space=?", (self.space,))}
        return {number for number, text in passages if text_key(text) not in stored}

    def score_all(self, question: str, passages: Sequence[tuple[int, str]], *, uncached_order: Sequence[int],
                  max_uncached: int = MAX_UNCACHED) -> tuple[list[float] | None, dict[int, Sequence[float]]]:
        """Return the vector of the question and one for every passage that has one, all at length one.

        Stored vectors have no limit. Up to ``max_uncached`` other passages are embedded in ``uncached_order``, and what
        the deadline cuts off is left out. Without a vector for the question the result is (None, {}).
        """
        until = time.monotonic() + self.deadline
        self.partial = False
        try:
            asked = unit(request(self.inner, [question], self.deadline)[0])
        except Exception:
            self.failed = True
            return None, {}
        texts = dict(passages)
        keys = {number: text_key(text) for number, text in texts.items()}
        # A model that was replaced under the same name can have another number of dimensions.
        known = {key: vector for key, vector in self.load_cached(set(keys.values())).items() if len(vector) == len(asked)}
        missing = {keys[number]: texts[number] for number in uncached_order if number in keys and keys[number] not in known}
        missing = list(missing.items())[:max(0, max_uncached)]
        for start in range(0, len(missing), self.batch):
            part = missing[start:start + self.batch]
            try:
                vectors = request(self.inner, [text for _, text in part], until - time.monotonic())
                known.update({key: unit(self._keep(key, vector)) for (key, _), vector in zip(part, vectors)})
            except Exception:
                self.partial = True
                break
        return asked, {number: known[key] for number, key in keys.items() if key in known}

    def embed(self, texts: Sequence[str]) -> list[Sequence[float]]:
        """All or nothing: one vector for the question and for each passage, or the error that stopped it."""
        question, *passages = texts
        keys = [text_key(text) for text in passages]
        until = time.monotonic() + self.deadline
        try:
            known = {key: vector for key in keys if (vector := self._stored(key)) is not None}
            missing = list({key: text for key, text in zip(keys, passages) if key not in known}.items())
            asked = None
            for start in range(0, len(missing) or 1, self.batch):
                part = missing[start:start + self.batch]
                head = [question] if asked is None else []
                vectors = request(self.inner, [*head, *(text for _, text in part)], until - time.monotonic())
                if head:
                    asked = vectors[0]
                known.update({key: self._keep(key, vector) for (key, _), vector in zip(part, vectors[len(head):])})
        except Exception:
            self.failed = True
            raise
        return [asked, *(known[key] for key in keys)]


def _number(value, kinds) -> bool:
    return isinstance(value, kinds) and not isinstance(value, bool)


# The keys of [embeddings]: how to read one from a WAYSLATE_EMBED_* variable, what is valid, and what to say if it is not.
_SETTINGS = {
    "url": (str, lambda value: isinstance(value, str) and (not value.strip() or re.match(r"\s*https?://", value, re.I)),
            "must be an address that starts with http:// or https://"),
    "model": (str, lambda value: isinstance(value, str) and value.strip(), "must be the name of a model"),
    "api_key_env": (str, lambda value: isinstance(value, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value),
                    "must be the name of an environment variable, never the key itself"),
    "timeout": (float, lambda value: _number(value, (int, float)) and 0 < value <= MAX_SECONDS,
                f"must be a number of seconds above 0, up to {MAX_SECONDS}"),
    "max_uncached": (int, lambda value: _number(value, int) and value >= 0, "must be a whole number, 0 or more"),
}
_DEFAULTS = {"url": "", "model": "nomic-embed-text", "api_key_env": "", "timeout": 5.0, "max_uncached": MAX_UNCACHED}


def setting_problems(table) -> list[str]:
    """What is wrong with the [embeddings] table of config/knowledge.toml. No message repeats a value."""
    if not isinstance(table, dict):
        return ["[embeddings] in config/knowledge.toml must be a table"]
    problems = ["use api_key_env instead of storing an API key in config/knowledge.toml"] if "api_key" in table else []
    for name, value in table.items():
        if name in _SETTINGS:
            _, valid, expected = _SETTINGS[name]
            if not valid(value):
                problems.append(f"{name} in [embeddings] of config/knowledge.toml {expected}")
        elif name != "api_key":
            problems.append(f"unknown key {name!r} in [embeddings] of config/knowledge.toml. Known keys: {', '.join(_SETTINGS)}")
    return problems


def _from_environment() -> dict:
    found = {}
    for name, (read, valid, expected) in _SETTINGS.items():
        variable = f"WAYSLATE_EMBED_{name.upper()}"
        text = os.environ.get(variable, "").strip()
        if not text:
            continue
        try:
            value = read(text)
        except ValueError:
            value = None
        # Any address was always accepted here. One that does not work leaves the answer to the word search.
        if name != "url" and not valid(value):
            raise ValueError(f"{variable} {expected}")
        found[name] = value
    return found


def from_config(config: dict) -> OpenAICompatibleEmbeddings | None:
    """The adapter that [embeddings] in config/knowledge.toml describes, or None without an address.

    WAYSLATE_EMBED_* variables win over the file. Nothing is printed here: ``warning`` of the result says when text leaves
    this machine and names the host, which a client of a shared server may not learn.
    """
    table = config.get("embeddings", {})
    problems = setting_problems(table)
    if problems:
        raise ValueError(problems[0])
    override = _from_environment()
    settings = {**_DEFAULTS, **table, **override}
    endpoint = settings["url"].strip()
    if not endpoint:
        return None
    named_key = os.environ.get(settings["api_key_env"], "") if settings["api_key_env"] else ""
    api_key = os.environ.get("WAYSLATE_EMBED_API_KEY", "").strip() or named_key.strip() or None
    warning = None
    if not is_loopback(endpoint):
        # Allowed on purpose: a model server on the local network is a normal setup.
        try:
            host = urlsplit(endpoint).hostname or "an unrecognized host"
        except ValueError:
            host = "an unrecognized host"
        origin = "WAYSLATE_EMBED_URL" if "url" in override else "[embeddings] in config/knowledge.toml"
        warning = f"{origin} sends the question and visible passages to {host}, outside this machine"
    return OpenAICompatibleEmbeddings(endpoint=endpoint, model=settings["model"].strip(), api_key=api_key,
                                      timeout=float(settings["timeout"]), max_uncached=settings["max_uncached"],
                                      warning=warning)


def from_env() -> OpenAICompatibleEmbeddings | None:
    """The adapter of the WAYSLATE_EMBED_* variables alone, for callers without a configuration. Prints the warning."""
    adapter = from_config({})
    if adapter and adapter.warning:
        print(f"warning: {adapter.warning}", file=sys.stderr)
    return adapter


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def rerank_rrf(
    lexical_ids: Sequence[int],
    semantic_ids: Sequence[int],
    *,
    k: int = 60,
    weights: tuple[float, float] = (1.0, 1.0),
) -> list[int]:
    """Combine two rankings, such as a lexical and a semantic one, using weighted Reciprocal Rank Fusion."""
    scores: dict[int, float] = {}
    for weight, ranking in zip(weights, (lexical_ids, semantic_ids)):
        for rank, doc_id in enumerate(ranking, 1):
            scores[doc_id] = scores.get(doc_id, 0.0) + weight / (k + rank)
    return sorted(scores, key=lambda doc_id: -scores[doc_id])
