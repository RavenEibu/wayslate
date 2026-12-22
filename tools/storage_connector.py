"""Stdlib validator for Wayslate BYO-Storage connector manifests (wayslate-storage-connector/v1)."""
from __future__ import annotations

import json
import os
import re
import sys
from functools import cache
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote, unquote, urlsplit, urljoin
from urllib.error import HTTPError
from xml.etree import ElementTree

try:
    from .wayslate_http import open_direct
except ImportError:
    from wayslate_http import open_direct

FORBIDDEN_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ya29\.[A-Za-z0-9._-]{10,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\b(?:https?|mysql|postgres(?:ql)?|oracle|webdavs?)://[^\s/:@]+:[^\s/@]+@"),
)


def _schema_path() -> Path:
    relative = Path("contracts/storage-connector.schema.json")
    env_kit = os.environ.get("WAYSLATE_KIT")
    if env_kit:
        override = Path(env_kit).expanduser().resolve() / relative
        if override.is_file():
            return override
    here = Path(__file__).resolve()
    for base in (here.parents[1], Path(sys.prefix) / "share" / "wayslate"):
        candidate = base / relative
        if candidate.is_file():
            return candidate
    try:
        if __package__:
            from .wayslate.common import bundled_root
        else:
            from wayslate.common import bundled_root
        candidate = bundled_root() / relative
        if candidate.is_file():
            return candidate
    except ImportError:
        pass
    return here.parents[1] / relative


@cache
def load_schema() -> dict[str, Any]:
    return json.loads(_schema_path().read_text(encoding="utf-8"))


def detect_inline_secrets(manifest: Any) -> list[str]:
    """Return pattern descriptions for any inline secret found in a serialized manifest."""
    serialized = json.dumps(manifest, ensure_ascii=False)
    hits: list[str] = []
    for pat in FORBIDDEN_SECRET_PATTERNS:
        if pat.search(serialized):
            hits.append(f"inline secret detected matching {pat.pattern}")
    return hits


def _local_backend(backend: Any) -> bool:
    return backend in ("git", "local_fs", "obsidian_vault", "custom_connector")


def _locator_path(locator: str) -> Path | None:
    if locator.startswith(("//", "\\\\")):
        return None
    if re.match(r"^[A-Za-z]:[\\/]", locator):
        return Path(locator).expanduser()
    if locator.lower().startswith("file:"):
        parsed = urlsplit(locator)
        if parsed.netloc and parsed.netloc.lower() != "localhost":
            return None
        filename = unquote(parsed.path)
        if os.name == "nt" and re.match(r"^/[A-Za-z]:", filename):
            filename = filename[1:]
        return Path(filename).expanduser() if filename else None
    if re.match(r"^[^/\\:]+:", locator):
        return None
    return Path(locator).expanduser()


def _linux_removable(device: Path, seen: set[Path]) -> bool:
    device = device.resolve()
    if device in seen:
        return False
    seen.add(device)
    flag = device / "removable"
    if flag.is_file() and flag.read_text(encoding="utf-8", errors="ignore").strip() == "1":
        return True
    if (device / "partition").is_file() and _linux_removable(device.parent, seen):
        return True
    return any(_linux_removable(child, seen) for child in (device / "slaves").glob("*"))


def is_removable_media(path: Path) -> bool:
    """Detect removable filesystem devices where the operating system exposes them."""
    candidate = path.resolve()
    if os.name == "nt":
        import ctypes

        return bool(candidate.anchor) and ctypes.windll.kernel32.GetDriveTypeW(candidate.anchor) == 2
    if sys.platform.startswith("linux"):
        for parent in (candidate, *candidate.parents):
            try:
                device = parent.stat().st_dev
            except (FileNotFoundError, NotADirectoryError):
                continue
            return _linux_removable(Path("/sys/dev/block") / f"{os.major(device)}:{os.minor(device)}", set())
    return False


def validate_storage_boundary(
    manifest: dict[str, Any], *, removable_detector: Callable[[Path], bool] = is_removable_media,
    push_target: str | None = None,
) -> list[str]:
    boundary = manifest.get("storage_boundary", "UNRESTRICTED")
    if boundary not in ("UNRESTRICTED", "CLOUD_ONLY", "LOCAL_ONLY", "NO_REMOVABLE_MEDIA"):
        return [f"invalid storage_boundary: {boundary!r}"]
    backend = manifest.get("backend_type")
    capabilities = manifest.get("capabilities")
    root = manifest.get("root_locator")
    mounted_locally = _local_backend(backend)
    if boundary == "CLOUD_ONLY":
        errors = []
        if backend in ("local_fs", "obsidian_vault"):
            errors.append("CLOUD_ONLY forbids local storage backends")
        elif mounted_locally and isinstance(root, str) and root and _locator_path(root) is not None:
            errors.append("CLOUD_ONLY forbids a local root_locator")
        if "local_cache_dir" in manifest:
            errors.append("CLOUD_ONLY forbids local_cache_dir")
        if isinstance(capabilities, dict) and capabilities.get("offline_cache") is True:
            errors.append("CLOUD_ONLY forbids capabilities.offline_cache")
        return errors
    if boundary == "LOCAL_ONLY":
        errors = []
        if not mounted_locally:
            errors.append("LOCAL_ONLY forbids hosted backends")
        if isinstance(root, str) and _locator_path(root) is None:
            errors.append("LOCAL_ONLY forbids a remote root_locator")
        if any((push_target, manifest.get("push_target"), manifest.get("push_targets"))):
            errors.append("LOCAL_ONLY forbids push targets")
        return errors
    if boundary == "NO_REMOVABLE_MEDIA":
        paths = []
        if mounted_locally and isinstance(root, str) and root:
            local_root = _locator_path(root)
            if local_root is not None:
                paths.append(("root_locator", local_root))
        cache_dir = manifest.get("local_cache_dir")
        if isinstance(cache_dir, str) and cache_dir:
            paths.append(("local_cache_dir", Path(cache_dir).expanduser()))
        errors = []
        for field, path in paths:
            try:
                if removable_detector(path):
                    errors.append(f"NO_REMOVABLE_MEDIA forbids {field} on removable media")
            except OSError as exc:
                errors.append(f"NO_REMOVABLE_MEDIA could not inspect {field}: {exc}")
        return errors
    return []


def validate_schema(
    manifest: Any, schema: dict[str, Any] | None = None, *,
    removable_detector: Callable[[Path], bool] = is_removable_media,
    push_target: str | None = None,
) -> list[str]:
    """Validate a storage connector manifest against storage-connector.schema.json."""
    if schema is None:
        schema = load_schema()
    if not isinstance(manifest, dict):
        return ["manifest root must be a JSON object"]

    errors: list[str] = []
    for key in schema["required"]:
        if key not in manifest:
            errors.append(f"missing required key: {key}")

    allowed = set(schema["properties"].keys())
    extra = set(manifest.keys()) - allowed
    if extra:
        errors.append(f"unexpected keys: {sorted(extra)}")

    if manifest.get("schema_version") != schema["properties"]["schema_version"]["const"]:
        errors.append("invalid schema_version")

    cid = manifest.get("connector_id", "")
    if not isinstance(cid, str) or not re.match(schema["properties"]["connector_id"]["pattern"], cid):
        errors.append(f"invalid connector_id: {cid!r}")

    if "root_locator" in manifest and (
        not isinstance(manifest["root_locator"], str) or not manifest["root_locator"]
    ):
        errors.append("root_locator must be a non-empty string")

    for str_key in ("display_name", "domain", "local_cache_dir", "connector_driver"):
        if str_key in manifest and not isinstance(manifest[str_key], str):
            errors.append(f"{str_key} must be a string")
    if "display_name" in manifest and isinstance(manifest["display_name"], str):
        if not (1 <= len(manifest["display_name"]) <= 120):
            errors.append("display_name length must be between 1 and 120")

    if "provider_bindings" in manifest:
        bindings = manifest["provider_bindings"]
        if not isinstance(bindings, dict) or any(
            not isinstance(k, str) or not isinstance(v, str) for k, v in bindings.items()
        ):
            errors.append("provider_bindings must be an object mapping strings to strings")

    for enum_key in ("backend_type", "approval_mode", "write_policy", "freshness_token_kind"):
        if enum_key in manifest:
            valid = schema["properties"][enum_key]["enum"]
            if manifest[enum_key] not in valid:
                errors.append(f"invalid {enum_key}: {manifest[enum_key]!r}")

    caps_schema = schema["properties"]["capabilities"]
    caps = manifest.get("capabilities")
    if isinstance(caps, dict):
        allowed_caps = set(caps_schema["properties"].keys())
        extra_caps = set(caps.keys()) - allowed_caps
        if extra_caps:
            errors.append(f"unexpected capability keys: {sorted(extra_caps)}")
        for req_cap in caps_schema["required"]:
            if req_cap not in caps or not isinstance(caps[req_cap], bool):
                errors.append(f"missing or non-bool capability: {req_cap}")
        if "change_feed" in caps and not isinstance(caps["change_feed"], bool):
            errors.append("capabilities.change_feed must be a boolean")
    else:
        errors.append("capabilities must be an object")

    auth_schema = schema["properties"]["auth"]
    auth = manifest.get("auth")
    if isinstance(auth, dict):
        allowed_auth = set(auth_schema["properties"].keys())
        extra_auth = set(auth.keys()) - allowed_auth
        if extra_auth:
            errors.append(f"unexpected auth keys: {sorted(extra_auth)}")
        valid_modes = auth_schema["properties"]["mode"]["enum"]
        if auth.get("mode") not in valid_modes:
            errors.append(f"invalid auth.mode: {auth.get('mode')!r}")
        if "credential_ref" in auth:
            ref_pat = auth_schema["properties"]["credential_ref"]["pattern"]
            if not isinstance(auth["credential_ref"], str) or not re.match(ref_pat, auth["credential_ref"]):
                errors.append(f"invalid auth.credential_ref format: {auth['credential_ref']!r}")
    else:
        errors.append("auth must be an object")

    if "mounts" in manifest:
        mount_item = schema["properties"]["mounts"]["items"]
        valid_surfaces = mount_item["properties"]["surface"]["enum"]
        allowed_mount_keys = set(mount_item["properties"].keys())
        if not isinstance(manifest["mounts"], list):
            errors.append("mounts must be a list")
        else:
            for idx, m in enumerate(manifest["mounts"]):
                if not isinstance(m, dict):
                    errors.append(f"mounts[{idx}] must be an object")
                    continue
                extra_m = set(m.keys()) - allowed_mount_keys
                if extra_m:
                    errors.append(f"mounts[{idx}] unexpected keys: {sorted(extra_m)}")
                for rk in mount_item["required"]:
                    if rk not in m:
                        errors.append(f"mounts[{idx}] missing required key: {rk}")
                if "surface" in m and m["surface"] not in valid_surfaces:
                    errors.append(f"mounts[{idx}] invalid surface: {m['surface']!r}")
                if "path" in m and (not isinstance(m["path"], str) or not m["path"]):
                    errors.append(f"mounts[{idx}] path must be non-empty string")
                if "read_only" in m and not isinstance(m["read_only"], bool):
                    errors.append(f"mounts[{idx}] read_only must be boolean")

    return errors + validate_storage_boundary(
        manifest, removable_detector=removable_detector, push_target=push_target,
    )


def validate_connector_manifest(
    manifest: Any, schema: dict[str, Any] | None = None, *,
    removable_detector: Callable[[Path], bool] = is_removable_media,
    push_target: str | None = None,
) -> list[str]:
    """Validate schema rules and secret hygiene for a storage connector manifest."""
    return validate_schema(manifest, schema, removable_detector=removable_detector,
                           push_target=push_target) + detect_inline_secrets(manifest)


# ---------------------------------------------------------------------------
# Executable BYO-Storage runtime drivers (6 deterministic primitives)
# ---------------------------------------------------------------------------

import base64
import hashlib
import shutil
import urllib.request
from typing import Protocol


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
    errors = validate_connector_manifest(manifest)
    if errors or manifest.get("backend_type") not in backends:
        raise StorageConnectorError("; ".join(errors) or "connector backend mismatch")


def _check_write(manifest, path, *, commit=False):
    parts = _parts(path)
    policy = manifest.get("write_policy", "propose_only")
    if policy == "read_only" or (commit and policy != "approved_apply"):
        raise StorageConnectorError(f"write forbidden by {policy}")
    if commit and (parts[0].casefold() in {"applied", "proposals"} or any(p.startswith(".") for p in parts)):
        raise StorageConnectorError("reserved target path")
    for mount in manifest.get("mounts", []):
        prefix = mount["path"].strip("/").casefold()
        if mount.get("read_only") and (prefix in ("", ".") or path.casefold() == prefix
                                       or path.casefold().startswith(prefix + "/")):
            raise StorageConnectorError("read-only mount")


def _check_cache(manifest, cache_dir):
    if manifest.get("storage_boundary") == "CLOUD_ONLY":
        raise StorageConnectorError("CLOUD_ONLY forbids local cache synchronization")
    errors = validate_storage_boundary({**manifest, "local_cache_dir": str(cache_dir)})
    if errors:
        raise StorageConnectorError("; ".join(errors))


def _safe_proposal_name(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,120}", name):
        raise StorageConnectorError(f"invalid proposal name: {name!r}")
    return name


class LocalFsConnector:
    """Executable stdlib driver for local_fs, obsidian_vault, and local git checkouts."""

    def __init__(self, manifest: dict[str, Any]) -> None:
        _validate_driver(manifest, ("local_fs", "obsidian_vault", "git"))
        self.manifest = manifest
        loc = _locator_path(str(manifest.get("root_locator", "")))
        if loc is None:
            raise StorageConnectorError("local connector requires a filesystem root_locator")
        self.root = loc.resolve()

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
        rev = "sha256:" + hashlib.sha256(raw).hexdigest()
        return raw, rev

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
        data = content.encode("utf-8") if isinstance(content, str) else bytes(content)
        text = data.decode("utf-8", errors="replace")
        for pat in FORBIDDEN_SECRET_PATTERNS:
            if pat.search(text):
                raise StorageConnectorError("refusing to stage proposal containing an inline secret")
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
        return {
            "proposal": safe_name,
            "path": f"proposals/{safe_name}",
            "revision": "sha256:" + hashlib.sha256(data).hexdigest(),
        }

    def commit_approved(
        self,
        proposal_name: str,
        target_rel_path: str,
        *,
        expected_revision: str | None = None,
    ) -> dict[str, Any]:
        safe_name = _safe_proposal_name(proposal_name)
        if __package__:
            from .wayslate.common import atomic_write, locked
        else:
            from wayslate.common import atomic_write, locked

        _check_write(self.manifest, target_rel_path, commit=True)
        _check_write(self.manifest, f"proposals/{safe_name}")
        _check_write(self.manifest, f"applied/{safe_name}")
        with locked(_safe_rel(self.root, ".wayslate-commit.lock")):
            proposal = _safe_rel(self.root, f"proposals/{safe_name}")
            applied = _safe_rel(self.root, f"applied/{safe_name}")
            target = _safe_rel(self.root, target_rel_path)
            if not proposal.is_file() or applied.exists():
                raise StorageConnectorError("missing proposal or duplicate archive")
            current = self.stat_revision(target_rel_path)["revision"]
            if current != expected_revision:
                raise StorageConnectorError(f"STALE_WRITE: expected {expected_revision}, observed {current}")
            data = proposal.read_bytes()
            applied.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(target, data)
            if target.read_bytes() != data:
                raise StorageConnectorError("committed content changed during readback")
            proposal.rename(applied)
            return {
                "committed": target_rel_path,
                "archived_proposal": f"applied/{safe_name}",
                "revision": "sha256:" + hashlib.sha256(data).hexdigest(),
            }

    def sync_cache(self, cache_dir: Path) -> dict[str, Any]:
        dest_root = cache_dir.expanduser().resolve()
        _check_cache(self.manifest, dest_root)
        if dest_root.is_relative_to(self.root) or self.root.is_relative_to(dest_root):
            raise StorageConnectorError("cache and source must be separate trees")
        dest_root.mkdir(parents=True, exist_ok=True)
        copied = 0
        for item in self.list():
            src = _safe_rel(self.root, item["path"])
            dst = _safe_rel(dest_root, item["path"])
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            copied += 1
        return {"cache_dir": str(dest_root), "synced_files": copied}


class WebDavConnector:
    """Executable stdlib WebDAV driver (Nextcloud, OwnCloud, Synology, or custom WebDAV).

    Credentials are read strictly from the environment variable referenced in
    ``auth.credential_ref`` (format ``env:VAR_NAME`` as ``user:pass`` or bearer token).
    """

    def __init__(self, manifest: dict[str, Any], *, timeout: float = 15.0) -> None:
        _validate_driver(manifest, ("nextcloud_webdav",))
        self.manifest = manifest
        base_url = str(manifest.get("root_locator", "")).rstrip("/")
        parsed = urlsplit(base_url)
        if (parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username is not None
                or parsed.query or parsed.fragment):
            raise StorageConnectorError("WebDAV connector requires an http(s):// root_locator")
        if manifest["auth"].get("credential_ref") and parsed.scheme != "https":
            raise StorageConnectorError("WebDAV credentials require HTTPS")
        self.base_url = base_url
        self.timeout = timeout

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

    def _request(self, method: str, rel_path: str, data: bytes | None = None, extra_headers: dict[str, str] | None = None):
        headers = self._auth_header()
        if extra_headers:
            headers.update(extra_headers)
        req = urllib.request.Request(self._url(rel_path), data=data, headers=headers, method=method)
        return open_direct(req, timeout=self.timeout)

    def list(self, prefix: str = "") -> list[dict[str, Any]]:
        base = urlsplit(self.base_url)
        root = unquote(base.path).rstrip("/") + "/"
        url = self._url(prefix) + "/"
        with self._request("PROPFIND", prefix, extra_headers={"Depth": "1"}) as resp:
            body = resp.read(4_000_001)
        if len(body) > 4_000_000 or b"<!DOCTYPE" in body.upper():
            raise StorageConnectorError("invalid or oversized PROPFIND response")
        try:
            xml = ElementTree.fromstring(body)
        except ElementTree.ParseError as exc:
            raise StorageConnectorError("invalid WebDAV XML") from exc
        items = []
        for response in xml.findall("{DAV:}response"):
            href = response.findtext("{DAV:}href")
            if not href or response.find(".//{DAV:}collection") is not None:
                continue
            parsed = urlsplit(urljoin(url, href))
            path = unquote(parsed.path, errors="strict")
            if (parsed.scheme, parsed.netloc) != (base.scheme, base.netloc) or parsed.query or parsed.fragment:
                raise StorageConnectorError("foreign WebDAV href")
            if path.endswith("/") or path == root.rstrip("/"):
                continue
            if not path.startswith(root):
                raise StorageConnectorError("WebDAV href outside root")
            rel = path[len(root):]
            if rel == prefix:
                continue
            _parts(rel)
            items.append({"path": rel})
        return items

    def read(self, rel_path: str) -> tuple[bytes, str]:
        with self._request("GET", rel_path) as resp:
            raw = resp.read()
            etag = resp.headers.get("ETag")
        rev = etag.strip('"') if etag else ("sha256:" + hashlib.sha256(raw).hexdigest())
        return raw, rev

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

    def stage_proposal(self, name: str, content: bytes | str) -> dict[str, Any]:
        safe_name = _safe_proposal_name(name)
        data = content.encode("utf-8") if isinstance(content, str) else bytes(content)
        text = data.decode("utf-8", errors="replace")
        for pat in FORBIDDEN_SECRET_PATTERNS:
            if pat.search(text):
                raise StorageConnectorError("refusing to stage proposal containing an inline secret")
        rel = f"proposals/{safe_name}"
        _check_write(self.manifest, rel)
        with self._request("PUT", rel, data=data, extra_headers={"Content-Type": "application/octet-stream",
                                                               "If-None-Match": "*"}):
            pass
        return {"proposal": safe_name, "path": rel, "revision": "sha256:" + hashlib.sha256(data).hexdigest()}

    def commit_approved(
        self,
        proposal_name: str,
        target_rel_path: str,
        *,
        expected_revision: str | None = None,
    ) -> dict[str, Any]:
        safe_name = _safe_proposal_name(proposal_name)
        _check_write(self.manifest, target_rel_path, commit=True)
        data, _ = self.read(f"proposals/{safe_name}")
        headers = {"Content-Type": "application/octet-stream"}
        if expected_revision is None:
            headers["If-None-Match"] = "*"
        else:
            if not re.fullmatch(r'[!#-~]+', expected_revision) or expected_revision.startswith(("W/", "sha256:")):
                raise StorageConnectorError("WebDAV conditional writes require a strong ETag")
            headers["If-Match"] = f'"{expected_revision}"'
        try:
            with self._request("PUT", target_rel_path, data=data, extra_headers=headers):
                pass
        except HTTPError as exc:
            if exc.code == 412:
                raise StorageConnectorError("STALE_WRITE: WebDAV precondition failed") from exc
            raise
        actual, revision = self.read(target_rel_path)
        if actual != data:
            raise StorageConnectorError("WebDAV readback mismatch")
        return {"committed": target_rel_path, "revision": revision}

    def sync_cache(self, cache_dir: Path) -> dict[str, Any]:
        dest_root = cache_dir.expanduser().resolve()
        _check_cache(self.manifest, dest_root)
        dest_root.mkdir(parents=True, exist_ok=True)
        copied = 0
        for item in self.list():
            rel = item["path"]
            data, _ = self.read(rel)
            dst = _safe_rel(dest_root, rel)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
            copied += 1
        return {"cache_dir": str(dest_root), "synced_files": copied}


def open_connector(manifest: dict[str, Any]) -> StorageConnector:
    """Validate a connector manifest and instantiate an executable runtime driver."""
    if not isinstance(manifest, dict):
        raise StorageConnectorError("manifest root must be an object")
    backend = manifest.get("backend_type")
    if backend in ("local_fs", "obsidian_vault", "git"):
        return LocalFsConnector(manifest)
    if backend == "nextcloud_webdav":
        return WebDavConnector(manifest)
    raise StorageConnectorError(
        f"no built-in runtime driver for backend_type={backend!r} "
        "(supported executable drivers: local_fs, obsidian_vault, git, nextcloud_webdav)"
    )
