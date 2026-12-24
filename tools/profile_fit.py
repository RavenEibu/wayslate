"""Does the workspace's first read fit the model's window? Advice only: Wayslate never infers the model.

The person declares the window, in tokens, in the workspace's CONTEXT.toml or in the home's config/model.toml:

    [model]
    context_tokens = 8192

The files an assistant reads on entry should take at most a quarter of that window, so there is room to work.
"""
from __future__ import annotations

import os
import tomllib
from pathlib import Path

# profile -> files read on entry. The sizes the profiles promise are in core/README.md and the docs.
ENTRY = {"lite": ("AI_BOOTSTRAP.md", "CONTEXT.md", "RULES.md"),
         "full": ("AI_BOOTSTRAP.md", "RULES.md", "context.md", "CONTEXT.md")}
SHARE = 0.25
BYTES_PER_TOKEN = 3  # a cautious figure for mixed prose, code and non-English text


def _toml(path: Path) -> dict:
    try:
        return tomllib.loads(path.read_bytes().decode("utf-8-sig"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return {}


def declared_window(root: Path, home: Path | None = None) -> int | None:
    home = home or Path(os.environ.get("WAYSLATE_HOME") or "~/.wayslate").expanduser()
    for table in (_toml(root / "CONTEXT.toml").get("model"), _toml(home / "config" / "model.toml").get("model")):
        value = table.get("context_tokens") if isinstance(table, dict) else None
        if type(value) is int and value > 0:
            return value
    return None


def entry_tokens(root: Path, profile: str) -> tuple[int, list[str]]:
    sizes = {name: (root / name).stat().st_size for name in ENTRY[profile] if (root / name).is_file()}
    return -(-sum(sizes.values()) // BYTES_PER_TOKEN), sorted(sizes)


def assess(root: Path, home: Path | None = None) -> list[dict]:
    """Return findings: PROFILE_FIT (INFO) when it fits, PROFILE_TOO_LARGE (WARN) when it does not."""
    root = Path(root)
    window = declared_window(root, home)
    if window is None or not (root / "CONTEXT.toml").is_file():
        return []
    profile = "lite" if _toml(root / "CONTEXT.toml").get("profile") == "lite" else "full"
    tokens, names = entry_tokens(root, profile)
    limit = int(window * SHARE)
    base = {"category": "profile", "path": "CONTEXT.toml", "evidence": f"{tokens} tokens in {', '.join(names) or 'no files'}"}
    if tokens <= limit:
        return [{**base, "id": "PROFILE_FIT", "severity": "INFO",
                 "message": f"The {profile} profile fits a {window}-token window ({tokens} of {limit} tokens)"}]
    advice = ("trim RULES.md and CONTEXT.md, or use a larger window" if profile == "lite"
              else "trim RULES.md and context.md, or create a new Lite folder with "
                   "`wayslate start NEW_DIR --profile lite` and copy what you need (a Full folder cannot become Lite)")
    return [{**base, "id": "PROFILE_TOO_LARGE", "severity": "WARN",
             "message": f"The {profile} profile reads {tokens} tokens on entry; a {window}-token window allows {limit}. "
                        f"Try: {advice}"}]
