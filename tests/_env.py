"""Temporary user profiles for Wayslate tests. Never inherit provider settings."""
import errno
import os
import sys
import tempfile
import time
from pathlib import Path


class TemporaryWorkspace(tempfile.TemporaryDirectory):
    """Retry only a transient macOS ENOTEMPTY while tearing down a seeded test home."""

    def cleanup(self):
        for delay in (0.05, 0.1, 0.2, None):
            try:
                return super().cleanup()
            except OSError as error:
                if sys.platform != "darwin" or error.errno != errno.ENOTEMPTY or delay is None:
                    raise
                time.sleep(delay)


def isolated_env(tmp_path, *, wayslate_home=None, enable_providers=()):
    base = Path(tmp_path).resolve()
    account = base / "account"
    account.mkdir(parents=True, exist_ok=True)
    home = Path(wayslate_home).resolve() if wayslate_home else base / "home"
    if not home.is_relative_to(base):
        raise ValueError("test home must be inside the temporary directory")
    config = home / "config" / "providers.toml"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text("".join(
        f"[providers.{name}]\nenabled = {str(name in enable_providers).lower()}\n"
        for name in ("claude", "codex", "gemini")
    ), encoding="utf-8")

    keep = ("PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT")
    env = {key: os.environ[key] for key in keep if key in os.environ}
    env.update(
        HOME=str(account), USERPROFILE=str(account), CODEX_HOME=str(account / "codex"),
        USER="sam", USERNAME="sam", WAYSLATE_HOME=str(home), WAYSLATE_HUMAN="sam",
        APPDATA=str(account / "AppData/Roaming"), LOCALAPPDATA=str(account / "AppData/Local"),
        XDG_CONFIG_HOME=str(account / ".config"), XDG_CACHE_HOME=str(account / ".cache"),
        XDG_DATA_HOME=str(account / ".local/share"),
        TMPDIR=str(base), TEMP=str(base), TMP=str(base),
        PYTHONUTF8="1", PYTHONNOUSERSITE="1",
        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
        GIT_AUTHOR_NAME="Wayslate Test", GIT_AUTHOR_EMAIL="test@example.invalid",
        GIT_COMMITTER_NAME="Wayslate Test", GIT_COMMITTER_EMAIL="test@example.invalid",
    )
    return env
