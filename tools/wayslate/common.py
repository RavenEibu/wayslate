"""Paths, configuration, and filesystem utilities shared by the commands."""
import getpass
import hashlib
import json
import os
import re
import shutil
import site
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile


_ZIPAPP_KIT_CACHE: Path | None = None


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
    uid_tag = str(os.getuid()) if hasattr(os, "getuid") else re.sub(r"[^A-Za-z0-9_-]", "_", getpass.getuser())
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
    installed = Path(sys.prefix) / "share" / "wayslate"
    if (installed / "core" / "CORE_RULES.md").is_file():
        return installed
    user_base = getattr(site, "USER_BASE", None)
    if user_base:
        user_installed = Path(user_base) / "share" / "wayslate"
        if (user_installed / "core" / "CORE_RULES.md").is_file():
            return user_installed
    return checkout


def home():
    return Path(os.environ.get("WAYSLATE_HOME") or "~/.wayslate").expanduser().resolve()


def human():
    return os.environ.get("WAYSLATE_HUMAN") or os.environ.get("AGENT_HUMAN") or getpass.getuser()


def author():
    return re.sub(r"[^A-Za-z0-9_.-]", "_", human())[:32]


def read_config(name):
    try:
        with (home() / "config" / f"{name}.toml").open("rb") as stream:
            return tomllib.load(stream)
    except FileNotFoundError:
        return {}


@dataclass(frozen=True)
class Provider:
    skills_dir: Path
    session_log_dirs: tuple[Path, ...]


def providers():
    codex_home = Path(os.environ.get("CODEX_HOME") or "~/.codex").expanduser()
    defaults = {
        "claude": Provider(Path("~/.claude/skills"), (Path("~/.claude/projects"),)),
        "codex": Provider(codex_home / "skills", (codex_home / "sessions",)),
        "gemini": Provider(Path("~/.gemini/antigravity-cli/skills"), ()),
    }
    overrides = read_config("providers").get("providers", {})
    configured = {}
    for name in dict.fromkeys([*defaults, *overrides]):
        settings = overrides.get(name, {})
        if settings.get("enabled", True) is False:
            continue
        default = defaults.get(name)
        directory = settings.get("skills_dir", default.skills_dir if default else None)
        logs = settings.get("session_log_dirs", default.session_log_dirs if default else ())
        if not isinstance(directory, (str, Path)) or not directory:
            raise ValueError(f"provider {name} requires a skills_dir")
        if not isinstance(logs, (list, tuple)):
            raise ValueError(f"provider {name} requires a list of session_log_dirs")
        configured[name] = Provider(expand_path(directory), tuple(expand_path(path) for path in logs))
    return configured


def expand_path(value):
    if not isinstance(value, (str, Path)):
        raise ValueError("provider paths must be strings")
    path = Path(os.path.expandvars(str(value))).expanduser()
    return path if path.is_absolute() else home() / path


def git(root, *args, check=True, input=None):
    return subprocess.run(
        ["git", "--literal-pathspecs", "-C", str(root), *args],
        capture_output=True, check=check, input=input,
    )


def git_root(directory):
    try:
        result = git(directory, "rev-parse", "--show-toplevel", check=False)
    except FileNotFoundError:
        return None
    if result.returncode == 0:
        return Path(os.fsdecode(result.stdout.rstrip(b"\r\n"))).resolve()
    return None


def commit(root, message, *paths):
    identity = []
    for field, fallback in (("name", "Wayslate"), ("email", "wayslate@localhost")):
        key = f"user.{field}"
        if git(root, "config", "--get", key, check=False).returncode:
            identity.extend(("-c", f"{key}={fallback}"))
    args = ("--", *paths) if paths else ()
    git(root, *identity, "commit", "-q", "-m", message, *args)


def atomic_write(path, contents):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(contents)
            stream.close()
            temporary.replace(path)
        finally:
            stream.close()
            temporary.unlink(missing_ok=True)


@contextmanager
def locked(path):
    """Hold a process lock whose operating system releases it on exit."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        if os.name == "nt":
            import msvcrt

            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        yield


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


def is_portable(root: Path) -> bool:
    if not root.is_dir():
        return False
    names = {p.name for p in root.iterdir()}
    return ("CONTEXT.toml" not in names and "AI_BOOTSTRAP.md" in names
            and (root / "AI_BOOTSTRAP.md").is_file()
            and any((root / name).is_file() for name in {"CONTEXT.md", "RULES.md"} & names))


def _companions(path):
    try:
        with path.open("rb") as stream:
            entries = tomllib.load(stream).get("companions", {})
    except FileNotFoundError:
        return {}
    except tomllib.TOMLDecodeError as exc:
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


def companion_for(directory: Path) -> tuple[Path, Path] | None:
    """Look up the nearest mapping without walking out of a nested repo/worktree."""
    directory = directory.expanduser().resolve()
    if not directory.is_dir():
        return None
    entries = _companions(home() / ".wayslate-state/companions.toml")
    if not entries:
        return None
    for candidate in (directory, *directory.parents):
        if (candidate / "CONTEXT.toml").is_file():
            break
        value = entries.get(str(candidate))
        if value:
            target = _valid_companion_target(candidate, value)
            if target is not None:
                return candidate, target
            break
        marker = candidate / ".git"
        if marker.is_file():
            # Linked Git worktrees may share their main worktree's companion mapping.
            try:
                res = git(candidate, "rev-parse", "--git-common-dir", check=False)
                if res.returncode == 0:
                    common_dir = Path(os.fsdecode(res.stdout.strip()))
                    if not common_dir.is_absolute():
                        common_dir = (candidate / common_dir).resolve()
                    else:
                        common_dir = common_dir.resolve()
                    if common_dir.name == ".git":
                        main_wt = common_dir.parent
                        target = _valid_companion_target(candidate, entries.get(str(main_wt)))
                        if target is not None:
                            return candidate, target
            except FileNotFoundError:
                pass
            break
        if marker.is_dir() or (candidate / "AI_BOOTSTRAP.md").is_file():
            break
    return None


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
        if (candidate / "CONTEXT.toml").is_file():
            break
    return None


def workspace_root(directory: Path) -> Path:
    match = companion_for(directory)
    return match[1] if match else directory.expanduser().resolve()
