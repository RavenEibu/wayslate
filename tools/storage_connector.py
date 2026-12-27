"""Validator for the manifest of a BYO-Storage connector (wayslate-storage-connector/v1). `wayslate doctor` uses it.

The reference drivers for local folders and WebDAV are an example that no package carries:
examples/storage-connector/ in the repository.
"""
from __future__ import annotations

import json
import os
import re
import sys
from functools import cache
from pathlib import Path
from typing import Any, Callable
from urllib.parse import unquote, urlsplit

FORBIDDEN_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ya29\.[A-Za-z0-9._-]{10,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"glpat-[A-Za-z0-9_.-]{12,}"),
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\b(?:https?|mysql|postgres(?:ql)?|oracle|webdavs?)://[^\s/:@]+:[^\s/@]+@"),
)


def shared_detector() -> Callable[[str], bool] | None:
    """The screening that lessons and the knowledge index use, or None in a partial kit without it."""
    kit = str(Path(__file__).resolve().parents[1])  # run as a script, only tools/ is importable
    for attempt in range(2):
        try:
            from modules.knowledge.secrets import has_secret

            return has_secret
        except ModuleNotFoundError:
            if attempt or kit in sys.path:
                return None
            sys.path.insert(0, kit)
    return None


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
    detector = shared_detector()
    if not hits and detector and detector(serialized):
        hits.append("inline secret detected by the shared screening policy")
    return hits


def _local_backend(backend: Any) -> bool:
    return backend in ("git", "local_fs", "obsidian_vault", "custom_connector")


def locator_path(locator: str) -> Path | None:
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
        elif mounted_locally and isinstance(root, str) and root and locator_path(root) is not None:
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
        if isinstance(root, str) and locator_path(root) is None:
            errors.append("LOCAL_ONLY forbids a remote root_locator")
        if any((push_target, manifest.get("push_target"), manifest.get("push_targets"))):
            errors.append("LOCAL_ONLY forbids push targets")
        return errors
    if boundary == "NO_REMOVABLE_MEDIA":
        paths = []
        if mounted_locally and isinstance(root, str) and root:
            local_root = locator_path(root)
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


def _normalized_mount(path: str) -> bool:
    """Accept one spelling per location, so a read-only mount cannot be written under another name."""
    if path in (".", "/"):
        return True  # the whole root
    if "\\" in path or "\0" in path or "//" in path:
        return False
    return all(part not in ("", ".", "..") for part in path.strip("/").split("/"))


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
                elif "path" in m and not _normalized_mount(m["path"]):
                    errors.append(f"mounts[{idx}] path must be normalized, without '.', '..', '//' or '\\'")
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


if __name__ == "__main__":
    sys.exit("storage_connector: this file only checks manifests, for `wayslate doctor FOLDER`. The drivers and the `approve` "
             "command are in examples/storage-connector/ of the Wayslate repository since 0.27.0.")
