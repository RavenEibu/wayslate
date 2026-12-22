#!/usr/bin/env python3
"""Versioned, backward-compatible consumer upstream lockfile reader and writer.

Canonical path: framework/upstream.lock.json
Read fallbacks: upstream.lock.json, upstream.lock (offline onboarding legacy)

Python 3.11+ standard library only (safe under `python -I` without wayslate package).
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CANONICAL_LOCK_PATH = "framework/upstream.lock.json"
LOCK_CANDIDATES = (
    "framework/upstream.lock.json",
    "upstream.lock.json",
    "upstream.lock",
)
SUPPORTED_LOCK_VERSIONS = frozenset({1})
MAX_SUPPORTED_LOCK_VERSION = max(SUPPORTED_LOCK_VERSIONS)

# Legacy onboarding (<= 0.18.0) recorded the kit template path instead of the
# installed destination path. Map it transparently on read when the template
# path does not exist locally and the installed path does.
LEGACY_BLOB_DESTINATIONS: dict[str, str] = {
    "templates/task-context.md": "tasks/task-context.md",
}

COMMIT_RE = re.compile(r"^(?:[0-9a-f]{7,40}|[0-9a-f]{64})$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
RECOGNIZED_LOCK_KEYS = frozenset({
    "version",
    "framework",
    "framework_version",
    "generation",
    "commit",
    "upstream_commit",
    "upstream_ref",
    "genealogy",
    "blobs",
    "files",
    "adoption",
})


class UpstreamLockError(ValueError):
    """Invalid or unsupported upstream lockfile."""


class UpstreamLockConflictError(UpstreamLockError):
    """Conflicting duplicate upstream lockfiles present in the same repository."""


class UnsupportedLockVersionError(UpstreamLockError):
    """Lockfile declares a newer integer schema version than this Wayslate release supports."""


@dataclass(frozen=True)
class LockDocument:
    path: Path
    rel_path: str
    data: dict[str, Any]
    all_rel_paths: tuple[str, ...] = ()


@dataclass(frozen=True)
class ResolvedBlob:
    dest_rel: str
    source_rel: str | None
    expected_sha: str
    is_legacy: bool
    editable: bool = False


def sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _safe_rel_path(root: Path, rel: str) -> Path:
    if not isinstance(rel, str) or not rel.strip() or rel.startswith(("/", "\\")):
        raise UpstreamLockError(f"unsafe relative path: {rel!r}")
    rel_obj = Path(rel)
    if rel_obj.is_absolute() or ".." in rel_obj.parts or not rel_obj.parts:
        raise UpstreamLockError(f"path escapes repository root: {rel!r}")
    root_resolved = root.resolve()
    cur = root_resolved
    for part in rel_obj.parts:
        cur = cur / part
        if cur.is_symlink():
            raise UpstreamLockError(f"symlink path not allowed in lockfile: {rel!r}")
    resolved = cur.resolve()
    if not resolved.is_relative_to(root_resolved):
        raise UpstreamLockError(f"path escapes repository root: {rel!r}")
    return resolved


def find_lockfiles(repo_dir: Path) -> list[tuple[str, Path]]:
    """Locate all existing lockfile candidates in priority order."""
    root = repo_dir.resolve()
    found: list[tuple[str, Path]] = []
    for rel in LOCK_CANDIDATES:
        candidate = root / rel
        if candidate.is_symlink():
            raise UpstreamLockError(f"lockfile must not be a symlink: {rel}")
        if candidate.exists():
            if not candidate.is_file():
                raise UpstreamLockError(f"lockfile path is not a regular file: {rel}")
            resolved = candidate.resolve()
            if not resolved.is_relative_to(root):
                raise UpstreamLockError(f"lockfile escapes repository root: {rel}")
            found.append((rel, resolved))
    return found


def derive_kit_source(dest_rel: str, kit_root: Path | None = None) -> tuple[str | None, str | None]:
    """Derive a kit-relative source path from an installed destination path.

    Returns (source_rel, error_message). If kit_root is provided and the path is an
    embedded framework skill, resolves the unique module providing that skill.
    """
    source = Path(dest_rel)
    if source.is_absolute() or ".." in source.parts or not source.parts:
        return None, f"Unsafe managed path skipped: {dest_rel}"
    if source.parts[:1] == ("framework",):
        embedded = source.relative_to("framework")
        if embedded.parts[:1] in (("core",), ("templates",)) or embedded == Path("SKILLS_INDEX.md"):
            return embedded.as_posix(), None
        if len(embedded.parts) == 3 and embedded.parts[0] == "skills" and embedded.name == "SKILL.md":
            if kit_root is None:
                return embedded.as_posix(), None
            candidates = [
                module / embedded
                for module in sorted((kit_root / "modules").glob("*"))
                if (module / embedded).is_file()
            ]
            if len(candidates) != 1:
                return None, f"Expected one managed skill source for {dest_rel}"
            return candidates[0].relative_to(kit_root).as_posix(), None
    return source.as_posix(), None


def resolve_blob(
    repo_dir: Path,
    item: dict[str, Any],
    *,
    kit_root: Path | None = None,
) -> tuple[ResolvedBlob | None, str | None]:
    """Resolve installed destination path and kit source path for a lockfile blob entry."""
    if not isinstance(item, dict):
        return None, "Invalid blob entry (expected object)"
    raw_path = item.get("path")
    expected_sha = item.get("sha256")
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None, "Managed blob entry missing path"
    if not isinstance(expected_sha, str) or not SHA256_RE.fullmatch(expected_sha.strip()):
        return None, f"Managed blob `{raw_path}` has invalid sha256"
    raw_path = raw_path.strip()
    expected_sha = expected_sha.strip()
    editable_raw = item.get("editable")
    if editable_raw is not None and type(editable_raw) is not bool:
        return None, f"Managed blob `{raw_path}` has invalid editable flag"
    editable = bool(editable_raw)

    explicit_source_raw = item.get("source")
    if explicit_source_raw is None:
        explicit_source_raw = item.get("source_path")
    if explicit_source_raw is not None:
        if not isinstance(explicit_source_raw, str) or not explicit_source_raw.strip():
            return None, f"Managed blob `{raw_path}` has invalid source path"
        return ResolvedBlob(
            dest_rel=raw_path,
            source_rel=explicit_source_raw.strip(),
            expected_sha=expected_sha,
            is_legacy=False,
            editable=editable,
        ), None

    # Backward compatibility for <= 0.18.0 onboarding lockfiles that stored
    # "templates/task-context.md" as `path` even though the file was installed at
    # "tasks/task-context.md".
    legacy_dest = LEGACY_BLOB_DESTINATIONS.get(raw_path)
    if legacy_dest is not None:
        raw_candidate = repo_dir / raw_path
        legacy_candidate = repo_dir / legacy_dest
        if not raw_candidate.is_file() and legacy_candidate.is_file():
            return ResolvedBlob(
                dest_rel=legacy_dest,
                source_rel=raw_path,
                expected_sha=expected_sha,
                is_legacy=True,
                editable=editable or legacy_dest == "tasks/task-context.md",
            ), None

    source_rel, err = derive_kit_source(raw_path, kit_root=kit_root)
    if err is not None:
        return None, err
    return ResolvedBlob(
        dest_rel=raw_path,
        source_rel=source_rel,
        expected_sha=expected_sha,
        is_legacy=False,
        editable=editable,
    ), None


def check_blob_drift(repo_dir: Path, data: dict[str, Any]) -> list[tuple[str, str]]:
    """Return non-fatal drift warnings `(dest_rel, reason)` for non-editable managed blobs.

    User-editable starter templates (marked `editable: true`) are skipped when edited locally.
    """
    warnings: list[tuple[str, str]] = []
    blobs = data.get("blobs")
    if not isinstance(blobs, list):
        return warnings
    for item in blobs:
        if not isinstance(item, dict):
            continue
        resolved, err = resolve_blob(repo_dir, item)
        if err is not None or resolved is None:
            continue
        target = _safe_rel_path(repo_dir, resolved.dest_rel)
        if not target.is_file():
            if not resolved.editable:
                warnings.append((resolved.dest_rel, "managed blob missing locally"))
            continue
        if sha256_file(target) != resolved.expected_sha:
            if not resolved.editable:
                warnings.append((resolved.dest_rel, "managed blob modified locally"))
    return warnings


def validate_lock_data(
    data: Any,
    *,
    repo_dir: Path | None = None,
    check_files: bool = False,
    check_blobs: bool = False,
) -> dict[str, Any]:
    """Validate lockfile structure, version, optional commit/genealogy, and optional files/blobs.

    Null optional fields are treated as absent. Unknown top-level and nested fields
    are preserved without modification.
    """
    if not isinstance(data, dict):
        raise UpstreamLockError("upstream lock must be a JSON object")
    if not (set(data) & RECOGNIZED_LOCK_KEYS):
        raise UpstreamLockError("upstream lock has no recognized lock fields")

    version = data.get("version")
    if version is not None:
        if isinstance(version, bool) or not isinstance(version, int) or version < 1:
            raise UpstreamLockError(f"invalid upstream lock version: {version!r}")
        if version > MAX_SUPPORTED_LOCK_VERSION:
            raise UnsupportedLockVersionError(f"unsupported newer upstream lock version: {version}")

    commit_raw = data.get("commit")
    upstream_commit_raw = data.get("upstream_commit")
    for field_name, val in (("commit", commit_raw), ("upstream_commit", upstream_commit_raw)):
        if val is None or val == "":
            continue
        if not isinstance(val, str) or not COMMIT_RE.fullmatch(val):
            raise UpstreamLockError(f"invalid {field_name}: {val!r}")
    if (
        isinstance(commit_raw, str)
        and commit_raw
        and isinstance(upstream_commit_raw, str)
        and upstream_commit_raw
        and commit_raw != upstream_commit_raw
    ):
        raise UpstreamLockError("conflicting commit and upstream_commit values")

    revision = commit_raw or upstream_commit_raw or None
    lineage = data.get("genealogy")
    if lineage is not None:
        if (
            not revision
            or not isinstance(lineage, list)
            or not lineage
            or lineage[-1] != revision
            or len(set(lineage)) != len(lineage)
            or any(not isinstance(v, str) or not COMMIT_RE.fullmatch(v) for v in lineage)
        ):
            raise UpstreamLockError("inconsistent upstream genealogy")

    files_map = data.get("files")
    if files_map is not None:
        if not isinstance(files_map, dict):
            raise UpstreamLockError("files must be an object mapping relative paths to sha256 digests")
        for rel, digest in files_map.items():
            if not isinstance(rel, str) or not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
                raise UpstreamLockError(f"invalid file digest entry for {rel!r}")
            if check_files and repo_dir is not None:
                target = _safe_rel_path(repo_dir, rel)
                if not target.is_file() or sha256_file(target) != digest:
                    raise UpstreamLockError(f"managed file missing or modified: {rel}")

    blobs = data.get("blobs")
    if blobs is not None:
        if not isinstance(blobs, list):
            raise UpstreamLockError("blobs must be a list")
        for item in blobs:
            if not isinstance(item, dict):
                raise UpstreamLockError("each blob entry must be an object")
            if repo_dir is not None:
                resolved, err = resolve_blob(repo_dir, item)
                if err is not None or resolved is None:
                    raise UpstreamLockError(err or "invalid blob entry")
                target = _safe_rel_path(repo_dir, resolved.dest_rel)
                if check_blobs and not resolved.editable:
                    if not target.is_file() or sha256_file(target) != resolved.expected_sha:
                        raise UpstreamLockError(f"managed blob missing or modified: {resolved.dest_rel}")
            else:
                path_val = item.get("path")
                sha_val = item.get("sha256")
                if not isinstance(path_val, str) or not path_val.strip():
                    raise UpstreamLockError("blob entry missing path")
                if not isinstance(sha_val, str) or not SHA256_RE.fullmatch(sha_val.strip()):
                    raise UpstreamLockError(f"blob entry has invalid sha256: {path_val}")
                src_val = item.get("source") if item.get("source") is not None else item.get("source_path")
                if src_val is not None and (not isinstance(src_val, str) or not src_val.strip()):
                    raise UpstreamLockError(f"blob entry has invalid source: {path_val}")
                editable_val = item.get("editable")
                if editable_val is not None and type(editable_val) is not bool:
                    raise UpstreamLockError(f"blob entry has invalid editable flag: {path_val}")

    return data


def load_lock(
    repo_dir: Path,
    *,
    check_files: bool = False,
    check_blobs: bool = False,
) -> LockDocument | None:
    """Load the repository's upstream lockfile with fallback and duplicate conflict detection.

    Returns None if no lockfile exists. Raises UpstreamLockConflictError if multiple
    lockfiles exist with differing content, UnsupportedLockVersionError on newer schema
    versions, or UpstreamLockError on parse/validation errors.
    """
    found = find_lockfiles(repo_dir)
    if not found:
        return None

    parsed: list[tuple[str, Path, dict[str, Any]]] = []
    for rel, path in found:
        try:
            raw = path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            if len(found) > 1:
                rels = ", ".join(r for r, _ in found)
                raise UpstreamLockConflictError(
                    f"conflicting duplicate lockfiles ({rels}): failed reading {rel}: {exc}"
                ) from exc
            raise UpstreamLockError(f"invalid JSON in {rel}: {exc}") from exc
        if not isinstance(data, dict):
            if len(found) > 1:
                rels = ", ".join(r for r, _ in found)
                raise UpstreamLockConflictError(f"conflicting duplicate lockfiles ({rels}): {rel} is not a JSON object")
            raise UpstreamLockError(f"upstream lock {rel} must be a JSON object")
        parsed.append((rel, path, data))

    if len(parsed) > 1:
        first_data = parsed[0][2]
        for _, _, other_data in parsed[1:]:
            if other_data != first_data:
                rels = ", ".join(r for r, _, _ in parsed)
                raise UpstreamLockConflictError(f"conflicting duplicate lockfiles: {rels}")

    rel, path, data = parsed[0]
    validate_lock_data(data, repo_dir=repo_dir, check_files=check_files, check_blobs=check_blobs)
    return LockDocument(
        path=path,
        rel_path=rel,
        data=copy.deepcopy(data),
        all_rel_paths=tuple(r for r, _, _ in parsed),
    )


def _atomic_write_json(target: Path, payload: dict[str, Any]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
        os.replace(tmp_name, target)
    finally:
        Path(tmp_name).unlink(missing_ok=True)


def write_lock(
    repo_dir: Path,
    data: dict[str, Any],
    *,
    rel_path: str = CANONICAL_LOCK_PATH,
    sync_duplicates: bool = False,
) -> list[Path]:
    """Validate and atomically write a lockfile, preserving unknown and optional offline fields.

    When `sync_duplicates=True` and multiple identical lockfiles already exist, updates all of
    them together atomically so identical duplicates never diverge. Returns written Paths.
    """
    root = repo_dir.resolve()
    payload = copy.deepcopy(data)
    if payload.get("version") is None:
        payload["version"] = 1
    validate_lock_data(payload)

    existing = find_lockfiles(root)
    targets_to_write: list[str] = [rel_path]
    if existing:
        parsed_existing: list[tuple[str, dict[str, Any]]] = []
        for other_rel, other_path in existing:
            try:
                other_data = json.loads(other_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise UpstreamLockConflictError(
                    f"cannot write {rel_path} while unreadable duplicate lockfile {other_rel} exists"
                ) from exc
            if not isinstance(other_data, dict):
                raise UpstreamLockConflictError(
                    f"cannot write {rel_path} while non-object duplicate lockfile {other_rel} exists"
                )
            parsed_existing.append((other_rel, other_data))

        if len(parsed_existing) > 1:
            first_existing = parsed_existing[0][1]
            if any(other_data != first_existing for _, other_data in parsed_existing[1:]):
                rels = ", ".join(r for r, _ in parsed_existing)
                raise UpstreamLockConflictError(
                    f"conflicting duplicate lockfiles exist ({rels}); reconcile before writing {rel_path}"
                )

        for other_rel, other_data in parsed_existing:
            if other_rel == rel_path:
                continue
            if sync_duplicates:
                targets_to_write.append(other_rel)
            elif other_data != payload:
                raise UpstreamLockConflictError(
                    f"conflicting duplicate lockfile exists at {other_rel}; reconcile before writing {rel_path}"
                )

    written: list[Path] = []
    for target_rel in dict.fromkeys(targets_to_write):
        target = _safe_rel_path(root, target_rel)
        _atomic_write_json(target, payload)
        written.append(target)
    return written
