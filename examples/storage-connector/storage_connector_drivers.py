"""Reference drivers for BYO-Storage connectors (wayslate-storage-connector/v1): a local folder and WebDAV.

An example to run from a checkout of Wayslate, or to copy and change. No package carries it and no `wayslate` command uses it.
A copy somewhere else needs the tools/ folder of a checkout in PYTHONPATH.

An operator approves one staged proposal from a terminal, outside any agent session:

    python3 examples/storage-connector/storage_connector_drivers.py approve MANIFEST PROPOSAL TARGET
"""
from __future__ import annotations

import base64
import difflib
import hashlib
import json
import os
import re
import secrets
import shutil
import sys
import tempfile
import time
import unicodedata
import urllib.request
from collections import deque
from pathlib import Path
from typing import Any, Callable, Protocol
from urllib.error import HTTPError
from urllib.parse import quote, unquote, urljoin, urlsplit
from xml.etree import ElementTree

sys.path.append(str(Path(__file__).resolve().parent.parent.parent / "tools"))  # last, so that PYTHONPATH wins

import storage_connector as validator  # noqa: E402
from wayslate import agent_guard, common  # noqa: E402
from wayslate_http import open_direct  # noqa: E402

APPROVAL_SECONDS = 300
MAX_OBJECT_BYTES = 64_000_000
CACHE_MANIFEST = ".wayslate-cache.json"
WEBDAV_LIMITS = {"depth": 16, "collections": 1_000, "bytes": 32_000_000, "seconds": 60.0}


class StorageConnectorError(RuntimeError):
    """Raised when a storage connector operation violates policy or fails."""


class StorageConnector(Protocol):
    """Runtime contract for the 6 Wayslate BYO-Storage primitives."""

    def list(self, prefix: str = "") -> list[dict[str, Any]]: ...
    def read(self, rel_path: str) -> tuple[bytes, str]: ...
    def stat_revision(self, rel_path: str) -> dict[str, Any]: ...
    def stage_proposal(self, name: str, content: bytes | str) -> dict[str, Any]: ...
    def commit_approved(
        self,
        proposal_name: str,
        target_rel_path: str,
        *,
        expected_revision: str | None = None,
    ) -> dict[str, Any]: ...
    def sync_cache(self, cache_dir: Path) -> dict[str, Any]: ...


def _sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


class ApprovalStore:
    """Single-use operator approvals, kept outside the storage they authorize.

    The operating system account is the real boundary: deny the agent write access to
    this directory. A receipt covers one exact request and expires after five minutes.
    """

    def __init__(self, directory: Path | None, storage_root: Path | None) -> None:
        self._directory = directory
        self._storage_root = storage_root

    def path(self) -> Path:
        configured = self._directory or os.environ.get("WAYSLATE_STORAGE_APPROVALS")
        if configured:
            directory = Path(configured).expanduser()
        else:
            directory = common.home() / ".wayslate-state" / "storage-approvals"
        directory = directory.resolve()
        root = self._storage_root
        if root is not None and (directory.is_relative_to(root) or root.is_relative_to(directory)):
            raise StorageConnectorError("keep approval state outside the storage root")
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name != "nt":
            info = directory.stat()
            if info.st_uid != os.getuid() or info.st_mode & 0o022:
                raise StorageConnectorError("approval state must belong to you and deny group and other writes")
        return directory

    @staticmethod
    def _key(request: dict[str, Any]) -> str:
        # The decision is left out, so a later rejection replaces an earlier approval.
        bound = {name: value for name, value in request.items() if name != "decision"}
        return hashlib.sha256(json.dumps(bound, sort_keys=True).encode()).hexdigest()

    def _write(self, path: Path, record: dict[str, Any]) -> None:
        common.atomic_write(path, json.dumps(record, sort_keys=True).encode())

    def issue(self, request: dict[str, Any]) -> Path:
        directory = self.path()
        with common.locked(directory / ".lock"):
            path = directory / f"{self._key(request)}.json"
            self._write(path, {"request": request, "expires": time.time() + APPROVAL_SECONDS})
        return path

    def consume(self, request: dict[str, Any]) -> Path:
        """Claim the receipt before the write. The returned record tracks an unfinished commit."""
        directory = self.path()
        key = self._key(request)
        with common.locked(directory / ".lock"):
            path = directory / f"{key}.json"
            try:
                record = json.loads(path.read_bytes())
            except FileNotFoundError:
                raise StorageConnectorError(
                    "APPROVAL_REQUIRED: no operator receipt covers this proposal, target and revision") from None
            except ValueError as exc:
                raise StorageConnectorError("APPROVAL_REQUIRED: unreadable operator receipt") from exc
            if not isinstance(record, dict) or record.get("request") != request:
                raise StorageConnectorError("APPROVAL_REQUIRED: the operator did not approve this request")
            expires = record.get("expires")
            if not isinstance(expires, (int, float)) or not 0 < expires - time.time() <= APPROVAL_SECONDS:
                path.unlink()
                raise StorageConnectorError("APPROVAL_REQUIRED: operator receipt expired")
            pending = directory / f"pending-{key}.json"
            path.replace(pending)
        return pending

    def pending(self, request: dict[str, Any]) -> Path | None:
        path = self.path() / f"pending-{self._key(request)}.json"
        return path if path.is_file() else None

    def finish(self, pending: Path) -> None:
        pending.replace(pending.with_name(f"used-{secrets.token_hex(16)}.json"))


def _approval_request(connector, target_rel_path, expected_revision, data, decision="APPROVE"):
    return {
        "connector_id": connector.manifest["connector_id"],
        "storage_root": connector.location,
        "operation": "commit_approved",
        "target_path": target_rel_path,
        "expected_target_revision": expected_revision,
        "proposal_sha256": hashlib.sha256(data).hexdigest(),
        "decision": decision,
    }


def _printable(text: str) -> str:
    """Neutralize terminal control characters in content written by someone else."""
    return "".join(c if c in "\n\t" or c.isprintable() else c.encode("unicode_escape").decode() for c in text)


def _confirm_on_terminal(request: dict[str, Any], preview: str) -> bool:
    if not sys.stdin.isatty():
        raise StorageConnectorError("Interactive operator terminal required")
    print(_printable(preview))
    print(json.dumps(request, indent=2))
    return (input("Type the target path to confirm scope: ") == request["target_path"]
            and input(f"Type {request['decision']} to record one use: ") == request["decision"])


def issue_approval_receipt(
    connector: StorageConnector,
    proposal_name: str,
    target_rel_path: str,
    *,
    expected_revision: str | None = None,
    decision: str = "APPROVE",
    confirm: Callable[[dict[str, Any], str], bool] | None = None,
) -> dict[str, Any]:
    """Record a trusted operator's decision about the exact bytes staged now.

    Without ``confirm`` this asks on an interactive terminal. ``confirm`` exists for test
    harnesses and trusted adapters. Both are refused inside an agent session.
    """
    if sign := agent_guard.session_sign():
        raise StorageConnectorError(f"Approval is refused inside an agent session, and {sign} is set here")
    if decision not in ("APPROVE", "REJECT"):
        raise StorageConnectorError("decision must be APPROVE or REJECT")
    _check_write(connector.manifest, target_rel_path, commit=True)
    data, _ = connector.read(f"proposals/{_safe_proposal_name(proposal_name)}")
    observed = connector.stat_revision(target_rel_path)
    if observed["revision"] != expected_revision or (observed["exists"] and expected_revision is None):
        raise StorageConnectorError(
            f"STALE_WRITE: expected {expected_revision}, observed {observed['revision']}")
    request = _approval_request(connector, target_rel_path, expected_revision, data, decision)
    before = connector.read(target_rel_path)[0] if observed["exists"] else b""
    try:
        preview = "\n".join(difflib.unified_diff(
            before.decode("utf-8").splitlines(), data.decode("utf-8").splitlines(),
            "current", "proposed", lineterm=""))
    except UnicodeDecodeError:
        preview = f"binary content: {len(before)} bytes now, {len(data)} bytes proposed"
    if not (confirm or _confirm_on_terminal)(request, preview):
        raise StorageConnectorError("Approval cancelled")
    connector.approvals.issue(request)
    return request


def _parts(rel_path):
    parts = rel_path.split("/")
    if any(part in ("", ".", "..") or "\\" in part or ":" in part or "\0" in part for part in parts):
        raise StorageConnectorError(f"invalid relative path: {rel_path!r}")
    return parts


def _safe_rel(root: Path, rel_path: str) -> Path:
    target = root.resolve()
    for part in _parts(rel_path):
        target = target / part
        if target.is_symlink() or getattr(target, "is_junction", lambda: False)():
            raise StorageConnectorError(f"link in connector path: {rel_path!r}")
    if target.resolve() != target:
        raise StorageConnectorError(f"path escapes connector root: {rel_path!r}")
    return target


def _validate_driver(manifest, backends):
    errors = validator.validate_connector_manifest(manifest)
    if errors or manifest.get("backend_type") not in backends:
        raise StorageConnectorError("; ".join(errors) or "connector backend mismatch")


def _comparable(path: str) -> str:
    """Some filesystems treat letter case and Unicode composition as the same name."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", path).casefold())


def _check_write(manifest, path, *, commit=False):
    parts = _parts(path)
    wanted = _comparable(path)
    policy = manifest.get("write_policy", "propose_only")
    if policy == "read_only" or (commit and policy != "approved_apply"):
        raise StorageConnectorError(f"write forbidden by {policy}")
    if commit and (parts[0].casefold() in {"applied", "proposals"} or any(p.startswith(".") for p in parts)):
        raise StorageConnectorError("reserved target path")
    for mount in manifest.get("mounts", []):
        prefix = _comparable(mount["path"].strip("/"))
        if mount.get("read_only") and (prefix in ("", ".") or wanted == prefix or wanted.startswith(prefix + "/")):
            raise StorageConnectorError("read-only mount")


def _check_cache(manifest, cache_dir):
    if manifest.get("storage_boundary") == "CLOUD_ONLY":
        raise StorageConnectorError("CLOUD_ONLY forbids local cache synchronization")
    if manifest["capabilities"]["offline_cache"] is not True:
        raise StorageConnectorError("capabilities.offline_cache is false")
    errors = validator.validate_storage_boundary({**manifest, "local_cache_dir": str(cache_dir)})
    if errors:
        raise StorageConnectorError("; ".join(errors))


def _safe_proposal_name(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,120}", name):
        raise StorageConnectorError(f"invalid proposal name: {name!r}")
    return name


def _checked_proposal(content: bytes | str) -> bytes:
    data = content.encode("utf-8") if isinstance(content, str) else bytes(content)
    text = data.decode("utf-8", errors="replace")
    detector = validator.shared_detector()
    if detector is None:
        raise StorageConnectorError("cannot screen the proposal: modules/knowledge is missing from this kit")
    if detector(text) or any(pattern.search(text) for pattern in validator.FORBIDDEN_SECRET_PATTERNS):
        raise StorageConnectorError("refusing to stage proposal containing an inline secret")
    return data


def _mirror(connector, cache_dir: Path, fetch: Callable[[str, Path], None]) -> dict[str, Any]:
    """Copy the listed files. Replace or remove only copies this connector made and nobody edited.

    Any other file already in the way stays as it is and is reported.
    """
    dest_root = cache_dir.expanduser().resolve()
    _check_cache(connector.manifest, dest_root)
    items = connector.list()  # complete, or an error: a partial listing must never prune
    dest_root.mkdir(parents=True, exist_ok=True)
    record = _safe_rel(dest_root, CACHE_MANIFEST)
    source = {"connector_id": connector.manifest["connector_id"], "root": connector.location}
    managed: dict[str, str] = {}
    if record.exists():
        try:
            saved = json.loads(record.read_text(encoding="utf-8"))
            managed = dict(saved["files"])
            if saved["source"] != source or not all(isinstance(v, str) for v in managed.values()):
                raise ValueError
        except (ValueError, KeyError, TypeError) as exc:
            raise StorageConnectorError("cache directory belongs to another connector or has a damaged record") from exc

    synced, pruned, kept, unmanaged = 0, 0, [], []
    try:
        for item in items:
            rel = item["path"]
            dst = _safe_rel(dest_root, rel)
            dst.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=dest_root, prefix=".wayslate-sync-") as folder:
                fresh = Path(folder) / "file"
                fetch(rel, fresh)
                digest = _sha256(fresh.read_bytes())
                if dst.exists():
                    local = _sha256(dst.read_bytes()) if dst.is_file() else None
                    if local not in (digest, managed.get(rel, digest)):
                        (kept if rel in managed else unmanaged).append(rel)
                        continue
                fresh.replace(dst)
            managed[rel] = digest
            synced += 1
        for rel in sorted(managed.keys() - {item["path"] for item in items}):
            dst = _safe_rel(dest_root, rel)
            digest = managed.pop(rel)
            if not dst.is_file():
                continue
            if _sha256(dst.read_bytes()) != digest:
                kept.append(rel)
                continue
            dst.unlink()
            pruned += 1
            for parent in dst.parents:
                if parent == dest_root or any(parent.iterdir()):
                    break
                parent.rmdir()
    finally:
        payload = {"source": source, "files": dict(sorted(managed.items()))}
        record.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return {"cache_dir": str(dest_root), "synced_files": synced, "pruned_files": pruned,
            "kept_modified": sorted(kept), "kept_unmanaged": sorted(unmanaged)}


class LocalFsConnector:
    """Reference driver for local_fs, obsidian_vault, and local git checkouts."""

    def __init__(self, manifest: dict[str, Any], *, approval_state: Path | None = None) -> None:
        _validate_driver(manifest, ("local_fs", "obsidian_vault", "git"))
        self.manifest = manifest
        loc = validator.locator_path(str(manifest.get("root_locator", "")))
        if loc is None:
            raise StorageConnectorError("local connector requires a filesystem root_locator")
        self.root = loc.resolve()
        self.location = str(self.root)
        self.approvals = ApprovalStore(approval_state, self.root)

    def list(self, prefix: str = "") -> list[dict[str, Any]]:
        base = _safe_rel(self.root, prefix) if prefix else self.root
        if not base.exists():
            return []
        entries: list[dict[str, Any]] = []
        for item in sorted(base.rglob("*")):
            if not item.is_file() or item.is_symlink():
                continue
            rel = item.relative_to(self.root).as_posix()
            if any(part.startswith(".") for part in Path(rel).parts):
                continue
            st = item.stat()
            entries.append({"path": rel, "size": st.st_size, "mtime_ns": st.st_mtime_ns})
        return entries

    def read(self, rel_path: str) -> tuple[bytes, str]:
        target = _safe_rel(self.root, rel_path)
        if not target.is_file() or target.is_symlink():
            raise StorageConnectorError(f"file not found: {rel_path}")
        raw = target.read_bytes()
        return raw, _sha256(raw)

    def stat_revision(self, rel_path: str) -> dict[str, Any]:
        target = _safe_rel(self.root, rel_path)
        if not target.is_file() or target.is_symlink():
            return {"path": rel_path, "exists": False, "revision": None, "size": 0}
        raw = target.read_bytes()
        st = target.stat()
        return {
            "path": rel_path,
            "exists": True,
            "revision": "sha256:" + hashlib.sha256(raw).hexdigest(),
            "size": st.st_size,
            "mtime_ns": st.st_mtime_ns,
        }

    def stage_proposal(self, name: str, content: bytes | str) -> dict[str, Any]:
        safe_name = _safe_proposal_name(name)
        data = _checked_proposal(content)
        _check_write(self.manifest, f"proposals/{safe_name}")
        dest = _safe_rel(self.root, f"proposals/{safe_name}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        if _safe_rel(self.root, f"applied/{safe_name}").exists():
            raise StorageConnectorError("proposal already archived")
        try:
            with dest.open("xb") as stream:
                stream.write(data)
        except FileExistsError as exc:
            raise StorageConnectorError("proposal already staged") from exc
        return {"proposal": safe_name, "path": f"proposals/{safe_name}", "revision": _sha256(data)}

    def commit_approved(
        self,
        proposal_name: str,
        target_rel_path: str,
        *,
        expected_revision: str | None = None,
    ) -> dict[str, Any]:
        """Write the exact bytes an operator approved, then archive them.

        If a crash leaves the target written but the proposal unarchived, the same call
        finishes the archive without a second approval and without a second write.
        """
        safe_name = _safe_proposal_name(proposal_name)
        _check_write(self.manifest, target_rel_path, commit=True)
        _check_write(self.manifest, f"proposals/{safe_name}")
        _check_write(self.manifest, f"applied/{safe_name}")
        with common.locked(_safe_rel(self.root, ".wayslate-commit.lock")):
            proposal = _safe_rel(self.root, f"proposals/{safe_name}")
            applied = _safe_rel(self.root, f"applied/{safe_name}")
            target = _safe_rel(self.root, target_rel_path)
            source = proposal if proposal.is_file() else applied
            if not source.is_file():
                raise StorageConnectorError("missing proposal or duplicate archive")
            data = source.read_bytes()
            request = _approval_request(self, target_rel_path, expected_revision, data)
            current = self.stat_revision(target_rel_path)["revision"]
            pending = self.approvals.pending(request)
            if pending is None or current != _sha256(data):
                if source is applied or applied.exists():
                    raise StorageConnectorError("missing proposal or duplicate archive")
                if current != expected_revision:
                    raise StorageConnectorError(f"STALE_WRITE: expected {expected_revision}, observed {current}")
                pending = self.approvals.consume(request)
                # Other people and services may read this file, so its permissions are not ours to narrow.
                common.atomic_write(target, data, mode=common.file_mode(target))
                if target.read_bytes() != data:
                    raise StorageConnectorError("committed content changed during readback")
            # Archive the approved bytes themselves: the staged file may have changed meanwhile.
            if not applied.exists():
                common.atomic_write(applied, data, mode=common.file_mode(applied))
            elif applied.read_bytes() != data:
                raise StorageConnectorError("target written, but another archive already uses this proposal name")
            if proposal.is_file() and proposal.read_bytes() == data:
                proposal.unlink()
            self.approvals.finish(pending)
            return {
                "committed": target_rel_path,
                "archived_proposal": f"applied/{safe_name}",
                "proposal_removed": not proposal.exists(),
                "revision": _sha256(data),
            }

    def sync_cache(self, cache_dir: Path) -> dict[str, Any]:
        dest_root = cache_dir.expanduser().resolve()
        if dest_root.is_relative_to(self.root) or self.root.is_relative_to(dest_root):
            raise StorageConnectorError("cache and source must be separate trees")
        return _mirror(self, dest_root, lambda rel, dst: shutil.copy2(_safe_rel(self.root, rel), dst))


def _strong_etag(value: str | None) -> str | None:
    return value if value and re.fullmatch(r"[!#-~]+", value) and not value.startswith(("W/", "sha256:")) else None


def _read_bounded(response, limit: int, deadline: float | None = None) -> bytes:
    chunks, size = [], 0
    # read() waits for the whole amount, so a slow server could outlast the deadline.
    while chunk := response.read1(min(65_536, limit - size + 1)):
        size += len(chunk)
        if size > limit:
            raise StorageConnectorError("WebDAV response exceeds the size limit")
        if deadline is not None and time.monotonic() > deadline:
            raise StorageConnectorError("WebDAV listing exceeds the time limit")
        chunks.append(chunk)
    return b"".join(chunks)


class WebDavConnector:
    """Reference WebDAV driver (Nextcloud, ownCloud, Synology, or another WebDAV server).

    Credentials are read strictly from the environment variable referenced in
    ``auth.credential_ref`` (format ``env:VAR_NAME`` as ``user:pass`` or bearer token).
    """

    def __init__(self, manifest: dict[str, Any], *, timeout: float = 15.0,
                 approval_state: Path | None = None, limits: dict[str, float] | None = None) -> None:
        _validate_driver(manifest, ("nextcloud_webdav",))
        self.manifest = manifest
        base_url = str(manifest.get("root_locator", "")).rstrip("/")
        parsed = urlsplit(base_url)
        if (parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username is not None
                or parsed.query or parsed.fragment):
            raise StorageConnectorError("WebDAV connector requires an http(s):// root_locator")
        if manifest["auth"].get("credential_ref") and parsed.scheme != "https":
            raise StorageConnectorError("WebDAV credentials require HTTPS")
        if limits and not limits.keys() <= WEBDAV_LIMITS.keys():
            raise StorageConnectorError("unknown WebDAV limit")
        self.base_url = base_url
        self.location = base_url
        self.timeout = timeout
        self.limits = {**WEBDAV_LIMITS, **(limits or {})}
        self.approvals = ApprovalStore(approval_state, None)

    def _auth_header(self) -> dict[str, str]:
        ref = str((self.manifest.get("auth") or {}).get("credential_ref", ""))
        if not ref.startswith("env:"):
            if ref or self.manifest["auth"]["mode"] != "none":
                raise StorageConnectorError("WebDAV authentication requires an env credential reference")
            return {}
        val = os.environ.get(ref[4:], "").strip()
        if not val:
            raise StorageConnectorError("WebDAV credential is missing")
        if ":" in val and not val.lower().startswith("bearer "):
            token = base64.b64encode(val.encode("utf-8")).decode("ascii")
            return {"Authorization": f"Basic {token}"}
        return {"Authorization": val if val.lower().startswith("bearer ") else f"Bearer {val}"}

    def _url(self, rel_path: str) -> str:
        if not rel_path:
            return self.base_url
        return self.base_url + "/" + "/".join(quote(part, safe="") for part in _parts(rel_path))

    def _request(self, method: str, rel_path: str, data: bytes | None = None,
                 extra_headers: dict[str, str] | None = None, *, timeout: float | None = None):
        headers = self._auth_header()
        if extra_headers:
            headers.update(extra_headers)
        url = self._url(rel_path) + ("/" if method in ("PROPFIND", "MKCOL") else "")
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        return open_direct(req, timeout=timeout or self.timeout)

    def _make_collections(self, rel_path: str) -> None:
        """Create each missing parent collection of a file."""
        parts = _parts(rel_path)[:-1]
        for depth in range(1, len(parts) + 1):
            try:
                with self._request("MKCOL", "/".join(parts[:depth])):
                    pass
            except HTTPError as exc:
                if exc.code != 405:  # 405: the collection already exists
                    raise

    def _children(self, collection: str, body: bytes) -> list[tuple[str, bool, int | None]]:
        """Return (path, is_collection, size) for direct children, rejecting any other href."""
        if b"<!DOCTYPE" in body.upper():
            raise StorageConnectorError("invalid PROPFIND response")
        try:
            xml = ElementTree.fromstring(body)
        except ElementTree.ParseError as exc:
            raise StorageConnectorError("invalid WebDAV XML") from exc
        base = urlsplit(self.base_url)
        root = [unquote(part) for part in base.path.split("/") if part]
        here = root + (_parts(collection) if collection else [])
        children = []
        for response in xml.findall("{DAV:}response"):
            href = response.findtext("{DAV:}href")
            if not href:
                raise StorageConnectorError("WebDAV response without href")
            parsed = urlsplit(urljoin(self._url(collection) + "/", href.strip()))
            if (parsed.scheme, parsed.netloc) != (base.scheme, base.netloc) or parsed.query or parsed.fragment:
                raise StorageConnectorError("foreign WebDAV href")
            try:
                # Decode after splitting, so an encoded slash cannot add a path level.
                segments = [unquote(part, errors="strict") for part in parsed.path.split("/") if part]
            except UnicodeDecodeError as exc:
                raise StorageConnectorError("invalid WebDAV href encoding") from exc
            if segments == here:
                continue
            if segments[:-1] != here:
                raise StorageConnectorError("WebDAV href outside the requested collection")
            name = segments[-1]
            if "/" in name:
                raise StorageConnectorError("invalid WebDAV href")
            path = f"{collection}/{name}" if collection else name
            _parts(path)
            length = response.findtext(".//{DAV:}getcontentlength") or ""
            children.append((path, response.find(".//{DAV:}resourcetype/{DAV:}collection") is not None,
                             int(length) if re.fullmatch(r"[0-9]{1,18}", length) else None))
        return children

    def list(self, prefix: str = "") -> list[dict[str, Any]]:
        """Walk collections breadth first with Depth: 1 requests.

        Exceeding a limit is an error. A silently shortened listing would look like
        deleted files to the cache.
        """
        limits = self.limits
        deadline = time.monotonic() + limits["seconds"]
        remaining = int(limits["bytes"])
        queue = deque([(prefix, 0)])
        visited: set[str] = set()
        items: dict[str, dict[str, Any]] = {}
        while queue:
            collection, depth = queue.popleft()
            if collection in visited:
                continue
            visited.add(collection)
            if len(visited) > limits["collections"]:
                raise StorageConnectorError("WebDAV listing exceeds the collection limit")
            left = deadline - time.monotonic()
            if left <= 0:
                raise StorageConnectorError("WebDAV listing exceeds the time limit")
            try:
                with self._request("PROPFIND", collection, extra_headers={"Depth": "1"},
                                   timeout=min(self.timeout, left)) as resp:
                    body = _read_bounded(resp, remaining, deadline)
            except HTTPError as exc:
                if exc.code == 404 and prefix and collection == prefix:
                    return []
                raise
            remaining -= len(body)
            for path, is_collection, size in self._children(collection, body):
                if path.rsplit("/", 1)[-1].startswith("."):
                    continue
                if not is_collection:
                    items[path] = {"path": path} if size is None else {"path": path, "size": size}
                elif depth >= limits["depth"]:
                    raise StorageConnectorError("WebDAV listing exceeds the depth limit")
                else:
                    queue.append((path, depth + 1))
        return [items[path] for path in sorted(items)]

    def read(self, rel_path: str) -> tuple[bytes, str]:
        with self._request("GET", rel_path) as resp:
            raw = _read_bounded(resp, MAX_OBJECT_BYTES)
            etag = resp.headers.get("ETag")
        return raw, etag.strip('"') if etag else _sha256(raw)

    def stat_revision(self, rel_path: str) -> dict[str, Any]:
        try:
            with self._request("HEAD", rel_path) as resp:
                etag = (resp.headers.get("ETag") or "").strip('"') or None
                size = int(resp.headers.get("Content-Length") or 0)
            return {"path": rel_path, "exists": True, "revision": etag, "size": size}
        except HTTPError as exc:
            if exc.code != 404:
                raise
            return {"path": rel_path, "exists": False, "revision": None, "size": 0}

    def _put(self, rel_path: str, data: bytes, condition: dict[str, str]) -> None:
        self._make_collections(rel_path)
        with self._request("PUT", rel_path, data=data,
                           extra_headers={"Content-Type": "application/octet-stream", **condition}):
            pass

    def stage_proposal(self, name: str, content: bytes | str) -> dict[str, Any]:
        safe_name = _safe_proposal_name(name)
        data = _checked_proposal(content)
        rel = f"proposals/{safe_name}"
        _check_write(self.manifest, rel)
        if self.stat_revision(f"applied/{safe_name}")["exists"]:
            raise StorageConnectorError("proposal already archived")
        try:
            self._put(rel, data, {"If-None-Match": "*"})
        except HTTPError as exc:
            if exc.code == 412:
                raise StorageConnectorError("proposal already staged") from exc
            raise
        return {"proposal": safe_name, "path": rel, "revision": _sha256(data)}

    def _archive(self, safe_name: str, data: bytes, proposal_etag: str | None) -> bool:
        """Store the approved bytes, then remove the proposal only if it is still the one approved."""
        try:
            self._put(f"applied/{safe_name}", data, {"If-None-Match": "*"})
        except HTTPError as exc:
            if exc.code != 412:
                raise
            if self.read(f"applied/{safe_name}")[0] != data:
                raise StorageConnectorError(
                    "target written, but another archive already uses this proposal name") from exc
        if proposal_etag is None:
            return False
        try:
            with self._request("DELETE", f"proposals/{safe_name}", extra_headers={"If-Match": f'"{proposal_etag}"'}):
                return True
        except HTTPError as exc:
            if exc.code not in (404, 412):
                raise
            return exc.code == 404

    def commit_approved(
        self,
        proposal_name: str,
        target_rel_path: str,
        *,
        expected_revision: str | None = None,
    ) -> dict[str, Any]:
        """Write the exact bytes an operator approved, then archive them.

        A lost connection can hide a write that succeeded. The same call then finds the
        approved bytes in the target and only finishes the archive.
        """
        safe_name = _safe_proposal_name(proposal_name)
        _check_write(self.manifest, target_rel_path, commit=True)
        _check_write(self.manifest, f"proposals/{safe_name}")
        _check_write(self.manifest, f"applied/{safe_name}")
        if expected_revision is not None and _strong_etag(expected_revision) is None:
            raise StorageConnectorError("WebDAV conditional writes require a strong ETag")
        archived = self.stat_revision(f"applied/{safe_name}")["exists"]
        proposal_etag = None
        try:
            data, proposal_revision = self.read(f"proposals/{safe_name}")
            proposal_etag = _strong_etag(proposal_revision)
        except HTTPError as exc:
            if exc.code != 404:
                raise
            if not archived:
                raise StorageConnectorError("missing proposal or duplicate archive") from exc
            data, _ = self.read(f"applied/{safe_name}")
        request = _approval_request(self, target_rel_path, expected_revision, data)
        observed = self.stat_revision(target_rel_path)
        pending = self.approvals.pending(request)
        if pending is None or not observed["exists"] or self.read(target_rel_path)[0] != data:
            if archived:
                raise StorageConnectorError("missing proposal or duplicate archive")
            if observed["revision"] != expected_revision or (observed["exists"] and expected_revision is None):
                raise StorageConnectorError(
                    f"STALE_WRITE: expected {expected_revision}, observed {observed['revision']}")
            pending = self.approvals.consume(request)
            condition = ({"If-None-Match": "*"} if expected_revision is None
                         else {"If-Match": f'"{expected_revision}"'})
            try:
                self._put(target_rel_path, data, condition)
            except HTTPError as exc:
                if exc.code == 412:
                    raise StorageConnectorError("STALE_WRITE: WebDAV precondition failed") from exc
                raise
        actual, revision = self.read(target_rel_path)
        if actual != data:
            raise StorageConnectorError("WebDAV readback mismatch")
        removed = self._archive(safe_name, data, proposal_etag)
        self.approvals.finish(pending)
        return {"committed": target_rel_path, "archived_proposal": f"applied/{safe_name}",
                "proposal_removed": removed, "revision": revision}

    def sync_cache(self, cache_dir: Path) -> dict[str, Any]:
        return _mirror(self, cache_dir, lambda rel, dst: dst.write_bytes(self.read(rel)[0]))


def open_connector(manifest: dict[str, Any], *, approval_state: Path | None = None) -> StorageConnector:
    """Validate a connector manifest and instantiate its reference driver.

    ``approval_state`` defaults to $WAYSLATE_STORAGE_APPROVALS, then to
    ``.wayslate-state/storage-approvals`` in the Wayslate home.
    """
    if not isinstance(manifest, dict):
        raise StorageConnectorError("manifest root must be an object")
    backend = manifest.get("backend_type")
    if backend in ("local_fs", "obsidian_vault", "git"):
        return LocalFsConnector(manifest, approval_state=approval_state)
    if backend == "nextcloud_webdav":
        return WebDavConnector(manifest, approval_state=approval_state)
    raise StorageConnectorError(
        f"no built-in runtime driver for backend_type={backend!r} "
        "(supported executable drivers: local_fs, obsidian_vault, git, nextcloud_webdav)"
    )


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Record an operator decision about one staged proposal.")
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("approve", "reject"):
        command = commands.add_parser(action)
        command.add_argument("manifest", type=Path, help="connector manifest")
        command.add_argument("proposal", help="filename under proposals/")
        command.add_argument("target", help="path the proposal would replace")
        command.add_argument("--state", type=Path, help="approval state directory outside the storage root")
    args = parser.parse_args(argv)
    try:
        connector = open_connector(json.loads(args.manifest.read_text(encoding="utf-8")), approval_state=args.state)
        request = issue_approval_receipt(
            connector, args.proposal, args.target,
            expected_revision=connector.stat_revision(args.target)["revision"], decision=args.action.upper())
    except (OSError, ValueError, StorageConnectorError) as error:
        print(f"storage_connector_drivers: {error}", file=sys.stderr)
        return 1
    print(f"{request['decision']} recorded for {request['target_path']} at revision "
          f"{request['expected_target_revision']}, valid once for {APPROVAL_SECONDS // 60} minutes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
