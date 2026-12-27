#!/usr/bin/env python3
"""Deterministic project/task router for Wayslate.

Reads CONTEXT.toml and returns the smallest registered startup/routing surface for
an explicit project or a natural-language query. It performs no network access,
no external repository discovery and no runtime inspection.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
import unicodedata
from pathlib import Path, PureWindowsPath
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TASK_ID_RE = re.compile(r"(?<!\d)#?(\d{4,})(?!\d)")
DATED_NAME_RE = re.compile(r"(?:19|20)\d{2}-\d{2}-\d{2}")
CANONICAL_TASK_KEYS = {"task", "title", "status", "snapshot"}
KIND_RANK = {"label": 1, "alias": 2, "source": 3, "project_id": 4}
SPECIALIST_FIELDS = ("id", "role", "domains", "intents")


class AmbiguousTopicRoute(LookupError):
    """A topic ties another registry entry at the strongest match rank."""


# Scripts that do not put spaces between words, or that attach particles to them (Hangul).
UNSPACED = (
    "\u0e00-\u0eff"  # Thai, Lao
    "\u1000-\u109f\u1780-\u17ff"  # Myanmar, Khmer
    "\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"  # Kana, Han
    "\uac00-\ud7af"  # Hangul
    "\U00020000-\U0003ffff"  # Han extensions
)
UNSPACED_RE = re.compile(f"[{UNSPACED}]")


def normalize(value: str) -> str:
    """Fold case, width, punctuation and Latin accents, and keep the letters of every script."""
    kept: list[str] = []
    base = ""
    for char in unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", value).casefold()):
        if unicodedata.combining(char):
            if not base.isascii():  # "diseño" may be typed "diseno", but "й" and "が" are letters of their own
                kept.append(char)
            continue
        base = char
        # Vowel signs are marks in many scripts, and they are part of the word.
        kept.append(char if char.isalnum() or unicodedata.category(char).startswith("M") else " ")
    return " ".join(unicodedata.normalize("NFC", "".join(kept)).split())


def phrase_pattern(normalized: str) -> str:
    """Match a normalized phrase as whole words, or anywhere in text that has no spaces between words."""
    before = "" if UNSPACED_RE.match(normalized[0]) else f"(?<![^\\s{UNSPACED}])"
    after = "" if UNSPACED_RE.match(normalized[-1]) else f"(?![^\\s{UNSPACED}])"
    return before + re.escape(normalized) + after


def phrase_present(query: str, phrase: str) -> bool:
    p = normalize(phrase)
    return bool(p) and re.search(phrase_pattern(p), normalize(query)) is not None


def expand_aliases(query: str, registry: dict[str, Any]) -> str:
    """Single-pass expansion of optional CONTEXT.toml [aliases] without re-processing replacements."""
    aliases = registry.get("aliases")
    if not isinstance(aliases, dict) or not aliases:
        return query
    norm_q = normalize(query)
    if not norm_q:
        return query
    mapping: dict[str, str] = {}
    for raw_key, raw_target in aliases.items():
        if not isinstance(raw_key, str) or not isinstance(raw_target, str):
            continue
        nk = normalize(raw_key)
        nt = normalize(raw_target)
        if nk and nt and nk not in mapping:
            mapping[nk] = nt
    if not mapping:
        return query
    keys = sorted(mapping, key=lambda k: (-len(k), k))
    pattern = re.compile("|".join(phrase_pattern(key) for key in keys))
    replaced = pattern.sub(lambda m: mapping[m.group(0)], norm_q)
    return replaced if replaced != norm_q else query


def query_variants(query: str, registry: dict[str, Any]) -> list[str]:
    """Return distinct query variants (original and single-pass alias-expanded) to evaluate separately."""
    expanded = expand_aliases(query, registry)
    if normalize(expanded) != normalize(query):
        return [query, expanded]
    return [query]


def load_registry(root: Path = ROOT) -> dict[str, Any]:
    registry_path = root / "CONTEXT.toml"
    try:
        # Some Windows editors start the file with a byte order mark, which TOML does not allow.
        return tomllib.loads(registry_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"cannot read {registry_path}: {exc}") from exc


def source_hints(registry: dict[str, Any]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for source in registry.get("sources", []):
        if not isinstance(source, dict):
            continue
        project = source.get("project")
        repository = source.get("repository")
        if not isinstance(project, str) or not isinstance(repository, str):
            continue
        hints = out.setdefault(project, [])
        hints.append(repository)
        hints.append(repository.rsplit("/", 1)[-1])
    return out


def project_hints(project_id: str, meta: dict[str, Any], source_map: dict[str, list[str]]) -> list[tuple[str, int, str]]:
    hints: list[tuple[str, int, str]] = [(project_id, 100, "project_id")]

    label = meta.get("label")
    if isinstance(label, str) and label.strip():
        hints.append((label, 70, "label"))

    aliases = meta.get("aliases", [])
    if isinstance(aliases, list):
        for alias in aliases:
            if isinstance(alias, str) and alias.strip():
                hints.append((alias, 85, "alias"))

    for source in source_map.get(project_id, []):
        hints.append((source, 95, "source"))

    return hints


def score_query(query: str, project_id: str, meta: dict[str, Any], source_map: dict[str, list[str]]) -> tuple[int, list[dict[str, Any]]]:
    matched: list[dict[str, Any]] = []
    best = 0
    for phrase, base, kind in project_hints(project_id, meta, source_map):
        if not phrase_present(query, phrase):
            continue
        normalized = normalize(phrase)
        score = base + min(len(normalized), 40) + 5 * len(normalized.split())
        matched.append({"kind": kind, "phrase": phrase, "score": score})
        best = max(best, score)
    return best, sorted(matched, key=lambda x: (-x["score"], x["phrase"]))


def frontmatter(path: Path) -> dict[str, str]:
    try:
        lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError:
        return {}
    if not lines or lines[0].strip() != "---":
        return {}
    data: dict[str, str] = {}
    for line in lines[1:40]:
        if line.strip() == "---":
            return data
        if not line.strip() or line.lstrip().startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        data[key.strip()] = value.strip().strip("\"'")
    return {}


def truthy(value: str | None) -> bool:
    return normalize(value or "") in {"true", "yes", "1"}


def choose_task_context(exact: list[tuple[Path, dict[str, str]]], task_id: str) -> list[Path]:
    if not exact:
        return []

    explicitly_canonical = [
        path for path, meta_block in exact
        if truthy(meta_block.get("canonical"))
    ]
    if explicitly_canonical:
        return explicitly_canonical

    complete = [
        (path, meta_block)
        for path, meta_block in exact
        if CANONICAL_TASK_KEYS.issubset(meta_block)
        and normalize(meta_block.get("task", "")) == task_id
    ]
    pool = complete if complete else exact

    undated = [path for path, _ in pool if not DATED_NAME_RE.search(path.name)]
    if len(undated) == 1:
        return undated
    if undated:
        return undated
    return [path for path, _ in pool]


def task_matches(meta: dict[str, Any], query: str, *, root: Path = ROOT) -> list[str]:
    ids = sorted(set(TASK_ID_RE.findall(query)))
    task_glob = meta.get("task_glob")
    if not isinstance(task_glob, str) or not task_glob:
        return []

    candidates = [p for p in root.glob(task_glob) if p.is_file()]
    if not candidates:
        return []
    parsed = [(path, frontmatter(path)) for path in candidates]
    matches: list[str] = []

    matched_task_keys: set[str] = set()
    for path, meta_block in parsed:
        raw_task = meta_block.get("task", "").strip()
        norm_task = normalize(raw_task)
        if not norm_task:
            continue
        if norm_task in ids:
            matched_task_keys.add(norm_task)
        elif (len(norm_task) >= 3 or UNSPACED_RE.search(norm_task)) and phrase_present(query, raw_task):
            matched_task_keys.add(norm_task)

    for task_id in sorted(matched_task_keys | set(ids)):
        frontmatter_exact: list[tuple[Path, dict[str, str]]] = []
        filename_fallback: list[tuple[Path, dict[str, str]]] = []

        for path, meta_block in parsed:
            task_value = normalize(meta_block.get("task", ""))
            if task_value == task_id:
                frontmatter_exact.append((path, meta_block))
                continue

            # Filename fallback is only for legacy numeric task files that do not
            # declare task identity in frontmatter. This prevents dates/SHAs/numbers
            # embedded in filenames from being misclassified as ticket IDs.
            # A name that starts with a full date, such as 2026-12-01-notes.md, holds a year and no task.
            if (task_id in ids and "task" not in meta_block and path.name.startswith(f"{task_id}-")
                    and not DATED_NAME_RE.match(path.name)):
                filename_fallback.append((path, meta_block))

        exact = frontmatter_exact if frontmatter_exact else filename_fallback
        for path in choose_task_context(exact, task_id):
            rel = path.relative_to(root).as_posix()
            if rel not in matches:
                matches.append(rel)
    return sorted(matches)


def _projects_map(registry: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], bool] | None:
    """Support both table `[projects.<id>]` and compact list `[[projects]]` formats."""
    projects = registry.get("projects")
    if isinstance(projects, dict):
        return projects, False
    if isinstance(projects, list):
        mapped: dict[str, dict[str, Any]] = {}
        for item in projects:
            if not isinstance(item, dict):
                continue
            pid = item.get("id")
            if isinstance(pid, str) and pid.strip():
                mapped[pid] = item
        return mapped, True
    return None


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _string_list(value: Any) -> bool:
    return isinstance(value, list) and all(_nonempty(item) for item in value)


def escapes_root(root: Path, rel: str) -> bool:
    """Whether a registered path is absolute or resolves outside the repository, links included."""
    # PureWindowsPath also recognizes POSIX absolute paths, so the verdict is the same on every platform.
    if PureWindowsPath(rel).anchor or PureWindowsPath(rel).drive:
        return True
    return not (root / rel).resolve().is_relative_to(root.resolve())


def extension_errors(registry: dict[str, Any], *, root: Path | None = None) -> list[str]:
    """Validate optional routing tables without changing legacy project validation."""
    parsed = _projects_map(registry)
    project_ids = set(parsed[0]) if parsed else set()
    errors = []
    for table in ("topics", "specialists"):
        entries = registry.get(table, [])
        if not isinstance(entries, list):
            errors.append(f"[[{table}]] must be an array of tables")
            continue
        seen = set(project_ids) if table == "topics" else set()
        for index, item in enumerate(entries):
            prefix = f"{table}[{index}]"
            if not isinstance(item, dict):
                errors.append(f"{prefix} must be a table")
                continue
            identifier = item.get("id")
            if not _nonempty(identifier):
                errors.append(f"{prefix}.id must be a non-empty string")
            elif identifier in seen:
                errors.append(f"{prefix}.id duplicates {identifier!r}")
            else:
                seen.add(identifier)
            if table == "specialists":
                if item.keys() - set(SPECIALIST_FIELDS):
                    errors.append(f"{prefix} contains unsupported fields")
                if not _nonempty(item.get("role")):
                    errors.append(f"{prefix}.role must be a non-empty string")
                for field in ("domains", "intents"):
                    if not _string_list(item.get(field)):
                        errors.append(f"{prefix}.{field} must be an array of non-empty strings")
                continue
            if not _nonempty(item.get("label")):
                errors.append(f"{prefix}.label must be a non-empty string")
            if not _string_list(item.get("aliases", [])):
                errors.append(f"{prefix}.aliases must be an array of non-empty strings")
            card = item.get("card")
            if not _nonempty(card) or Path(card).anchor or ".." in Path(card).parts:
                errors.append(f"{prefix}.card must be a repository-relative file path")
            elif root is not None:
                target = (root / card).resolve()
                if not target.is_relative_to(root.resolve()) or not target.is_file():
                    errors.append(f"{prefix}.card does not resolve to a local file: {card}")
            truth = item.get("truth")
            if not (_nonempty(truth) or (_string_list(truth) and truth)):
                errors.append(f"{prefix}.truth must contain at least one owner pointer")
            entry = item.get("entry")
            if not (_nonempty(entry) or (isinstance(entry, dict) and entry)):
                errors.append(f"{prefix}.entry must be a non-empty string or table")
    if "aliases" in registry:
        aliases = registry["aliases"]
        if not isinstance(aliases, dict):
            errors.append("[aliases] must be a table of string-to-string mappings")
        else:
            seen_norm: dict[str, tuple[str, str]] = {}
            for k, v in aliases.items():
                if not _nonempty(k) or not _nonempty(v):
                    errors.append(f"[aliases].{k} must map a non-empty term to a non-empty canonical term")
                    continue
                nk = normalize(k)
                nt = normalize(v)
                if not nk or not nt:
                    errors.append(f"[aliases].{k} needs at least one letter or digit in its key and target")
                    continue
                if nk in seen_norm and seen_norm[nk][1] != nt:
                    prev_k, _ = seen_norm[nk]
                    errors.append(
                        f"[aliases].{k} collides with [aliases].{prev_k} after normalization with different targets"
                    )
                else:
                    seen_norm[nk] = (k, nt)
    return errors


def _task_matches_variants(meta: dict[str, Any], variants: list[str], *, root: Path = ROOT) -> list[str]:
    seen: set[str] = set()
    combined: list[str] = []
    for variant in variants:
        for rel in task_matches(meta, variant, root=root):
            if rel not in seen:
                seen.add(rel)
                combined.append(rel)
    return combined


def _score_query_variants(
    variants: list[str], project_id: str, meta: dict[str, Any], source_map: dict[str, list[str]]
) -> tuple[int, list[dict[str, Any]]]:
    best = 0
    seen: dict[tuple[str, str], dict[str, Any]] = {}
    for variant in variants:
        score, matches = score_query(variant, project_id, meta, source_map)
        best = max(best, score)
        for m in matches:
            key = (m["kind"], m["phrase"])
            if key not in seen or m["score"] > seen[key]["score"]:
                seen[key] = m
    return best, sorted(seen.values(), key=lambda x: (-x["score"], x["phrase"]))


def specialist_hints(registry: dict[str, Any], query: str) -> list[dict[str, Any]]:
    variants = query_variants(query, registry)
    entries = registry.get("specialists", [])
    ranked = []
    for item in entries if isinstance(entries, list) else []:
        if not isinstance(item, dict) or not all(
            _string_list(item.get(field)) for field in ("domains", "intents")
        ) or not all(_nonempty(item.get(field)) for field in ("id", "role")):
            continue
        domains = [term for term in item["domains"] if any(phrase_present(v, term) for v in variants)]
        intents = [term for term in item["intents"] if any(phrase_present(v, term) for v in variants)]
        rank = bool(domains) + bool(intents)
        if rank:
            hint = {field: item[field] for field in SPECIALIST_FIELDS}
            ranked.append((rank, {**hint, "matched_domains": domains, "matched_intents": intents}))
    best = max((rank for rank, _ in ranked), default=0)
    return sorted((item for rank, item in ranked if rank == best), key=lambda item: item["id"])


def _duplicate_projects(registry: dict[str, Any]) -> bool:
    entries = registry.get("projects")
    if not isinstance(entries, list):
        return False
    ids = [item["id"] for item in entries if isinstance(item, dict) and _nonempty(item.get("id"))]
    return len(ids) != len(set(ids))


def _routing_entries(registry: dict[str, Any]) -> dict[str, Any]:
    errors = extension_errors(registry)
    if _duplicate_projects(registry):
        errors.append("duplicate project id in [[projects]]")
    if errors:
        raise RuntimeError("; ".join(errors))
    parsed = _projects_map(registry)
    if parsed is None and ("projects" in registry or not registry.get("topics")):
        raise RuntimeError("CONTEXT.toml has no [projects] registry")
    return {**(parsed[0] if parsed else {}), **{row["id"]: row for row in registry.get("topics", [])}}


def _is_topic(registry: dict[str, Any], identifier: str) -> bool:
    return any(row["id"] == identifier for row in registry.get("topics", []))


def unresolved_result(registry: dict[str, Any], query: str, error: Exception) -> dict[str, Any]:
    status = "AMBIGUOUS" if isinstance(error, AmbiguousTopicRoute) else "UNRESOLVED"
    result = {"status": status, "error": str(error)}
    hints = specialist_hints(registry, query)
    if hints:
        result["specialists"] = hints
    return result


def resolve_project(
    registry: dict[str, Any], query: str, *, root: Path = ROOT
) -> tuple[str, dict[str, Any], list[dict[str, Any]]]:
    projects = _routing_entries(registry)
    variants = query_variants(query, registry)
    topic_ids = {row["id"] for row in registry.get("topics", [])}

    sources = source_hints(registry)
    candidates: list[dict[str, Any]] = []
    for project_id, meta in projects.items():
        if not isinstance(meta, dict):
            continue
        score, matches = _score_query_variants(variants, project_id, meta, sources)
        exact_tasks = [] if project_id in topic_ids else _task_matches_variants(meta, variants, root=root)
        if not score and not exact_tasks:
            continue
        best_kind_rank = max((KIND_RANK.get(match["kind"], 0) for match in matches), default=0)
        candidates.append({
            "project_id": project_id,
            "meta": meta,
            "matches": matches,
            "score": score,
            "kind_rank": best_kind_rank,
            "task_matches": exact_tasks,
            "task_rank": 1 if exact_tasks else 0,
        })

    if not candidates:
        raise LookupError("UNKNOWN: query did not match a registered project or topic id, label, alias, source or exact task")

    best_task_rank = max(candidate["task_rank"] for candidate in candidates)
    task_candidates = [candidate for candidate in candidates if candidate["task_rank"] == best_task_rank]
    if best_task_rank:
        if len(task_candidates) > 1:
            names = ", ".join(sorted(candidate["project_id"] for candidate in task_candidates))
            raise LookupError(f"AMBIGUOUS: exact task id exists in multiple projects: {names}")
        chosen = task_candidates[0]
        return chosen["project_id"], chosen["meta"], chosen["matches"]

    best_kind_rank = max(candidate["kind_rank"] for candidate in candidates)
    strong = [candidate for candidate in candidates if candidate["kind_rank"] == best_kind_rank]
    if len(strong) > 1:
        names = ", ".join(sorted(candidate["project_id"] for candidate in strong))
        if any(candidate["project_id"] in topic_ids for candidate in strong):
            raise AmbiguousTopicRoute(f"AMBIGUOUS: request names multiple equally authoritative routes: {names}")
        raise LookupError(f"AMBIGUOUS: request names multiple equally authoritative projects: {names}")

    chosen = strong[0]
    return chosen["project_id"], chosen["meta"], chosen["matches"]


def explicit_project(registry: dict[str, Any], project_id: str) -> tuple[str, dict[str, Any], list[dict[str, Any]]]:
    if _projects_map(registry) is None and not registry.get("topics"):
        raise LookupError(f"UNKNOWN: project {project_id!r} is not registered")
    entries = _routing_entries(registry)
    if project_id not in entries:
        raise LookupError(f"UNKNOWN: project {project_id!r} is not registered")
    meta = entries[project_id]
    if not isinstance(meta, dict):
        raise RuntimeError(f"invalid registry shape for project {project_id}")
    return project_id, meta, [{"kind": "explicit", "phrase": project_id, "score": 999}]


def project_sources(registry: dict[str, Any], project_id: str) -> list[dict[str, Any]]:
    return [
        source
        for source in registry.get("sources", [])
        if isinstance(source, dict) and source.get("project") == project_id
    ]


def result_for(
    registry: dict[str, Any], project_id: str, meta: dict[str, Any],
    matches: list[dict[str, Any]], query: str, *, root: Path = ROOT,
) -> dict[str, Any]:
    hints = specialist_hints(registry, query)
    extra = {"specialists": hints} if hints else {}
    if _is_topic(registry, project_id):
        return {
            "status": "RESOLVED",
            "kind": "topic",
            "topic": project_id,
            "label": meta["label"],
            "card": meta["card"],
            "truth": meta["truth"],
            "entry": meta["entry"],
            "matched_by": matches,
            **extra,
        }
    routes = meta.get("routes", {}) if isinstance(meta.get("routes", {}), dict) else {}
    startup = meta.get("startup", []) if isinstance(meta.get("startup", []), list) else []
    if not startup:
        startup = [meta[k] for k in ("readme", "context") if isinstance(meta.get(k), str) and meta[k]]
    escaping = [rel for rel in (*startup, *routes.values()) if isinstance(rel, str) and escapes_root(root, rel)]
    if escaping:
        raise RuntimeError(f"project {project_id} registers paths outside the repository: {', '.join(escaping)}")
    return {
        "status": "RESOLVED",
        "project": project_id,
        "label": meta.get("label"),
        "project_status": meta.get("status"),
        "matched_by": matches,
        "startup": startup,
        "task_matches": _task_matches_variants(meta, query_variants(query, registry), root=root),
        "routes": routes,
        "sources": project_sources(registry, project_id),
        "routing_contract": registry.get("routing", ""),
        **extra,
    }


def _claim_alias(alias_owner: dict[str, str], alias: str, owner: str) -> list[str]:
    previous = alias_owner.setdefault(normalize(alias), owner)
    return [f"duplicate alias {alias!r}: {previous} and {owner}"] if previous != owner else []


def _claim_topic_aliases(registry: dict[str, Any], alias_owner: dict[str, str]) -> list[str]:
    """Topics share the alias namespace with projects: resolve_project ranks both alike."""
    errors: list[str] = []
    topics = registry.get("topics", [])
    for topic in topics if isinstance(topics, list) else []:
        if not isinstance(topic, dict) or not _nonempty(topic.get("id")) or not _string_list(topic.get("aliases", [])):
            continue  # already reported by extension_errors
        for alias in topic.get("aliases", []):
            if normalize(alias):
                errors.extend(_claim_alias(alias_owner, alias, topic["id"]))
    return errors


def check_registry(registry: dict[str, Any], *, root: Path = ROOT) -> list[str]:
    errors = extension_errors(registry, root=root)
    alias_owner: dict[str, str] = {}
    parsed = _projects_map(registry)
    if parsed is None:
        if "projects" in registry or not registry.get("topics"):
            errors.append("missing [projects] registry")
        return errors + _claim_topic_aliases(registry, alias_owner)
    projects, is_compact = parsed

    if not projects and not registry.get("topics"):
        errors.append("projects must declare at least one project with an id")
    if is_compact:
        if _duplicate_projects(registry):
            errors.append("duplicate project id in [[projects]]")
        if any(not isinstance(p, dict) or not _nonempty(p.get("id")) for p in registry["projects"]):
            errors.append("each project needs a non-empty id")

    for key in ("routing", "route_helper"):
        if key in registry or not is_compact:
            rel = registry.get(key)
            if not _nonempty(rel):
                errors.append(f"top-level {key} path is missing")
            elif escapes_root(root, rel):
                errors.append(f"{key} target is outside the repository: {rel}")
            elif not (root / rel).is_file():
                errors.append(f"{key} target does not exist: {rel}")

    for project_id, meta in projects.items():
        if not isinstance(meta, dict):
            errors.append(f"projects.{project_id} is not a table")
            continue
        aliases = meta.get("aliases", [])
        if not isinstance(aliases, list) or (not aliases and not is_compact):
            errors.append(f"projects.{project_id}.aliases must be a non-empty array")
            aliases = []
        for alias in aliases:
            if not isinstance(alias, str) or not normalize(alias):
                errors.append(f"projects.{project_id}.aliases contains an invalid value")
                continue
            errors.extend(_claim_alias(alias_owner, alias, project_id))

        for field in ("readme", "context"):
            if field in meta:
                rel = meta[field]
                if _nonempty(rel) and escapes_root(root, rel):
                    errors.append(f"{field} target for project {project_id} is outside the repository: {rel}")
                elif not _nonempty(rel) or not (root / rel).is_file():
                    errors.append(f"missing {field} target for project {project_id}: {rel}")
        if "startup" in meta:
            startup = meta["startup"]
            if not _string_list(startup) or not startup:
                errors.append(f"projects.{project_id}.startup must be a non-empty array of paths")
            else:
                for rel in startup:
                    if escapes_root(root, rel):
                        errors.append(f"startup target for project {project_id} is outside the repository: {rel}")
                    elif not (root / rel).is_file():
                        errors.append(f"missing startup target for project {project_id}: {rel}")
        routes = meta.get("routes", {})
        if not isinstance(routes, dict):
            errors.append(f"projects.{project_id}.routes must be a table")
            continue
        for route_name, rel in routes.items():
            if _nonempty(rel) and escapes_root(root, rel):
                errors.append(
                    f"route target projects.{project_id}.routes.{route_name} is outside the repository: {rel}")
            elif not _nonempty(rel) or not (root / rel).exists():
                # A table that ended up here can hold a private term, so only a path is shown.
                errors.append(f"missing route target projects.{project_id}.routes.{route_name}: "
                              f"{rel if isinstance(rel, str) else 'it is not a path'}")

    return errors + _claim_topic_aliases(registry, alias_owner)


def print_specialists(result: dict[str, Any], *, stream=None) -> None:
    for hint in result.get("specialists", []):
        print(f"SPECIALIST={hint['id']} ({hint['role']})", file=stream)


def print_human(result: dict[str, Any], *, stream=None) -> None:
    if result.get("kind") == "topic":
        print("KIND=topic", file=stream)
        print(f"TOPIC={result['topic']}", file=stream)
        print(f"LABEL={result['label']}", file=stream)
        for field in ("card", "truth", "entry"):
            value = result[field]
            rendered = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
            print(f"{field.upper()}={rendered}", file=stream)
        print_specialists(result, stream=stream)
        return
    print(f"PROJECT={result['project']}", file=stream)
    print(f"LABEL={result.get('label') or ''}", file=stream)
    print(f"STATUS={result.get('project_status') or ''}", file=stream)
    if result["task_matches"]:
        print("TASK=" + ";".join(result["task_matches"]), file=stream)
    print("STARTUP=" + ";".join(result["startup"]), file=stream)
    if result["routing_contract"]:
        print("ROUTING_CONTRACT=" + str(result["routing_contract"]), file=stream)
    for name, path in sorted(result["routes"].items()):
        print(f"ROUTE_{name.upper()}={path}", file=stream)
    for source in result["sources"]:
        sid = source.get("id", "source")
        repository = source.get("repository", "")
        canonical = source.get("canonical")
        suffix = " canonical" if canonical is True else ""
        print(f"SOURCE_{str(sid).upper().replace('-', '_')}={repository}{suffix}", file=stream)

    print_specialists(result, stream=stream)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="workspace containing CONTEXT.toml")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--query", help="natural-language request to route")
    group.add_argument("--project", help="explicit registered project id")
    parser.add_argument("--check", action="store_true", help="validate routing metadata and exit")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    args = parser.parse_args()

    try:
        registry = load_registry(args.root)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if args.check:
        errors = check_registry(registry, root=args.root)
        if args.json:
            print(json.dumps({"status": "PASS" if not errors else "FAIL", "errors": errors}, indent=2))
        elif errors:
            print("ROUTING_CHECK=FAIL")
            for error in errors:
                print(f"ERROR: {error}")
        else:
            print("ROUTING_CHECK=PASS")
        return 0 if not errors else 1

    if not args.query and not args.project:
        parser.error("one of --query, --project or --check is required")

    query = args.query or args.project or ""
    try:
        if args.project:
            project_id, meta, matches = explicit_project(registry, args.project)
        else:
            project_id, meta, matches = resolve_project(registry, query, root=args.root)
        result = result_for(registry, project_id, meta, matches, query, root=args.root)
    except (LookupError, RuntimeError) as exc:
        result = unresolved_result(registry, query, exc)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(str(exc), file=sys.stderr)
            print_specialists(result, stream=sys.stderr)
        return 3

    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True, default=str))
    else:
        print_human(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
