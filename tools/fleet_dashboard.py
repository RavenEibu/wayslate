"""Read-only local Git inventory from a projects.toml registry."""
from __future__ import annotations

import json
import os
import subprocess
import tomllib
from pathlib import Path

if __package__:
    from .text_files import read_utf8_bom_safe
    from .wayslate.common import clean_git_env
else:
    from text_files import read_utf8_bom_safe
    from wayslate.common import clean_git_env

PROJECT_FIELDS = ("id", "label", "group", "status", "path", "truth", "entry")


def _local_path(value: str, base: Path) -> Path:
    return (base / Path(value).expanduser()).resolve()


def load_registry(path: Path):
    data = tomllib.loads(read_utf8_bom_safe(path))
    git_root = data.get("git_root")
    if not isinstance(git_root, str) or not git_root.strip():
        raise ValueError("git_root must be a non-empty path")
    root = _local_path(git_root, path.resolve().parent)
    projects = data.get("project", [])
    if not isinstance(projects, list):
        raise ValueError("[[project]] must be an array of tables")
    ids = set()
    paths = set()
    rows = []
    for index, row in enumerate(projects):
        if not isinstance(row, dict):
            raise ValueError(f"project[{index}] must be a table")
        for key in PROJECT_FIELDS:
            value = row.get(key)
            if key == "truth" and isinstance(value, list) and value and all(
                isinstance(item, str) and item.strip() for item in value
            ):
                continue
            if key == "entry" and isinstance(value, dict) and value:
                continue
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"project[{index}].{key} must be non-empty")
        repo = _local_path(row["path"], root)
        if row["id"] in ids or repo in paths:
            raise ValueError(f"duplicate project id or path: {row['id']}")
        ids.add(row["id"])
        paths.add(repo)
        rows.append({**{key: row[key] for key in PROJECT_FIELDS}, "path": str(repo)})
    return root, sorted(rows, key=lambda row: row["id"])


def local_git(directory: Path, *args: str):
    """Disable optional index writes and on-demand fetches from partial clones."""
    env = {**clean_git_env(), "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": ""}
    return subprocess.run(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", str(directory), *args],
        env=env,
        capture_output=True, check=False,
    )


def _git_path(proc):
    return Path(os.fsdecode(proc.stdout.removesuffix(b"\n"))).resolve() if proc.returncode == 0 else None


def inspect_repo(path: Path):
    missing = {"branch": None, "head": None, "dirty": None, "ahead": None, "behind": None,
               "classification": "VERIFY_MISSING"}
    if not path.is_dir():
        return {**missing, "reason": "directory unavailable"}
    bare = _bare_repository(path)
    if not bare and _git_path(local_git(path, "rev-parse", "--show-toplevel")) != path.resolve():
        return {**missing, "reason": "Git repository unavailable"}
    branch = local_git(path, "symbolic-ref", "--quiet", "--short", "HEAD")
    head = local_git(path, "rev-parse", "--verify", "HEAD")
    status = None if bare else local_git(path, "status", "--porcelain=v1", "-z", "--untracked-files=normal")
    branch_name = os.fsdecode(branch.stdout.rstrip(b"\n")) if branch.returncode == 0 else None
    if head.returncode or (status is not None and status.returncode):
        return {**missing, "branch": branch_name, "reason": "HEAD or worktree status unavailable"}
    head_id = head.stdout.decode("ascii").strip()
    ahead = behind = None
    upstream = local_git(path, "rev-parse", "--verify", "@{upstream}")
    if upstream.returncode == 0:
        drift = local_git(path, "rev-list", "--left-right", "--count",
                          f"{head_id}...{upstream.stdout.decode('ascii').strip()}")
        if drift.returncode:
            return {**missing, "branch": branch_name, "head": head_id, "reason": "tracking history unavailable"}
        ahead, behind = map(int, drift.stdout.split())
    dirty = bool(status.stdout) if status is not None else None
    return {"branch": branch_name, "head": head_id, "dirty": dirty, "ahead": ahead, "behind": behind,
            "classification": "RECONCILE_DRIFT" if dirty or ahead or behind else "ROUTE_WORK"}


def _bare_repository(path: Path) -> bool:
    if not ((path / "HEAD").is_file() and (path / "objects").is_dir()):
        return False
    result = local_git(path, "rev-parse", "--is-bare-repository", "--absolute-git-dir")
    bare, _, directory = result.stdout.partition(b"\n")
    return result.returncode == 0 and bare == b"true" and Path(os.fsdecode(directory.rstrip(b"\n"))).resolve() == path.resolve()


def disk_repos(root: Path):
    repos = set()

    def fail(error):
        raise error

    for directory, dirs, _ in os.walk(root, onerror=fail):
        location = Path(directory)
        if (location / ".git").exists():
            dirs[:] = [name for name in dirs if name != ".git"]
            if _git_path(local_git(location, "rev-parse", "--show-toplevel")) == location.resolve():
                repos.add(location.resolve())
        elif _bare_repository(location):
            repos.add(location.resolve())
            dirs.clear()
    return repos


def dashboard(registry_path: Path, *, check: bool = False):
    root, projects = load_registry(registry_path)
    rows = [{**row, **inspect_repo(Path(row["path"]))} for row in projects]
    report = {"git_root": str(root), "projects": rows}
    if check:
        registered = {Path(row["path"]) for row in rows}
        discovered = disk_repos(root) if root.is_dir() else set()
        unregistered = sorted(map(str, discovered - registered))
        missing = sorted(row["path"] for row in rows if row["classification"] == "VERIFY_MISSING")
        outside = sorted(str(path) for path in registered if not path.is_relative_to(root))
        report["coverage"] = {"ok": root.is_dir() and not (missing or unregistered or outside),
                              "root_available": root.is_dir(), "missing": missing,
                              "unregistered": unregistered, "outside_git_root": outside}
    return report


def _cell(value):
    if value is None:
        return ""
    if isinstance(value, (list, dict, bool)):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def print_report(report, *, markdown=False):
    columns = ("id", "label", "group", "status", "classification", "branch", "head", "dirty",
               "ahead", "behind", "path", "truth", "entry")
    if markdown:
        print("| " + " | ".join(columns) + " |")
        print("| " + " | ".join("---" for _ in columns) + " |")
    for row in report["projects"]:
        if markdown:
            print("| " + " | ".join(_cell(row[key]) for key in columns) + " |")
        else:
            details = " ".join(f"{key}={_cell(row[key])}" for key in columns[1:])
            print(f"{row['id']} {details}")
    if "coverage" in report:
        coverage = report["coverage"]
        if markdown:
            print()
        print("Coverage: " + ("PASS" if coverage["ok"] else "FAIL"))
        if not coverage["root_available"]:
            print("- Git root unavailable")
        for key in ("missing", "unregistered", "outside_git_root"):
            for path in coverage[key]:
                print(f"- {key}: {_cell(path)}")
