"""Optional local or OpenAI-compatible embedding adapter. Lexical retrieval needs no provider."""
from __future__ import annotations

import hashlib
import ipaddress
import json
import math
import os
import queue
import sys
import threading
import time
import urllib.request
from array import array
from typing import Protocol, Sequence
from urllib.parse import urlsplit

try:
    from tools.wayslate_http import open_direct
except ModuleNotFoundError:
    from wayslate_http import open_direct


EMBED_CHARS = 1000  # leading characters of a chunk that a provider sees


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
    ) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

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


class CachedEmbeddings:
    """Embed only text not seen before. ``db`` is the private snapshot of the index.

    The key is the text itself, so an edited chunk is simply a miss and nothing goes stale.
    The question is never stored. Finished batches survive a timeout and speed up the next ask.
    """

    def __init__(self, inner, db, deadline: float = 5.0, batch: int = 32) -> None:
        self.inner, self.db, self.deadline, self.batch = inner, db, deadline, batch
        # Hashed, because an endpoint URL can carry credentials.
        self.space = text_key(f"{getattr(inner, 'endpoint', '')} {getattr(inner, 'model', '')}")
        self.new: dict[str, bytes] = {}
        self.failed = False

    def _stored(self, key: str):
        row = self.db.execute("SELECT vector FROM vectors WHERE key=? AND space=?", (key, self.space)).fetchone()
        return array("f", row[0]) if row else None

    def embed(self, texts: Sequence[str]) -> list[Sequence[float]]:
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
                left = until - time.monotonic()
                if left <= 0:
                    raise TimeoutError("embedding deadline")
                if hasattr(self.inner, "timeout"):
                    self.inner.timeout = max(0.1, left)
                vectors = _call(self.inner.embed, [*head, *(text for _, text in part)], left)
                if head:
                    asked = vectors[0]
                for (key, _), vector in zip(part, vectors[len(head):], strict=True):
                    known[key] = array("f", vector)
                    self.new[key] = known[key].tobytes()
        except Exception:
            self.failed = True
            raise
        return [asked, *(known[key] for key in keys)]


def _is_loopback(endpoint: str) -> bool:
    try:
        host = urlsplit(endpoint).hostname or ""
        return host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def from_env() -> OpenAICompatibleEmbeddings | None:
    """Return an adapter when WAYSLATE_EMBED_URL is explicitly configured; None by default."""
    endpoint = os.environ.get("WAYSLATE_EMBED_URL", "").strip()
    if not endpoint:
        return None
    model = os.environ.get("WAYSLATE_EMBED_MODEL", "nomic-embed-text").strip() or "nomic-embed-text"
    api_key = os.environ.get("WAYSLATE_EMBED_API_KEY", "").strip() or None
    if not _is_loopback(endpoint):
        # Allowed on purpose: a model server on the local network is a normal setup.
        try:
            host = urlsplit(endpoint).hostname or "an unrecognized host"
        except ValueError:
            host = "an unrecognized host"
        print(f"warning: WAYSLATE_EMBED_URL sends the question and visible passages to {host}, "
              "outside this machine", file=sys.stderr)
    return OpenAICompatibleEmbeddings(endpoint=endpoint, model=model, api_key=api_key)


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
) -> list[int]:
    """Combine lexical and semantic rankings using Reciprocal Rank Fusion."""
    scores: dict[int, float] = {}
    for rank, doc_id in enumerate(lexical_ids, 1):
        scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
    for rank, doc_id in enumerate(semantic_ids, 1):
        scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores, key=lambda doc_id: -scores[doc_id])
