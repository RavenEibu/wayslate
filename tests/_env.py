"""Temporary user profiles for Wayslate tests. Never inherit provider settings."""
import atexit
import errno
import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

_PRESET_ZIPAPP: str = os.environ.get("WAYSLATE_TEST_ZIPAPP", "").strip()
_ZIPAPP_PATH: Path | None = None
_ZIPAPP_LOCK = threading.Lock()


def shared_zipapp() -> Path:
    """Return a pre-built wayslate.pyz (read-only), building it at most once per run.

    Reuses WAYSLATE_TEST_ZIPAPP when provided by a parallel test runner (captured at
    import time so tests that clear os.environ still reuse it); otherwise builds once
    per Python process and removes the temporary folder at exit. Callers that mutate,
    truncate, move, or need a custom destination path should call cached_zipapp(output).
    """
    global _ZIPAPP_PATH
    preset = os.environ.get("WAYSLATE_TEST_ZIPAPP", _PRESET_ZIPAPP).strip()
    if preset:
        candidate = Path(preset)
        if candidate.is_file():
            return candidate.resolve()
    with _ZIPAPP_LOCK:
        if _ZIPAPP_PATH is None or not _ZIPAPP_PATH.is_file():
            tools = str(Path(__file__).resolve().parent.parent / "tools")
            if tools not in sys.path:
                sys.path.insert(0, tools)
            import build_zipapp  # noqa: PLC0415

            folder = Path(tempfile.mkdtemp(prefix="wayslate-test-zipapp-"))
            atexit.register(shutil.rmtree, folder, True)
            _ZIPAPP_PATH = build_zipapp.build_zipapp(folder / "wayslate.pyz")
        return _ZIPAPP_PATH


def cached_zipapp(output: Path) -> Path:
    """Copy the shared wayslate.pyz to output so each test gets an isolated mutable file."""
    dest = Path(output).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(shared_zipapp(), dest)
    return dest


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
        # A commit can start maintenance in the background, which leaves its lock in .git while a test compares that folder.
        GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="gc.auto", GIT_CONFIG_VALUE_0="0",
        GIT_CONFIG_KEY_1="maintenance.auto", GIT_CONFIG_VALUE_1="false",
    )
    return env
