"""What an MCP server may offer and read: the operator's limits, the folders it may open, and what a shared client may see.

The limits are fixed when the server starts. Everything here can run in several threads at once.
"""
from __future__ import annotations

import os
import re
import sys
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path

from . import common

PROFILES = ("full", "lite")
# The everyday tools, for a model with a small window: ask, check the answer, read a file, know the rules, note a lesson.
LITE_TOOLS = frozenset({
    "wayslate_ask", "wayslate_ask_check", "wayslate_slice", "wayslate_rules_list", "wayslate_learn",
})
# Lessons, reviews, host probes and the repository inventory come from the private home. The repository tools
# report on every file, branch and registry entry they find, including what the shared roots exclude.
WITHHELD_FROM_SHARED = frozenset({
    "wayslate_learn", "wayslate_review_list", "wayslate_where", "wayslate_fleet",
    "wayslate_doctor", "wayslate_check", "wayslate_team_status", "wayslate_route", "wayslate_rule_cards",
    "wayslate_journal", "wayslate_reflect", "wayslate_quota",
})


@dataclass(frozen=True)
class ServerPolicy:
    """What the operator allowed when starting the server. Clients cannot change it."""
    read_only: bool = False
    shared_only: bool = False
    auto_update: bool = True
    profile: str = "full"

    def denial(self, tool: str, arguments: dict | None = None) -> str | None:
        """Why this call is refused, or None. Without arguments, whether the tool is offered at all."""
        if self.read_only and tool == "wayslate_learn":
            return "disabled by --read-only"
        # Only what is known to read may pass, so that a misspelled or new action never writes.
        if self.read_only and tool == "wayslate_journal" and (arguments or {}).get("action", "show") != "show":
            return "disabled by --read-only, except for the action show"
        if self.read_only and tool == "wayslate_quota":
            action = (arguments or {}).get("action", "status")
            if action not in ("status", "pick") or (action == "pick" and bool((arguments or {}).get("reserve"))):
                return "disabled by --read-only, except for status and non-reserving pick"
        if self.shared_only and tool in WITHHELD_FROM_SHARED:
            return "disabled by --shared-only"
        if self.profile == "lite" and tool not in LITE_TOOLS:
            return "disabled by --profile lite"
        return None


_policy = ServerPolicy()


def policy() -> ServerPolicy:
    return _policy


def set_policy(*, read_only: bool = False, shared_only: bool = False, auto_update: bool = True,
               profile: str = "full") -> ServerPolicy:
    global _policy
    if profile not in PROFILES:
        raise ValueError(f"unknown profile {profile!r}. Choose from: {', '.join(PROFILES)}")
    _policy = ServerPolicy(read_only=read_only, shared_only=shared_only, auto_update=auto_update, profile=profile)
    return _policy


# ---- What only the operator reads ----

_operator = None  # the standard error that a running server was started with


@contextmanager
def operator_stream():
    """Keep the present standard error for the operator's messages while a server runs, and return it."""
    global _operator
    previous, _operator = _operator, sys.stderr
    try:
        yield _operator
    finally:
        _operator = previous


def operator_log(message: str, stream=None) -> None:
    """Tell the person who started the server. No client ever sees this, and a closed terminal stops no answer."""
    stream = stream or _operator or sys.stderr
    with suppress(OSError, ValueError, AttributeError):
        stream.write(f"{message}\n")
        stream.flush()


# An absolute path, or a table of config/knowledge.toml. The addresses of resources (wayslate://...) are neither.
_PRIVATE_PLACE = re.compile(r"(?<![\w:/.~-])~?/(?!/)[^\s/]|\b[A-Za-z]:[\\/](?!/)|\\\\\w|\[roots\.")


def failure_text(error: Exception, shared: bool) -> str:
    """What a client may read about a failure. For a shared one, whatever could name a private place goes to the operator."""
    text = str(error)
    if not shared or (isinstance(error, ValueError) and not isinstance(error, UnicodeError) and not _PRIVATE_PLACE.search(text)):
        return text
    operator_log(f"mcp: {type(error).__name__}: {text}")
    return f"the server could not answer ({type(error).__name__}). Its operator can see why"


# ---- Which paths a client may name ----

def working_root() -> Path | None:
    """The server's current directory, or None where it would open a person's whole account.

    Desktop clients often start servers in the home folder or in `/`. Nobody chose those as a workspace.
    """
    try:
        directory = Path.cwd().resolve()
    except OSError:
        return None
    try:
        account = Path.home().resolve()
    except (OSError, RuntimeError):  # no HOME and no passwd entry
        account = Path(directory.anchor)
    return None if account.is_relative_to(directory) else directory


def allowed_path_roots() -> list[Path]:
    """Return resolved root directories that MCP file-reading tools may access."""
    roots: list[Path] = []
    shared_only = _policy.shared_only
    implicit = (common.kit_root(),) if shared_only else (working_root(), common.home(), common.kit_root())
    for candidate in filter(None, implicit):
        try:
            resolved = candidate.expanduser().resolve()
        except OSError:
            continue
        if resolved not in roots:
            roots.append(resolved)
    knowledge_cfg = common.read_config("knowledge").get("roots", {})
    if isinstance(knowledge_cfg, dict):
        home_dir = common.home()
        for spec in knowledge_cfg.values():
            if (isinstance(spec, dict) and isinstance(spec.get("path"), str) and spec["path"].strip()
                    and (not shared_only or spec.get("visibility") == "shared")):
                try:
                    resolved = (home_dir / Path(spec["path"]).expanduser()).resolve()
                except OSError:
                    continue
                if resolved not in roots:
                    roots.append(resolved)
    extra = os.environ.get("WAYSLATE_MCP_ALLOWED_ROOTS", "").strip()
    if extra:
        for item in extra.split(os.pathsep):
            item = item.strip()
            if not item:
                continue
            try:
                resolved = Path(item).expanduser().resolve()
            except OSError:
                continue
            if resolved not in roots:
                roots.append(resolved)
    return roots


def resolve_allowed_path(raw_path: str) -> Path | None:
    try:
        candidate = Path(raw_path).expanduser().resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    if any(candidate.is_relative_to(root) for root in allowed_path_roots()):
        return candidate if not _policy.shared_only or is_shared(candidate) else None
    return None


def resolve_workspace(raw_path: str) -> Path | None:
    """Resolve a repository argument to the directory the tools will really read.

    A code repository can point to a companion context elsewhere, so a shared-only
    server checks that directory as well.
    """
    resolved = resolve_allowed_path(raw_path)
    if resolved is None:
        return None
    try:
        target = common.workspace_root(resolved)
    except (OSError, ValueError):
        if _policy.shared_only:
            return None  # the error would name a private path
        raise
    return target if target == resolved else resolve_allowed_path(str(target))


# ---- What a --shared-only server may show of a file ----

def owner_root(path: Path, sources):
    """The most specific knowledge root that holds this path."""
    return max((root for root in sources if path.is_relative_to(root.path)),
               key=lambda root: len(root.path.parts), default=None)


def _has_dangling_link(path: Path) -> bool:
    """True when ``path`` or any ancestor is a symlink/junction whose target is missing."""
    return any(common.is_link(part) and not part.exists() for part in (path, *path.parents))


def configured_sources():
    """Configured knowledge roots, or none when no Wayslate home exists yet.

    Any dangling symlink on or above the home path, and under ``--shared-only`` an
    explicit WAYSLATE_HOME that does not exist, fails closed instead of returning [].
    """
    chosen = os.environ.get("WAYSLATE_HOME")
    raw_home = Path(chosen).expanduser() if chosen else Path("~/.wayslate").expanduser()
    anchored = raw_home if raw_home.is_absolute() else Path.cwd() / raw_home
    if _has_dangling_link(anchored):
        raise FileNotFoundError(f"Wayslate home link target is missing: {anchored}")
    if not anchored.exists():
        if chosen and _policy.shared_only:
            raise FileNotFoundError(f"WAYSLATE_HOME does not exist: {anchored}")
        return []
    from . import index

    return index.sources()


def is_shared(candidate: Path) -> bool:
    """Apply the retrieval boundary to a direct file or directory read."""
    sources = configured_sources()
    private = [root.path for root in sources if root.visibility != "shared"]
    # A directory that contains private material cannot be checked as a whole.
    if any(path.is_relative_to(candidate) for path in private):
        return False
    owner = owner_root(candidate, sources)
    if owner is None:
        return True  # the kit, or a directory the operator listed explicitly
    if owner.visibility != "shared":
        return False
    relative = candidate.relative_to(owner.path)
    if any(part.startswith(".") for part in relative.parts):
        return False
    text = relative.as_posix()
    if candidate.is_file():
        from modules.knowledge.store import DEFAULT_EXCLUDED_DIRS

        return (owner.accepts(text) and DEFAULT_EXCLUDED_DIRS.isdisjoint(relative.parts[:-1])
                and not owner.withholds_file(candidate))
    return not relative.parts or not (owner.excluded(text) or owner.omits(text))


def shareable_text(path: Path, texts: list[str], lines: tuple[int, int] | None = None) -> bool:
    """Apply the index's text screening to a direct read from a ``--shared-only`` server."""
    from modules.knowledge.query import visibility
    from modules.knowledge.secrets import has_secret, overlaps, private_key_ranges

    sources = configured_sources()
    owner = owner_root(path, sources)
    if owner is None and path.is_relative_to(common.kit_root()):
        return True  # published with Wayslate itself
    if any(has_secret(text) for text in texts):
        return False
    keys = private_key_ranges(path.read_text(encoding="utf-8", errors="replace").splitlines())
    if keys and (lines is None or overlaps(keys, *lines)):
        return False
    if owner is None:
        return True  # a directory the operator listed explicitly
    visible = visibility(sources, None)
    relative = path.relative_to(owner.path).as_posix()
    return all(visible(owner.name, relative, text) for text in texts)


def slice_is_shareable(path: Path, report: dict) -> bool:
    """Screen everything that one report of ``context_slice.evaluate`` would show."""
    def strings(value, key=""):
        if isinstance(value, str) and key != "file" and not key.endswith("sha256"):
            yield value
        elif isinstance(value, dict):
            for name, item in value.items():
                yield from strings(item, name)
        elif isinstance(value, list):
            for item in value:
                yield from strings(item, key)

    parts = report.get("sections") or ([report] if "content" in report else [])
    if not parts:
        return shareable_text(path, list(strings(report)), (0, 0))  # headings or an error, never file text
    return all(shareable_text(path, list(strings(part)), (part["start_line"], part["end_line"])) for part in parts)
