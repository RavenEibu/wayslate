#!/usr/bin/env python3
"""Agnostic Wayslate release rollout engine for registered consumer repositories.

Reads an adoption registry validated against contracts/adoption-registry.schema.json,
enforces strict allowlist (status == "active") plus scope/pattern exclusions, detects
each consumer's installed Wayslate version, collects intermediate CHANGELOG.md upgrade
notes across multi-version jumps, updates only framework-owned surfaces without
overwriting consumer content, respects per-repo merge policies, and emits a report.

Zero third-party dependencies (Python 3.11+ stdlib only).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

if __package__:
    from . import upstream_lock
    from .wayslate._version import __version__
    from .wayslate.common import bundled_root
    from .wayslate.contracts import validate
else:
    import upstream_lock
    from wayslate._version import __version__
    from wayslate.common import bundled_root
    from wayslate.contracts import validate

SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-([A-Za-z0-9.-]+))?(?:\+[A-Za-z0-9.-]+)?$")
CHANGELOG_HEADING_RE = re.compile(r"^##\s+(\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?)\b")
LOCK_CANDIDATES = upstream_lock.LOCK_CANDIDATES


def parse_semver(version: str) -> tuple[int, int, int, int, tuple[tuple[int, int | str], ...]] | None:
    """Parse a SemVer string into a comparable tuple (release sorts after prerelease;
    numeric prerelease identifiers compare numerically so rc.2 < rc.10)."""
    match = SEMVER_RE.match(version.strip())
    if not match:
        return None
    major, minor, patch = int(match.group(1)), int(match.group(2)), int(match.group(3))
    pre_raw = match.group(4)
    if pre_raw is None:
        return (major, minor, patch, 1, ())
    parts = pre_raw.split(".")
    if any(not part for part in parts):
        return None
    pre_key = tuple((0, int(part)) if part.isdigit() else (1, part) for part in parts)
    return (major, minor, patch, 0, pre_key)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_cmd(cmd: list[str], *, cwd: Path | None = None, check: bool = False) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env.setdefault("GIT_TERMINAL_PROMPT", "0")
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        text=True,
        capture_output=True,
        check=check,
    )


def git_cmd(repo: Path, *args: str, check: bool = False) -> subprocess.CompletedProcess[str]:
    return run_cmd(["git", "-C", str(repo), *args], check=check)


def git_no_hooks(repo: Path, *args: str, check: bool = False) -> subprocess.CompletedProcess[str]:
    return run_cmd(["git", "-C", str(repo), "-c", f"core.hooksPath={os.devnull}", *args], check=check)


def _add_pending(res: "RepoResult", message: str) -> None:
    cleaned = str(message or "").strip()
    if cleaned and cleaned not in res.pending:
        res.pending.append(cleaned)


def resolve_target_release(
    kit_root: Path,
    *,
    version: str | None = None,
    commit: str | None = None,
    license_name: str = "APACHE-2.0",
) -> dict[str, str]:
    """Resolve target Wayslate version and commit from args or kit checkout."""
    resolved_version = (version or "").strip()
    if not resolved_version:
        pyproject = kit_root / "pyproject.toml"
        if pyproject.is_file():
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
            resolved_version = str(data.get("project", {}).get("version", "")).strip()
        else:
            resolved_version = __version__
    if not resolved_version or not parse_semver(resolved_version):
        raise ValueError(f"invalid or missing target version: {resolved_version!r}")

    resolved_commit = (commit or "").strip().lower()
    if resolved_commit:
        if not upstream_lock.COMMIT_RE.fullmatch(resolved_commit):
            raise ValueError(f"invalid target commit SHA: {commit!r}")
        if len(resolved_commit) < 40 and (kit_root / ".git").exists():
            expanded = git_cmd(kit_root, "rev-parse", "--verify", f"{resolved_commit}^{{commit}}")
            if expanded.returncode == 0:
                candidate = expanded.stdout.strip().lower()
                if upstream_lock.COMMIT_RE.fullmatch(candidate):
                    resolved_commit = candidate
    elif (kit_root / ".git").exists():
        proc = git_cmd(kit_root, "rev-parse", "HEAD")
        if proc.returncode == 0:
            resolved_commit = proc.stdout.strip().lower()
    resolved_ref = resolved_commit[:7] if resolved_commit else ""
    return {
        "version": resolved_version,
        "commit": resolved_commit,
        "ref": resolved_ref,
        "license": license_name,
    }


def parse_changelog_upgrades(
    changelog_path: Path,
    from_version: str | None,
    to_version: str,
) -> list[dict[str, Any]]:
    """Collect intermediate CHANGELOG sections strictly after from_version up to to_version in ascending order."""
    if not changelog_path.is_file():
        return []
    target_key = parse_semver(to_version)
    if target_key is None:
        return []
    from_key = parse_semver(from_version) if from_version else None

    sections: dict[str, list[str]] = {}
    current_ver: str | None = None
    for line in changelog_path.read_text(encoding="utf-8").splitlines():
        match = CHANGELOG_HEADING_RE.match(line.strip())
        if match:
            current_ver = match.group(1)
            sections.setdefault(current_ver, [])
            continue
        if current_ver is not None:
            if line.startswith("## "):
                current_ver = None
                continue
            sections[current_ver].append(line)

    selected: list[tuple[tuple[Any, ...], str, list[str]]] = []
    for ver, body_lines in sections.items():
        key = parse_semver(ver)
        if key is None or key > target_key:
            continue
        if from_key is not None and key <= from_key:
            continue
        selected.append((key, ver, body_lines))
    selected.sort(key=lambda item: item[0])

    result: list[dict[str, Any]] = []
    for _, ver, body_lines in selected:
        upgrade_notes: list[str] = []
        highlights: list[str] = []
        in_upgrade_notes = False
        for raw in body_lines:
            stripped = raw.strip()
            if not stripped:
                continue
            if re.match(r"^-\s+\*\*Upgrade notes\*\*", stripped, re.IGNORECASE):
                in_upgrade_notes = True
                continue
            if in_upgrade_notes:
                if raw.startswith("  ") and stripped.startswith("- "):
                    upgrade_notes.append(stripped[2:].strip())
                    continue
                if stripped.startswith("- "):
                    in_upgrade_notes = False
            if stripped.startswith("- "):
                highlights.append(stripped[2:].strip())
        result.append({
            "version": ver,
            "upgrade_notes": upgrade_notes,
            "highlights": highlights[:5],
        })
    return result


def validate_registry(data: dict[str, Any], kit_root: Path | None = None) -> dict[str, Any]:
    """Validate adoption registry JSON against contracts/adoption-registry.schema.json."""
    # Import validators from the running distribution, never an asset override.
    validate("adoption-registry", data)
    seen: set[str] = set()
    for entry in data["adoptions"]:
        rid = entry["repository_id"]
        if rid in seen:
            raise ValueError(f"duplicate repository_id in adoption registry: {rid}")
        seen.add(rid)
    return data


def load_projects_map(projects_toml: Path | None) -> dict[str, Path]:
    """Optional path resolver from a workspace projects.toml registry."""
    if not projects_toml or not projects_toml.is_file():
        return {}
    data = tomllib.loads(projects_toml.read_text(encoding="utf-8"))
    git_root_raw = data.get("git_root", "")
    git_root = (projects_toml.resolve().parent / Path(git_root_raw).expanduser()).resolve() if git_root_raw else None
    mapping: dict[str, Path] = {}
    for row in data.get("project", []):
        if not isinstance(row, dict):
            continue
        rid = row.get("id")
        raw_path = row.get("path")
        if isinstance(rid, str) and rid and isinstance(raw_path, str) and raw_path.strip():
            candidate = Path(raw_path).expanduser()
            if not candidate.is_absolute() and git_root is not None:
                candidate = git_root / candidate
            mapping[rid] = candidate.resolve()
    return mapping


def evaluate_eligibility(entry: dict[str, Any], policy: dict[str, Any]) -> tuple[bool, str, str]:
    """Enforce allowlist (status == 'active') plus explicit/scope/pattern exclusions."""
    status = entry.get("status", "")
    if status != "active":
        return False, "SKIPPED_INACTIVE", f"status={status} (only status=active is eligible)"
    if entry.get("excluded") is True:
        return False, "SKIPPED_EXCLUDED", "excluded=true in registry"

    exclude_scopes = {str(s).strip().lower() for s in policy.get("exclude_scopes", []) if str(s).strip()}
    scope = str(entry.get("scope", "")).strip().lower()
    if scope in exclude_scopes or scope in {"work", "corporate"} or scope.startswith("work-"):
        return False, "SKIPPED_EXCLUDED_SCOPE", f"scope={scope} is excluded by policy"

    rid = str(entry.get("repository_id", ""))
    repo_slug = str(entry.get("repository", ""))
    for raw_pattern in policy.get("exclude_patterns", []):
        try:
            pattern = re.compile(str(raw_pattern), re.IGNORECASE)
        except re.error as exc:
            raise ValueError(f"invalid exclude_patterns regex {raw_pattern!r}: {exc}") from exc
        if pattern.search(rid) or pattern.search(repo_slug):
            return False, "SKIPPED_EXCLUDED_PATTERN", f"matched exclusion pattern {raw_pattern!r}"

    return True, "ELIGIBLE", ""


def resolve_local_path(
    entry: dict[str, Any],
    *,
    projects_map: dict[str, Path],
    workspace_root: Path | None,
) -> Path | None:
    raw_local = str(entry.get("local_path", "")).strip()
    if raw_local:
        candidate = Path(raw_local).expanduser().resolve()
        if candidate.is_dir() and (candidate / ".git").exists():
            return candidate
    rid = entry["repository_id"]
    if rid in projects_map:
        candidate = projects_map[rid]
        if candidate.is_dir() and (candidate / ".git").exists():
            return candidate
    if workspace_root is not None:
        candidate = (workspace_root / rid).resolve()
        if candidate.is_dir() and (candidate / ".git").exists():
            return candidate
    return None


def derive_clone_url(entry: dict[str, Any]) -> str:
    explicit = str(entry.get("clone_url", "")).strip()
    if explicit:
        return explicit
    repo = str(entry["repository"]).strip()
    if "://" in repo or repo.startswith("git@"):
        return repo
    provider = str(entry.get("provider", "github")).strip().lower()
    if provider == "gitlab":
        return f"https://gitlab.com/{repo}.git"
    return f"https://github.com/{repo}.git"


def detect_installed_version(repo_dir: Path) -> dict[str, Any]:
    """Detect installed Wayslate version and commit from lockfile or CONTEXT.toml."""
    try:
        doc = upstream_lock.load_lock(repo_dir)
    except upstream_lock.UpstreamLockConflictError as exc:
        return {
            "version": "",
            "commit": "",
            "ref": "",
            "source": "",
            "error": str(exc),
            "error_status": "PENDING_LOCK_CONFLICT",
        }
    except upstream_lock.UpstreamLockError as exc:
        return {
            "version": "",
            "commit": "",
            "ref": "",
            "source": "",
            "error": str(exc),
            "error_status": "PENDING_INVALID_LOCK",
        }

    if doc is not None:
        data = doc.data
        adoption = data.get("adoption") if isinstance(data.get("adoption"), dict) else {}
        version = str(
            data.get("framework_version")
            or adoption.get("framework_version")
            or data.get("generation")
            or ""
        ).strip()
        commit = str(data.get("upstream_commit") or data.get("commit") or "").strip()
        ref = str(data.get("upstream_ref") or adoption.get("framework_ref") or commit[:7]).strip()
        return {
            "version": version,
            "commit": commit,
            "ref": ref,
            "source": doc.rel_path,
            "lock_paths": list(doc.all_rel_paths or (doc.rel_path,)),
            "lock_data": data,
        }

    context_toml = repo_dir / "CONTEXT.toml"
    if context_toml.is_file():
        try:
            data = tomllib.loads(context_toml.read_text(encoding="utf-8"))
            fw = data.get("framework")
            if isinstance(fw, dict):
                version = str(fw.get("version") or "").strip()
                commit = str(fw.get("upstream_commit") or "").strip()
                ref = str(fw.get("upstream_ref") or commit[:7]).strip()
                return {"version": version, "commit": commit, "ref": ref, "source": "CONTEXT.toml"}
        except (OSError, ValueError):
            pass

    return {"version": "", "commit": "", "ref": "", "source": ""}


def fetch_upstream_version(
    upstream_repo: str = "RavenEibu/wayslate",
    branch: str = "main",
    *,
    timeout: float = 3.0,
) -> str | None:
    """Best-effort HTTPS check for latest Wayslate version in pyproject.toml. Never raises."""
    if not re.fullmatch(r"[A-Za-z0-9._-]+/[A-Za-z0-9._-]+", upstream_repo) or not re.fullmatch(r"[A-Za-z0-9._/-]+", branch):
        return None
    url = f"https://raw.githubusercontent.com/{upstream_repo}/{branch}/pyproject.toml"
    req = urllib.request.Request(url, headers={"User-Agent": "wayslate-update-check"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if getattr(resp, "status", 200) != 200:
                return None
            raw = resp.read(32768).decode("utf-8", errors="replace")
        data = tomllib.loads(raw)
        ver = str(data.get("project", {}).get("version", "")).strip()
        return ver if parse_semver(ver) else None
    except (OSError, urllib.error.URLError, ValueError):
        return None


def check_workspace_update(
    repo_dir: Path,
    *,
    kit_root: Path | None = None,
    online: bool = False,
    timeout: float = 3.0,
) -> dict[str, Any]:
    """Non-blocking passive update check for a single consumer workspace."""
    detected = detect_installed_version(repo_dir)
    if detected.get("error"):
        status = "LOCK_CONFLICT" if detected.get("error_status") == "PENDING_LOCK_CONFLICT" else "LOCK_ERROR"
        return {
            "repo": str(repo_dir),
            "status": status,
            "update_available": False,
            "installed_version": "",
            "latest_version": "",
            "source": detected.get("source", ""),
            "error": detected["error"],
        }
    installed = detected.get("version", "")
    if not installed or not parse_semver(installed):
        return {
            "repo": str(repo_dir),
            "status": "NO_FRAMEWORK_LOCK",
            "update_available": False,
            "installed_version": installed,
            "latest_version": "",
            "source": detected.get("source", ""),
        }

    local_target = resolve_target_release(kit_root or bundled_root())
    latest = local_target["version"]
    latest_source = "local_kit"

    if online:
        lock_data = detected.get("lock_data") if isinstance(detected.get("lock_data"), dict) else {}
        upstream_repo = str(lock_data.get("upstream_repository") or "RavenEibu/wayslate").strip()
        upstream_branch = str(lock_data.get("upstream_branch") or "main").strip()
        remote_ver = fetch_upstream_version(upstream_repo, upstream_branch, timeout=timeout)
        remote_key = parse_semver(remote_ver) if remote_ver else None
        local_key = parse_semver(latest)
        if remote_ver and remote_key and local_key and remote_key >= local_key:
            latest = remote_ver
            latest_source = f"upstream:{upstream_repo}@{upstream_branch}"

    inst_key = parse_semver(installed)
    lat_key = parse_semver(latest)
    update_available = bool(inst_key and lat_key and lat_key > inst_key)
    result: dict[str, Any] = {
        "repo": str(repo_dir),
        "status": "UPDATE_AVAILABLE" if update_available else "UP_TO_DATE",
        "update_available": update_available,
        "installed_version": installed,
        "latest_version": latest,
        "source": detected.get("source", ""),
        "latest_source": latest_source,
    }
    if update_available:
        result["notice"] = (
            f"Wayslate {latest} is available (this workspace is on {installed}). "
            "Ask your AI to update or run `wayslate rollout`."
        )
    return result


def _update_lock_data(
    lock_data: dict[str, Any],
    *,
    target: dict[str, str],
    today: str,
) -> dict[str, Any]:
    updated = json.loads(json.dumps(lock_data))
    if "framework" in updated or "framework_version" in updated:
        if updated.get("framework") == "wayslate":
            updated["upstream_repository"] = "RavenEibu/wayslate"
            if updated.get("development_repository") == "RavenEibu/ai-context":
                updated.pop("development_repository")
                updated["relationship"] = "PINNED_ADOPTION_OBSERVES_EVOLUTION"
        updated["framework_version"] = target["version"]
        if target["ref"]:
            updated["upstream_ref"] = target["ref"]
        if target["commit"]:
            updated["upstream_commit"] = target["commit"]
        if "license_status" in updated and target["license"]:
            updated["license_status"] = target["license"]
        if isinstance(updated.get("adoption"), dict):
            updated["adoption"]["framework_version"] = target["version"]
            if target["ref"]:
                updated["adoption"]["framework_ref"] = target["ref"]
            updated["adoption"]["updated_on"] = today
    elif "generation" in updated:
        updated["generation"] = target["version"]
        if target["ref"]:
            updated["upstream_ref"] = target["ref"]
        if target["commit"]:
            updated["upstream_commit"] = target["commit"]

    if target["commit"]:
        if "commit" in updated and updated["commit"] is not None:
            updated["commit"] = target["commit"]
        if isinstance(updated.get("genealogy"), list):
            lineage = [c for c in updated["genealogy"] if c != target["commit"]]
            lineage.append(target["commit"])
            updated["genealogy"] = lineage
    return updated


def _update_context_toml_framework(
    text: str,
    *,
    target: dict[str, str],
) -> tuple[str, bool]:
    """Surgically update scalar version/ref/commit/license keys inside [framework] only."""
    lines = text.splitlines(keepends=True)
    in_framework = False
    changed = False
    updates = {
        "version": target["version"],
    }
    if target["ref"]:
        updates["upstream_ref"] = target["ref"]
    if target["commit"]:
        updates["upstream_commit"] = target["commit"]
    if target["license"]:
        updates["license_note"] = f"{target['license']}."

    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            in_framework = stripped == "[framework]"
            out.append(line)
            continue
        if in_framework:
            matched_key = None
            for key, new_val in updates.items():
                if re.match(rf"^{re.escape(key)}\s*=\s*\"[^\"]*\"", stripped):
                    matched_key = key
                    eol = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else "")
                    replacement = f'{key} = "{new_val}"{eol}'
                    if replacement != line:
                        changed = True
                    out.append(replacement)
                    break
            if matched_key is not None:
                continue
        out.append(line)
    return "".join(out), changed


def _check_managed_surfaces(
    repo_dir: Path,
    lock_data: dict[str, Any] | None,
    kit_root: Path,
    *,
    dry_run: bool,
) -> tuple[list[str], list[str]]:
    """Verify and update unmodified kit-managed blobs; fail closed on missing sources or local edits."""
    updated_files: list[str] = []
    conflicts: list[str] = []
    if not isinstance(lock_data, dict):
        return updated_files, conflicts

    blobs = lock_data.get("blobs")
    if isinstance(blobs, list):
        repo_resolved = repo_dir.resolve()
        kit_resolved = kit_root.resolve()
        for item in blobs:
            resolved, err = upstream_lock.resolve_blob(repo_dir, item, kit_root=kit_root)
            if err is not None or resolved is None or resolved.source_rel is None:
                conflicts.append(err or "Invalid managed blob entry")
                continue
            rel = resolved.dest_rel
            source_rel = resolved.source_rel
            expected_sha = resolved.expected_sha
            raw_dst = repo_dir / rel
            raw_src = kit_root / source_rel
            if raw_dst.is_symlink() or raw_src.is_symlink():
                conflicts.append(f"Unsafe symlink managed path skipped: {rel}")
                continue
            dst = raw_dst.resolve()
            src = raw_src.resolve()
            if not dst.is_relative_to(repo_resolved) or not src.is_relative_to(kit_resolved):
                conflicts.append(f"Unsafe managed path skipped: {rel}")
                continue
            if not src.is_file():
                conflicts.append(f"Managed kit source missing for `{rel}` (expected `{source_rel}`)")
                continue
            src_sha = sha256_file(src)
            if not dst.is_file():
                if resolved.editable:
                    continue
                conflicts.append(f"Managed file missing locally (review manually): {rel}")
                continue
            cur_sha = sha256_file(dst)
            if cur_sha == src_sha:
                if not dry_run:
                    item["sha256"] = src_sha
                    if resolved.is_legacy:
                        item["path"] = rel
                        item["source"] = source_rel
                continue
            if cur_sha == expected_sha:
                if not dry_run:
                    shutil.copy2(src, dst)
                    item["sha256"] = src_sha
                    if resolved.is_legacy:
                        item["path"] = rel
                        item["source"] = source_rel
                updated_files.append(rel)
            elif resolved.editable:
                # Preserve user-editable starter template edits without blocking rollout.
                continue
            else:
                conflicts.append(
                    f"Local edits detected in managed file `{rel}` (hash differs from upstream lock); preserved untouched."
                )
    return updated_files, conflicts


def _detect_prose_version_mentions(repo_dir: Path, old_version: str) -> list[str]:
    """Find consumer prose files that still mention the previous version for human review."""
    if not old_version:
        return []
    notes: list[str] = []
    for rel in ("AI_BOOTSTRAP.md", "README.md"):
        path = repo_dir / rel
        if path.is_file():
            content = path.read_text(encoding="utf-8", errors="replace")
            if old_version in content:
                notes.append(f"`{rel}` still mentions `{old_version}` (prose not auto-rewritten; review manually).")
    return notes


def build_pr_body(
    *,
    repo_id: str,
    previous_version: str,
    target: dict[str, str],
    merge_policy: str,
    updated_files: list[str],
    conflicts: list[str],
    manual_review: list[str],
    changelog_steps: list[dict[str, Any]],
) -> str:
    lines = [
        f"## Summary",
        "",
        f"- Upgrade Wayslate framework metadata in `{repo_id}` from `{previous_version or 'unknown'}` to `{target['version']}`"
        + (f" (`{target['ref']}`)" if target["ref"] else "")
        + ".",
        f"- Merge policy: `{merge_policy}`.",
        f"- Framework surfaces updated: {', '.join(f'`{f}`' for f in updated_files) if updated_files else 'none'}.",
        "- Consumer-owned content (`context.md`, `decisions.md`, memory, domain files) was not modified.",
        "",
    ]

    if changelog_steps:
        lines.append("## Intermediate Release Upgrade Notes")
        lines.append("")
        for step in changelog_steps:
            lines.append(f"### {step['version']}")
            if step["upgrade_notes"]:
                for note in step["upgrade_notes"]:
                    lines.append(f"- **Upgrade note:** {note}")
            elif step["highlights"]:
                for item in step["highlights"]:
                    lines.append(f"- {item}")
            else:
                lines.append("- No specific upgrade notes recorded.")
            lines.append("")

    if conflicts or manual_review:
        lines.append("## Conflicts & Manual Review Required")
        lines.append("")
        for item in conflicts:
            lines.append(f"- [ ] **Conflict:** {item}")
        for item in manual_review:
            lines.append(f"- [ ] {item}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


@dataclass
class RepoResult:
    repository_id: str
    repository: str
    previous_version: str = ""
    target_version: str = ""
    status: str = ""
    merge_policy: str = "pr_only"
    pr: str = ""
    branch: str = ""
    used_temp_clone: bool = False
    updated_files: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    pending: list[str] = field(default_factory=list)
    upgrade_notes: list[dict[str, Any]] = field(default_factory=list)
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "repository_id": self.repository_id,
            "repository": self.repository,
            "previous_version": self.previous_version,
            "target_version": self.target_version,
            "status": self.status,
            "merge_policy": self.merge_policy,
            "pr": self.pr,
            "branch": self.branch,
            "used_temp_clone": self.used_temp_clone,
            "updated_files": self.updated_files,
            "conflicts": self.conflicts,
            "pending": self.pending,
            "upgrade_notes": self.upgrade_notes,
            "reason": self.reason,
        }


def _resolve_default_branch(repo_dir: Path, entry: dict[str, Any], orig_branch: str) -> str:
    explicit = str(entry.get("default_branch", "")).strip()
    if explicit:
        return explicit
    origin_head = git_cmd(repo_dir, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
    if origin_head.returncode == 0:
        ref = origin_head.stdout.strip()
        if ref.startswith("origin/"):
            ref = ref[len("origin/"):]
        if ref:
            return ref
    if orig_branch and not orig_branch.startswith("wayslate/upgrade-"):
        return orig_branch
    for candidate in ("main", "master"):
        if git_cmd(repo_dir, "show-ref", "--verify", "--quiet", f"refs/heads/{candidate}").returncode == 0:
            return candidate
        if git_cmd(repo_dir, "show-ref", "--verify", "--quiet", f"refs/remotes/origin/{candidate}").returncode == 0:
            return candidate
    return ""


def _resolve_branch_commit(repo_dir: Path, branch: str) -> str:
    for ref in (f"refs/heads/{branch}^{{commit}}", f"refs/remotes/origin/{branch}^{{commit}}"):
        proc = git_cmd(repo_dir, "rev-parse", "--verify", ref)
        if proc.returncode == 0:
            return proc.stdout.strip()
    return ""


def _process_checkout(
    entry: dict[str, Any],
    repo_dir: Path,
    *,
    target: dict[str, str],
    changelog_path: Path,
    kit_root: Path,
    dry_run: bool,
    no_push: bool,
    used_temp_clone: bool,
) -> RepoResult:
    rid = entry["repository_id"]
    merge_policy = entry.get("merge_policy", "pr_only")
    res = RepoResult(
        repository_id=rid,
        repository=entry["repository"],
        target_version=target["version"],
        merge_policy=merge_policy,
        used_temp_clone=used_temp_clone,
    )

    # Check clean working tree first
    status_proc = git_cmd(repo_dir, "status", "--porcelain")
    if status_proc.returncode != 0:
        res.status = "PENDING_GIT_ERROR"
        res.reason = (status_proc.stderr or status_proc.stdout).strip() or "git status failed"
        _add_pending(res, res.reason)
        return res
    if status_proc.stdout.strip():
        res.status = "SKIPPED_DIRTY"
        res.reason = "working tree has uncommitted changes"
        _add_pending(res, "Commit or stash local changes before upgrading.")
        return res

    # Record current branch/HEAD before switching.
    orig_branch_proc = git_cmd(repo_dir, "symbolic-ref", "--quiet", "--short", "HEAD")
    orig_branch = orig_branch_proc.stdout.strip() if orig_branch_proc.returncode == 0 else ""
    orig_head_proc = git_cmd(repo_dir, "rev-parse", "--verify", "HEAD")
    orig_head = orig_head_proc.stdout.strip() if orig_head_proc.returncode == 0 else ""

    if orig_branch.startswith("wayslate/upgrade-"):
        res.status = "PENDING_BRANCH_ERROR"
        res.reason = f"refusing to run rollout from upgrade branch {orig_branch}"
        _add_pending(res, res.reason)
        return res

    default_branch = _resolve_default_branch(repo_dir, entry, orig_branch)
    if not default_branch:
        res.status = "PENDING_BRANCH_ERROR"
        res.reason = "could not determine default branch; set default_branch in registry"
        _add_pending(res, res.reason)
        return res
    if default_branch.startswith("wayslate/upgrade-"):
        res.status = "PENDING_BRANCH_ERROR"
        res.reason = f"refusing to use upgrade branch {default_branch} as default branch"
        _add_pending(res, res.reason)
        return res

    switched_branch = False
    created_branch = ""
    made_commit = False

    try:
        if dry_run:
            target_oid = _resolve_branch_commit(repo_dir, default_branch)
            if not target_oid:
                res.status = "PENDING_BRANCH_ERROR"
                res.reason = f"could not resolve default branch {default_branch}"
                _add_pending(res, res.reason)
                return res
            if orig_branch != default_branch or orig_head != target_oid:
                co_base = git_no_hooks(repo_dir, "checkout", "--detach", target_oid)
                head_after = git_cmd(repo_dir, "rev-parse", "--verify", "HEAD").stdout.strip()
                if co_base.returncode != 0 or head_after != target_oid:
                    res.status = "PENDING_BRANCH_ERROR"
                    detail = (co_base.stderr or co_base.stdout).strip() or "HEAD did not move to target commit"
                    res.reason = f"could not inspect default branch {default_branch}: {detail}"
                    _add_pending(res, res.reason)
                    return res
                switched_branch = True
        elif orig_branch != default_branch:
            co_base = git_no_hooks(repo_dir, "checkout", default_branch)
            branch_after = git_cmd(repo_dir, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip()
            if co_base.returncode != 0 or branch_after != default_branch:
                res.status = "PENDING_BRANCH_ERROR"
                detail = (co_base.stderr or co_base.stdout).strip() or "HEAD did not move to default branch"
                res.reason = f"could not checkout default branch {default_branch}: {detail}"
                _add_pending(res, res.reason)
                return res
            switched_branch = True

        detected = detect_installed_version(repo_dir)
        prev_ver = detected.get("version", "")
        prev_commit = detected.get("commit", "")
        prev_ref = detected.get("ref", "")

        if detected.get("error"):
            res.previous_version = entry.get("adopted_version", "")
            res.status = detected.get("error_status", "PENDING_INVALID_LOCK")
            res.reason = detected["error"]
            _add_pending(res, detected["error"])
            return res

        # Only treat the repo as having a version if it was actually detected inside the repo.
        if not prev_ver:
            res.previous_version = entry.get("adopted_version", "")
            res.status = "PENDING_NO_LOCK"
            res.reason = "no upstream lockfile or CONTEXT.toml [framework] version found"
            _add_pending(res, res.reason)
            return res

        res.previous_version = prev_ver

        same_ver = prev_ver == target["version"]
        same_commit = (
            not target["commit"]
            or prev_commit == target["commit"]
            or (target["ref"] and prev_ref == target["ref"])
        )
        if same_ver and same_commit:
            res.status = "UP_TO_DATE"
            return res

        changelog_steps = parse_changelog_upgrades(changelog_path, res.previous_version, target["version"])
        res.upgrade_notes = changelog_steps
        for step in changelog_steps:
            for note in step["upgrade_notes"]:
                _add_pending(res, f"[{step['version']}] {note}")

        lock_data = detected.get("lock_data")
        lock_paths = list(detected.get("lock_paths") or ([detected["source"]] if detected.get("source") in LOCK_CANDIDATES else []))
        managed_updated, conflicts = _check_managed_surfaces(repo_dir, lock_data, kit_root, dry_run=True)
        prose_notes = _detect_prose_version_mentions(repo_dir, res.previous_version)
        res.conflicts.extend(conflicts)
        for item in conflicts:
            _add_pending(res, item)
        for item in prose_notes:
            _add_pending(res, item)

        today = dt.date.today().isoformat()
        planned_lock: dict[str, Any] | None = None
        if lock_data is not None and detected.get("source") in LOCK_CANDIDATES:
            planned_lock = _update_lock_data(lock_data, target=target, today=today)
            try:
                upstream_lock.validate_lock_data(planned_lock)
            except upstream_lock.UpstreamLockConflictError as exc:
                res.status = "PENDING_LOCK_CONFLICT"
                res.reason = str(exc)
                _add_pending(res, res.reason)
                return res
            except upstream_lock.UpstreamLockError as exc:
                res.status = "PENDING_INVALID_LOCK"
                res.reason = str(exc)
                _add_pending(res, res.reason)
                return res

        planned_files: list[str] = []
        if planned_lock is not None and planned_lock != lock_data:
            planned_files.extend(lock_paths)
        context_toml = repo_dir / "CONTEXT.toml"
        if context_toml.is_file():
            _, would_change_toml = _update_context_toml_framework(
                context_toml.read_text(encoding="utf-8"),
                target=target,
            )
            if would_change_toml:
                planned_files.append("CONTEXT.toml")
        planned_files.extend(managed_updated)
        res.updated_files = planned_files

        branch_name = f"wayslate/upgrade-{target['version']}"
        res.branch = branch_name

        # Fail closed on missing kit sources or managed-surface conflicts.
        if conflicts:
            res.status = "PENDING_CONFLICT"
            res.reason = "; ".join(conflicts)
            return res

        if not planned_files and same_ver:
            res.status = "UP_TO_DATE"
            return res

        if dry_run:
            res.status = "WOULD_AUTO_MERGE" if merge_policy == "auto_merge" else "WOULD_OPEN_PR"
            return res

        branch_check = git_cmd(repo_dir, "rev-parse", "--verify", f"refs/heads/{branch_name}")
        if branch_check.returncode == 0:
            res.status = "PENDING_BRANCH_EXISTS"
            res.reason = f"branch {branch_name} already exists"
            _add_pending(res, res.reason)
            return res

        mk_branch = git_no_hooks(repo_dir, "checkout", "-b", branch_name)
        branch_now = git_cmd(repo_dir, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip()
        if mk_branch.returncode != 0 or branch_now != branch_name:
            res.status = "PENDING_BRANCH_ERROR"
            res.reason = (mk_branch.stderr or mk_branch.stdout).strip() or f"could not create branch {branch_name}"
            _add_pending(res, res.reason)
            return res
        switched_branch = True
        created_branch = branch_name

        actually_updated: list[str] = []
        actual_conflicts: list[str] = []

        if lock_data is not None and detected.get("source") in LOCK_CANDIDATES:
            managed_applied, actual_conflicts = _check_managed_surfaces(repo_dir, lock_data, kit_root, dry_run=False)
            if actual_conflicts:
                res.conflicts = actual_conflicts
                res.status = "PENDING_CONFLICT"
                res.reason = "; ".join(actual_conflicts)
                for item in actual_conflicts:
                    _add_pending(res, item)
                return res
            actually_updated.extend(managed_applied)
            new_lock = _update_lock_data(lock_data, target=target, today=today)
            written_paths = upstream_lock.write_lock(
                repo_dir,
                new_lock,
                rel_path=detected["source"],
                sync_duplicates=True,
            )
            repo_resolved = repo_dir.resolve()
            for written in written_paths:
                actually_updated.append(written.relative_to(repo_resolved).as_posix())

        if context_toml.is_file():
            new_toml, toml_changed = _update_context_toml_framework(
                context_toml.read_text(encoding="utf-8"),
                target=target,
            )
            if toml_changed:
                context_toml.write_text(new_toml, encoding="utf-8")
                actually_updated.append("CONTEXT.toml")

        actually_updated = list(dict.fromkeys(actually_updated))
        res.updated_files = actually_updated
        res.conflicts = actual_conflicts

        if not actually_updated:
            res.status = "UP_TO_DATE"
            return res

        git_cmd(repo_dir, "add", "--", *actually_updated, check=True)
        diff_proc = git_cmd(repo_dir, "diff", "--cached", "--quiet")
        if diff_proc.returncode == 0:
            res.updated_files = []
            res.status = "UP_TO_DATE"
            return res

        commit_msg = f"chore: upgrade wayslate framework to {target['version']}"
        commit_proc = git_cmd(repo_dir, "commit", "-m", commit_msg)
        if commit_proc.returncode != 0:
            res.status = "PENDING_COMMIT_ERROR"
            res.reason = (commit_proc.stderr or commit_proc.stdout).strip() or "git commit failed"
            _add_pending(res, res.reason)
            return res
        made_commit = True

        if no_push:
            res.status = "COMMITTED_LOCAL"
            return res

        push_proc = git_cmd(repo_dir, "push", "-u", "origin", branch_name)
        if push_proc.returncode != 0:
            res.status = "PENDING_PUSH_ERROR"
            res.reason = (push_proc.stderr or push_proc.stdout).strip() or "git push failed"
            _add_pending(res, res.reason)
            return res

        gh_path = shutil.which("gh")
        if not gh_path or str(entry.get("provider", "github")).lower() != "github":
            res.status = "BRANCH_PUSHED_NO_PR_CLI"
            _add_pending(res, f"Open PR manually from branch `{branch_name}`.")
            return res

        pr_body = build_pr_body(
            repo_id=rid,
            previous_version=res.previous_version,
            target=target,
            merge_policy=merge_policy,
            updated_files=actually_updated,
            conflicts=actual_conflicts,
            manual_review=prose_notes,
            changelog_steps=changelog_steps,
        )
        pr_title = f"chore: upgrade Wayslate to {target['version']}"
        pr_cmd = [gh_path, "pr", "create", "--title", pr_title, "--body", pr_body]
        if default_branch:
            pr_cmd.extend(["--base", default_branch])
        pr_proc = run_cmd(pr_cmd, cwd=repo_dir)
        if pr_proc.returncode != 0:
            res.status = "PENDING_PR_ERROR"
            res.reason = (pr_proc.stderr or pr_proc.stdout).strip() or "gh pr create failed"
            _add_pending(res, res.reason)
            return res

        pr_url = pr_proc.stdout.strip().splitlines()[-1].strip() if pr_proc.stdout.strip() else ""
        res.pr = pr_url

        if merge_policy == "auto_merge" and not actual_conflicts and pr_url:
            merge_proc = run_cmd([gh_path, "pr", "merge", pr_url, "--merge"], cwd=repo_dir)
            if merge_proc.returncode == 0:
                res.status = "MERGED"
            else:
                res.status = "PR_OPEN"
                detail = (merge_proc.stderr or merge_proc.stdout).strip() or "unknown error"
                _add_pending(res, f"Auto-merge failed ({detail}); review PR manually.")
        else:
            res.status = "PR_OPEN"

        return res
    finally:
        if switched_branch and (dry_run or not made_commit):
            restore_ok = False
            restore_detail = ""
            if orig_branch:
                restore_proc = git_no_hooks(repo_dir, "checkout", orig_branch)
                cur_branch = git_cmd(repo_dir, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip()
                restore_ok = restore_proc.returncode == 0 and cur_branch == orig_branch
                restore_detail = (restore_proc.stderr or restore_proc.stdout).strip()
            elif orig_head:
                restore_proc = git_no_hooks(repo_dir, "checkout", "--detach", orig_head)
                cur_head = git_cmd(repo_dir, "rev-parse", "--verify", "HEAD").stdout.strip()
                restore_ok = restore_proc.returncode == 0 and cur_head == orig_head
                restore_detail = (restore_proc.stderr or restore_proc.stdout).strip()
            if created_branch and not made_commit and restore_ok:
                git_cmd(repo_dir, "branch", "-D", created_branch)
            if not restore_ok:
                res.status = "PENDING_GIT_ERROR"
                res.reason = f"could not restore original branch/HEAD: {restore_detail or 'checkout failed'}"
                _add_pending(res, res.reason)


def run_rollout(
    registry_path: Path,
    *,
    kit_root: Path | None = None,
    projects_toml: Path | None = None,
    workspace_root: Path | None = None,
    target_version: str | None = None,
    target_commit: str | None = None,
    target_license: str = "APACHE-2.0",
    changelog_path: Path | None = None,
    dry_run: bool = False,
    no_push: bool = False,
    no_clone: bool = False,
    update_registry: bool = False,
) -> dict[str, Any]:
    kit_root = kit_root or bundled_root()
    raw = json.loads(registry_path.read_text(encoding="utf-8"))
    registry = validate_registry(raw, kit_root=kit_root)
    policy = registry.get("policy", {})
    target = resolve_target_release(
        kit_root,
        version=target_version,
        commit=target_commit,
        license_name=target_license,
    )
    changelog = changelog_path or (kit_root / "CHANGELOG.md")
    projects_map = load_projects_map(projects_toml)

    # Reject --no-push + temp clone + --update-registry cleanly before mutating any repo or registry.
    if no_push and update_registry and not dry_run and not no_clone:
        temp_clone_repos = [
            entry["repository_id"]
            for entry in registry["adoptions"]
            if evaluate_eligibility(entry, policy)[0]
            and resolve_local_path(entry, projects_map=projects_map, workspace_root=workspace_root) is None
        ]
        if temp_clone_repos:
            joined = ", ".join(temp_clone_repos)
            raise ValueError(
                f"--no-push cannot be combined with temporary clones and --update-registry "
                f"(temporary clone commits are discarded for: {joined}; pass --no-clone or provide local checkouts)"
            )

    results: list[RepoResult] = []
    for entry in registry["adoptions"]:
        rid = entry["repository_id"]
        eligible, skip_status, skip_reason = evaluate_eligibility(entry, policy)
        if not eligible:
            results.append(
                RepoResult(
                    repository_id=rid,
                    repository=entry["repository"],
                    previous_version=entry.get("adopted_version", ""),
                    target_version=target["version"],
                    status=skip_status,
                    merge_policy=entry.get("merge_policy", "pr_only"),
                    reason=skip_reason,
                )
            )
            continue

        local_dir = resolve_local_path(entry, projects_map=projects_map, workspace_root=workspace_root)
        if local_dir is not None:
            try:
                result = _process_checkout(
                    entry,
                    local_dir,
                    target=target,
                    changelog_path=changelog,
                    kit_root=kit_root,
                    dry_run=dry_run,
                    no_push=no_push,
                    used_temp_clone=False,
                )
            except (ValueError, OSError, subprocess.CalledProcessError) as exc:
                reason = str(exc).strip() or exc.__class__.__name__
                result = RepoResult(
                    repository_id=rid,
                    repository=entry["repository"],
                    previous_version=entry.get("adopted_version", ""),
                    target_version=target["version"],
                    status="PENDING_ERROR",
                    merge_policy=entry.get("merge_policy", "pr_only"),
                    used_temp_clone=False,
                    reason=reason,
                    pending=[reason],
                )
            results.append(result)
            continue

        if no_clone:
            results.append(
                RepoResult(
                    repository_id=rid,
                    repository=entry["repository"],
                    previous_version=entry.get("adopted_version", ""),
                    target_version=target["version"],
                    status="PENDING_NO_CLONE",
                    merge_policy=entry.get("merge_policy", "pr_only"),
                    reason="no local clone found and --no-clone was specified",
                    pending=["Clone repository or omit --no-clone to allow temporary clone."],
                )
            )
            continue

        clone_url = derive_clone_url(entry)
        try:
            with tempfile.TemporaryDirectory(prefix=f"wayslate-rollout-{rid}-") as tmp:
                clone_dir = Path(tmp) / rid
                clone_args = ["git", "clone"]
                if dry_run:
                    clone_args.extend(["--depth", "1"])
                clone_args.extend([clone_url, str(clone_dir)])
                proc = run_cmd(clone_args)
                if proc.returncode != 0:
                    reason = (proc.stderr or proc.stdout).strip() or f"git clone failed for {clone_url}"
                    results.append(
                        RepoResult(
                            repository_id=rid,
                            repository=entry["repository"],
                            previous_version=entry.get("adopted_version", ""),
                            target_version=target["version"],
                            status="PENDING_NO_CLONE",
                            merge_policy=entry.get("merge_policy", "pr_only"),
                            reason=reason,
                            pending=[f"Could not clone {clone_url}: {reason}"],
                        )
                    )
                    continue
                result = _process_checkout(
                    entry,
                    clone_dir,
                    target=target,
                    changelog_path=changelog,
                    kit_root=kit_root,
                    dry_run=dry_run,
                    no_push=no_push,
                    used_temp_clone=True,
                )
                results.append(result)
        except (ValueError, OSError, subprocess.CalledProcessError) as exc:
            reason = str(exc).strip() or exc.__class__.__name__
            results.append(
                RepoResult(
                    repository_id=rid,
                    repository=entry["repository"],
                    previous_version=entry.get("adopted_version", ""),
                    target_version=target["version"],
                    status="PENDING_ERROR",
                    merge_policy=entry.get("merge_policy", "pr_only"),
                    used_temp_clone=True,
                    reason=reason,
                    pending=[reason],
                )
            )

    if update_registry and not dry_run:
        today = dt.date.today().isoformat()
        registry["updated_at"] = today
        registry["upstream"]["latest_version"] = target["version"]
        if target["commit"]:
            registry["upstream"]["latest_commit"] = target["commit"]
        by_id = {r.repository_id: r for r in results}
        for entry in registry["adoptions"]:
            res = by_id.get(entry["repository_id"])
            if not res:
                continue
            entry["last_status"] = res.status
            if res.pr:
                entry["last_pr"] = res.pr
            # Advance adopted_version ONLY when the target default branch actually contains the update.
            if res.status in ("MERGED", "UP_TO_DATE"):
                entry["adopted_version"] = target["version"]
                if target["ref"]:
                    entry["adopted_ref"] = target["ref"]
                if target["commit"]:
                    entry["adopted_commit"] = target["commit"]
            cleaned_pending = [item.strip() for item in res.pending if isinstance(item, str) and item.strip()]
            if cleaned_pending:
                entry["pending"] = cleaned_pending
            elif res.status in ("MERGED", "UP_TO_DATE"):
                entry["pending"] = []
        validate_registry(registry, kit_root=kit_root)
        registry_path.write_text(json.dumps(registry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return {
        "dry_run": dry_run,
        "registry": str(registry_path),
        "target": target,
        "results": [r.to_dict() for r in results],
    }


def has_failures(report: dict[str, Any]) -> bool:
    """Return True if any repository rollout result failed closed (PENDING_*)."""
    return any(
        str(row.get("status", "")).startswith("PENDING_")
        for row in report.get("results", [])
    )


def format_markdown_report(report: dict[str, Any]) -> str:
    mode = "DRY-RUN PLAN" if report["dry_run"] else "ROLLOUT REPORT"
    target = report["target"]
    ref_part = f" (`{target['ref']}`)" if target.get("ref") else ""
    lines = [
        f"# Wayslate {mode} -> {target['version']}{ref_part}",
        "",
        f"Registry: `{report['registry']}`",
        "",
        "| Repo | Previous | Target | Merge Policy | Status / PR | Pending / Conflicts |",
        "|---|---|---|---|---|---|",
    ]
    for row in report["results"]:
        status_cell = row["status"]
        if row.get("pr"):
            status_cell = f"{status_cell} ({row['pr']})"
        elif row.get("reason") and row["status"].startswith(("SKIPPED_", "PENDING_")):
            status_cell = f"{status_cell}: {row['reason']}"
        pending_items = row.get("pending") or []
        pending_cell = "; ".join(pending_items[:3])
        if len(pending_items) > 3:
            pending_cell += f" (+{len(pending_items) - 3} more)"
        pending_cell = pending_cell.replace("|", "\\|").replace("\n", " ")
        status_cell = status_cell.replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| `{row['repository_id']}` | `{row['previous_version'] or '-'}` | `{row['target_version']}` "
            f"| `{row['merge_policy']}` | {status_cell} | {pending_cell or '-'} |"
        )

    jumps = [r for r in report["results"] if r.get("upgrade_notes")]
    if jumps:
        lines.extend(["", "## Intermediate Upgrade Notes"])
        for row in jumps:
            lines.append(f"\n### `{row['repository_id']}` (`{row['previous_version']}` -> `{row['target_version']}`)")
            for step in row["upgrade_notes"]:
                lines.append(f"- **{step['version']}**")
                notes = step.get("upgrade_notes") or step.get("highlights") or ["No upgrade notes."]
                for note in notes:
                    lines.append(f"  - {note}")
    return "\n".join(lines) + "\n"


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="rollout_upgrade.py",
        description="Propagate a Wayslate release across registered consumer repositories.",
    )
    p.add_argument("--registry", type=Path, help="Path to adoption registry JSON")
    p.add_argument("--check-update", type=Path, nargs="?", const=Path("."), help="Run a non-blocking passive update check on a single workspace")
    p.add_argument("--online", action="store_true", help="With --check-update, also query upstream Wayslate over HTTPS (3s timeout, silent if offline)")
    p.add_argument("--projects", type=Path, help="Optional projects.toml to resolve local repository paths")
    p.add_argument("--workspace-root", type=Path, help="Optional root directory containing local repository checkouts")
    p.add_argument("--target-version", help="Target Wayslate version (defaults to pyproject.toml)")
    p.add_argument("--target-commit", help="Target Wayslate commit SHA (defaults to Wayslate HEAD)")
    p.add_argument("--changelog", type=Path, help="Path to Wayslate CHANGELOG.md")
    p.add_argument("--dry-run", action="store_true", help="Inspect and print rollout plan without modifying repos")
    p.add_argument("--no-push", action="store_true", help="Commit locally on upgrade branches without pushing or opening PRs")
    p.add_argument("--no-clone", action="store_true", help="Do not clone missing repos into temporary directories")
    p.add_argument("--update-registry", action="store_true", help="Write rollout results back to the registry JSON")
    p.add_argument("--json", action="store_true", help="Emit machine-readable JSON instead of Markdown")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    try:
        if args.check_update is not None:
            info = check_workspace_update(args.check_update.expanduser().resolve(), online=args.online)
            if args.json:
                print(json.dumps(info, indent=2, ensure_ascii=False))
            elif info.get("error"):
                print(f"{info['status']}: {info['error']}")
            elif info["update_available"]:
                print(info["notice"])
            else:
                print(f"{info['status']}: {info['installed_version'] or 'none'} (latest: {info['latest_version'] or '-'})")
            return 1 if info.get("error") or info.get("status") in ("LOCK_ERROR", "LOCK_CONFLICT") else 0
        if not args.registry:
            print("error: --registry is required unless --check-update is used", file=sys.stderr)
            return 2
        report = run_rollout(
            args.registry.expanduser().resolve(),
            projects_toml=args.projects.expanduser().resolve() if args.projects else None,
            workspace_root=args.workspace_root.expanduser().resolve() if args.workspace_root else None,
            target_version=args.target_version,
            target_commit=args.target_commit,
            changelog_path=args.changelog.expanduser().resolve() if args.changelog else None,
            dry_run=args.dry_run,
            no_push=args.no_push,
            no_clone=args.no_clone,
            update_registry=args.update_registry,
        )
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_markdown_report(report), end="")
    return 1 if has_failures(report) else 0


if __name__ == "__main__":
    raise SystemExit(main())
