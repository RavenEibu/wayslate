"""Friendly one-command setup wizard: home, rules, skills, project, knowledge index, and check."""
import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Literal

from . import check as check_cmd
from . import index as index_cmd
from . import init_home, init_project, lang, rule_blocks, sync as sync_cmd
from .common import (atomic_write, clean_git_env, commit, companion_for, edit_text, git, git_root, home, human,
                     installed_clients, is_link, locked, own_workspace, providers, read_toml, register_companion)

BANNER = r"""
  ┌────────────────────────────────────────────────────────────────────────┐
  │  ██╗    ██╗ █████╗ ██╗   ██╗███████╗██╗      █████╗ ████████╗███████╗  │
  │  ██║    ██║██╔══██╗╚██╗ ██╔╝██╔════╝██║     ██╔══██╗╚══██╔══╝██╔════╝  │
  │  ██║ █╗ ██║███████║ ╚████╔╝ ███████╗██║     ███████║   ██║   █████╗    │
  │  ██║███╗██║██╔══██║  ╚██╔╝  ╚════██║██║     ██╔══██║   ██║   ██╔══╝    │
  │  ╚███╔███╔╝██║  ██║   ██║   ███████║███████╗██║  ██║   ██║   ███████╗  │
  │   ╚══╝╚══╝ ╚═╝  ╚═╝   ╚═╝   ╚══════╝╚══════╝╚═╝  ╚═╝   ╚═╝   ╚══════╝  │
  │                TUA SCIENTIA · TUAE LEGES · QUAVIS MENTE                │
  └────────────────────────────────────────────────────────────────────────┘
"""


VAULT_ROLE = "obsidian_vault"
CODE_MARKER_FILES = (
    "pyproject.toml",
    "setup.py",
    "requirements.txt",
    "package.json",
    "Cargo.toml",
    "go.mod",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "Makefile",
    "CMakeLists.txt",
    "composer.json",
    "Gemfile",
    "tsconfig.json",
)
CODE_MARKER_DIRS = ("src", "app", "cmd", "pkg", "lib")
CODE_MARKER_SUFFIXES = (".sln", ".csproj")
CODE_SOURCE_SUFFIXES = (".py", ".ts", ".tsx", ".js", ".jsx", ".rs", ".go", ".java", ".c", ".cpp", ".cs", ".rb")


def detect_obsidian_vault(repo: Path) -> bool:
    """Whether Obsidian opened this folder as a vault. Ask this before looking for code: a vault can hold scripts too."""
    return (repo / ".obsidian").is_dir()


def detect_code_repository(path: Path) -> list[str]:
    """Return code-project markers found at the top level of path (empty for personal/non-code folders)."""
    if not path.is_dir():
        return []
    strong: list[str] = []
    for name in CODE_MARKER_FILES:
        if (path / name).is_file():
            strong.append(name)
    if (path / ".github" / "workflows").is_dir():
        strong.append(".github/workflows/")
    has_git = (path / ".git").is_dir() or (path / ".git").is_file()
    top_source_files: list[str] = []
    try:
        for item in sorted(path.iterdir()):
            if not item.is_file():
                continue
            suf = item.suffix.lower()
            if suf in CODE_MARKER_SUFFIXES:
                strong.append(item.name)
            elif suf in CODE_SOURCE_SUFFIXES:
                top_source_files.append(item.name)
    except OSError:
        pass
    if top_source_files and (has_git or len(top_source_files) >= 2):
        strong.extend(top_source_files[:2])

    ambiguous_dirs = [f"{name}/" for name in CODE_MARKER_DIRS if (path / name).is_dir()]
    if strong:
        return strong + ambiguous_dirs
    if has_git and ambiguous_dirs:
        return ambiguous_dirs
    return []


# A folder with one of these is a package of its own. A Makefile or a requirements.txt inside src/ is not.
PACKAGE_FILES = ("pyproject.toml", "setup.py", "package.json", "Cargo.toml", "go.mod", "pom.xml", "build.gradle",
                 "build.gradle.kts", "composer.json", "Gemfile")


def _owns(folder: Path) -> bool:
    """Whether a folder is a project of its own, whatever lies around it."""
    return detect_obsidian_vault(folder) or any((folder / name).is_file() for name in ("CONTEXT.toml", "AI_BOOTSTRAP.md", *PACKAGE_FILES))


def _account() -> Path | None:
    try:
        return Path.home().resolve()
    except (OSError, RuntimeError):
        return None


def vault_around(directory: Path) -> Path | None:
    """The Obsidian vault that a folder is part of, with or without Git. A project or a repository inside a vault is no part of it."""
    account = _account()
    for candidate in (directory, *directory.parents):
        # Obsidian can also open a whole account or disk. That does not make it a project.
        if candidate == account or candidate.parent == candidate:
            return None
        if detect_obsidian_vault(candidate):
            return candidate
        if _owns(candidate) or (candidate / ".git").exists():
            return None
    return None


def project_folder(directory: Path) -> Path:
    """Climb from a plain subfolder, such as src/, to the project that owns it."""
    top = git_root(directory)
    # Some people keep their whole home folder in Git. That does not make it a project.
    if top is None or top == _account() or not directory.is_relative_to(top):
        return vault_around(directory) or directory
    for candidate in (directory, *directory.parents):
        if candidate == top or _owns(candidate):
            return candidate
    return directory


def refuse_home(folder: Path) -> None:
    """Stop before any write when the folder is a person's whole account or the Wayslate home itself."""
    def same(other):
        return folder == other or (folder.exists() and other.exists() and folder.samefile(other))

    if same(home()):
        raise ValueError(f"{folder} is your Wayslate home. It is already searched in every project, and registering it "
                         "again would stop `wayslate ask`. Choose a project folder, "
                         "for example `wayslate start ~/my-project`")
    account = _account()
    if account is not None and same(account):
        raise ValueError(f"{folder} is your home folder. Wayslate would treat your whole account as one project. "
                         "Choose or create a folder inside it, for example `wayslate start ~/my-project`")


def companion_context_path(repo: Path) -> Path:
    """Return the sibling <repo>-context path; reject filesystem roots."""
    resolved = repo.expanduser().resolve()
    if resolved.parent == resolved or not resolved.name:
        raise ValueError(f"cannot derive companion context path for filesystem root: {resolved}")
    if resolved.name.lower().endswith("-context"):
        return resolved
    return resolved.parent / f"{resolved.name}-context"


def _registered_project_ids(data: dict) -> list[str]:
    projects = data.get("projects")
    if isinstance(projects, list):
        return [p["id"] for p in projects if isinstance(p, dict) and isinstance(p.get("id"), str) and p["id"].strip()]
    if isinstance(projects, dict):
        return [k for k in projects if isinstance(k, str) and k.strip()]
    return []


def _checkout(path: Path) -> tuple[Path, Path] | None:
    """Identify a folder by its repository and its place inside it. Linked worktrees share both."""
    top = git_root(path)
    if top is None:
        return None
    shared = os.fsdecode(git(path, "rev-parse", "--git-common-dir").stdout.rstrip(b"\r\n"))
    return (path / shared).resolve(), path.resolve().relative_to(top)


def _link_code_source(context_dir: Path, slug: str, code_repo: Path,
                      role: str = "code_repository") -> Literal["created", "unchanged", "error"]:
    """Safely append a portable [[sources]] entry in CONTEXT.toml after validating TOML in memory."""
    toml_path = context_dir / "CONTEXT.toml"
    if toml_path.is_symlink() or not toml_path.is_file():
        return "error"
    try:
        data = read_toml(toml_path)
    except (ValueError, OSError):
        return "error"

    registered_ids = _registered_project_ids(data)
    if not registered_ids:
        return "error"
    target_project = slug if slug in registered_ids else registered_ids[0]

    try:
        rel_path = Path(os.path.relpath(code_repo, context_dir)).as_posix()
    except ValueError:
        rel_path = ""

    existing_sources = data.get("sources", [])
    if not isinstance(existing_sources, list):
        return "error"
    checkout = _checkout(code_repo)
    used_ids: set[str] = set()
    for existing in existing_sources:
        if not isinstance(existing, dict):
            return "error"
        eid = existing.get("id")
        if isinstance(eid, str) and eid.strip():
            used_ids.add(eid.strip())
        if existing.get("repository") == code_repo.name and existing.get("path", "") == rel_path:
            return "unchanged"
        location = existing.get("path")
        if checkout and isinstance(location, str) and location.strip():
            other = context_dir / location
            if other.is_dir() and _checkout(other) == checkout:
                return "unchanged"  # another worktree of a repository that is already listed

    base_id = f"{target_project}-{'vault' if role == VAULT_ROLE else 'code'}"
    source_id = base_id
    counter = 2
    while source_id in used_ids:
        source_id = f"{base_id}-{counter}"
        counter += 1

    lines = [
        "",
        "[[sources]]",
        f"id = {json.dumps(source_id, ensure_ascii=False)}",
        f"project = {json.dumps(target_project, ensure_ascii=False)}",
        f"repository = {json.dumps(code_repo.name, ensure_ascii=False)}",
    ]
    if rel_path:
        lines.append(f"path = {json.dumps(rel_path, ensure_ascii=False)}")
    lines.append(f'role = "{role}"')
    block = "\n".join(lines) + "\n"

    def append(text):
        candidate = text.rstrip() + "\n" + block
        tomllib.loads(candidate)
        return candidate

    try:
        edit_text(toml_path, append)
    except (OSError, ValueError):
        return "error"
    return "created"


def register(commands):
    p = commands.add_parser("start", help="guided one-command setup for a new user and project")
    p.add_argument("repo", nargs="?", type=Path, default=Path.cwd(), help="project folder to initialize (default: current directory)")
    p.add_argument("--name", help="project name")
    p.add_argument("--owner", help="your name or login")
    p.add_argument("--language", help="preferred language (default: auto; or BCP 47 tag such as en, es, zh, ja)")
    p.add_argument("--mode", choices=("solo", "team"), help="working style: solo or team")
    p.add_argument(
        "--layout",
        choices=("auto", "companion", "inline"),
        default="auto",
        help="context layout: auto (separate <project>-context for code repos and Obsidian vaults, inline for other folders), "
             "companion, or inline",
    )
    p.add_argument("--context-repo", type=Path, help="explicit path for companion context workspace (implies --layout companion)")
    p.add_argument("--yes", action="store_true", help="accept defaults without prompting")
    p.add_argument("--no-sync", action="store_true",
                   help="leave AI provider directories alone: no skill links and no rule copies")
    p.add_argument("--no-sync-rules", action="store_true",
                   help="link skills, but do not copy your rules into each client's global rules file")
    init_project.scaffold_flags(p)
    p.add_argument("--link-code-pointer", action="store_true", help="create a Git-excluded local AGENTS.md pointer")
    p.set_defaults(run=run)


def _prompt(question, default, non_interactive):
    if non_interactive:
        return default
    try:
        answer = input(f"{question} [{default}]: ").strip()
    except EOFError:
        return default
    return answer or default


def _is_legacy_slug_entry(key, entry, owner):
    return (
        isinstance(entry, dict)
        and "login" not in entry
        and "aliases" not in entry
        and key == init_project.slugify(owner)
        and lang.normalize(entry.get("name", key)) in {lang.normalize(owner), lang.normalize(key)}
    )


def _replace_language(text, key, language):
    """Set one person's language in humans.toml, leaving every other byte as it was."""
    lines = text.splitlines(keepends=True)
    header = None
    position = len(lines)
    for number, line in enumerate(lines):
        if header is not None and (line.lstrip().startswith("[") or re.match(r"\s*language\s*=", line)):
            position = number
            break
        if header is None and line.lstrip().startswith("["):
            with contextlib.suppress(ValueError):
                if tomllib.loads(line) == {"humans": {key: {}}}:
                    header = number
    if header is not None:
        ending = "\r\n" if lines[header].endswith("\r\n") else "\n"
        found = position < len(lines) and re.match(r"\s*language\s*=", lines[position])
        at = position if found else header + 1
        if not lines[header].endswith("\n"):
            lines[header] += ending
        lines[at:at + bool(found)] = [f"language = {json.dumps(language, ensure_ascii=False)}{ending}"]
    updated = "".join(lines)
    expected = tomllib.loads(text)
    expected["humans"][key]["language"] = language
    if tomllib.loads(updated) != expected:
        raise ValueError(f"cannot update the language of {key!r} in config/humans.toml. Edit that file and retry")
    return updated


def _set_user_language(home_dir, owner, language, *, explicit=False):
    """Record the person's language. A later run changes it only when the language was given explicitly."""
    humans_path = home_dir / "config" / "humans.toml"
    if not humans_path.is_file():
        return False

    def change(key):
        if not explicit or not isinstance(humans.get(key), dict) or humans[key].get("language") == language:
            return False
        edit_text(humans_path, lambda text: _replace_language(text, key, language))
        print(f"language: {language} is now the preference of {owner}")
        return True

    with locked(home_dir / ".wayslate-state" / "home.lock"):
        humans = read_toml(humans_path).get("humans", {})
        login = human()
        known = lang.identities(humans)
        owner_key = lang.normalize(owner)
        login_key = lang.normalize(login)
        if login_key in known:
            existing = known[login_key]
            owner_match = known.get(owner_key)
            if owner_match not in (None, existing, lang._AMBIGUOUS):
                if not _is_legacy_slug_entry(owner_match, humans.get(owner_match), owner):
                    raise ValueError(f"human alias collision: {owner!r}")
            return existing is not lang._AMBIGUOUS and change(existing)
        owner_match = known.get(owner_key)
        if owner_match not in (None, lang._AMBIGUOUS) and _is_legacy_slug_entry(owner_match, humans.get(owner_match), owner):
            # Reuse legacy 0.18.x slug-keyed entry rather than colliding with OS login.
            return change(owner_match)
        aliases = sorted({owner_key, init_project.slugify(owner)})
        entry = dict(login=login, display_name=owner, aliases=aliases, language=language)
        lang.identities({**humans, login: entry})
        block = f"\n[humans.{json.dumps(login, ensure_ascii=False)}]\n" + "".join(
            f"{key} = {json.dumps(value, ensure_ascii=False)}\n" for key, value in entry.items())
        edit_text(humans_path, lambda text: text + block)
        return True


_OWN_POINTER_RE = re.compile(r"^Read `[^`\n]+AI_BOOTSTRAP\.md` first and follow it\.\r?\n?$")


def _check_link_pointer(code, target):
    if git_root(code) != code:
        raise ValueError("--link-code-pointer requires a Git worktree root")
    pointer = code / "AGENTS.md"
    body = f"Read `{target / 'AI_BOOTSTRAP.md'}` first and follow it.\n"
    if git(code, "ls-files", "-z", "--", pointer.name).stdout or pointer.is_symlink() or pointer.is_dir():
        raise ValueError(f"refusing to replace an existing or tracked {pointer}")
    if pointer.is_file():
        existing = pointer.read_text(encoding="utf-8")
        if existing != body and not _OWN_POINTER_RE.fullmatch(existing):
            raise ValueError(f"refusing to replace an existing or tracked {pointer}")
    location = git(code, "rev-parse", "--git-path", "info/exclude").stdout.rstrip(b"\r\n")
    exclude = code / os.fsdecode(location)
    if exclude.is_symlink() or exclude.parent.is_symlink():
        raise ValueError(f"unsafe Git exclude path: {exclude}")
    return pointer, body, exclude


def _link_pointer(code, target):
    pointer, body, exclude = _check_link_pointer(code, target)
    exclude.parent.mkdir(parents=True, exist_ok=True)
    if not exclude.is_file() or "/AGENTS.md" not in exclude.read_text(encoding="utf-8").splitlines():
        with exclude.open("a", encoding="utf-8") as stream:
            stream.write("\n/AGENTS.md\n")
    # check-ignore rejects the --literal-pathspecs added by our Git wrapper.
    if subprocess.run(["git", "-C", code, "check-ignore", "-q", "--", pointer.name],
                      env=clean_git_env()).returncode:
        raise ValueError("Git does not ignore AGENTS.md, skipping local pointer")
    atomic_write(pointer, body.encode("utf-8"))


def _has_link_pointer(code):
    pointer = code / "AGENTS.md"
    try:
        return pointer.is_file() and _OWN_POINTER_RE.fullmatch(pointer.read_text(encoding="utf-8")) is not None
    except (OSError, UnicodeDecodeError):
        return False


def _can_link_pointer(code, target):
    try:
        _check_link_pointer(code, target)
    except (OSError, ValueError, subprocess.CalledProcessError):
        return False
    return True


def _rules_are_copied(home_dir):
    try:
        return bool(rule_blocks.recorded_owners(home_dir))
    except (OSError, ValueError):
        return False


def _offer_rule_copies(home_dir, installed, non_interactive):
    """Preview the rule copies for the clients on this machine, then write them unless the answer is no."""
    configured = {name: provider for name, provider in providers().items() if provider.rules_file is not None
                  and not is_link(provider.rules_file) and name in installed}
    preview = io.StringIO()
    try:
        # A file this step would refuse is explained by `wayslate sync --rules`, not here.
        with contextlib.redirect_stdout(preview), contextlib.redirect_stderr(io.StringIO()):
            rule_blocks.sync(home_dir, configured, set(configured), dry_run=True)
        if "would write" not in preview.getvalue():
            return
        print("\nYour AI clients can load your rules in any folder and after context compaction. Wayslate adds one "
              "marked block\nto each file below, with the core rules, the automatic triggers and your rules/user.md, "
              "and keeps your own text:")
        print("".join(f"  {line}\n" for line in preview.getvalue().splitlines()), end="")
        if _prompt("Copy the rules now? (yes or no)", "yes", non_interactive).lower() not in ("y", "yes"):
            print("No rules were copied.")
            return
        with locked(home_dir / ".wayslate-state" / "home.lock"):
            rule_blocks.sync(home_dir, configured, set(configured))
        print("  Undo: wayslate sync --rules --unsync")
    except (OSError, ValueError) as error:
        print(f"Note: your rules were not copied into the AI clients ({error}).", file=sys.stderr)


def _register_knowledge_root(home_dir, slug, repo, mode="solo", *, vault=False):
    cfg = home_dir / "config" / "knowledge.toml"
    repo_resolved = repo.expanduser().resolve()
    if not cfg.is_file() or repo_resolved == home_dir:  # the home is always a root of its own
        return None
    with locked(home_dir / ".wayslate-state" / "home.lock"):
        roots = read_toml(cfg).get("roots", {})
        for existing_spec in roots.values():
            if isinstance(existing_spec, dict) and isinstance(existing_spec.get("path"), str):
                existing_path = (home_dir / Path(existing_spec["path"]).expanduser()).resolve()
                if existing_path == repo_resolved:
                    return None
        key = re.sub(r"[^a-zA-Z0-9_-]+", "_", slug) or "project"
        if key == "home":
            key = "home-project"
        if key in roots:
            suffix = hashlib.sha256(str(repo_resolved).encode("utf-8")).hexdigest()[:6]
            key = f"{key}-{suffix}"
            while key in roots:
                key = f"{key}-x"
        # Retrieval compares the owner with the operating system login, never a display name.
        access = 'visibility = "shared"\n' if mode == "team" else (
            f'visibility = "private"\nowner = {json.dumps(index_cmd.login(), ensure_ascii=False)}\n')
        # `*` also stands for folders, so the first pattern takes the notes of every folder of a vault.
        globs = ('include = ["*.md"]\nexclude = [".obsidian/*", ".trash/*"]\n' if vault else
                 'include = ["*.md", "templates/*.md", "decisions/*.md", "docs/*.md"]\n'
                 'exclude = ["node_modules/*", "venv/*", "dist/*", "build/*", "target/*", "vendor/*"]\n')
        block = (
            f"\n[roots.{key}]\n"
            f"path = {json.dumps(str(repo_resolved), ensure_ascii=False)}\n"
            f"{access}{globs}"
        )
        edit_text(cfg, lambda text: text + block)
        return key


def _commit_home_config(home_dir, message, *relative_paths):
    try:
        if git_root(home_dir) != home_dir:
            return
        with locked(home_dir / ".wayslate-state" / "home.lock"):
            existing = [p for p in relative_paths if (home_dir / p).is_file()]
            if not existing:
                return
            if not git(home_dir, "status", "--porcelain", "--", *existing).stdout:
                return
            git(home_dir, "add", "--", *existing)
            commit(home_dir, message, *existing)
    except (FileNotFoundError, OSError, subprocess.CalledProcessError):
        pass


def run(args):
    non_interactive = args.yes or not sys.stdin.isatty()
    repo = args.repo.expanduser().resolve()
    match = companion_for(repo) if args.layout != "inline" else None
    if match:
        repo = match[0]
    else:
        named, here = repo, repo == Path.cwd().resolve()
        if here:
            repo = project_folder(repo)
        elif args.layout == "auto" and getattr(args, "context_repo", None) is None:
            # A folder that somebody names is taken as it is, but nothing is written into a vault that nobody chose to change.
            repo = vault_around(repo) or repo
        if repo != named:
            print(f"Using the project folder that contains this one: {repo}")
    refuse_home(repo)
    default_owner = human()
    default_name = repo.name or "My Project"

    vault = detect_obsidian_vault(repo)
    code_markers = [] if vault else detect_code_repository(repo)
    explicit_context_repo = getattr(args, "context_repo", None)
    requested_layout = getattr(args, "layout", "auto") or "auto"
    if match and explicit_context_repo is None:
        explicit_context_repo = match[1]
    if explicit_context_repo is not None:
        requested_layout = "companion"

    print(BANNER)
    print("Welcome to Wayslate. Press Enter to accept defaults.\n")

    owner = args.owner or _prompt("Your name or public alias", default_owner, non_interactive)
    language = args.language or _prompt("Language (auto detects what you write; or e.g. en, es, zh)", "auto", non_interactive)
    name = args.name or _prompt("Project name", default_name, non_interactive)
    slug = init_project.slugify(name)

    use_companion = False
    code_repo: Path | None = None
    if requested_layout == "companion":
        use_companion = True
    elif (
        requested_layout == "auto"
        and (vault or code_markers)
        and repo.parent != repo
        and not repo.name.lower().endswith("-context")
        and not (repo / "AI_BOOTSTRAP.md").is_file()
        and not own_workspace(repo)
    ):
        suggested = companion_context_path(repo)
        if non_interactive:
            use_companion = True
        else:
            found = ("Obsidian vault detected. Keep the files of Wayslate out of it and its graph," if vault else
                     f"Code project detected ({', '.join(code_markers[:3])}). Keep context separate")
            choice = _prompt(
                f"{found} in {suggested}? (companion or inline)",
                "companion",
                non_interactive,
            ).lower()
            use_companion = choice not in ("inline", "in-place", "inside", "no", "n")

    if use_companion:
        code_repo = repo
        if explicit_context_repo is not None:
            target_dir = explicit_context_repo.expanduser().resolve()
        else:
            target_dir = companion_context_path(repo)
        if target_dir == code_repo or target_dir.is_relative_to(code_repo):
            raise ValueError(
                f"companion context directory ({target_dir}) must be separate from and outside the code repository ({code_repo}); "
                "pass --context-repo PATH or use --layout inline"
            )
    else:
        target_dir = repo
    refuse_home(target_dir)
    if use_companion and not any((target_dir / name).exists() for name in ("CONTEXT.toml", "AI_BOOTSTRAP.md", "CONTEXT.md")):
        print(f"warning: this creates a new, empty context in {target_dir}. If this project already has one in another "
              "repository, clone that one to the same path and run `wayslate start` again. Git needs this folder to be "
              "gone first.", file=sys.stderr)

    profile = init_project.resolve_profile(target_dir, args.profile, full=args.full, team=args.mode == "team")
    default_mode = init_project.existing_mode(target_dir) or "solo"
    mode = args.mode or ("solo" if profile == "lite" else
                         _prompt("Working mode (solo or team)", default_mode, non_interactive).lower())
    if mode not in ("solo", "team"):
        mode = default_mode
    init_project.require_mode(target_dir, mode, minimal=args.minimal)
    state, _ = init_project.surfaces(target_dir, profile)
    goal = "" if (target_dir / state).is_file() else _prompt("Project goal (one line, optional)", "", non_interactive)
    link_pointer = args.link_code_pointer
    if link_pointer:
        if not code_repo or git_root(code_repo) != code_repo:
            raise ValueError("--link-code-pointer requires a companion workspace and Git worktree root")
        _check_link_pointer(code_repo, target_dir)
    # In a vault, that file would be a note in its graph. Whoever wants it can still pass the flag.
    if code_repo and not vault and not link_pointer and not non_interactive and git_root(code_repo) == code_repo:
        link_pointer = _prompt("Create a Git-excluded AGENTS.md in the code repo?", "no", False).lower() in ("y", "yes")
        if link_pointer:
            _check_link_pointer(code_repo, target_dir)

    installed = installed_clients()  # before linking skills, which can create a configured client's folder
    print("\nSetting up Wayslate...")
    init_home.run(argparse.Namespace(no_seed=False))
    home_dir = home()
    config_changed = []
    if _set_user_language(home_dir, owner, language, explicit=bool(args.language)):
        config_changed.append("config/humans.toml")

    if not args.no_sync:
        rc = sync_cmd.run(argparse.Namespace(only=None, dry_run=False))
        if rc != 0:
            print("Note: some provider skill links already existed and were kept untouched.")

    init_project.run(argparse.Namespace(repo=target_dir, name=name, owner=owner, language=language,
                                        entry=[], adapters=None, mode=mode, profile=profile,
                                        full=getattr(args, "full", False),
                                        minimal=getattr(args, "minimal", False), goal=goal))
    if code_repo and _link_code_source(target_dir, slug, code_repo, VAULT_ROLE if vault else "code_repository") == "error":
        raise ValueError(f"cannot link {code_repo} in {target_dir / 'CONTEXT.toml'}; "
                         "check write access, project IDs and [[sources]] tables, then retry start")

    # A source in CONTEXT.toml only names a folder. The vault is searched because it is a knowledge root as well.
    registered = [_register_knowledge_root(home_dir, slug, target_dir, mode, vault=vault and target_dir == repo)]
    if vault and code_repo:
        registered.append(_register_knowledge_root(home_dir, f"{slug}-vault", code_repo, mode, vault=True))
    for registered_key in filter(None, registered):
        config_changed.append("config/knowledge.toml")
        scope = "shared with your team" if mode == "team" else "private to you"
        print(f"knowledge: registered {registered_key} ({scope}) in {home_dir / 'config' / 'knowledge.toml'}")

    if config_changed:
        _commit_home_config(home_dir, f"start: configure {slug}", *config_changed)

    # Another project's missing folder must not stop this one.
    index_rc = index_cmd.run(argparse.Namespace(action="build", lenient=True))
    if index_rc != 0:
        print("Note: knowledge index build reported a warning; run `wayslate index build` later.", file=sys.stderr)

    check_rc = check_cmd.run(argparse.Namespace(repo=target_dir, json=False))

    if check_rc:
        print(f'Fix the errors above and rerun wayslate check "{target_dir}" before retrying start.', file=sys.stderr)
        return check_rc
    if code_repo:
        register_companion(code_repo, target_dir)
        if link_pointer:
            _link_pointer(code_repo, target_dir)
    if not args.no_sync and not args.no_sync_rules:
        _offer_rule_copies(home_dir, installed, non_interactive)
    print("\nReady.")
    print(f"  Core rules (universal): {home_dir / 'rules' / 'core.md'}")
    print(f"  Your rules (grows with you): {home_dir / 'rules' / 'user.md'}")
    if code_repo is not None and code_repo != target_dir:
        print(f"  {'Obsidian vault' if vault else 'Code repository'} (kept clean): {code_repo}")
        print(f"  Companion context workspace: {target_dir}")
    print(f"  Project entry point: {target_dir / 'AI_BOOTSTRAP.md'}")
    if code_repo and not link_pointer and not _has_link_pointer(code_repo):
        print(f"\nAI clients opened in the {'vault' if vault else 'code repository'} do not find this context on their own.")
        linkable = not vault and _can_link_pointer(code_repo, target_dir)
        print(f"  Open them in {target_dir}" + (", or run:" if linkable else "."))
        if linkable:
            print(f'    wayslate start "{code_repo}" --link-code-pointer')
            print("  It adds an AGENTS.md that points to the context and that Git ignores.")
    if not _rules_are_copied(home_dir):
        print("\nTo load your rules in every AI client, in any folder and after context compaction:")
        print("  Preview: wayslate sync --rules --dry-run")
        print("  Apply:   wayslate sync --rules")
    print("\nNext step: open any AI client (web chat, CLI agent, IDE assistant, MCP client, or local model) "
          f"in {target_dir} and start working.")
    if profile == "lite":
        print('In a new chat, start with: "Read AI_BOOTSTRAP.md and tell me where we left off."')
    print('Try: wayslate ask "What is the current goal?"')
    if not args.no_sync:
        print("Connect your AI clients (skills, rules, MCP server and hooks): wayslate connect --all --dry-run")
    return 0
