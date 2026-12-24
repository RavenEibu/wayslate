"""Tool-call guard for agent sessions: keep the gate's own surface read-only.

Best-effort layer. The operating system must still deny the agent write access
to the approval state, Git hooks and workspace settings.
"""
import fnmatch
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import unicodedata
from functools import lru_cache

from . import commit_format, receipts
from .hook_clients import MARKERS

# Which environment variables and workspace files belong to which agent client is data: see hook_clients.MARKERS.
AGENT_ENV = {name for marker in MARKERS.values() for name in marker.get("env", ())}
AGENT_ENV_PREFIXES = tuple(prefix for marker in MARKERS.values() for prefix in marker.get("env_prefixes", ()))
# Settings people export in their own shell profile. They say nothing about a running session.
# Match exact names only: an unknown prefixed variable still counts as a session.
STATIC_CONFIG_ENV = {name for marker in MARKERS.values() for name in marker.get("static_env", ())}
# Directories and files that configure agents or hooks inside a workspace.
SETTINGS = tuple(dict.fromkeys(name for marker in MARKERS.values() for name in marker.get("settings", ())))
READ_ONLY = {"read", "grep", "glob", "ls", "list", "view", "search", "websearch", "webfetch"}
SHELL_HINTS = ("bash", "shell", "exec", "command", "terminal", "run")
# Compared without case or underscores: clients spell the same field as file_path, filePath or TargetFile.
PATH_KEYS = {"filepath", "path", "notebookpath", "paths", "file", "files", "filename", "targetfile",
             "absolutepath", "oldpath", "newpath", "destination"}
# Hook payload fields per client. Only one spelling of each may appear in an event.
NAME_KEYS = ("tool_name", "toolName", "tool", "agent_action_name")
INPUT_KEYS = ("tool_input", "toolInput", "toolArgs", "tool_info", "arguments", "args", "input")
# Where a call says its command runs, in the same normalized spelling.
CWD_KEYS = {"cwd", "workdir", "workingdir", "workingdirectory", "directory", "dirpath"}
COMMAND_KEYS = {"command", "commandline", "cmd", "script"}
# Text a tool writes or sends. It may mention any path, so it is not read as a path itself.
CONTENT_KEYS = {"content", "contents", "text", "oldstring", "newstring", "oldstr", "newstr", "oldtext", "newtext",
                "filetext", "codecontent", "newsource", "description", "prompt", "message", "query", "pattern",
                "instruction", "instructions", "explanation"}
SOURCE_KEYS = {"source", "sourcepath", "src", "from", "folder", "directory", "dirpath"}
DESTINATION_KEYS = {"destination", "newpath", "to", "target"}
# Git also accepts any unambiguous abbreviation of --no-verify.
DANGEROUS_COMMAND = re.compile(
    r"\bgate\s+approve\b|hookspath|--no-veri|\.git/hooks|core\.hooks", re.IGNORECASE
)
PATCH_PATH = re.compile(
    r"^[ \t]*(?:\*\*\* (?:(?:Add|Update|Delete) File|Move(?: File)? to):|(?:\+\+\+|---) (?:[ab]/)?|rename (?:from|to) )"
    r"[ \t]*([^\t\r\n]+)", re.IGNORECASE | re.MULTILINE)
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish", "pwsh", "powershell", "cmd", "eval"}
WRAPPERS = {"sudo", "doas", "env", "command", "builtin", "exec", "nohup", "time", "nice", "timeout", "xargs", "busybox"}
KEYWORDS = {"if", "then", "elif", "else", "while", "until", "do", "!", "{"}
REMOVERS = {"rm", "rmdir", "unlink", "shred", "del", "erase", "rd", "ri", "remove-item"}
MOVERS = {"mv", "move", "move-item"}
PERMISSIONS = {"chmod", "chown", "chgrp"}
# A search with one of these deletes selected files, not the whole tree.
FIND_FILTERS = {"-name", "-iname", "-path", "-ipath", "-wholename", "-regex", "-iregex"}
HEREDOC = re.compile(r"""<<-?[ \t]*(["']?)(\w+)\1""")
REMOVING_TOOLS = ("delete", "remove", "trash")
MOVING_TOOLS = ("move", "rename")
MAX_PATH_TEXT = 4096


def in_agent_session(environ=None):
    environ = os.environ if environ is None else environ
    return any(k in AGENT_ENV or (k.startswith(AGENT_ENV_PREFIXES) and k not in STATIC_CONFIG_ENV)
               for k in environ)


def _fold(text):
    """Letter case and Unicode composition do not separate files on every filesystem."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", str(text)).casefold())


@lru_cache(maxsize=4096)
def _parts(path):
    return tuple(_fold(part) for part in path.parts)


def _inside(path, base):
    parts, area = _parts(path), _parts(base)
    return parts[:len(area)] == area


def _key(name):
    return str(name).replace("_", "").replace("-", "").lower()


def _expand(text, base=None):
    """Expand the home directory and environment variables the way a shell or client would."""
    home = str(Path.home())
    text = re.sub(r"(?<![\w/.~-])~(?=[/\\]|$|[\s\"';|&)])", lambda _: home, text)
    text = re.sub(r"\$\{HOME\}|\$HOME\b|\$env:USERPROFILE\b|%USERPROFILE%", lambda _: home, text, flags=re.IGNORECASE)
    if base is not None:
        text = re.sub(r"\$\{PWD\}|\$PWD\b", lambda _: str(base), text)
    return os.path.expandvars(text)


def _resolved(raw, bases):
    """Every location a path could mean, as written and after expansion."""
    found = []
    for base in bases:
        for text in dict.fromkeys((raw, _expand(raw, base))):
            found.append((base / text).resolve())
    return found


def user_files():
    """Files in the person's own folders that the guard depends on: the client files that hold Wayslate hooks, the
    record of which they are, and the personal controls. They are identified by their resolved path, never by name,
    so a folder somewhere else with the same name is a different place. Removing or moving a parent counts too."""
    from . import hooks
    from .common import home
    try:
        files = [*hooks.installed_paths(), hooks.registry_path(), home() / "rules" / "controls.toml"]
        return [Path(path.absolute().parent.resolve() / path.name) for path in files]
    except (OSError, RuntimeError):
        return []


def protected_paths(root, state, extra=()):
    root = Path(root).resolve()
    paths = [Path(state).resolve(), *(Path(p).resolve() for p in extra), *user_files()]
    paths += [(root / name).resolve() for name in SETTINGS]
    return paths


def _entries(value, key=""):
    """Yield (normalized key, string) at any depth: batched edits nest their targets."""
    if isinstance(value, str):
        yield key, value
    elif isinstance(value, dict):
        for name, item in value.items():
            name = _key(name)
            # A path field keeps its meaning for whatever it holds.
            yield from _entries(item, key if key in PATH_KEYS and name not in CONTENT_KEYS else name)
    elif isinstance(value, list):
        for item in value:
            yield from _entries(item, key)


def _tokens(text, posix=True):
    """Split a command into words and operators, or return None when its quoting is unusual."""
    lexer = shlex.shlex(text.replace("\\\r\n", "").replace("\\\n", ""), posix=posix, punctuation_chars="();<>|&\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        tokens = list(lexer)
    except ValueError:
        return None
    if posix:
        return tokens
    return [t[1:-1] if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'" else t for t in tokens]


def _segments(tokens):
    """Yield (separator before it, words) for each simple command."""
    separator, words = "", []
    for token in tokens:
        if token and set(token) <= set("();<>|&\n"):
            if set(token) & set("<>") and not set(token) & set("();\n"):
                continue  # a redirection does not end the command
            yield separator, words
            separator, words = token, []
        else:
            words.append(token)
    yield separator, words


def _program(word):
    name = re.split(r"[/\\]", word)[-1].lower()
    return name[:-4] if name.endswith(".exe") else name


def _commit_skips_hooks(words):
    """Whether these words run ``git commit`` with -n, alone or inside a cluster such as -nm."""
    for start, word in enumerate(words):
        if _program(word) != "git":
            continue
        rest = iter(words[start + 1:])
        for option in rest:
            if option in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"):
                next(rest, None)
            elif not option.startswith("-"):
                break
        else:
            continue
        if option.lower() != "commit":
            continue
        for argument in rest:
            if argument == "--":
                break
            if argument in ("--message", "--file", "--author", "--date", "--template", "--reuse-message",
                            "--reedit-message", "--fixup", "--squash", "--trailer", "--cleanup"):
                next(rest, None)
            elif re.match(r"-[^-]", argument):
                for position, letter in enumerate(argument[1:], 2):
                    if letter == "n":
                        return True
                    if letter in "mFCct":  # takes a value: the rest of the word, or the next one
                        if position == len(argument):
                            next(rest, None)
                        break
                    if letter in "uS":  # takes an optional value inside the same word
                        break
    return False


_POLICY = None  # the project's commit format while decide() runs


def _git_call(words):
    """Return (subcommand, arguments) of the first git command in these words, or None."""
    for start, word in enumerate(words):
        if _program(word) != "git":
            continue
        rest = list(words[start + 1:])
        index = 0
        while index < len(rest):
            option = rest[index]
            if option in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"):
                index += 2
            elif option.startswith("-"):
                index += 1
            else:
                return option.lower(), rest[index + 1:]
    return None


def _format_problem(words):
    """Check a branch creation or a commit message against the project's format."""
    call = _git_call(words)
    if call is None:
        return None
    sub, arguments = call
    try:
        if sub in ("checkout", "switch", "branch"):
            flags = {"checkout": ("-b", "-B"), "switch": ("-c", "-C", "--create", "--force-create"), "branch": ()}[sub]
            names = [a for a in arguments if not a.startswith("-")]
            if sub == "branch" and names and not any(a in ("-d", "-D", "-m", "-M", "-c", "-C", "--delete", "--move", "--copy")
                                                      for a in arguments):
                commit_format.check_branch(_POLICY, names[0])
            elif flags and any(a in flags for a in arguments):
                at = next(i for i, a in enumerate(arguments) if a in flags)
                if at + 1 < len(arguments):
                    commit_format.check_branch(_POLICY, arguments[at + 1])
        elif sub == "commit":
            messages = []
            for position, argument in enumerate(arguments):
                if (argument == "--message" or re.fullmatch(r"-[A-Za-ln-z]*m", argument)) and position + 1 < len(arguments):
                    messages.append(arguments[position + 1])
                elif argument.startswith("--message="):
                    messages.append(argument.partition("=")[2])
                elif re.fullmatch(r"-[A-Za-ln-z]*m.+", argument):
                    messages.append(argument.split("m", 1)[1])
            if messages:
                commit_format.check_subject(_POLICY, messages[0].strip().splitlines()[0] if messages[0].strip() else "")
    except ValueError as error:
        return str(error)
    return None


# ---- Protected repositories: a receipt from the operator for writes, commits, pushes and merge requests ----

_REPOS, _REQUIRED, _STATE, _NEEDS = (), receipts.OPERATIONS, None, []
# Programs whose every path argument is something they change.
WRITE_PROGRAMS = {"mv", "rm", "rmdir", "unlink", "touch", "mkdir", "tee", "truncate", "chmod", "chown", "chgrp",
                  "patch", "ed", "ex", "vi", "vim", "nvim", "nano", "emacs", "shred", "del", "erase", "move",
                  "remove-item", "move-item", "set-content", "add-content", "out-file", "new-item", "ni", "sc", "ac"}
# Programs that only change their last argument, or the directory named by -t.
COPY_PROGRAMS = {"cp", "install", "ln", "rsync", "scp", "copy", "copy-item"}
# Programs that write to the file named after one of these flags.
OUTPUT_FLAGS = {"curl": ("-o", "--output"), "wget": ("-O", "-o", "--output-document", "--output-file")}
IN_PLACE = {"sed", "perl", "ruby", "awk", "gawk"}
REMOTE_SHELLS = {"ssh", "sftp", "mosh", "rsh", "telnet"}
READ_GIT = {"status", "diff", "log", "show", "blame", "rev-parse", "ls-files", "ls-tree", "grep", "describe", "remote",
            "config", "fetch", "add", "branch", "tag", "shortlog", "cat-file", "rev-list", "for-each-ref", "reflog",
            "show-ref", "help", "version", "merge-base", "name-rev", "ls-remote", "check-ignore", "check-attr",
            "count-objects", "diff-tree", "diff-index", "whatchanged", "var", "stripspace", "notes"}
FORGES = {"gh": "pr", "glab": "mr"}
FORGE_WRITES = {"create", "merge", "close", "reopen", "edit", "update", "ready", "draft", "approve", "unapprove",
                "rebase", "revoke", "delete", "review", "comment", "note"}
REMOTE_PATH = re.compile(r"^(?:[\w.-]+@)?[\w.-]{2,}:(?!//)")


class Repo:
    def __init__(self, root, remote=None):
        self.root, self.remote = Path(root).expanduser().resolve(), remote

    def __eq__(self, other):
        return isinstance(other, Repo) and self.root == other.root

    def __hash__(self):
        return hash(self.root)


def parse_repo(text):
    """`PATH` or `PATH=REMOTE`, where REMOTE must appear in one of the repository's remote URLs."""
    path, _, remote = str(text).partition("=")
    return Repo(path, remote or None)


def _repo_of(path):
    return next((repo for repo in _REPOS if _inside(path, repo.root)), None)


def _identity(repo):
    top = Path(receipts.git(repo.root, "rev-parse", "--show-toplevel").decode().strip()).resolve()
    if top != repo.root:
        return False
    return repo.remote is None or repo.remote in receipts.git(repo.root, "remote", "-v").decode()


def _git_dirs(words, bases):
    """Directories a git command runs in: the bases, moved by each -C in order."""
    dirs, start = list(bases), next((i for i, w in enumerate(words) if _program(w) == "git"), None)
    if start is None:
        return dirs
    rest = words[start + 1:]
    for i, word in enumerate(rest):
        if word == "-C" and i + 1 < len(rest):
            dirs = [(d / _expand(rest[i + 1], d)).resolve() for d in dirs]
        elif not word.startswith("-") and (i == 0 or rest[i - 1] not in ("-C", "-c", "--git-dir", "--work-tree")):
            break
    return dirs


def _forge_target(words, bases, program, arguments):
    """Return the repositories a forge command would act on: where it runs, or the one `-R` names."""
    slug = next((arguments[i + 1] for i, a in enumerate(arguments[:-1]) if a in ("-R", "--repo")), None)
    slug = slug or next((a.partition("=")[2] for a in arguments if a.startswith("--repo=")), None)
    found = {repo for base in bases if (repo := _repo_of(base))}
    if slug:
        for repo in _REPOS:
            try:
                if slug.lower().removesuffix(".git") in receipts.git(repo.root, "remote", "-v").decode().lower():
                    found.add(repo)
            except (OSError, ValueError, subprocess.CalledProcessError):
                found.add(repo)  # cannot tell, so protect it
    return found


def _collect(words, bases, redirected):
    """Append what this command needs from the operator to _NEEDS."""
    program, arguments = _command_word(words)
    if not program or program in REMOTE_SHELLS:
        return
    if program == "git":
        call = _git_call(words)
        sub = call[0] if call else ""
        for repo in {r for d in _git_dirs(words, bases) if (r := _repo_of(d))}:
            if sub == "commit":
                if "--dry-run" not in arguments:
                    _NEEDS.append((repo, "commit", None))
            elif sub == "push":
                _NEEDS.append((repo, "push", None))
            elif sub not in READ_GIT:
                _NEEDS.append((repo, "refuse", f"git {sub}"))
        return
    if program in FORGES:
        positional = [a for a in arguments if not a.startswith("-")]
        if positional[:1] == [FORGES[program]] and positional[1:2] and positional[1] in FORGE_WRITES:
            for repo in _forge_target(words, bases, program, arguments):
                _NEEDS.append((repo, "merge-request", [program, *arguments]))
        return
    writes = program in WRITE_PROGRAMS or (
        program in IN_PLACE and any(re.match(r"-[a-zA-Z]*i|--in-place", a) for a in arguments)) or (
        program == "find" and any(a in ("-delete", "-exec", "-execdir", "-fprint", "-fprintf", "-fls") for a in arguments))
    targets = [w for w in redirected if w in words]
    if writes:
        targets += [w for w in words if w != words[0]]
    elif program in COPY_PROGRAMS:
        positional = [a for a in arguments if not a.startswith("-")]
        directory = next((arguments[i + 1] for i, a in enumerate(arguments[:-1]) if a in ("-t", "--target-directory")), None)
        directory = directory or next((a.partition("=")[2] for a in arguments if a.startswith("--target-directory=")), None)
        targets += [directory] if directory else positional[-1:]
    elif program in OUTPUT_FLAGS:
        targets += [arguments[i + 1] for i, a in enumerate(arguments[:-1]) if a in OUTPUT_FLAGS[program]]
    elif program == "dd":
        targets += [a.partition("=")[2] for a in arguments if a.startswith("of=")]
    for word in dict.fromkeys(targets):
        if not word or len(word) > MAX_PATH_TEXT or word in ("/dev/null", "&1", "&2") or word.isdigit():
            continue
        if program in ("scp", "rsync") and REMOTE_PATH.match(word):
            continue  # the other end of a copy lives on another machine
        candidates = [word, word.partition("=")[2]] if "=" in word else [word]
        for path in dict.fromkeys(p for text in candidates if text for p in _resolved(text, bases)):
            if (repo := _repo_of(path)):
                _NEEDS.append((repo, "edit", path.relative_to(repo.root).as_posix() if path != repo.root else "."))


def _enforce():
    """Check every need against the operator's receipts, then spend the single-use ones."""
    spend, edits, merged = [], {}, {}
    try:
        for repo in dict.fromkeys(repo for repo, _, _ in _NEEDS):
            if not _identity(repo):
                return f"Protected repository {repo.root.name}: its identity changed, so it is closed to agents"
        for repo, operation, detail in _NEEDS:
            if operation == "refuse":
                return (f"Protected repository {repo.root.name}: `{detail}` changes history or the working tree, "
                        "so it is refused to agents. Ask the operator")
            if operation not in _REQUIRED:
                continue
            if operation == "edit":
                edits.setdefault(repo, set()).add(detail)
            elif operation == "merge-request":
                merged[(repo, tuple(detail))] = detail
            elif not receipts.peek_any(_STATE, repo.root, operation):
                return f"Protected repository {repo.root.name}: it needs a {operation} receipt from the operator"
        for repo, files in edits.items():
            request = receipts.intent(repo.root, "edit", sorted(files))
            if not receipts.peek(_STATE, request):
                return f"Protected repository {repo.root.name}: it needs an edit receipt for exactly {', '.join(sorted(files))}"
            spend.append(request)
        for (repo, _), words in merged.items():
            request = receipts.intent(repo.root, "merge-request", [], receipts.command_scope(words))
            if not receipts.peek(_STATE, request):
                return f"Protected repository {repo.root.name}: it needs a merge-request receipt for this exact command"
            spend.append(request)
        for request in spend:
            receipts.consume(_STATE, request)
    except (OSError, ValueError, subprocess.CalledProcessError):
        return "Protected repository: the receipt check failed, so the repository stays closed"
    return None


def _command_word(words):
    """Return (program, arguments) after shell keywords, assignments and wrappers such as sudo."""
    for position, word in enumerate(words):
        name = _program(word)
        if name in WRAPPERS:
            # Wrapper options can take values, so look for a command that matters further on.
            for later in range(position + 1, len(words)):
                name = _program(words[later])
                if name in REMOVERS | MOVERS | PERMISSIONS | SHELLS | {"find", "rsync"}:
                    return name, words[later + 1:]
            return "", []
        if name not in KEYWORDS and not re.match(r"[A-Za-z_]\w*=", word):
            return name, words[position + 1:]
    return "", []


def _destroyed(program, arguments):
    """Paths that a deleting, moving or recursive permission command acts on."""
    plain = [a for a in arguments if not a.startswith("-")]
    options = [a.lower() for a in arguments if a.startswith("-")]
    if program in REMOVERS:
        return plain
    if program in MOVERS:
        for position, argument in enumerate(arguments):
            if argument in ("-t", "--target-directory"):
                return [a for a in arguments[:position] + arguments[position + 2:] if not a.startswith("-")]
            if argument.startswith("--target-directory="):
                return plain
        return plain[:-1]
    if program in PERMISSIONS:
        recursive = any(o == "--recursive" or re.match(r"-[a-z]*r", o) for o in options)
        return plain if recursive else []
    if program == "rsync" and any(o.startswith("--del") for o in options):
        return plain[-1:]
    if (program == "find" and FIND_FILTERS.isdisjoint(options)
            and ("-delete" in options or any(_program(a) in REMOVERS for a in arguments))):
        paths = []
        for argument in arguments:
            if argument.startswith(("-", "(", "!")):
                break
            paths.append(argument)
        return paths or ["."]
    return []


def _glob_hits(raw, base, area):
    """Whether a shell pattern would match this protected path or one of its parents."""
    pattern = _parts(Path(os.path.normpath(base / _expand(raw, base))))
    for path in (area, *area.parents):
        parts = _parts(path)
        if len(parts) == len(pattern) and all(
                fnmatch.fnmatchcase(part, wanted) and (part[:1] != "." or wanted[:1] == ".")
                for part, wanted in zip(parts, pattern)):
            return area.exists()
    return False


def _hits_parent(raw, bases, blocked):
    """Whether removing this path would take a protected path with it."""
    if any(c in raw for c in "*?[") and any(_glob_hits(raw, base, area) for base in bases for area in blocked):
        return True
    return any(_inside(area, path) for path in _resolved(raw, bases) for area in blocked)


def _redirect_targets(tokens):
    """Words that follow an output redirection such as > or >>."""
    return {tokens[i + 1] for i, token in enumerate(tokens[:-1])
            if token and set(token) <= set("<>&|") and ">" in token}


def _check_command(tokens, bases, blocked):
    """Follow a command line word by word, including its ``cd`` steps and nested shells."""
    bases, saved = list(bases), []
    redirected = _redirect_targets(tokens)
    for separator, words in _segments(tokens):
        for symbol in separator:
            if symbol == "(":
                saved.append(bases)
            elif symbol == ")" and saved:
                bases = saved.pop()
        if _commit_skips_hooks(words):
            return "Protected command"
        if _POLICY is not None:
            problem = _format_problem(words)
            if problem:
                return problem
        if _REPOS:
            _collect(words, bases, redirected)
        for word in dict.fromkeys(words):
            for value in dict.fromkeys((word, word.partition("=")[2])):
                if value and len(value) <= MAX_PATH_TEXT and any(
                        _inside(path, area) for path in _resolved(value, bases) for area in blocked):
                    return "Protected path"
        program, arguments = _command_word(words)
        if any(_hits_parent(target, bases, blocked) for target in _destroyed(program, arguments)):
            return "Protected path"
        if program in SHELLS:
            for argument in arguments:
                reason = _check_text(argument, bases, blocked) if re.search(r"\s", argument) else None
                if reason:
                    return reason
        if program in ("cd", "pushd", "chdir", "set-location"):
            target = next((a for a in arguments if not a.startswith("-")), None)
            if target is not None:
                moved = [(base / _expand(target, base)).resolve() for base in bases]
                # The step fails when the directory is missing, and the next command still runs here.
                bases = moved if all(path.is_dir() for path in moved) else [*bases, *moved]
    return None


def _without_documents(text):
    """Drop heredoc bodies, which are data, unless a shell reads them."""
    lines = text.split("\n")
    last = {line.strip(): number for number, line in enumerate(lines)}
    kept, number = [], 0
    while number < len(lines):
        line = lines[number]
        number += 1
        opening = HEREDOC.search(line)
        if opening and last.get(opening[2], -1) >= number:
            line = line[:opening.start()] + line[opening.end():]
            read_by_shell = any(_program(word) in SHELLS for word in re.split(r"[\s;|&()]+", line))
            end = number
            while lines[end].strip() != opening[2]:
                end += 1
            kept += [line, *(lines[number:end] if read_by_shell else ())]
            number = end + 1
        else:
            kept.append(line)
    return "\n".join(kept)


def _check_text(text, bases, blocked):
    text = _without_documents(text)
    tokens = _tokens(text)
    if tokens is None:  # unbalanced quotes
        if re.search(r"\bgit\b[^\n;|&]*\bcommit\b[^\n;|&]*\s-[A-Za-z]*n[A-Za-z]*(?!\S)", text):
            return "Protected command"
        tokens = re.sub(r"[\"']", " ", text).replace("\n", " \n ").split(" ")
        tokens = [token for token in tokens if token]
    reason = _check_command(tokens, bases, blocked)
    if not reason and "\\" in text:
        win_tokens = _tokens(text, posix=False)
        if win_tokens:
            reason = _check_command(win_tokens, bases, blocked)
    for match in () if reason else re.finditer(r"\$\(([^()]+)\)|`([^`]+)`", text):
        nested = _tokens(match[1] or match[2])
        reason = reason or (nested and _check_command(nested, bases, blocked))
    return reason or None


def _commands(tool_input):
    """Yield command text, and word lists for clients that split the command themselves."""
    for key, value in tool_input.items():
        if isinstance(value, list) and value and all(isinstance(item, str) for item in value):
            yield value
        elif isinstance(value, str) and _key(key) not in CWD_KEYS | {"description", "explanation"}:
            yield value
        elif isinstance(value, dict):
            yield from _commands(value)
    command, arguments = tool_input.get("command"), tool_input.get("args")
    if isinstance(command, str) and isinstance(arguments, list) and all(isinstance(a, str) for a in arguments):
        yield [*(_tokens(command) or [command]), *arguments]


def normalize(event):
    """Return {tool_name, tool_input, cwd} from any supported client shape, or None if ambiguous."""
    if not isinstance(event, dict):
        return None
    names = [event[key] for key in NAME_KEYS if key in event]
    inputs = [event[key] for key in INPUT_KEYS if key in event]
    if len(names) != 1 or len(inputs) > 1:
        return None
    event = {"tool_name": names[0], "tool_input": inputs[0] if inputs else None, "cwd": event.get("cwd")}
    if not (isinstance(event.get("tool_name"), str) and event["tool_name"].strip()):
        return None
    if isinstance(event["tool_input"], str):  # some clients send their arguments as JSON text
        if event["tool_input"].lstrip().startswith("*** Begin Patch"):
            event["tool_input"] = {"patch": event["tool_input"]}
        else:
            try:
                event["tool_input"] = json.loads(event["tool_input"])
            except ValueError:
                return None
    if not inputs and event["tool_name"].strip().lower() in READ_ONLY:
        event["tool_input"] = {}
    if not isinstance(event["tool_input"], dict) or not isinstance(event["cwd"], (str, type(None))):
        return None
    event["tool_name"] = event["tool_name"].strip().lower()
    return event


def decide(event, root, state, extra=(), policy=None, repos=(), required=receipts.OPERATIONS):
    """Return a denial reason, or None when the call may proceed."""
    global _POLICY, _REPOS, _REQUIRED, _STATE, _NEEDS
    _POLICY, _REPOS, _REQUIRED, _STATE, _NEEDS = policy, tuple(repos), tuple(required), Path(state).resolve(), []
    try:
        reason = _decide(event, root, state, extra)
        if reason is None and _NEEDS:
            reason = _enforce()
        return reason
    finally:
        _POLICY, _REPOS, _REQUIRED, _STATE, _NEEDS = None, (), receipts.OPERATIONS, None, []


def _decide(event, root, state, extra=()):
    event = normalize(event)
    if event is None:
        return "Unrecognized tool call"
    name = event["tool_name"]
    if name in READ_ONLY:
        return None
    root, tool_input = Path(root).resolve(), event["tool_input"]
    blocked = protected_paths(root, state, extra)
    # Some clients put the directory inside the tool input. The agent controls that one,
    # so it adds a reading of each relative path and never replaces the event's own.
    bases = [root / _expand(event["cwd"] or ".")]
    keys = {_key(key) for key in tool_input}
    shell = any(hint in name for hint in SHELL_HINTS) or not COMMAND_KEYS.isdisjoint(keys)
    for key, value in tool_input.items():
        if _key(key) in CWD_KEYS and isinstance(value, str):
            bases.append(bases[0] / _expand(value))
    if shell and any(_inside(base.resolve(), area) for base in bases for area in blocked):
        return "Protected path"
    removes, moves = (any(word in name for word in group) for group in (REMOVING_TOOLS, MOVING_TOOLS))
    # A move may put a file into a parent directory. Only its source is at risk.
    at_risk = PATH_KEYS | SOURCE_KEYS | DESTINATION_KEYS if removes else (PATH_KEYS | SOURCE_KEYS) - DESTINATION_KEYS
    entries = list(_entries(tool_input))
    for key, text in entries:
        paths = [match[1].strip().strip("\"'") for match in PATCH_PATH.finditer(text)
                 if key not in CONTENT_KEYS or "patch" in name]
        if key in PATH_KEYS or (key not in CONTENT_KEYS and "\n" not in text and len(text) <= MAX_PATH_TEXT):
            paths.append(text)
        for raw in paths:
            if any(_inside(path, area) for path in _resolved(raw, bases) for area in blocked):
                return "Protected path"
        if _REPOS and not shell:
            explicit = [match[1].strip().strip("\"'") for match in PATCH_PATH.finditer(text)
                        if key not in CONTENT_KEYS or "patch" in name]
            if key in PATH_KEYS | SOURCE_KEYS | DESTINATION_KEYS:
                explicit.append(text)
            for raw in explicit:
                for path in dict.fromkeys(_resolved(raw, bases)):
                    if (repo := _repo_of(path)):
                        _NEEDS.append((repo, "edit", path.relative_to(repo.root).as_posix() if path != repo.root else "."))
        if (removes or moves) and key in at_risk and any(_hits_parent(raw, bases, blocked) for raw in paths):
            return "Protected path"
    texts = [text for _, text in entries]
    if shell:
        # A shell can change directory first, so match a nested file by its own name.
        names = [re.compile(r"(?<![\w.-])" + re.escape(Path(n).name) + r"(?![\w-])", re.IGNORECASE) for n in SETTINGS]
        for text in texts:
            if DANGEROUS_COMMAND.search(text):
                return "Protected command"
            if any(n.search(text) for n in names):
                return "Protected path"
        for command in _commands(tool_input):
            reason = (_check_command(command, bases, blocked) if isinstance(command, list)
                      else _check_text(command, bases, blocked))
            if reason:
                return reason
    for text in texts:
        seen = _fold(text) + "\n" + _fold(_expand(text))
        if any(_fold(spelling) in seen for area in blocked for spelling in (area, area.as_posix())):
            return "Protected path"
    return None


PROTECTED = ("Protected path", "Protected command", "Unrecognized tool call")


def _repos(args):
    from . import controls
    from .standing_rules import nearest_workspace
    project = getattr(args, "project", None)
    if project is None and (workspace := nearest_workspace(Path.cwd())):
        project = workspace / "CONTEXT.toml"
    merged = controls.effective(project)
    repos = [parse_repo(text) for text in (*merged["protect_repos"], *(getattr(args, "protect_repo", None) or []))]
    return repos, tuple(merged["require_receipt"]) or receipts.OPERATIONS


def run(args):
    try:
        event = json.load(sys.stdin)
    except ValueError:
        event = None
    try:
        policy = commit_format.load(args.policy) if getattr(args, "policy", None) else None
        repos, required = _repos(args)
        reason = decide(event, args.root, args.state, args.protect, policy, repos, required)
    except (OSError, RuntimeError, TypeError, ValueError):
        # A hook that crashes lets the call through, so an unreadable event is a denial.
        reason = "Unrecognized tool call"
    if reason:
        reason += ": the gate surface is read-only for agents." if reason in PROTECTED else ""
        print(f"{reason}\nThe call did not run. Say so in your reply.", file=sys.stderr)
        return 2
    return 0


def add_arguments(parser):
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--protect", type=Path, action="append", default=[])
    parser.add_argument("--policy", type=Path, help="TOML file with [commit_format]: check branch names and commit subjects")
    parser.add_argument("--protect-repo", action="append", metavar="PATH[=REMOTE]",
                        help="repository that needs the operator's receipt to write, commit, push or open a merge request")
    parser.add_argument("--project", type=Path, help="CONTEXT.toml with [controls] (default: the workspace's)")
