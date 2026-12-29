"""The ways to set up a workspace. The menu, the options, the questions for an assistant and the guide all read them from here."""
import json
import os
import shutil
import textwrap
from pathlib import Path
from typing import NamedTuple

from .common import companion_for, git, git_root, is_link, own_workspace, read_toml


class Question(NamedTuple):
    id: str  # also its key in a file for --answers
    text: str
    option: str
    kind: str = "text"  # text, choice, folder or folders
    options: tuple = ()
    default: str = ""


class Case(NamedTuple):
    id: str
    title: str
    detail: str
    context: str  # where it goes: "beside" the project, "here", or "existing"
    questions: tuple
    required: tuple = ()
    required_in_empty: tuple = ()  # what only a folder that holds no project yet leaves open


QUESTIONS = {question.id: question for question in (
    Question("projects", "Folder of the {other}project", "--project-repo", "folders"),
    Question("context", "Folder of that context", "--context-repo", "folder"),
    Question("name", "What is the project called?", "--name"),
    Question("owner", "Your name or public alias", "--owner"),
    Question("mode", "Do you work on it alone or with a team? (solo or team)", "--mode", "choice", ("solo", "team"), "solo"),
    Question("goal", "Goal (one line, optional)", "--goal"),
)}
ABOUT = ("name", "owner", "mode", "goal")
CASES = (
    Case("project", "A project that I already have",
         "Its context goes into a folder of its own. The project gets no new files.",
         "beside", ("projects", *ABOUT), required_in_empty=("projects",)),
    Case("several", "Several projects that share one context",
         "One folder for the context, linked to each project.",
         "beside", ("projects", *ABOUT), required=("projects",)),
    Case("single", "Everything in one folder",
         "For something personal and private, or to keep the context inside a project on purpose.",
         "here", ABOUT),
    Case("join", "Join a context that already exists",
         "One from another computer or from your team. Clone or copy it to this computer first.",
         "existing", ("context", "owner"), required=("context",)),
)
CASE = {case.id: case for case in CASES}

# Files that people keep to read, look at or listen to. A project is everything else, whatever language or program made it,
# so this list never has to know a language.
DOCUMENT_SUFFIXES = frozenset(
    ".md .markdown .txt .rst .org .adoc .tex .bib .rtf .pdf .doc .docx .odt .pages .epub .xls .xlsx .ods .numbers .csv .tsv "
    ".ppt .pptx .odp .key .gdoc .gsheet .gslides .png .jpg .jpeg .gif .webp .svg .heic .bmp .tif .tiff .mp3 .m4a .wav .ogg "
    ".flac .mp4 .mov .mkv .webm .ics .vcf .eml .url .webloc".split())
DOCUMENT_NAMES = frozenset(("readme", "license", "licence", "copying", "notice", "authors", "contributors", "changelog",
                            "contributing", "todo", "notes", "thumbs.db", "desktop.ini",
                            "context.toml", "deployment.json"))  # these two are files of a context
# Hidden files that a repository of notes can have as well: settings of Git, of editors, of note apps and of AI clients.
HIDDEN_SETTINGS = frozenset((
    ".gitignore", ".gitattributes", ".gitmodules", ".gitkeep", ".keep", ".mailmap", ".editorconfig", ".ds_store", ".nojekyll",
    ".github", ".vscode", ".idea", ".obsidian", ".trash", ".logseq", ".stfolder", ".stignore", ".prettierrc", ".prettierignore",
    ".markdownlint.json", ".markdownlint.yaml", ".markdownlintignore", ".claude", ".codex", ".gemini", ".cursor", ".windsurf",
    ".windsurfrules", ".cursorrules", ".agents", ".mcp.json"))
LOOK_AT_MOST = 20_000  # files, before a folder that holds only documents so far counts as one that does


def detect_obsidian_vault(repo: Path) -> bool:
    """Whether Obsidian opened this folder as a vault. Ask this before looking for code: a vault can hold scripts too."""
    return (repo / ".obsidian").is_dir()


def _is_document(name: str) -> bool:
    lowered = name.lower()
    # People put the single-file Wayslate next to their notes to run it there.
    return (lowered in DOCUMENT_NAMES or Path(lowered).suffix in DOCUMENT_SUFFIXES
            or lowered.startswith("wayslate") and lowered.endswith(".pyz"))


def _hidden_work(folder: Path) -> list[str]:
    """The hidden entries at the top of a repository that Git tracks and that are its content, as in one for dotfiles."""
    try:
        listed = git(folder, "-c", "core.fsmonitor=false", "ls-files", "-z", "--", ".", check=False)
    except FileNotFoundError:
        return []
    found = {}
    for path in map(os.fsdecode, filter(None, listed.stdout.split(b"\0"))):
        parts = path.split("/")
        # Settings that lie deeper, as those of a vault in a subfolder, are settings too.
        if (any(part.startswith(".") for part in parts) and not any(part.lower() in HIDDEN_SETTINGS for part in parts)
                and not _is_document(parts[-1])):
            found[parts[0] + ("/" if len(parts) > 1 else "")] = None
    return list(found)


def project_files(folder: Path) -> list[str]:
    """What makes a folder a project: each entry at its top that is no document, or that holds a file that is none.

    A folder of notes, pictures or spreadsheets has none. Hidden files count only when they are the content of a repository,
    and so do the workflows of a forge.
    """
    if not folder.is_dir():
        return []
    looked = 0
    versioned = (folder / ".git").exists()

    def holds_work(directory: Path) -> bool:
        nonlocal looked
        for place, folders, files in os.walk(directory):
            if not versioned and (owns(Path(place)) or (Path(place) / ".git").exists()):
                folders.clear()  # a project that only lies in this folder, as in one that collects several
                continue
            folders[:] = sorted(name for name in folders if not name.startswith("."))
            if any(not name.startswith(".") and not _is_document(name) for name in files):
                return True
            looked += len(files)
            if looked > LOOK_AT_MOST:
                break
        return False

    found = [".github/workflows/"] if (folder / ".github" / "workflows").is_dir() else []
    try:
        entries = sorted(folder.iterdir())
    except OSError:
        return found
    files = [item.name for item in entries if not item.name.startswith(".") and item.is_file() and not _is_document(item.name)]
    # The files of the folder itself say enough, so nothing below it is read then.
    found += files or ([] if found else [f"{item.name}/" for item in entries if not item.name.startswith(".")
                                         and item.is_dir() and not is_link(item) and holds_work(item)])
    return found or (_hidden_work(folder) if versioned else [])


# A folder with one of these is a package of its own. A Makefile or a requirements.txt inside src/ is not.
PACKAGE_FILES = ("pyproject.toml", "setup.py", "package.json", "Cargo.toml", "go.mod", "pom.xml", "build.gradle",
                 "build.gradle.kts", "composer.json", "Gemfile")


def owns(folder: Path) -> bool:
    """Whether a folder is a project of its own, whatever lies around it."""
    return detect_obsidian_vault(folder) or any((folder / name).is_file() for name in ("CONTEXT.toml", "AI_BOOTSTRAP.md", *PACKAGE_FILES))


def companion_context_path(repo: Path) -> Path:
    """Return the sibling <repo>-context path; reject filesystem roots."""
    resolved = repo.expanduser().resolve()
    if resolved.parent == resolved or not resolved.name:
        raise ValueError(f"cannot derive companion context path for filesystem root: {resolved}")
    if resolved.name.lower().endswith("-context"):
        return resolved
    return resolved.parent / f"{resolved.name}-context"


# What a folder is, before anybody chose anything.
FOUND = {
    "project": "It holds a project ({files}).",
    "vault": "It is an Obsidian vault.",
    "context": "Its name says that it is for a context.",
    "new": "It is empty.",
    "documents": "It holds documents and no project.",
}


def is_context(folder: Path) -> bool:
    return (folder / "AI_BOOTSTRAP.md").is_file() or own_workspace(folder)


def folder_kind(repo: Path) -> str:
    if repo.name.lower().endswith("-context") or repo.parent == repo:
        return "context"
    if detect_obsidian_vault(repo):
        return "vault"
    if project_files(repo):
        return "project"
    try:
        return "documents" if any(not item.name.startswith(".") for item in repo.iterdir()) else "new"
    except OSError:
        return "new"


def waits(kind: str) -> bool:
    """Whether a folder has no project of its own, so that it can hold the context of another one."""
    return kind in ("new", "context")


def project_beside(context: Path) -> Path | None:
    """The folder whose context this one is, going by its name."""
    if not context.name.lower().endswith("-context"):
        return None
    name = context.name[:-len("-context")]
    return context.with_name(name) if name and context.with_name(name).is_dir() else None


def publishing_repository(folder: Path) -> Path | None:
    """The Git repository with a remote that a folder belongs to, also when the folder does not exist yet."""
    place = next((place for place in (folder, *folder.parents) if place.is_dir()), None)
    top = git_root(place) if place else None
    return top if top and git(top, "remote", check=False).stdout.strip() else None


def suggested(repo: Path, kind: str) -> str:
    """The case that fits a folder, as far as the folder can tell."""
    return "project" if kind in ("project", "vault") or kind == "context" and project_beside(repo) else "single"


def text_of(question: Question, kind: str) -> str:
    return question.text.format(other="" if waits(kind) else "other ")


def required(case: Case, kind: str) -> tuple:
    return case.required + (case.required_in_empty if waits(kind) else ())


def context_folder(case: Case, repo: Path, kind: str) -> Path | None:
    if case.context == "beside" and not waits(kind):
        return companion_context_path(repo)
    return None if case.context == "existing" else repo


def note(case: Case, repo: Path) -> str:
    """What somebody has to know about a case in this folder before choosing it. Whether a remote is public, only they know."""
    if case.context == "here" and publishing_repository(repo):
        return "This folder has a Git remote, so choose this only if that repository is private."
    return ""


class Plan(NamedTuple):
    context: Path
    projects: list  # the folders that this context is about, unless it is the context itself


def plan(case: Case, repo: Path, kind: str, projects=(), context: Path | None = None) -> Plan:
    """Where a case puts the context, and what it links to it. Only a wrong answer stops it, never a missing one."""
    if case.context == "existing" and not (context != repo and is_context(context)):
        raise ValueError(f"{context} holds no Wayslate context. Clone or copy the context to this computer first, for example: "
                         f'git clone ADDRESS "{companion_context_path(repo)}"')
    if case.context != "here" and (context or not waits(kind)):
        projects = (repo, *projects)
    return Plan(context or context_folder(case, repo, kind), list(dict.fromkeys(projects)))


def configured(repo: Path) -> Path | None:
    """The context that a folder already has, its own or the one registered for it."""
    match = companion_for(repo)
    return match[1] if match else repo if own_workspace(repo) else None


def linked_projects(context: Path) -> list[str]:
    try:
        sources = read_toml(context / "CONTEXT.toml").get("sources", [])
        return [str(source.get("path") or source.get("repository")) for source in sources if isinstance(source, dict)]
    except (OSError, ValueError, AttributeError):
        return []


def next_steps(context: Path) -> list[tuple[str, str]]:
    return [("Add a project to it", f'wayslate start PROJECT --case join --context-repo "{context}"'),
            ("Check it", f'wayslate check "{context}"'),
            ("Connect AI clients", "wayslate connect --all --dry-run")]


def questions(repo: Path, owner: str) -> dict:
    """Everything an assistant needs to set this up for somebody who sees no terminal. It reads and changes nothing."""
    result = {"format": "wayslate-start/1", "folder": str(repo)}
    context = configured(repo)
    if context:
        return {**result, "status": "CONFIGURED", "context": str(context), "projects": linked_projects(context),
                "next": [{"text": text, "command": command} for text, command in next_steps(context)]}
    kind = folder_kind(repo)
    beside = project_beside(repo)
    defaults = {"owner": owner, "name": (beside or repo).name, "projects": [str(beside)] if beside else []}
    asked = {question.id: {"text": text_of(question, kind), "option": question.option, "type": question.kind,
                           **({"options": list(question.options)} if question.options else {}),
                           "default": defaults.get(question.id, question.default) or None} for question in QUESTIONS.values()}
    cases = []
    for case in CASES:
        folder = context_folder(case, repo, kind)
        # In the first case, the project is this folder itself, unless it holds none.
        ids = [name for name in case.questions if name != "projects" or name in required(case, kind)]
        cases.append({"id": case.id, "title": case.title, "detail": case.detail, "note": note(case, repo) or None,
                      "context": str(folder) if folder else None, "questions": ids, "required": list(required(case, kind))})
    here = f'wayslate start "{repo}"'
    return {**result, "status": "NEW", "found": kind, "evidence": project_files(repo)[:3] if kind == "project" else [],
            "suggested": suggested(repo, kind), "cases": cases, "questions": asked,
            "steps": ["Ask the person which case fits and then its questions, in their language. Do not choose for them.",
                      f"Preview, which writes nothing: {here} --case ID [OPTION ANSWER ...] --dry-run --json",
                      f"Create it: {here} --case ID [OPTION ANSWER ...] --yes --json",
                      "Instead of options, --answers FILE takes a JSON object with \"case\" and the ids as keys."]}


def missing(case: Case, kind: str, answers: dict) -> list[dict]:
    return [{"id": question.id, "text": text_of(question, kind), "option": question.option}
            for question in map(QUESTIONS.get, required(case, kind)) if not answers.get(question.id)]


def read_answers(source: str, text: str) -> dict:
    """The answers of a file for --answers, checked against the questions."""
    try:
        answers = json.loads(text)
    except ValueError as error:
        raise ValueError(f"{source} is not valid JSON: {error}") from None
    if not isinstance(answers, dict):
        raise ValueError(f"{source} has to hold one JSON object")
    unknown = sorted(set(answers) - {"case", *QUESTIONS})
    if unknown:
        raise ValueError(f"{source} has unknown answers: {', '.join(unknown)}. Choose from case, {', '.join(QUESTIONS)}")
    for key, value in answers.items():
        many = key in QUESTIONS and QUESTIONS[key].kind == "folders"
        if value is not None and not (isinstance(value, list) and all(isinstance(item, str) for item in value) if many
                                      else isinstance(value, str)):
            raise ValueError(f"{source}: {key} has to be {'a list of texts' if many else 'a text'}")
        allowed = tuple(CASE) if key == "case" else QUESTIONS[key].options
        if value is not None and allowed and value not in allowed:
            raise ValueError(f"{source}: {key} has to be one of {', '.join(allowed)}")
    return {key: value for key, value in answers.items() if value is not None}


def guide_table() -> str:
    """The table in docs/cli.md."""
    rows = [f"| {number} | {case.title} | {case.detail} | `--case {case.id}` |" for number, case in enumerate(CASES, 1)]
    return "\n".join(["| Menu | What you set up | In short | Option |", "|---|---|---|---|", *rows])


# The menu for a person at a terminal.

def say(text, indent="", first=None):
    width = min(shutil.get_terminal_size().columns, 80) - 1
    print(textwrap.fill(text, max(width, 30), initial_indent=indent if first is None else first, subsequent_indent=indent,
                        break_long_words=False, break_on_hyphens=False))


def _ask_folder(question, default=None, *, optional=False):
    """A folder that exists. The person gets three tries, so a script that answers wrongly does not run forever."""
    for _ in range(3):
        answer = input(f"{question}{f' [{default}]' if default else ''}: ").strip().strip("\"'")
        if not answer and optional:
            return None
        if answer or default:
            folder = Path(answer or default).expanduser().resolve()
            if folder.is_dir():
                return folder
            print(f"{folder} is not a folder on this computer.")
    raise ValueError("no folder was chosen, and nothing was changed. Run `wayslate start` again when you have it")


def greet(repo: Path, kind: str) -> Plan:
    """Let the person choose what Wayslate is for in this folder."""
    fits = suggested(repo, kind)
    print(f"This folder: {repo}")
    say(FOUND[kind].format(files=", ".join(project_files(repo)[:3]) if kind == "project" else ""))
    print("\nWhat do you want to set up?\n")
    for number, case in enumerate(CASES, 1):
        say(f"{number}. {case.title}{' (suggested)' if case.id == fits else ''}", "     ", "  ")
        say(" ".join(filter(None, (case.detail, note(case, repo)))), "     ")
    print()
    try:
        for _ in range(3):
            default = 1 + list(CASE).index(fits)
            answer = input(f"Your choice, 1 to {len(CASES)} [{default}]: ").strip() or str(default)
            if answer in map(str, range(1, len(CASES) + 1)):
                break
            print("Type one of the numbers, or press Enter.")
        else:
            raise ValueError("no choice was made, and nothing was changed")
        case = CASES[int(answer) - 1]
        projects, context = [], None
        if "projects" in required(case, kind):
            beside = project_beside(repo) if waits(kind) else None
            projects.append(_ask_folder(text_of(QUESTIONS["projects"], kind), beside))
            while case.id == "several" and (folder := _ask_folder("Another one? (Enter when there are no more)", optional=True)):
                projects.append(folder)
        if "context" in required(case, kind):
            beside = companion_context_path(repo)
            context = _ask_folder(QUESTIONS["context"].text, beside if beside != repo and is_context(beside) else None)
    except EOFError:
        raise ValueError("the answers ended before the setup was complete, and nothing was changed") from None
    return plan(case, repo, kind, projects, context)
