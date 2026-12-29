"""Friendly one-command setup wizard: home, rules, skills, project, knowledge index, and check."""
import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Literal

from . import check as check_cmd
from . import index as index_cmd
from . import init_home, init_project, lang, rule_blocks, setup_cases, sync as sync_cmd
from .common import (atomic_write, clean_git_env, commit, companion_for, edit_text, git, git_root, home, human,
                     installed_clients, is_link, locked, own_workspace, providers, read_toml, register_companion)
from .setup_cases import (CASE, companion_context_path, detect_obsidian_vault, folder_kind, is_context, owns,
                          project_beside, publishing_repository)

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
        if owns(candidate) or (candidate / ".git").exists():
            return None
    return None


def project_folder(directory: Path) -> Path:
    """Climb from a plain subfolder, such as src/, to the project that owns it."""
    top = git_root(directory)
    # Some people keep their whole home folder in Git. That does not make it a project.
    if top is None or top == _account() or not directory.is_relative_to(top):
        return vault_around(directory) or directory
    for candidate in (directory, *directory.parents):
        if candidate == top or owns(candidate):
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
    p = commands.add_parser("start", help="guided one-command setup for a new user and project",
                       epilog="An assistant that sets this up for somebody else starts with `wayslate start DIR --questions`.")
    p.add_argument("repo", nargs="?", type=Path, default=Path.cwd(), help="project folder to initialize (default: current directory)")
    p.add_argument("--case", choices=tuple(CASE), help="what to set up: " + ", ".join(
        f"{case.id} ({case.title[0].lower()}{case.title[1:]})" for case in CASE.values()))
    p.add_argument("--name", help="project name")
    p.add_argument("--owner", help="your name or login")
    p.add_argument("--language", help="preferred language (default: auto; or BCP 47 tag such as en, es, zh, ja)")
    p.add_argument("--mode", choices=("solo", "team"), help="working style: solo or team")
    p.add_argument("--goal", help="goal of the project, one line")
    p.add_argument("--context-repo", type=Path, help="folder of the context, a new one or one that already exists")
    p.add_argument("--project-repo", type=Path, action="append", default=[], metavar="PATH",
                   help="a project that this context is about, besides DIR when DIR is a project. Repeat it for more")
    p.add_argument("--layout", choices=("auto", "companion", "inline"), default="auto",
                   help="the older way to choose: companion is --case project, and inline is --case single")
    p.add_argument("--questions", action="store_true",
                   help="for an assistant: print the cases and their questions for this folder as JSON, and change nothing")
    p.add_argument("--answers", metavar="FILE", help="read the answers from a JSON file, or from standard input with -")
    p.add_argument("--dry-run", action="store_true", help="show what would be created, and change nothing")
    p.add_argument("--json", action="store_true", help="print the result, the preview or what is missing as one JSON object")
    p.add_argument("--yes", action="store_true", help="accept defaults without prompting")
    p.add_argument("--no-sync", action="store_true",
                   help="leave AI provider directories alone: no skill links and no rule copies")
    p.add_argument("--no-sync-rules", action="store_true",
                   help="link skills, but do not copy your rules into each client's global rules file")
    init_project.scaffold_flags(p)
    p.add_argument("--link-code-pointer", action="store_true", help="create a Git-excluded local AGENTS.md pointer")
    p.set_defaults(run=run)


def _has_terminal():
    """Whether somebody can answer. On Windows, isatty() is also true for NUL, the input that a tool gives to a command."""
    if not sys.stdin.isatty():
        return False
    if os.name == "nt":
        import ctypes
        import msvcrt

        with contextlib.suppress(AttributeError, OSError, ValueError):  # a stream without a file of its own
            handle = msvcrt.get_osfhandle(sys.stdin.fileno())
            return bool(ctypes.windll.kernel32.GetConsoleMode(ctypes.c_void_p(handle), ctypes.byref(ctypes.c_ulong())))
    return True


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


def _apply_answers(args):
    """Fill in what no option said from the file for --answers."""
    if not args.answers:
        return
    text = sys.stdin.read() if args.answers == "-" else Path(args.answers).expanduser().read_text(encoding="utf-8-sig")
    answers = setup_cases.read_answers("standard input" if args.answers == "-" else args.answers, text)
    for key in ("case", "name", "owner", "mode", "goal"):
        if getattr(args, key) is None:
            setattr(args, key, answers.get(key))
    if args.context_repo is None and answers.get("context"):
        args.context_repo = Path(answers["context"])
    if not args.project_repo:
        args.project_repo = [Path(path) for path in answers.get("projects", [])]


def _find_project(args):
    """The folder that the person means, and the context that is registered for it."""
    repo = args.repo.expanduser().resolve()
    match = companion_for(repo) if args.layout != "inline" else None
    if match:
        repo = match[0]
    else:
        named, here = repo, repo == Path.cwd().resolve()
        if here:
            repo = project_folder(repo)
        elif args.layout == "auto" and args.context_repo is None and args.case in (None, "project"):
            # A folder that somebody names is taken as it is, but nothing is written into a vault that nobody chose to change.
            repo = vault_around(repo) or repo
        if repo != named:
            print(f"Using the project folder that contains this one: {repo}", file=sys.stderr if args.questions else None)
    refuse_home(repo)
    return repo, match


def _chosen_case(args, kind, context):
    """The case that the options name, or None. The options from before --case keep their meaning."""
    layout = {"companion": ("project", "several"), "inline": ("single",)}.get(args.layout)
    if args.case:
        if layout and args.case not in layout:
            raise ValueError(f"--case {args.case} and --layout {args.layout} contradict each other. Use only --case")
        return CASE[args.case]
    if args.layout == "inline":
        return CASE["single"]
    if context is not None:
        return CASE["join" if is_context(context) else "project"]
    if args.project_repo:
        return CASE["several"]
    return CASE["project"] if args.layout == "companion" else None


class MissingAnswers(ValueError):
    def __init__(self, case, questions):
        self.result = {"status": "MISSING_ANSWERS", "case": case.id, "missing": questions}
        super().__init__("nothing was changed, because an answer is missing. " + " ".join(
            f"{question['text']}: use {question['option']}." for question in questions))


def _make_plan(args, repo, match, kind, interactive):
    """Where the context goes and which projects it is about."""
    extra = [path.expanduser().resolve() for path in args.project_repo]
    context = args.context_repo.expanduser().resolve() if args.context_repo is not None else None
    if match and context is None:
        return setup_cases.Plan(match[1], list(dict.fromkeys([repo, *extra])))
    if context is None and args.layout == "auto" and is_context(repo):
        return setup_cases.Plan(repo, extra)
    case = _chosen_case(args, kind, context)
    if case is None:
        if interactive:
            return setup_cases.greet(repo, kind)
        case = CASE["project" if kind in ("project", "vault") else "single"]
    if context is not None or args.layout == "companion":
        kind = "project"  # the options say that this folder is one
    if questions := setup_cases.missing(case, kind, {"projects": extra, "context": context}):
        raise MissingAnswers(case, questions)
    return setup_cases.plan(case, repo, kind, extra, context)


def _generate(target_dir, link, **settings):
    """Write the files of the context. A new folder appears complete or not at all, also when the power fails."""
    if target_dir.exists():
        init_project.run(argparse.Namespace(repo=target_dir, **settings))
        link(target_dir)
        return
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    unfinished = target_dir.with_name(f".{target_dir.name}.unfinished")
    with locked(home() / ".wayslate-state" / "start.lock"):
        if unfinished.exists():
            shutil.rmtree(unfinished)  # from a run that was cut off. Nobody else writes there while this one holds the lock
        try:
            init_project.run(argparse.Namespace(repo=unfinished, shown=target_dir, **settings))
            link(unfinished)
            unfinished.rename(target_dir)
        except BaseException:
            shutil.rmtree(unfinished, ignore_errors=True)
            raise


def _show_preview(preview):
    print("\nThis will be set up:\n")
    print(f"  Context:  {preview['context']}" + (" (new folder)" if preview["new_folder"] else ""))
    if preview["files"]:
        setup_cases.say(", ".join(preview["files"]), "            ")
    else:
        print("            It is complete, so nothing is written there.")
    for project in preview["projects"]:
        print(f"  Project:  {project} (gets no new files{', except an AGENTS.md that Git ignores' if project in preview['pointers'] else ''})")
    print(f"  Name:     {preview['name']}")
    print(f"  Mode:     {preview['mode']}{', Lite' if preview['profile'] == 'lite' else ''}")
    print(f"  Home:     {preview['home']} (your own rules and the search index{'' if preview['home_exists'] else ', new'})")
    if preview["clients"]:
        print(f"  Skills:   linked into {', '.join(preview['clients'])}")
    print()


def run(args):
    if not args.json:
        try:
            return _run(args)[0]
        except MissingAnswers as error:
            print(json.dumps(error.result, indent=2, ensure_ascii=False))
            print(f"wayslate: {error}", file=sys.stderr)
            return 2
    # Everything that a person reads goes to standard error, so that standard output is one JSON object.
    try:
        with contextlib.redirect_stdout(sys.stderr):
            code, result = _run(args)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        code = 2 if isinstance(error, MissingAnswers) else 1
        result = getattr(error, "result", None) or {"status": "ERROR", "message": str(error)}
        print(f"wayslate: {error}", file=sys.stderr)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return code


def _welcome(repo, match, known, banner=True):
    if banner:
        print(BANNER if shutil.get_terminal_size().columns >= 78 else "WAYSLATE\n")
    print("Welcome to Wayslate. It keeps what your AI has to know in files that you own.\n")
    if not known:
        return
    context = match[1] if match else repo
    print(f"Wayslate is already set up here. Context: {context}")
    if linked := setup_cases.linked_projects(context):
        print(f"Projects in it: {', '.join(linked)}")
    print()
    for text, command in setup_cases.next_steps(context):
        print(f"  {text + ':':<21} {command}")
    print("\nThis run refreshes what Wayslate writes. Your own files stay as they are.")


def _run(args):
    _apply_answers(args)
    interactive = not args.yes and not args.json and not args.dry_run and not args.answers and _has_terminal()
    repo, match = _find_project(args)
    default_owner = human()
    if args.questions:
        found = setup_cases.questions(repo, default_owner)
        if not args.json:
            print(json.dumps(found, indent=2, ensure_ascii=False))
        return 0, found
    known = bool(match) or own_workspace(repo)
    kind = "project" if known else folder_kind(repo)

    if interactive:
        _welcome(repo, match, known)
        target_dir, projects = _make_plan(args, repo, match, kind, True)
    else:  # a missing answer is said before anything else, so that an assistant can read it
        target_dir, projects = _make_plan(args, repo, match, kind, False)
        _welcome(repo, match, known, banner=not args.json)
    refuse_home(target_dir)
    for project in projects:
        refuse_home(project)
        if target_dir == project or target_dir.is_relative_to(project):
            raise ValueError(
                f"companion context directory ({target_dir}) must be separate from and outside the project ({project}); "
                "pass --context-repo PATH or use --case single"
            )
        if not project.is_dir():
            raise ValueError(f"{project} is not a folder on this computer, so no context can be linked to it")
    vaults = {project for project in projects if detect_obsidian_vault(project)}

    warnings = []
    fresh = not any((target_dir / name).exists() for name in ("CONTEXT.toml", "AI_BOOTSTRAP.md", "CONTEXT.md"))
    if fresh and projects:
        warnings.append(f"this creates a new, empty context in {target_dir}. If this project already has one in another "
                        "repository, clone that one to the same path and run `wayslate start` again. Git needs this folder to be "
                        "gone first.")
    if fresh and (published := publishing_repository(target_dir)):
        warnings.append(f"{published} has a Git remote, so the notes and rules of this context go there with your next commit "
                        "and push. If that repository is public, everybody can read them. "
                        + ("--case project keeps them in a folder of their own." if target_dir == repo else
                           "--context-repo PATH puts them into another folder."))
    warnings += [f"{project} has a context of its own, and that one counts there." for project in projects if own_workspace(project)]
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)

    # A context that exists already has a name, a mode and a goal.
    describe = interactive and not known and not own_workspace(target_dir)
    ask = setup_cases.QUESTIONS
    owner = args.owner or _prompt(ask["owner"].text, default_owner, not interactive or known)
    language = args.language or "auto"
    name = args.name or (projects[0] if len(projects) == 1 else repo).name or "My Project"
    slug = init_project.slugify(name)

    profile = init_project.resolve_profile(target_dir, args.profile, full=args.full, team=args.mode == "team")
    default_mode = init_project.existing_mode(target_dir) or "solo"
    mode = args.mode or ("solo" if profile == "lite" else _prompt(ask["mode"].text, default_mode, not describe).lower())
    if mode not in ("solo", "team"):
        mode = default_mode
    init_project.require_mode(target_dir, mode, minimal=args.minimal)
    state, _ = init_project.surfaces(target_dir, profile)
    goal = args.goal or ""
    if not goal and not (target_dir / state).is_file():
        goal = _prompt(ask["goal"].text, "", not describe)
    pointers = []
    if args.link_code_pointer:
        if not projects or any(git_root(project) != project for project in projects):
            raise ValueError("--link-code-pointer requires a companion workspace and Git worktree root")
        pointers = projects
    elif interactive and not known:
        # In a vault, that file would be a note in its graph. Whoever wants it can still pass the flag.
        able = [project for project in projects if project not in vaults and not _has_link_pointer(project)
                and _can_link_pointer(project, target_dir)]
        if able and _prompt("Add an AGENTS.md that Git ignores to the project, so AI clients find this context?",
                            "no", False).lower() in ("y", "yes"):
            pointers = able
    for project in pointers:
        _check_link_pointer(project, target_dir)

    installed = installed_clients()  # before linking skills, which can create a configured client's folder
    settings = dict(name=name, owner=owner, language=language, entry=[], adapters=None, mode=mode, profile=profile,
                    full=args.full, minimal=args.minimal, goal=goal)
    home_dir = home()
    preview = {"status": "PREVIEW", "context": str(target_dir), "new_folder": not target_dir.exists(),
               "files": init_project.planned(argparse.Namespace(repo=target_dir, **settings)),
               "projects": [str(project) for project in projects], "pointers": [str(project) for project in pointers],
               "name": name, "owner": owner, "mode": mode, "profile": profile, "goal": goal,
               "home": str(home_dir), "home_exists": home_dir.is_dir(),
               "clients": [] if args.no_sync else sorted(installed), "warnings": warnings}
    _show_preview(preview)
    if args.dry_run:
        print("Nothing was changed. Run it again without --dry-run to set it up.")
        return 0, preview
    if describe and _prompt("Set it up? (yes or no)", "yes", False).lower() not in ("y", "yes"):
        print("Nothing was changed.")
        return 2, {**preview, "status": "DECLINED"}

    print("Setting up Wayslate...")
    init_home.run(argparse.Namespace(no_seed=False))
    config_changed = []
    if _set_user_language(home_dir, owner, language, explicit=bool(args.language)):
        config_changed.append("config/humans.toml")

    if not args.no_sync:
        rc = sync_cmd.run(argparse.Namespace(only=None, dry_run=False))
        if rc != 0:
            print("Note: some provider skill links already existed and were kept untouched.")

    def link(folder):
        for project in projects:
            role = VAULT_ROLE if project in vaults else "code_repository"
            if _link_code_source(folder, slug, project, role) == "error":
                raise ValueError(f"cannot link {project} in {target_dir / 'CONTEXT.toml'}; "
                                 "check write access, project IDs and [[sources]] tables, then retry start")

    _generate(target_dir, link, **settings)

    # A source in CONTEXT.toml only names a folder. The vault is searched because it is a knowledge root as well.
    registered = [_register_knowledge_root(home_dir, slug, target_dir, mode, vault=detect_obsidian_vault(target_dir))]
    registered += [_register_knowledge_root(home_dir, f"{slug}-vault", vault, mode, vault=True) for vault in sorted(vaults)]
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
    result = {**preview, "status": "READY", "entry_point": str(target_dir / "AI_BOOTSTRAP.md")}

    if check_rc:
        print(f'Fix the errors above and rerun wayslate check "{target_dir}" before retrying start.', file=sys.stderr)
        return check_rc, {**result, "status": "CHECK_FAILED"}
    for project in projects:
        register_companion(project, target_dir)
        if project in pointers:
            _link_pointer(project, target_dir)
    if not args.no_sync and not args.no_sync_rules:
        _offer_rule_copies(home_dir, installed, not interactive)
    print("\nReady.")
    print(f"  Core rules (universal): {home_dir / 'rules' / 'core.md'}")
    print(f"  Your rules (grows with you): {home_dir / 'rules' / 'user.md'}")
    for project in projects:
        print(f"  {'Obsidian vault' if project in vaults else 'Project'} (kept clean): {project}")
    if projects:
        print(f"  Its context: {target_dir}")
    print(f"  Project entry point: {target_dir / 'AI_BOOTSTRAP.md'}")
    lost = [project for project in projects if project not in pointers and not _has_link_pointer(project)]
    if lost:
        linkable = [project for project in lost if project not in vaults and _can_link_pointer(project, target_dir)]
        print(f"\nAI clients opened in the {'vault' if lost[0] in vaults else 'project'} do not find this context on their own.")
        print(f"  Open them in {target_dir}" + (", or run:" if linkable else "."))
        for project in linkable:
            print(f'    wayslate start "{project}" --link-code-pointer')
        if linkable:
            print("  It adds an AGENTS.md that points to the context and that Git ignores.")
    if not projects and target_dir.name.lower().endswith("-context") and not setup_cases.linked_projects(target_dir):
        beside = project_beside(target_dir)
        print("\nThis context names no project yet. To link one:")
        print("  wayslate start " + (f'"{beside}"' if beside else "PROJECT") + f' --context-repo "{target_dir}"')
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
    return 0, result
