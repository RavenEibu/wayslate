#!/usr/bin/env python3
"""Read-only mechanical checks for context repositories."""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import unquote

# Git exports these to hooks, where they override `git -C <root>`. Repeated from wayslate.common because
# this file also runs without that package.
GIT_LOCATION_VARS = frozenset({
    "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_PREFIX", "GIT_QUARANTINE_PATH",
    "GIT_SUPER_PREFIX",
})


def clean_git_env() -> dict[str, str]:
    """Return the environment without the variables that redirect Git to another repository."""
    return {key: value for key, value in os.environ.items() if key.upper() not in GIT_LOCATION_VARS}


try:
    from wayslate.common import is_portable, workspace_entries
except ModuleNotFoundError:
    def workspace_entries(root: Path, *, creating: bool = False) -> dict[str, str]:
        if not root.is_dir():
            return {}
        names = {p.name for p in root.iterdir()}
        tracked: set[str] = set()
        try:
            res = subprocess.run(
                ["git", "-C", str(root), "-c", "core.fsmonitor=false", "ls-files", "-z", "--", "."],
                capture_output=True,
                check=False,
                env=clean_git_env(),
            )
            if not res.returncode:
                tracked = {os.fsdecode(p.partition(b"/")[0]) for p in res.stdout.split(b"\0") if p}
        except FileNotFoundError:
            pass
        groups: dict[str, set[str]] = {}
        for name in names | tracked:
            key = name.casefold()
            if key in {"context.md", "rules.md", "skills", "proposals", "tasks", "skills.md", "proposals.md"}:
                groups.setdefault(key, set()).add(name)
        for variants in groups.values():
            if len(variants) > 1:
                raise ValueError(
                    "WORKSPACE_AMBIGUOUS: keep one spelling in the directory and Git index: "
                    + ", ".join(sorted(variants))
                )
        if creating:
            for name in tracked - names:
                if name.casefold() in {"context.md", "rules.md"}:
                    raise ValueError(f"{name} is missing from the working tree; restore it or stage its deletion first")
        return {name.casefold(): name for name in names}

    def is_portable(root: Path) -> bool:
        if not root.is_dir():
            return False
        names = {p.name for p in root.iterdir()}
        return (
            "CONTEXT.toml" not in names
            and "AI_BOOTSTRAP.md" in names
            and (root / "AI_BOOTSTRAP.md").is_file()
            and any((root / name).is_file() for name in {"CONTEXT.md", "RULES.md"} & names)
        )

if __package__:
    from . import secret_patterns
    from .route_context import escapes_root, extension_errors
    from .structured_index_check import FORMATS, check_indexes
else:
    if str(Path(__file__).resolve().parent) not in sys.path:  # `python -I` leaves the script's own folder out
        sys.path.append(str(Path(__file__).resolve().parent))
    import secret_patterns
    from route_context import escapes_root, extension_errors
    from structured_index_check import FORMATS, check_indexes

DECISION_STATES = {
    "ACTIVE", "ACCEPTED", "PENDING", "DEFERRED", "SATISFIED",
    "SUPERSEDED", "DEPRECATED", "DISCARDED",
}
ROOT_REQUIRED = {
    "AI_BOOTSTRAP.md", "CONTEXT.toml",
}
ADAPTERS = {"AGENTS.md", "GEMINI.md", "CLAUDE.md"}
TASK_FRONTMATTER = {"task", "title", "status", "snapshot"}
TEXT_SUFFIXES = {".md", ".txt", ".yaml", ".yml", ".json", ".jsonl", ".toml", ".tsv"}

# Context budgets are WARN-only maintenance signals. They are deliberately not
# hard failures: safety and technical knowledge must never be deleted merely to
# pass a size metric.
ROOT_BOOTSTRAP_WARN_BYTES = 8_000
PROJECT_README_WARN_BYTES = 10_000
PROJECT_CONTEXT_WARN_BYTES = 12_000
PROJECT_STARTUP_WARN_BYTES = 18_000
TASK_WARN_BYTES = 14_000

# Minimal semantic-retention markers for critical compact startup surfaces.
# Deep policy may live elsewhere, but these guardrails must remain discoverable
# from normal startup after future compaction.
CRITICAL_MARKERS: dict[str, tuple[str, ...]] = {
    "AI_BOOTSTRAP.md": (
        "MODE = READ_ONLY",
        "EVIDENCE != AUTHORIZATION",
        "CONTEXT.toml",
    ),
}


CRITICAL_MARKER_ALIASES = {"MODE = READ_ONLY": ("MODE = AUDIT",)}


def issue(level: str, code: str, path: Path, message: str) -> dict[str, str]:
    return {"level": level, "code": code, "path": str(path), "message": message}


# Folders that hold other people's files. Nobody can fix a finding in them, and they can be huge.
THIRD_PARTY_DIRS = frozenset({
    ".git", ".cache", "__pycache__", "node_modules", "venv", ".venv", "site-packages",
})


def walk_files(root: Path) -> Iterable[Path]:
    """Yield the files under root in a stable order, without entering dependency folders or links."""
    for directory, folders, names in os.walk(root):
        folders[:] = sorted(name for name in folders if name not in THIRD_PARTY_DIRS)
        for name in sorted(names):
            path = Path(directory, name)
            if not path.is_symlink() and path.is_file():
                yield path


def iter_text_files(root: Path) -> Iterable[Path]:
    for p in walk_files(root):
        if p.suffix.lower() in TEXT_SUFFIXES:
            yield p


def read(path: Path) -> str:
    """Read text for a check. A byte order mark from a Windows editor is not part of the content."""
    return path.read_text(encoding="utf-8-sig", errors="replace")


def byte_size(path: Path) -> int:
    return len(path.read_bytes())


def parse_frontmatter(text: str) -> dict[str, str] | None:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    data: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return data
        if not line.strip() or line.lstrip().startswith("#") or ":" not in line:
            continue
        k, v = line.split(":", 1)
        data[k.strip()] = v.strip().strip("\"'")
    return None


def load_registry(root: Path) -> tuple[dict[str, Any] | None, list[dict[str, str]]]:
    path = root / "CONTEXT.toml"
    if not path.is_file():
        return None, [issue("ERROR", "CONTEXT_REGISTRY_MISSING", path, "CONTEXT.toml is missing")]
    try:
        data = tomllib.loads(read(path))
    except (tomllib.TOMLDecodeError, UnicodeError, RecursionError) as exc:
        return None, [issue("ERROR", "CONTEXT_REGISTRY_PARSE", path, f"invalid TOML: {exc}")]
    if not isinstance(data, dict):
        return None, [issue("ERROR", "CONTEXT_REGISTRY_SHAPE", path, "registry root must be a TOML table")]
    return data, []


def check_required(root: Path) -> list[dict[str, str]]:
    out = []
    for name in sorted(ROOT_REQUIRED):
        if not (root / name).is_file():
            out.append(issue("ERROR", "ROOT_REQUIRED_MISSING", root / name, "required root file is missing"))
    return out


def check_projects(root: Path) -> list[dict[str, str]]:
    out = []
    projects = root / "projects"
    if not projects.is_dir():
        return []
    for p in sorted(x for x in projects.iterdir() if x.is_dir()):
        has_readme = (p / "README.md").is_file()
        has_context = (p / "context.md").is_file()
        if has_readme != has_context:
            out.append(issue("ERROR", "PROJECT_STARTUP_PAIR", p, "project must have both README.md and context.md or neither"))
    return out


def check_registry(root: Path, registry=None) -> list[dict[str, str]]:
    registry, out = load_registry(root) if registry is None else (registry, [])
    if registry is None:
        return out

    out.extend(issue("ERROR", "CONTEXT_ROUTING_EXTENSION", root / "CONTEXT.toml", error)
               for error in extension_errors(registry, root=root))
    if isinstance(registry.get("profile"), str) and registry["profile"] not in ("full", "lite"):
        out.append(issue("WARN", "CONTEXT_PROFILE_UNKNOWN", root / "CONTEXT.toml",
                         f"profile {registry['profile']!r} is not full or lite, so full applies"))
    projects_obj = registry.get("projects")
    if "projects" not in registry and registry.get("topics"):
        projects_obj = []
    if isinstance(projects_obj, list):
        declared = set()
        for project in projects_obj:
            key = project.get("id") if isinstance(project, dict) else None
            if not isinstance(key, str) or not key:
                out.append(issue("ERROR", "CONTEXT_PROJECT_SHAPE", root / "CONTEXT.toml", "expected project id"))
                continue
            if key in declared:
                out.append(issue("ERROR", "CONTEXT_PROJECT_DUPLICATE", root / "CONTEXT.toml", f"duplicate project: {key}"))
            declared.add(key)
        projects_obj = {p["id"]: p for p in projects_obj if isinstance(p, dict) and isinstance(p.get("id"), str)}
        flat = True
    else:
        flat = False
    if not isinstance(projects_obj, dict):
        out.append(issue("ERROR", "CONTEXT_PROJECTS_MISSING", root / "CONTEXT.toml", "[projects] registry is missing"))
        return out

    projects_dir = root / "projects"
    actual = {p.name for p in projects_dir.iterdir() if p.is_dir()} if projects_dir.is_dir() else set()
    declared = set(projects_obj)
    missing = sorted(actual - declared)
    extra = sorted(declared - actual)
    if missing and not flat:
        out.append(issue("ERROR", "CONTEXT_PROJECT_UNREGISTERED", root / "CONTEXT.toml", "unregistered project directories: " + ", ".join(missing)))
    if extra and not flat:
        out.append(issue("ERROR", "CONTEXT_PROJECT_UNKNOWN", root / "CONTEXT.toml", "registry entries without project directories: " + ", ".join(extra)))

    audit_registry_rel = registry.get("audit_registry")
    if isinstance(audit_registry_rel, str):
        audit_path = root / audit_registry_rel
        if not audit_path.resolve().is_relative_to(root.resolve()) or not audit_path.is_file():
            out.append(issue("ERROR", "CONTEXT_AUDIT_REGISTRY_MISSING", audit_path, "audit registry declared by CONTEXT.toml does not exist"))
        else:
            try:
                audit_data = json.loads(read(audit_path))
            except json.JSONDecodeError as exc:
                out.append(issue("ERROR", "CONTEXT_AUDIT_REGISTRY_PARSE", audit_path, f"invalid JSON: {exc}"))
            else:
                audit_projects = audit_data.get("projects") if isinstance(audit_data, dict) else None
                if not isinstance(audit_projects, dict):
                    out.append(issue("ERROR", "CONTEXT_AUDIT_PROJECTS_MISSING", audit_path, "audit registry has no projects object"))
                else:
                    audit_declared = set(audit_projects)
                    missing_audit = sorted(declared - audit_declared)
                    extra_audit = sorted(audit_declared - declared)
                    if missing_audit:
                        out.append(issue("ERROR", "CONTEXT_AUDIT_PROJECT_UNREGISTERED", audit_path, "projects missing from audit registry: " + ", ".join(missing_audit)))
                    if extra_audit:
                        out.append(issue("ERROR", "CONTEXT_AUDIT_PROJECT_UNKNOWN", audit_path, "audit-only project keys missing from CONTEXT.toml: " + ", ".join(extra_audit)))
    elif audit_registry_rel is not None:
        out.append(issue("ERROR", "CONTEXT_AUDIT_REGISTRY_FIELD", root / "CONTEXT.toml", "audit_registry must be a path string"))

    for project_id, meta in sorted(projects_obj.items()):
        if not isinstance(meta, dict):
            out.append(issue("ERROR", "CONTEXT_PROJECT_SHAPE", root / "CONTEXT.toml", f"projects.{project_id} must be a table"))
            continue
        startup = meta.get("startup")
        if flat and startup is None:
            startup = [meta[k] for k in ("readme", "context") if k in meta]
        if not isinstance(startup, list) or not startup:
            out.append(issue("ERROR", "CONTEXT_STARTUP_MISSING", root / "CONTEXT.toml", f"projects.{project_id}.startup must be a non-empty array"))
        else:
            seen: set[str] = set()
            for rel in startup:
                if not isinstance(rel, str):
                    out.append(issue("ERROR", "CONTEXT_STARTUP_TYPE", root / "CONTEXT.toml", f"projects.{project_id}.startup contains a non-string value"))
                    continue
                if rel in seen:
                    out.append(issue("ERROR", "CONTEXT_STARTUP_DUPLICATE", root / "CONTEXT.toml", f"projects.{project_id}.startup duplicates {rel}"))
                seen.add(rel)
                if escapes_root(root, rel):
                    out.append(issue("ERROR", "CONTEXT_STARTUP_TARGET", root / "CONTEXT.toml", f"startup target for {project_id} is outside the repository: {rel}"))
                elif not (root / rel).is_file():
                    out.append(issue("ERROR", "CONTEXT_STARTUP_TARGET", root / rel, f"startup target for {project_id} does not exist"))

        routes = meta.get("routes", {})
        if not isinstance(routes, dict):
            out.append(issue("ERROR", "CONTEXT_ROUTES_SHAPE", root / "CONTEXT.toml", f"projects.{project_id}.routes must be a table"))
        else:
            for route_name, rel in sorted(routes.items()):
                if not isinstance(rel, str):
                    out.append(issue("ERROR", "CONTEXT_ROUTE_TYPE", root / "CONTEXT.toml", f"projects.{project_id}.routes.{route_name} must be a string"))
                    continue
                if escapes_root(root, rel):
                    out.append(issue("ERROR", "CONTEXT_ROUTE_TARGET", root / "CONTEXT.toml", f"route projects.{project_id}.routes.{route_name} is outside the repository: {rel}"))
                elif not (root / rel).exists():
                    out.append(issue("ERROR", "CONTEXT_ROUTE_TARGET", root / rel, f"route projects.{project_id}.routes.{route_name} does not exist"))

    sources = registry.get("sources", [])
    if not isinstance(sources, list):
        out.append(issue("ERROR", "CONTEXT_SOURCES_SHAPE", root / "CONTEXT.toml", "[[sources]] must parse as an array of tables"))
    else:
        ids: set[str] = set()
        for idx, source in enumerate(sources):
            if not isinstance(source, dict):
                out.append(issue("ERROR", "CONTEXT_SOURCE_SHAPE", root / "CONTEXT.toml", f"sources[{idx}] is not a table"))
                continue
            sid = source.get("id")
            if not isinstance(sid, str) or not sid:
                out.append(issue("ERROR", "CONTEXT_SOURCE_ID", root / "CONTEXT.toml", f"sources[{idx}] has no stable id"))
                continue
            if sid in ids:
                out.append(issue("ERROR", "CONTEXT_SOURCE_DUPLICATE", root / "CONTEXT.toml", f"duplicate source id: {sid}"))
            ids.add(sid)
            project = source.get("project")
            if not isinstance(project, str) or project not in declared:
                out.append(issue("ERROR", "CONTEXT_SOURCE_PROJECT", root / "CONTEXT.toml", f"source {sid} points to unknown project {project!r}"))

    return out


def check_structured_files(root: Path, registry=None) -> list[dict[str, str]]:
    registry, out = load_registry(root) if registry is None else (registry, [])
    if registry is None:
        return out
    specs = registry.get("structured_files", [])
    if not isinstance(specs, list):
        return out + [issue("ERROR", "STRUCTURED_REGISTRY_SHAPE", root / "CONTEXT.toml", "[[structured_files]] must be an array of tables")]
    for finding in check_indexes(root, registry):
        if finding["error"]:
            out.append(issue("ERROR", "STRUCTURED_INDEX_COUNT", root / finding["path"], finding["error"]))

    declared_paths: set[str] = set()
    for idx, spec in enumerate(specs):
        if not isinstance(spec, dict):
            out.append(issue("ERROR", "STRUCTURED_SPEC_SHAPE", root / "CONTEXT.toml", f"structured_files[{idx}] is not a table"))
            continue
        rel = spec.get("path")
        fmt = spec.get("format")
        authority = spec.get("authority")
        if not isinstance(rel, str) or not rel:
            out.append(issue("ERROR", "STRUCTURED_PATH_MISSING", root / "CONTEXT.toml", f"structured_files[{idx}] has no path"))
            continue
        if rel in declared_paths:
            out.append(issue("ERROR", "STRUCTURED_PATH_DUPLICATE", root / "CONTEXT.toml", f"structured path declared twice: {rel}"))
        declared_paths.add(rel)
        has_row_count = bool({"row_count", "expected_rows"} & spec.keys())
        path = root / rel
        if has_row_count and fmt is None:
            fmt = FORMATS.get(path.suffix.lower())
        if not path.resolve().is_relative_to(root.resolve()) or not path.is_file():
            out.append(issue("ERROR", "STRUCTURED_FILE_MISSING", path, "declared structured file does not exist"))
            continue
        if not isinstance(authority, str) or not (root / authority).is_file():
            out.append(issue("ERROR", "STRUCTURED_AUTHORITY_MISSING", root / str(authority or ""), f"authority for {rel} does not exist"))

        if fmt == "json":
            try:
                json.loads(read(path))
            except json.JSONDecodeError as exc:
                out.append(issue("ERROR", "STRUCTURED_JSON_PARSE", path, f"invalid JSON: {exc}"))
        elif fmt == "jsonl":
            seen_ids: set[str] = set()
            for lineno, raw in enumerate(read(path).splitlines(), 1):
                if not raw.strip():
                    continue
                try:
                    obj = json.loads(raw)
                except json.JSONDecodeError as exc:
                    out.append(issue("ERROR", "STRUCTURED_JSONL_PARSE", path, f"line {lineno}: {exc}"))
                    continue
                if isinstance(obj, dict) and "id" in obj:
                    rid = str(obj["id"])
                    if rid in seen_ids:
                        out.append(issue("ERROR", "STRUCTURED_JSONL_DUPLICATE_ID", path, f"duplicate id {rid!r} at line {lineno}"))
                    seen_ids.add(rid)
        elif fmt == "tsv":
            primary_key = spec.get("primary_key")
            if not isinstance(primary_key, list) or not primary_key or not all(isinstance(x, str) and x for x in primary_key):
                out.append(issue("ERROR", "STRUCTURED_TSV_PK_SPEC", root / "CONTEXT.toml", f"{rel} must declare a non-empty primary_key"))
                continue
            rows = list(csv.reader(read(path).splitlines(), delimiter="\t"))
            if not rows:
                out.append(issue("ERROR", "STRUCTURED_TSV_EMPTY", path, "TSV must contain a header"))
                continue
            header = rows[0]
            if not header or len(set(header)) != len(header) or any(not h for h in header):
                out.append(issue("ERROR", "STRUCTURED_TSV_HEADER", path, "TSV header must contain unique non-empty column names"))
                continue
            missing_pk = [key for key in primary_key if key not in header]
            if missing_pk:
                out.append(issue("ERROR", "STRUCTURED_TSV_PK_COLUMN", path, "missing primary-key columns: " + ", ".join(missing_pk)))
                continue
            positions = [header.index(key) for key in primary_key]
            seen_keys: set[tuple[str, ...]] = set()
            for lineno, row in enumerate(rows[1:], 2):
                if len(row) != len(header):
                    out.append(issue("ERROR", "STRUCTURED_TSV_WIDTH", path, f"line {lineno} has {len(row)} columns; expected {len(header)}"))
                    continue
                key = tuple(row[pos] for pos in positions)
                if any(not value for value in key):
                    out.append(issue("ERROR", "STRUCTURED_TSV_EMPTY_PK", path, f"line {lineno} has an empty primary-key component"))
                    continue
                if key in seen_keys:
                    out.append(issue("ERROR", "STRUCTURED_TSV_DUPLICATE_PK", path, f"duplicate primary key {key!r} at line {lineno}"))
                seen_keys.add(key)
        elif fmt not in ("csv", "markdown", "md") or not has_row_count:
            out.append(issue("ERROR", "STRUCTURED_FORMAT_UNKNOWN", path, f"unsupported format {fmt!r}"))
    return out


def check_adapters(root: Path) -> list[dict[str, str]]:
    out = []
    for name in sorted(ADAPTERS):
        p = root / name
        if not p.exists():
            continue
        text = read(p)
        if "AI_BOOTSTRAP.md" not in text:
            out.append(issue("ERROR", "ADAPTER_NO_BOOTSTRAP", p, "adapter must point to AI_BOOTSTRAP.md"))
        if len(text.splitlines()) > 80:
            out.append(issue("WARN", "ADAPTER_TOO_LARGE", p, "adapter should remain a thin shim, not duplicate policy"))
    return out


def check_decisions(root: Path) -> list[dict[str, str]]:
    out = []
    for p in root.glob("projects/*/decisions.md"):
        ids: set[str] = set()
        lines = read(p).splitlines()
        for i, line in enumerate(lines):
            m = re.match(r"^##\s+(D\d{3,})\b", line)
            if not m:
                continue
            did = m.group(1)
            if did in ids:
                out.append(issue("ERROR", "DUPLICATE_DECISION_ID", p, f"{did} is duplicated within this project decision file"))
            else:
                ids.add(did)
            window = lines[i + 1:i + 9]
            status_line = next((x for x in window if x.startswith("Status:") or x.startswith("**Status:**")), None)
            if not status_line:
                out.append(issue("ERROR", "DECISION_STATUS_MISSING", p, f"{did} has no Status line nearby"))
                continue
            raw = status_line.split(":", 1)[1].strip().strip("*")
            base = raw.split("/", 1)[0].strip().split("—", 1)[0].strip()
            if base not in DECISION_STATES:
                out.append(issue("WARN", "DECISION_STATUS_UNKNOWN", p, f"{did} uses unrecognized base status {base!r}"))
    return out


def check_tasks(root: Path) -> list[dict[str, str]]:
    out = []
    for p in root.glob("projects/*/tasks/*.md"):
        if p.name.lower() == "readme.md":
            continue
        fm = parse_frontmatter(read(p))
        if fm is None:
            out.append(issue("ERROR", "TASK_FRONTMATTER_MISSING", p, "task file must start with YAML-like frontmatter"))
            continue
        missing = sorted(TASK_FRONTMATTER - set(fm))
        if missing:
            out.append(issue("ERROR", "TASK_FRONTMATTER_FIELDS", p, "missing fields: " + ", ".join(missing)))
    return out


# The target is <bracketed>, or text where parentheses are balanced or part of a "title".
MARKDOWN_LINK_RE = re.compile(r'''\[[^\]]+\]\((<[^<>\n]*>[^)\n]*|(?:[^()"\n]|\([^()\n]*\)|"[^"\n]*")+)\)''')
CODE_SPAN_RE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")
FENCE_RE = re.compile(r"\s*(?:>\s*)*(?:[-*+]\s+|\d+[.)]\s+)?(`{3,}|~{3,})(.*)$")
COMMENT_RE = re.compile(r"<!--.*?-->")
# Two or more characters, so a Windows drive letter is not a scheme.
URI_RE = re.compile(r"(?:[a-z][a-z0-9+-]+:|//)", re.I)


def markdown_prose(text: str) -> str:
    """Blank out fenced code, inline code and HTML comments, where a link is only an example or never shown."""
    out = []
    fence = ""
    comment = False
    for line in text.splitlines():
        if comment:
            _, end, line = line.partition("-->")
            if not end:
                out.append("")
                continue
            comment = False
        match = FENCE_RE.match(line)
        if fence:
            if match and match[1].startswith(fence) and not match[2].strip():
                fence = ""
            out.append("")
        elif match and not (match[1][0] == "`" and "`" in match[2]):
            fence = match[1]
            out.append("")
        else:
            # Keep a placeholder: `[`name`](path.md)` is still a link.
            line = COMMENT_RE.sub("", CODE_SPAN_RE.sub("code", line))
            line, comment_start, _ = line.partition("<!--")
            comment = bool(comment_start)
            out.append(line)
    return "\n".join(out)


def check_links(root: Path) -> list[dict[str, str]]:
    out = []
    for p in walk_files(root):
        if p.suffix != ".md":
            continue
        rel_parts = p.relative_to(root).parts
        # Skip vendored third-party inactive skill catalogs whose relative links target upstream repos.
        if rel_parts[:3] == ("modules", "skills-learning", "catalog") or rel_parts[:1] == ("catalog",):
            continue
        for raw in MARKDOWN_LINK_RE.findall(markdown_prose(read(p))):
            target = _normalize_bootstrap_target(raw)
            if not target or URI_RE.match(target):
                continue
            dest = (p.parent / target).resolve()
            try:
                dest.relative_to(root.resolve())
            except ValueError:
                out.append(issue("WARN", "LINK_OUTSIDE_ROOT", p, "link leaves repository"))
                continue
            if not dest.exists():
                out.append(issue("WARN", "BROKEN_LOCAL_LINK", p, f"local link target does not exist: {target}"))
    return out


# One tight `key: value` block between two `---` lines. A horizontal rule has a blank line or prose after it.
FRONTMATTER_KEY_RE = re.compile(r"""["']?(\w[\w.-]*)["']?\s*:(?:\s|$)""")
FRONTMATTER_MORE_RE = re.compile(r"\s*$|\s+\S|-\s|#(?!#)")  # blank, continued, list and comment lines
SECTION_RE = re.compile(r" {0,3}##(?:[ \t]|$)")


def _frontmatter_block(lines: list[str], start: int) -> tuple[int, set[str]] | None:
    """Return (index after the closing `---`, keys) when a frontmatter block opens at `start`."""
    if start + 1 >= len(lines) or lines[start].rstrip() != "---" or not FRONTMATTER_KEY_RE.match(lines[start + 1]):
        return None
    keys: set[str] = set()
    for number in range(start + 1, len(lines)):
        line = lines[number]
        if line.rstrip() == "---":
            return number + 1, keys
        if key := FRONTMATTER_KEY_RE.match(line):
            keys.add(key[1].casefold())
        elif not FRONTMATTER_MORE_RE.match(line):
            return None
    return None


def state_structure(text: str) -> list[tuple[str, str]]:
    """Return (code, message) for each part of a state file that was added again instead of updated in place.

    Fenced code and HTML comments are examples, not structure. `###` headings may repeat: `### Status` under every
    section is normal.
    """
    lines = text.splitlines()
    top = next((n for n, line in enumerate(lines) if line.strip()), 0)
    first = _frontmatter_block(lines, top)
    # The frontmatter is not Markdown, so a fence inside it does not open a code block in the rest.
    body = first[0] if first else 0
    prose = [""] * body + markdown_prose("\n".join(lines[body:])).split("\n")
    found = []
    number = body
    while first and number < len(prose):
        block = _frontmatter_block(prose, number)
        if not block:
            number += 1
            continue
        between = any(line.strip() for line in prose[body:number])
        if first[1] & block[1] or not between:
            found.append(("CONTEXT_FRONTMATTER_DUPLICATE",
                          f"second frontmatter block at line {number + 1}, the first is at line {top + 1}; "
                          "keep one, with the current values"))
        number = block[0]
    seen: dict[str, int] = {}
    for number, line in enumerate(prose):
        if not SECTION_RE.match(line):
            continue
        # The prose has code spans blanked, so take the title from the line as it was written.
        title = " ".join(COMMENT_RE.sub("", lines[number]).strip()[2:].split())
        opened = title.rstrip("#")
        title = opened if opened.endswith(" ") else title  # `## NEXT ##` closes the heading, `## C#` does not
        key = title.strip("*_: ").casefold()  # `## **Next:**` names the same section as `## NEXT`
        if not key:
            continue
        if key in seen:
            found.append(("CONTEXT_HEADING_DUPLICATE",
                          f"heading {'## ' + title[:60]!r} at line {number + 1} repeats line {seen[key] + 1}; "
                          "merge both sections and update the one that stays"))
        seen.setdefault(key, number)
    return found


def check_state_structure(root: Path) -> list[dict[str, str]]:
    """Warn when CONTEXT.md holds the same section or frontmatter twice, so a reader cannot tell which one is current."""
    files = [p for p in root.iterdir() if p.name.casefold() == "context.md"] if root.is_dir() else []
    files += root.glob("projects/*/context.md")
    return [issue("WARN", code, path, message)
            for path in sorted(files) if path.is_file() for code, message in state_structure(read(path))]


CONFLICT_START_RE = re.compile(r"<{7}(?: |$)")
CONFLICT_MIDDLE_RE = re.compile(r"={7}$")
CONFLICT_END_RE = re.compile(r">{7}(?: |$)")


def conflict_line(text: str) -> int | None:
    """Return the line of the first Git conflict marker that a merge left in Markdown, or None.

    Markers in fenced code and HTML comments are examples. Seven `>` alone can be a quote, so that marker counts only
    after a separator. That also finds a conflict whose first marker somebody already removed.
    """
    middle = None
    for number, line in enumerate(markdown_prose(text).split("\n"), 1):
        line = line.rstrip()
        if CONFLICT_START_RE.match(line):
            return number
        if CONFLICT_MIDDLE_RE.match(line):
            middle = number
        elif middle and CONFLICT_END_RE.match(line):
            return middle
    return None


def check_conflict_markers(root: Path) -> list[dict[str, str]]:
    """Refuse notes with an unfinished merge: both versions are in the file, and nothing says which one is current."""
    out = []
    for p in walk_files(root):
        if p.suffix.lower() == ".md" and (number := conflict_line(read(p))):
            out.append(issue("ERROR", "MERGE_CONFLICT_MARKER", p,
                             f"unfinished Git merge at line {number}; keep the current text and delete the marker lines"))
    return out


def check_context_budgets(root: Path) -> list[dict[str, str]]:
    out = []
    bootstrap = root / "AI_BOOTSTRAP.md"
    if bootstrap.is_file() and byte_size(bootstrap) > ROOT_BOOTSTRAP_WARN_BYTES:
        out.append(issue(
            "WARN", "ROOT_BOOTSTRAP_BUDGET", bootstrap,
            f"bootstrap is {byte_size(bootstrap)} bytes; target <= {ROOT_BOOTSTRAP_WARN_BYTES} for progressive loading",
        ))

    if root.is_dir():
        for capsule in root.iterdir():
            if capsule.name.casefold() not in {"context.md", "resume.md", "startup.md"}:
                continue
            if capsule.is_file() and byte_size(capsule) > PROJECT_CONTEXT_WARN_BYTES:
                out.append(issue("WARN", "CAPSULE_BUDGET", capsule, f"capsule exceeds {PROJECT_CONTEXT_WARN_BYTES} bytes"))

    projects = root / "projects"
    if projects.is_dir():
        for project in sorted(x for x in projects.iterdir() if x.is_dir()):
            readme = project / "README.md"
            context = project / "context.md"
            if readme.is_file() and byte_size(readme) > PROJECT_README_WARN_BYTES:
                out.append(issue(
                    "WARN", "PROJECT_README_BUDGET", readme,
                    f"README is {byte_size(readme)} bytes; consider moving deep knowledge to routed docs",
                ))
            if context.is_file() and byte_size(context) > PROJECT_CONTEXT_WARN_BYTES:
                out.append(issue(
                    "WARN", "PROJECT_CONTEXT_BUDGET", context,
                    f"context is {byte_size(context)} bytes; keep it as a compressed current handoff",
                ))
            if readme.is_file() and context.is_file():
                total = byte_size(readme) + byte_size(context)
                if total > PROJECT_STARTUP_WARN_BYTES:
                    out.append(issue(
                        "WARN", "PROJECT_STARTUP_BUDGET", project,
                        f"README+context startup is {total} bytes; target <= {PROJECT_STARTUP_WARN_BYTES}",
                    ))

    for task in root.glob("projects/*/tasks/*.md"):
        if task.name.lower() in {"readme.md", "_template.md"}:
            continue
        if byte_size(task) > TASK_WARN_BYTES:
            out.append(issue(
                "WARN", "TASK_CONTEXT_BUDGET", task,
                f"task is {byte_size(task)} bytes; consider moving dated/detail evidence to artifacts",
            ))
    return out


def check_semantic_retention(root: Path, portable=False) -> list[dict[str, str]]:
    out = []
    for rel, markers in CRITICAL_MARKERS.items():
        p = root / rel
        if not p.is_file():
            out.append(issue("ERROR", "CRITICAL_CONTEXT_MISSING", p, "critical startup surface is missing"))
            continue
        text = read(p)
        for marker in markers:
            if not any(value in text for value in (marker, *CRITICAL_MARKER_ALIASES.get(marker, ()))):
                out.append(issue(
                    "WARN" if portable else "ERROR", "CRITICAL_MARKER_MISSING", p,
                    f"critical progressive-context invariant missing: {marker!r}",
                ))
    return out


def _normalize_bootstrap_target(value: str) -> str:
    raw = value.strip()
    if not raw:
        return ""
    if raw.startswith("<"):
        end = raw.find(">")
        raw = raw[1:end] if end != -1 else raw.strip("<>")
    else:
        # Strip optional Markdown link title: path.md "title" or path.md 'title'
        m = re.match(r'^(\S+)(?:\s+(?:"[^"]*"|\'[^\']*\'|\([^)]*\)))?\s*$', raw)
        if m:
            raw = m.group(1)
    rel = unquote(raw.split("#", 1)[0].split("?", 1)[0]).strip()
    return rel


def check_bootstrap_targets(root: Path, registry) -> list[dict[str, str]]:
    path = root / "AI_BOOTSTRAP.md"
    if not path.is_file():
        return []
    text = read(path)
    required_targets: set[str] = set()
    prose_targets: set[str] = set()
    # A fenced entry list can include extensionless files and paths with spaces.
    entries = False
    fence = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            fence = None if fence else stripped[:3]
        elif fence:
            if entries and stripped:
                required_targets.add(stripped.removeprefix("- ").strip("`"))
        elif stripped.startswith("#"):
            entries = bool(re.search(r"\bentry[ -]+files?\b", stripped, re.I))
        elif "optional" not in line.casefold():
            prose_targets.update(re.findall(r"`([\w./-]+\.(?:md|toml|json|txt|ya?ml|py|mdc))`", line, re.I))
    prose_targets.update(MARKDOWN_LINK_RE.findall(markdown_prose(text)))
    if registry and isinstance(registry.get("bootstrap"), str):
        required_targets.add(registry["bootstrap"])
    out = []
    seen_required: set[str] = set()
    for value in sorted(required_targets):
        rel = _normalize_bootstrap_target(value)
        if not rel or "://" in rel or URI_RE.match(rel) or rel.startswith(("~/", "$")) or any(c in rel for c in "<>{}*"):
            continue
        seen_required.add(rel)
        target = root / rel
        if not target.resolve().is_relative_to(root) or not target.exists():
            out.append(issue("ERROR", "BOOTSTRAP_TARGET_MISSING", path, f"missing local entry file: {rel}"))
    for value in sorted(prose_targets):
        rel = _normalize_bootstrap_target(value)
        if not rel or rel in seen_required or "://" in rel or URI_RE.match(rel) or rel.startswith(("~/", "$")) or any(c in rel for c in "<>{}*"):
            continue
        target = root / rel
        if not target.resolve().is_relative_to(root) or not target.exists():
            out.append(issue("WARN", "BOOTSTRAP_TARGET_MISSING", path, f"missing referenced local target: {rel}"))
    return out


def check_secrets(root: Path) -> list[dict[str, str]]:
    out = []
    assignment = re.compile(
        r"(?i)\b(password|passwd|token|api[_-]?key|secret)\b\s*[:=]\s*[\"']?([^\s\"']{6,})"
    )
    uri = re.compile(rf"(?i)\b(?:https?|mysql|postgres(?:ql)?|oracle)://{secret_patterns.USER}+:{secret_patterns.PASSWORD}+@")
    # Well-known shapes only. The search index and the outgoing scan, which read the same list, also look for literal values.
    shapes = [secret_patterns.refused()[kind] for kind in ("secret-token", "credential-uri")]
    placeholders = {"<secret>", "<password>", "<token>", "changeme", "example", "redacted", "***"}
    for p in iter_text_files(root):
        text = read(p)
        if "-----BEGIN " in text and "PRIVATE KEY-----" in text:
            out.append(issue("ERROR", "PRIVATE_KEY_MATERIAL", p, "private key marker found in tracked text"))
        for lineno, line in enumerate(text.splitlines(), 1):
            rest = uri.sub(" ", line)
            if rest != line:
                out.append(issue("ERROR", "CREDENTIAL_URI", p, f"credential-like URI at line {lineno}"))
            if any(pattern.search(rest) for pattern in shapes):
                out.append(issue("WARN", "SECRET_LIKE_TOKEN", p, f"token-like value at line {lineno}; remove it and revoke the token"))
                continue
            m = assignment.search(line)
            if m:
                val = m.group(2).rstrip(",;)").lower()
                if val not in placeholders and not val.startswith("<") and not val.startswith("${"):
                    out.append(issue("WARN", "SECRET_LIKE_ASSIGNMENT", p, f"secret-like assignment at line {lineno}; review manually"))
    return out


def check_local_user_paths(root: Path) -> list[dict[str, str]]:
    """Warn when tracked text files contain workstation-specific user home paths.

    Skips top-level `examples/`, `tests/`, and `catalog/` trees, which hold synthetic
    examples, test fixtures, or vendored third-party catalogs.
    """
    out = []
    # Unix/macOS: /home/<user> or /Users/<user> (not preceded by URL scheme // or :/)
    unix_pat = re.compile(r"(?<![A-Za-z0-9._:/-])/(?:home|Users)/([^/\"'\s<>|]+)(?:/|$|[\"'\s,;)\]])")
    # Windows: C:\Users\<user>, C:/Users/<user>, or JSON-escaped C:\\Users\\<user>
    win_pat = re.compile(
        r"(?i)(?<![A-Za-z0-9._:/-])[A-Z]:(?:\\\\|\\|/)Users(?:\\\\|\\|/)([^\\/\"'\r\n<>|]+?)(?:\\\\|\\|/|$|[\"'\r\n,;)\]])"
    )
    synthetic_users = {
        "user", "username", "yourname", "your-name", "you", "me",
        "alice", "bob", "sam", "example", "demo", "test", "runner", "ci",
    }
    skip_top = {"examples", "tests", "catalog"}
    for p in iter_text_files(root):
        rel = p.relative_to(root)
        if rel.parts and rel.parts[0] in skip_top:
            continue
        text = read(p)
        for lineno, line in enumerate(text.splitlines(), 1):
            found = False
            for pat in (win_pat, unix_pat):
                for m in pat.finditer(line):
                    user_seg = m.group(1).strip()
                    if not user_seg or user_seg.lower() in synthetic_users or user_seg.startswith("<"):
                        continue
                    out.append(
                        issue(
                            "WARN",
                            "LOCAL_USER_PATH",
                            p,
                            f"workstation user path detected at line {lineno}; review before sharing or making public",
                        )
                    )
                    found = True
                    break
                if found:
                    break
    return out


def main() -> int:
    default_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description="Mechanical lint for context.")
    ap.add_argument("--root", type=Path, default=default_root)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--profile", choices=("auto", "registered", "portable-5file"), default="auto")
    args = ap.parse_args()
    root = args.root.expanduser().resolve()

    findings: list[dict[str, str]] = []
    try:
        workspace_entries(root)
    except ValueError as exc:
        findings.append(issue("ERROR", "WORKSPACE_AMBIGUOUS", root, str(exc).partition(": ")[2]))
    portable = args.profile != "registered" and is_portable(root)
    registry = None
    if not portable:
        findings.extend(check_required(root))
        registry, errors = load_registry(root)
        findings.extend(errors)
        if registry is not None:
            findings.extend(check_registry(root, registry))
            findings.extend(check_structured_files(root, registry))
    findings.extend(check_semantic_retention(root, portable))
    findings.extend(check_bootstrap_targets(root, registry))
    for fn in (
        check_projects,
        check_adapters,
        check_decisions,
        check_tasks,
        check_links,
        check_context_budgets,
        check_state_structure,
        check_conflict_markers,
        check_secrets,
        check_local_user_paths,
    ):
        findings.extend(fn(root))

    findings.sort(key=lambda x: (x["level"], x["path"], x["code"], x["message"]))
    if args.json:
        print(json.dumps({"root": str(root), "findings": findings}, indent=2, ensure_ascii=False))
    else:
        if not findings:
            print("OK: no mechanical context lint findings")
        for f in findings:
            print(f"{f['level']} {f['code']} {f['path']}: {f['message']}")
        if findings:
            errors = sum(1 for f in findings if f["level"] == "ERROR")
            warns = sum(1 for f in findings if f["level"] == "WARN")
            print(f"Summary: {errors} error(s), {warns} warning(s)")
    return 1 if any(f["level"] == "ERROR" for f in findings) else 0


if __name__ == "__main__":
    raise SystemExit(main())
