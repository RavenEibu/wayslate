"""Paths, configuration, and filesystem utilities shared by the commands."""
import errno
import getpass
import hashlib
import json
import os
import re
import shutil
import site
import stat
import subprocess
import sys
import sysconfig
import tempfile
import time
import tomllib
import unicodedata
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import hook_clients
from .hook_clients import LEGACY_ALIASES, antigravity_legacy_skills, canonical  # noqa: F401


_ZIPAPP_KIT_CACHE: Path | None = None

TEAM_MODE = "GIT_REVIEWED_TEAM"  # the mode in which shared rules need review

# Git exports these to hooks and `rebase --exec` commands, where they override `git -C <root>`.
GIT_LOCATION_VARS = frozenset({
    "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_PREFIX", "GIT_QUARANTINE_PATH",
    "GIT_SUPER_PREFIX",
})


def clean_git_env():
    """Return the environment without the variables that redirect Git to another repository."""
    return {key: value for key, value in os.environ.items() if key.upper() not in GIT_LOCATION_VARS}


def git_alternate_object_dir(folder: str) -> str:
    """One directory for GIT_ALTERNATE_OBJECT_DIRECTORIES, which Git splits on os.pathsep."""
    if os.pathsep not in folder and '"' not in folder:
        return folder
    return '"' + folder.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _git_dir(*location, env=None):
    """The Git folder of one worktree, or None. Each linked worktree has its own."""
    found = subprocess.run(["git", *location, "rev-parse", "--absolute-git-dir"], capture_output=True,
                           stdin=subprocess.DEVNULL, env=env)
    return None if found.returncode else Path(os.fsdecode(found.stdout.rstrip(b"\r\n"))).resolve()


def staged_git_env(root):
    """clean_git_env() for a hook that reads what is being committed in `root`.

    `git commit FILE` and `git commit -a` prepare that in an index of their own, which only GIT_INDEX_FILE names. Without
    it, a check would read the usual index and approve something else than what is committed. That index belongs to one
    worktree. For any other, also one of the same repository, it would hide what is staged there.
    """
    env = clean_git_env()
    index = os.environ.get("GIT_INDEX_FILE")
    if index:
        asked = _git_dir("-C", str(root), env=env)
        if asked and asked in (_git_dir(), Path(index).resolve().parent):
            env["GIT_INDEX_FILE"] = index
    return env


def _login():
    try:
        return getpass.getuser()
    except (ImportError, KeyError, OSError):
        # Minimal containers can run under a user ID that has no passwd entry.
        return os.environ.get("USER") or (f"uid-{os.getuid()}" if hasattr(os, "getuid") else "user")


def _is_owned_by_current_user(path: Path) -> bool:
    if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
        return False
    if os.name == "nt":
        return True
    try:
        return path.lstat().st_uid == os.getuid()
    except OSError:
        return False


def _zipapp_cache_root() -> Path:
    xdg = os.environ.get("XDG_CACHE_HOME", "").strip()
    if xdg:
        base = Path(xdg).expanduser()
    elif os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA", "").strip()
        base = Path(local_app) if local_app else Path.home() / ".cache"
    else:
        base = Path.home() / ".cache"
    candidate = base / "wayslate-zipapp"
    try:
        candidate.mkdir(mode=0o700, parents=True, exist_ok=True)
        if _is_owned_by_current_user(candidate):
            if os.name != "nt":
                os.chmod(candidate, 0o700)
            return candidate
    except OSError:
        pass
    uid_tag = str(os.getuid()) if hasattr(os, "getuid") else re.sub(r"[^A-Za-z0-9_-]", "_", _login())
    fallback = Path(tempfile.gettempdir()) / f"wayslate-zipapp-{uid_tag}"
    fallback.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not _is_owned_by_current_user(fallback):
        return Path(tempfile.mkdtemp(prefix="wayslate-zipapp-"))
    if os.name != "nt":
        os.chmod(fallback, 0o700)
    return fallback


def _archive():
    return next((p for p in Path(__file__).parents if p.is_file() and zipfile.is_zipfile(p)), None)


def _verified_extracted_kit(dest: Path, archive_digest: str) -> bool:
    archive = _archive()
    if not archive or not dest.is_dir() or not _is_owned_by_current_user(dest):
        return False
    try:
        if os.name != "nt" and dest.stat().st_mode & 0o077:
            return False
        files = set()
        for item in dest.rglob("*"):
            if not _is_owned_by_current_user(item) or getattr(item, "is_junction", lambda: False)():
                return False
            if not item.is_dir():
                if not item.is_file():
                    return False
                files.add(item.relative_to(dest).as_posix())
        if (dest / ".extracted").read_text(encoding="utf-8").strip() != archive_digest:
            return False
        prefix = "share/wayslate/"
        with zipfile.ZipFile(archive) as bundle:
            expected = {name[len(prefix):] for name in bundle.namelist()
                        if name.startswith(prefix) and not name.endswith("/")}
            return (files == expected | {".extracted"} and "core/CORE_RULES.md" in expected
                    and all((dest / name).read_bytes() == bundle.read(prefix + name) for name in expected))
    except (OSError, UnicodeError):
        return False


def _extract_zipapp_kit() -> Path | None:
    """If running from a single-file .pyz zipapp, safely extract bundled share/wayslate once."""
    global _ZIPAPP_KIT_CACHE
    if _ZIPAPP_KIT_CACHE is not None and (_ZIPAPP_KIT_CACHE / "core" / "CORE_RULES.md").is_file():
        return _ZIPAPP_KIT_CACHE
    archive = _archive()
    if archive is None:
        return None
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    cache_root = _zipapp_cache_root()
    with locked(cache_root / f"kit-{digest}.lock"):
        return _extract_locked(archive, digest, cache_root)


def _extract_locked(archive, digest, cache_root):
    global _ZIPAPP_KIT_CACHE
    dest = cache_root / f"kit-{digest}"
    if not _verified_extracted_kit(dest, digest):
        prefix = "share/wayslate/"
        stage = Path(tempfile.mkdtemp(dir=cache_root, prefix=f".tmp-kit-{digest}-"))
        try:
            if os.name != "nt":
                os.chmod(stage, 0o700)
            stage_resolved = stage.resolve()
            with zipfile.ZipFile(archive, "r") as zf:
                for info in zf.infolist():
                    if info.is_dir() or not info.filename.startswith(prefix):
                        continue
                    rel = info.filename[len(prefix):]
                    target = (stage_resolved / rel).resolve()
                    if not target.is_relative_to(stage_resolved):
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(zf.read(info.filename))
            core = stage / "core" / "CORE_RULES.md"
            if not core.is_file():
                shutil.rmtree(stage, ignore_errors=True)
                return None
            (stage / ".extracted").write_text(f"{digest}\n", encoding="utf-8")
            if dest.exists() or dest.is_symlink():
                if _verified_extracted_kit(dest, digest):
                    shutil.rmtree(stage, ignore_errors=True)
                elif dest.is_dir() and _is_owned_by_current_user(dest):
                    shutil.rmtree(dest, ignore_errors=True)
                    stage.rename(dest)
                else:
                    # Pre-planted untrusted directory: keep using our private stage instead.
                    _ZIPAPP_KIT_CACHE = stage
                    return stage
            else:
                try:
                    stage.rename(dest)
                except OSError:
                    if _verified_extracted_kit(dest, digest):
                        shutil.rmtree(stage, ignore_errors=True)
                    else:
                        _ZIPAPP_KIT_CACHE = stage
                        return stage
        except Exception:
            shutil.rmtree(stage, ignore_errors=True)
            raise
    if _verified_extracted_kit(dest, digest):
        _ZIPAPP_KIT_CACHE = dest
        return dest
    return None


def tools_dir() -> Path:
    """Return the directory containing Wayslate's bundled standalone tool scripts."""
    return bundled_root() / "tools"


def kit_root():
    """An asset override must never select executable validators."""
    env = os.environ.get("WAYSLATE_KIT")
    return Path(env).expanduser().resolve() if env else bundled_root()


def bundled_root():
    zipped = _extract_zipapp_kit()
    if zipped is not None:
        return zipped
    checkout = Path(__file__).resolve().parents[2]
    if (checkout / "core" / "CORE_RULES.md").is_file():
        return checkout
    for prefix in _install_prefixes():
        installed = prefix / "share" / "wayslate"
        if (installed / "core" / "CORE_RULES.md").is_file():
            return installed
    return checkout


def _install_prefixes():
    """List the prefixes an installer may have used, starting with the one that holds this package."""
    # <prefix>/lib/pythonX.Y/site-packages/wayslate: covers `--prefix`, `--user`, and `--target`.
    prefixes = [*Path(__file__).resolve().parents[1:5]]
    # System pip on Debian and Ubuntu installs into /usr/local while sys.prefix stays /usr.
    prefixes += [Path(base) for base in (sysconfig.get_path("data"), sys.prefix, getattr(site, "USER_BASE", None))
                 if base]
    return prefixes


def default_home():
    """The home of somebody who never chose another folder."""
    return Path("~/.wayslate").expanduser().resolve()


def home():
    chosen = os.environ.get("WAYSLATE_HOME")
    return Path(chosen).expanduser().resolve() if chosen else default_home()


def require_home():
    """Stop when nothing was set up on this machine. Opening the index would find nothing in an empty home.

    The folder alone says little: `journal on` and `hooks install` create it for themselves.
    """
    root = home()
    if not any((root / name).is_file() for name in ("rules/core.md", "config/knowledge.toml", ".wayslate-state/index.sqlite")):
        absent = os.environ.get("WAYSLATE_HOME") and not root.is_dir()
        named = "WAYSLATE_HOME names a folder that does not exist. " if absent else ""
        raise ValueError(f"there is no Wayslate home on this machine yet. {named}Run `wayslate start .` in your project first")


def human():
    return os.environ.get("WAYSLATE_HUMAN") or os.environ.get("AGENT_HUMAN") or _login()


def author():
    normalized = unicodedata.normalize("NFC", human().strip())
    # Combining marks carry the vowels of many scripts, and \w does not match them.
    cleaned = "".join(ch if re.match(r"[\w.-]", ch) or unicodedata.category(ch).startswith("M") else "_"
                      for ch in normalized)[:32]
    return cleaned if any(ch.isalnum() for ch in cleaned) else "user"


def read_toml(path):
    """Parse a TOML file. Some Windows editors start it with a byte order mark, which TOML does not allow."""
    try:
        return tomllib.loads(path.read_bytes().decode("utf-8-sig"))
    except RecursionError as exc:
        raise ValueError(f"{path.name}: TOML is nested too deeply") from exc


def edit_text(path, change):
    """Rewrite a text file through ``change(text)``, which sees "\\n" line endings and no byte order mark.

    Both are put back as they were, and so is the mode. A linked file is changed at its source. A file that
    mixes line endings is passed as it is.
    """
    target = path.resolve()  # dotfile managers link configuration files
    if not os.access(target, os.W_OK):
        raise PermissionError(f"{target} is not writable")
    data = target.read_bytes()
    bom = data[:3] if data.startswith(b"\xef\xbb\xbf") else b""
    text = data[len(bom):].decode("utf-8")
    crlf = "\r\n" in text and text.count("\r\n") == text.count("\n")
    if crlf:
        text = text.replace("\r\n", "\n")
    updated = change(text)
    if crlf:
        updated = updated.replace("\n", "\r\n")
    atomic_write(target, bom + updated.encode("utf-8"), mode=stat.S_IMODE(target.stat().st_mode))


def read_config(name):
    path = home() / "config" / f"{name}.toml"
    try:
        return read_toml(path)
    except FileNotFoundError:
        if any(is_link(part) and not part.exists() for part in (path, path.parent)):
            raise
        return {}


@dataclass(frozen=True)
class Provider:
    skills_dir: Path | None  # None: this client only gets the rules
    session_log_dirs: tuple[Path, ...] = ()
    rules_file: Path | None = None


def _profiles():
    """Built-in clients with a skills folder as {name: (installed, defaults)}. No client is preferred over another."""
    return {name: (hook_clients.INSTALLED[name](), Provider(*profile())) for name, profile in hook_clients.PROFILES.items()}


def _provider_settings(overrides, installed):
    """Validate the [providers] tables and expand legacy aliases into the clients they stood for."""
    if not isinstance(overrides, dict) or not all(isinstance(item, dict) for item in overrides.values()):
        raise ValueError("config/providers.toml requires [providers.<name>] tables")
    # A table with its own folder was always a client of its own, whatever its name.
    settings = {name: dict(item) for name, item in overrides.items()
                if name not in LEGACY_ALIASES and (canonical(name) == name or "skills_dir" in item)}
    for name, item in overrides.items():
        if name not in settings and name not in LEGACY_ALIASES:  # another name of a client, such as the one in `mcp`
            settings[canonical(name)] = {**item, **settings.get(canonical(name), {})}
    for alias, names in LEGACY_ALIASES.items():
        if alias not in overrides:
            continue
        shared = overrides[alias]
        present = [name for name in names if name in installed] or names
        for name in names:
            own = settings.get(name)
            if shared.get("enabled", True) is False:
                # An opt-out covers both clients unless one of them is explicitly enabled.
                if own is None or own.get("enabled") is not True:
                    settings[name] = {**(own or {}), "enabled": False}
            elif own is not None or name in present:
                settings[name] = {**shared, **(own or {})}
    return settings


def resolve_providers(root, overrides, *, disabled=False):
    """Return the installed or explicitly configured clients for a Wayslate home.

    With ``disabled``, return only the clients the configuration turned off, so their links can be cleaned up.
    """
    profiles = _profiles()
    installed = {name for name, (found, _) in profiles.items() if found}
    settings = _provider_settings(overrides, installed)
    configured = {}
    for name in dict.fromkeys([*profiles, *settings]):
        if name not in settings and name not in installed:
            continue
        own = settings.get(name, {})
        if (own.get("enabled", True) is False) != disabled:
            continue
        if disabled and name not in profiles and "skills_dir" not in own:
            continue  # nothing says where a custom client kept its skills
        default = profiles[name][1] if name in profiles else None
        directory = own.get("skills_dir", default.skills_dir if default else None)
        logs = own.get("session_log_dirs", default.session_log_dirs if default else ())
        rules = own.get("rules_file", default.rules_file if default else None)
        if directory is None and name not in profiles and rules is None:
            raise ValueError(f"provider {name} requires a skills_dir or a rules_file")
        if directory is not None and (not isinstance(directory, (str, Path)) or not directory):
            raise ValueError(f"provider {name} requires a path in skills_dir")
        if not isinstance(logs, (list, tuple)):
            raise ValueError(f"provider {name} requires a list of session_log_dirs")
        if rules is not None and (not isinstance(rules, (str, Path)) or not rules):
            raise ValueError(f"provider {name} requires a path in rules_file")
        configured[name] = Provider(
            expand_path(directory, root) if directory is not None else None, tuple(expand_path(path, root) for path in logs),
            expand_path(rules, root) if rules is not None else None)
    return configured


def _provider_overrides():
    return read_config("providers").get("providers", {})


def providers():
    return resolve_providers(home(), _provider_overrides())


def disabled_providers():
    return resolve_providers(home(), _provider_overrides(), disabled=True)


def installed_clients():
    """Built-in clients found on this machine, whatever the configuration says. Not all of them have a skills folder."""
    return {name for name, found in hook_clients.INSTALLED.items() if found()}


def provider_disabled(name):
    """Whether the configuration opts this client out, directly or through a legacy alias."""
    return _provider_settings(_provider_overrides(), ()).get(canonical(name), {}).get("enabled", True) is False


def expand_path(value, root=None):
    if not isinstance(value, (str, Path)):
        raise ValueError("provider paths must be strings")
    path = Path(os.path.expandvars(str(value))).expanduser()
    return path if path.is_absolute() else (root or home()) / path


def git(root, *args, check=True, input=None, env=None):
    """Run Git in root. An explicit env is used as given, so build it from clean_git_env()."""
    return subprocess.run(
        ["git", "--literal-pathspecs", "-C", str(root), *args],
        capture_output=True, check=check, input=input,
        stdin=None if input is not None else subprocess.DEVNULL,
        env=clean_git_env() if env is None else env,
    )


def git_paths(root, *args, paths, check=True):
    """Run a pathspec-aware Git command without hitting the platform's argument limit."""
    return git(root, *args, "--pathspec-from-file=-", "--pathspec-file-nul", check=check,
               input=b"\0".join(os.fsencode(path) for path in paths))


def git_root(directory):
    try:
        result = git(directory, "rev-parse", "--show-toplevel", check=False)
    except FileNotFoundError:
        return None
    if result.returncode == 0:
        return Path(os.fsdecode(result.stdout.rstrip(b"\r\n"))).resolve()
    return None


def commit(root, message, *paths):
    """Commit the given paths only (other staged work stays staged), or the whole index without paths."""
    identity = []
    for field, fallback in (("name", "Wayslate"), ("email", "wayslate@localhost")):
        key = f"user.{field}"
        if git(root, "config", "--get", key, check=False).returncode:
            identity.extend(("-c", f"{key}={fallback}"))
    command = (*identity, "commit", "-q", "-m", message)
    if paths:
        git_paths(root, *command, paths=paths)
    else:
        git(root, *command)


def failure_reason(error, limit=300):
    """Why a Git step failed, on one line: what Git or a hook wrote, or else the error itself."""
    said = (getattr(error, "stderr", None) or b"").decode("utf-8", errors="replace").split()
    if not said:
        said = (f"git exited with status {error.returncode}" if isinstance(error, subprocess.CalledProcessError)
                else getattr(error, "strerror", None) or str(error)).split()
    line = "".join(char for char in " ".join(said) if char.isprintable())
    return line if len(line) <= limit else line[:limit].rstrip() + "..."


def is_link(path):
    """Whether the path itself is a symbolic link or a Windows junction."""
    return path.is_symlink() or getattr(path, "is_junction", lambda: False)()


def file_mode(path):
    """The permissions a replaced file keeps, or the ones a new file normally gets."""
    if path.exists():
        return stat.S_IMODE(path.stat().st_mode)
    mask = os.umask(0)
    os.umask(mask)
    return 0o666 & ~mask


def replace_text_file(path, contents):
    """Replace a user-visible file atomically, keeping its mode and never replacing a link."""
    if is_link(path):
        raise ValueError(f"refusing to replace a symbolic link: {path}")
    atomic_write(path, contents, mode=file_mode(path))


def atomic_write(path, contents, mode=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(contents)
            stream.close()
            if mode is not None:
                os.chmod(temporary, mode)
            for attempt in range(25):
                try:
                    temporary.replace(path)
                    break
                except PermissionError:
                    if os.name != "nt" or attempt == 24:
                        raise
                    time.sleep(min(0.01 * (attempt + 1), 0.05))
        finally:
            stream.close()
            temporary.unlink(missing_ok=True)


_LOCK_CONTENTION = frozenset(
    getattr(errno, name) for name in ("EACCES", "EAGAIN", "EWOULDBLOCK", "EDEADLK") if hasattr(errno, name)
)


@contextmanager
def locked(path, wait=None, mode=None):
    """Hold a process lock whose operating system releases it on exit."""
    path.parent.mkdir(parents=True, exist_ok=True)
    opener = (lambda name, flags: os.open(name, flags, mode)) if mode is not None else None
    with open(path, "a+b", opener=opener) as stream:
        fd = stream.fileno()
        if os.name == "nt":
            import msvcrt

            mode = msvcrt.LK_LOCK if wait is None else msvcrt.LK_NBLCK

            def acquire():
                stream.seek(0)
                msvcrt.locking(fd, mode, 1)
        else:
            import fcntl

            mode = fcntl.LOCK_EX if wait is None else fcntl.LOCK_EX | fcntl.LOCK_NB

            def acquire():
                fcntl.flock(fd, mode)

        if wait is None:
            acquire()
        else:
            deadline = time.monotonic() + max(0.0, float(wait))
            while True:
                try:
                    acquire()
                    break
                except OSError as exc:
                    if not isinstance(exc, (BlockingIOError, PermissionError)) and exc.errno not in _LOCK_CONTENTION:
                        raise
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError(f"timed out waiting for lock: {path}") from exc
                    time.sleep(min(0.02, remaining))
        yield


def json_layout(text):
    """Return (indent, trailing newline) of a JSON file, or None when it is not in standard layout."""
    data = json.loads(text)
    match = re.search(r"^([ \t]+)\S", text, re.M)
    indent = match.group(1) if match else "  "
    if indent.strip():
        return None
    unit = "\t" if "\t" in indent else len(indent) if len(set(indent)) == 1 else None
    if unit is None:
        return None
    newline = text.endswith("\n")
    canonical = json.dumps(data, indent=unit, ensure_ascii=False) + ("\n" if newline else "")
    return (unit, newline) if canonical == text else None


def json_text(data, style):
    """A JSON file in the layout that `json_layout` found."""
    unit, newline = style
    return json.dumps(data, indent=unit, ensure_ascii=False) + ("\n" if newline else "")


def positive_int(value):
    number = int(value)
    if number <= 0:
        raise ValueError("expected a positive integer")
    return number


@contextmanager
def staged_replacement(destination):
    """Build a replacement before moving the original out of the way."""
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        staged = Path(folder) / "new"
        yield staged
        backup = Path(folder) / "old"
        destination.rename(backup)
        try:
            staged.rename(destination)
        except OSError:
            backup.rename(destination)
            raise


def workspace_entries(root: Path, *, creating=False) -> dict[str, str]:
    """Preserve directory spelling, even on case-insensitive filesystems."""
    if not root.is_dir():
        return {}
    names = {p.name for p in root.iterdir()}
    tracked = set()
    try:
        result = git(root, "-c", "core.fsmonitor=false", "ls-files", "-z", "--", ".", check=False)
        if not result.returncode:
            tracked = {os.fsdecode(p.partition(b"/")[0]) for p in result.stdout.split(b"\0") if p}
    except FileNotFoundError:
        pass
    groups = {}
    for name in names | tracked:
        key = name.casefold()
        if key in {"context.md", "rules.md", "skills", "proposals", "tasks", "skills.md", "proposals.md"}:
            groups.setdefault(key, set()).add(name)
    for variants in groups.values():
        if len(variants) > 1:
            raise ValueError("WORKSPACE_AMBIGUOUS: keep one spelling in the directory and Git index: "
                             + ", ".join(sorted(variants)))
    if creating:
        for name in tracked - names:
            if name.casefold() in {"context.md", "rules.md"}:
                raise ValueError(f"{name} is missing from the working tree; restore it or stage its deletion first")
    return {name.casefold(): name for name in names}


def workspace_profile(root: Path) -> str | None:
    """Return "lite" or "full" for a registered workspace, or None when no readable CONTEXT.toml describes one."""
    if not own_workspace(root):
        return None
    try:
        data = read_toml(root / "CONTEXT.toml")
    except (OSError, ValueError):
        return None
    return "lite" if data.get("profile") == "lite" else "full"


def is_portable(root: Path) -> bool:
    if not root.is_dir():
        return False
    names = {p.name for p in root.iterdir()}
    return (not own_workspace(root) and "AI_BOOTSTRAP.md" in names
            and (root / "AI_BOOTSTRAP.md").is_file()
            and any((root / name).is_file() for name in {"CONTEXT.md", "RULES.md"} & names))


def _companions(path):
    try:
        entries = read_toml(path).get("companions", {})
    except FileNotFoundError:
        return {}
    except ValueError as exc:
        raise ValueError(f"invalid TOML in {path}: {exc}") from exc
    if not isinstance(entries, dict) or not all(isinstance(v, str) for v in entries.values()):
        raise ValueError(f"invalid companion mapping in {path}")
    return entries


def register_companion(code: Path, context: Path):
    path = home() / ".wayslate-state/companions.toml"
    with locked(path.with_name("home.lock")):
        entries = _companions(path)
        if entries.get(str(code)) == str(context):
            return
        entries[str(code)] = str(context)
        body = "".join(f"{json.dumps(k, ensure_ascii=False)} = {json.dumps(v, ensure_ascii=False)}\n"
                       for k, v in sorted(entries.items()))
        atomic_write(path, ("[companions]\n" + body).encode("utf-8"))


def _registered_context(target: Path) -> bool:
    # A private pointer alone must never expand the set of accessible roots.
    cfg_path = home() / "config" / "knowledge.toml"
    try:
        roots = read_config("knowledge").get("roots", {})
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"invalid TOML in {cfg_path}: {exc}") from exc
    return isinstance(roots, dict) and any(
        isinstance(spec, dict) and isinstance(spec.get("path"), str) and spec["path"]
        and (home() / Path(spec["path"]).expanduser()).resolve() == target
        for spec in roots.values()
    )


def _valid_companion_target(candidate: Path, value: str | None) -> Path | None:
    if not value:
        return None
    target = Path(value)
    if (target.is_absolute() and target.resolve() == target
            and not target.is_relative_to(candidate) and _registered_context(target)
            and (target / "CONTEXT.toml").is_file()):
        return target
    return None


def own_workspace(folder: Path, *, registered=False) -> bool:
    """Whether the CONTEXT.toml of a folder describes a workspace there.

    A code repository can also have one only for its settings, such as [pr_check]. Then its companion, or a folder above, is
    still its workspace. With a registered companion, only a list of projects says otherwise.
    """
    path = folder / "CONTEXT.toml"
    try:
        if not path.is_file():
            return False
        data = read_toml(path)
    except (OSError, ValueError):  # also a folder that this account may not open
        return not registered
    if data.get("projects") or data.get("topics"):
        return True
    return not registered and not set(data) <= {"pr_check", "commit_format", "controls"}


def _worktree_entry(folder: Path, entries: dict[str, str]) -> str | None:
    """The companion of the main worktree, which a linked Git worktree shares."""
    if not (folder / ".git").is_file():
        return None
    try:
        found = git(folder, "rev-parse", "--git-common-dir", check=False)
    except FileNotFoundError:
        return None
    main = (folder / os.fsdecode(found.stdout.strip())).resolve()
    return entries.get(str(main.parent)) if found.returncode == 0 and main.name == ".git" else None


def _companion_entry(directory: Path) -> tuple[Path, str, Path | None] | None:
    """Return (code folder, registered value, usable target or None) for the nearest mapping.

    The search never walks out of a nested repo/worktree.
    """
    directory = directory.expanduser().resolve()
    if not directory.is_dir():
        return None
    entries = _companions(home() / ".wayslate-state/companions.toml")
    if not entries:
        return None
    for candidate in (directory, *directory.parents):
        value = entries.get(str(candidate)) or _worktree_entry(candidate, entries)
        if own_workspace(candidate, registered=bool(value)):
            break
        if value:
            return candidate, value, _valid_companion_target(candidate, value)
        if (candidate / ".git").exists() or (candidate / "AI_BOOTSTRAP.md").is_file():
            break
    return None


def companion_for(directory: Path) -> tuple[Path, Path] | None:
    """Return the nearest (code folder, companion context) whose mapping still works."""
    entry = _companion_entry(directory)
    return (entry[0], entry[2]) if entry and entry[2] else None


def missing_companion(directory: Path) -> str:
    """Explain that the context registered for this folder is gone, or return an empty string."""
    entry = _companion_entry(directory)
    if entry is None or entry[2] is not None:
        return ""
    code, value, _ = entry
    return (f"the context folder registered for {code} is missing or no longer valid: {value}. "
            f'Restore it, run `wayslate start "{code}" --context-repo PATH` to register another one, or delete its line in '
            f"{home() / '.wayslate-state/companions.toml'}")


def warn_missing_companion(directory: Path, err=None) -> None:
    """A read goes on with the code folder itself, so say that this is not the registered context."""
    problem = missing_companion(directory)
    if problem:
        print(f"warning: {problem}", file=sys.stderr if err is None else err)


def require_working_companion(directory: Path) -> None:
    """Stop when the registered context is gone, instead of falling back to other folders."""
    problem = missing_companion(directory)
    if problem:
        raise ValueError(problem)


def event_folder(event: dict, base: str | Path = "") -> Path | None:
    """The folder that a client names in a hook event, or None. When it is gone, the nearest one around it.

    Only the event itself counts. What the call of a tool carries comes from the model.
    """
    named = event.get("cwd")
    if (not isinstance(named, str) or not named.strip()) and isinstance(event.get("workspacePaths"), list):
        named = next((item for item in event["workspacePaths"] if isinstance(item, str) and item.strip()), None)
    if not isinstance(named, str) or not named.strip():
        return None
    folder = Path(os.path.abspath(Path(base, named)))
    return next((place for place in (folder, *folder.parents) if place.is_dir()), folder)


def companion_code_folders(context: Path) -> list[Path]:
    """The code folders that are registered for this companion context."""
    return [Path(code) for code, value in _companions(home() / ".wayslate-state/companions.toml").items()
            if Path(value).is_absolute() and Path(value).resolve() == context]


def companion_context_root(directory: Path) -> Path | None:
    """Return the registered companion context root if directory is inside one."""
    directory = directory.expanduser().resolve()
    if not directory.is_dir():
        return None
    entries = _companions(home() / ".wayslate-state/companions.toml")
    if not entries:
        return None
    targets = {str(Path(v).resolve()) for v in entries.values() if Path(v).is_absolute()}
    for candidate in (directory, *directory.parents):
        if str(candidate) in targets and (candidate / "CONTEXT.toml").is_file() and _registered_context(candidate):
            return candidate
        if own_workspace(candidate):
            break
    return None


def workspace_root(directory: Path) -> Path:
    match = companion_for(directory)
    return match[1] if match else directory.expanduser().resolve()
