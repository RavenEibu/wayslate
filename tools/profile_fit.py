"""Does the workspace's first read fit the model's window? Advice only: Wayslate never infers the model.

The person declares the window, in tokens, in the workspace's CONTEXT.toml or in the home's config/model.toml:

    [model]
    context_tokens = 8192

The files an assistant reads on entry should take at most a quarter of that window, so there is room to work.
This measures size. It says nothing about how well a model follows what it reads.
"""
from __future__ import annotations

import os
import tomllib
from pathlib import Path

# profile -> files read on entry. The sizes the profiles promise are in core/README.md and the docs.
ENTRY = {"lite": ("AI_BOOTSTRAP.md", "CONTEXT.toml", "CONTEXT.md", "RULES.md"),
         "full": ("AI_BOOTSTRAP.md", "CONTEXT.toml", "RULES.md", "context.md", "CONTEXT.md")}
# A Full workspace also reads the person's rules. The Lite bootstrap carries its own short copy of the core rules.
HOME_ENTRY = {"lite": (), "full": ("rules/core.md", "rules/user.md")}
NOTE = "This is size, not how capable the model is, and what MCP tools or `wayslate ask` add comes on top"
SHARE = 0.25
BYTES_PER_TOKEN = 3  # a cautious figure for mixed prose, code and non-English text


def _toml(path: Path) -> dict:
    try:
        return tomllib.loads(path.read_bytes().decode("utf-8-sig"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError, RecursionError):
        return {}


def _home(home: Path | None) -> Path:
    return home or Path(os.environ.get("WAYSLATE_HOME") or "~/.wayslate").expanduser()


def declared_window(root: Path, home: Path | None = None) -> int | None:
    for table in (_toml(root / "CONTEXT.toml").get("model"), _toml(_home(home) / "config" / "model.toml").get("model")):
        value = table.get("context_tokens") if isinstance(table, dict) else None
        if type(value) is int and value > 0:
            return value
    return None


def entry_tokens(root: Path, profile: str, home: Path | None = None) -> tuple[int, list[str]]:
    files = {name: root / name for name in ENTRY[profile]}
    files.update((name, _home(home) / name) for name in HOME_ENTRY[profile])
    sizes, seen = {}, set()
    for name, path in files.items():
        if path.is_file():
            stat = path.stat()
            if (stat.st_dev, stat.st_ino) not in seen:  # context.md and CONTEXT.md are one file on macOS and Windows
                seen.add((stat.st_dev, stat.st_ino))
                sizes[name] = stat.st_size
    return -(-sum(sizes.values()) // BYTES_PER_TOKEN), sorted(sizes)


def assess(root: Path, home: Path | None = None) -> list[dict]:
    """Return findings: PROFILE_FIT (INFO) when it fits, PROFILE_TOO_LARGE (WARN) when it does not."""
    root = Path(root)
    window = declared_window(root, home)
    if window is None or not (root / "CONTEXT.toml").is_file():
        return []
    profile = "lite" if _toml(root / "CONTEXT.toml").get("profile") == "lite" else "full"
    tokens, names = entry_tokens(root, profile, home)
    limit = int(window * SHARE)
    base = {"category": "profile", "path": "CONTEXT.toml", "evidence": f"{tokens} tokens in {', '.join(names) or 'no files'}"}
    if tokens <= limit:
        return [{**base, "id": "PROFILE_FIT", "severity": "INFO",
                 "message": f"The {profile} profile fits a {window}-token window ({tokens} of {limit} tokens). {NOTE}"}]
    advice = ("trim RULES.md and CONTEXT.md, or use a larger window" if profile == "lite"
              else "trim RULES.md and context.md, or create a new Lite folder with "
                   "`wayslate start NEW_DIR --profile lite` and copy what you need (a Full folder cannot become Lite)")
    return [{**base, "id": "PROFILE_TOO_LARGE", "severity": "WARN",
             "message": f"The {profile} profile reads {tokens} tokens on entry; a {window}-token window allows {limit}. "
                        f"Try: {advice}. {NOTE}"}]
