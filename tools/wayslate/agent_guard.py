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
from urllib.parse import unquote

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
READ_ONLY = {"read", "grep", "glob", "ls", "list", "view", "search", "websearch", "webfetch", "find",
             "read_file", "read_many_files", "list_directory", "grep_search", "search_file_content", "web_fetch",
             "google_web_search", "read_mcp_resource", "list_mcp_resources"}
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
# Where a review tool takes its verdict.
VERDICT_KEYS = {"method", "event", "verdict", "action", "state", "decision"}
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
WINDOWS_SHELLS, PLAIN_SHELLS = {"pwsh", "powershell", "cmd"}, {"sh", "dash"}
LOOPS = {"for", "while", "until", "select"}
WRAPPERS = {"sudo", "doas", "env", "command", "builtin", "exec", "nohup", "time", "nice", "timeout", "xargs", "busybox"}
KEYWORDS = {"if", "then", "elif", "else", "while", "until", "do", "!", "{"}
REMOVERS = {"rm", "rmdir", "unlink", "shred", "del", "erase", "rd", "ri", "remove-item"}
MOVERS = {"mv", "move", "move-item"}
PERMISSIONS = {"chmod", "chown", "chgrp"}
# A search with one of these deletes selected files, not the whole tree.
FIND_FILTERS = {"-name", "-iname", "-path", "-ipath", "-wholename", "-regex", "-iregex"}
DESCRIPTOR = re.compile(r"(?<![^\s;&|()<>])\d+(?=[<>])")
DISGUISE, SHOW = {60: "\ue000", 62: "\ue001"}, {0xe000: "<", 0xe001: ">"}
HEREDOC = re.compile(r"""<<-?[ \t]*(["']?)(\w+)\1""")
REMOVING_TOOLS = ("delete", "remove", "trash")
MOVING_TOOLS = ("move", "rename")
MAX_PATH_TEXT = 4096


def session_sign(environ=None):
    """The name of the variable that shows an agent session, or None. A refusal names it, so that a person can find it."""
    environ = os.environ if environ is None else environ
    signs = [k for k in environ if k in AGENT_ENV or (k.startswith(AGENT_ENV_PREFIXES) and k not in STATIC_CONFIG_ENV)]
    return min(signs, key=lambda k: (k not in AGENT_ENV, k), default=None)


def in_agent_session(environ=None):
    return session_sign(environ) is not None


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


def _literal(text, posix=True):
    """For each character of a command, whether quotes or a backslash take its special meaning away."""
    marks, quote, escaped = bytearray(len(text)), "", False
    for position, char in enumerate(text):
        marks[position] = escaped or bool(quote)
        if escaped:
            escaped = False
        elif posix and char == "\\" and quote != "'":
            escaped = True
        elif quote:
            quote = "" if char == quote else quote
        elif char in "\"'":
            quote = char
    return marks


def _tokens(text, posix=True):
    """Split a command into words and operators, or return None when its quoting is unusual.

    In a word, a `<` or `>` that redirects nothing, as in `grep ">" FILE`, stays disguised until _segments yields it.
    """
    text = text.replace("\\\r\n", "").replace("\\\n", "")
    if "<" in text or ">" in text:
        text = "".join(char.translate(DISGUISE) if mark else char for char, mark in zip(text, _literal(text, posix)))
        text = DESCRIPTOR.sub("", text)  # the 2 of `2>log`. In `rm 2 >log`, the 2 is a file
    lexer = shlex.shlex(text, posix=posix, punctuation_chars="();<>|&\n")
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
    """Yield (separator before it, all its words, its words without redirections) for each simple command."""
    separator, words, command, file_next = "", [], [], False
    for token in tokens:
        if token and set(token) <= set("();<>|&\n"):
            if not set(token) & set("<>") or set(token) & set("();\n"):  # a redirection does not end the command
                yield separator, words, command
                separator, words, command = token, [], []
            file_next = bool(re.search(r"[<>][|&]?$", token))
        else:
            words.append(token.translate(SHOW))
            if not file_next:
                command.append(words[-1])
            file_next = False
    yield separator, words, command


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
_WINDOWS = False  # whether the shell of this call reads a backslash as part of a path
# Programs whose every path argument is something they change.
WRITE_PROGRAMS = {"mv", "rm", "rmdir", "unlink", "touch", "mkdir", "tee", "truncate", "chmod", "chown", "chgrp",
                  "patch", "ed", "ex", "vi", "vim", "nvim", "nano", "emacs", "shred", "del", "erase", "move",
                  "remove-item", "move-item", "set-content", "add-content", "out-file", "new-item", "ni", "sc", "ac"}
# Programs that only change their last argument, or the directory named by -t.
COPY_PROGRAMS = {"cp", "install", "ln", "rsync", "scp", "copy", "copy-item"}
IN_PLACE = {"sed": "ef", "perl": "Ee", "ruby": "e", "awk": "f", "gawk": "Eef"}  # and the options that hold the program text
EDITORS = {"ed", "ex", "vi", "vim", "nvim", "nano", "emacs"}
# Programs that change nothing when `find -exec` runs them. Any other one that the guard does not know may change files.
READERS = {"grep", "egrep", "fgrep", "rg", "cat", "head", "tail", "wc", "ls", "stat", "file", "du", "echo", "basename",
           "dirname", "readlink", "realpath", "md5sum", "sha1sum", "sha256sum"}
# Short options that take a value, in the same word or in the next one: for programs that change files, for the ones that
# reach a forge or a registry, and for wrappers.
OPTION_VALUES = {
    "mv": "St", "cp": "St", "ln": "St", "install": "Sgmot", "rsync": "BMTef", "mkdir": "m", "touch": "Adrt",
    "truncate": "rs", "shred": "ns", "patch": "BDFVYdgioprxz", "ed": "p",
    **dict.fromkeys(("ex", "vi", "vim", "nvim"), "PSTUWcituw"),
    "sed": "efl", "perl": "EIe", "ruby": "CEIer", "awk": "Fefilv", "gawk": "EFefilv",
    "curl": "ACDEFHKPQTUXYbcdemortuwxyz", "wget": "ABDIOPQRTUXaeilotw",
    "gh": "AFRbt", "glab": "Rm", "api": "FHXfpqt", "npm": "Cw", "pnpm": "CF", "poetry": "CP", "python": "WXcm",
    "sudo": "CDRTUacghprtu", "doas": "Cau", "env": "CPSu", "timeout": "ks", "nice": "n", "xargs": "EIJLPRSadns",
    "exec": "a", "time": "fo"}
# Options whose value can only be in the same word, such as the backup suffix of `sed -i.bak`.
ATTACHED_VALUES = {"sed": "Ii", "perl": "CDFMVdimx", "ruby": "FKTWix", "xargs": "eil"}
LONG_VALUES = {f"--{name}" for name in (
    "target-directory suffix group mode owner strip-program date reference time size iterations random-source from "
    "directory input output strip reject-file fuzz ifdef prefix basename-prefix version-control reject-format "
    "expression file line-length source include assign field-separator load "
    "exclude filter exclude-from include-from files-from rsh chmod chown temp-dir partial-dir log-file "
    "dump-header cookie-jar output-dir trace trace-ascii etag-save stderr output-document output-file append-output "
    "directory-prefix "
    "user host prompt chdir chroot role type close-from command-timeout other-user unset split-string signal kill-after "
    "adjustment arg-file delimiter max-args max-chars max-procs process-slot-var format").split()}
SERVICE_VALUES = {f"--{name}" for name in (
    "repo match-head-commit sha author-email body body-file subject message squash-message title "
    "method field raw-field form input header jq template preview cache hostname "
    "request data data-raw data-binary data-urlencode data-ascii json form-string upload-file url user "
    "post-data post-file body-data output dump-header cookie-jar trace trace-ascii etag-save stderr output-dir "
    "output-document output-file append-output directory-prefix "
    "prefix workspace filter registry tag access otp cwd dir directory project").split()}
# Options whose value is a file or folder that the command changes.
CHANGED_SHORT = {"mv": "t", "cp": "t", "ln": "t", "install": "t", "patch": "dor", "curl": "Dco", "wget": "Oao"}
CHANGED_LONG = ("--target-directory", "--directory", "--output", "--reject-file", "--dump-header", "--cookie-jar",
                "--output-dir", "--trace", "--trace-ascii", "--etag-save", "--stderr", "--output-document", "--output-file",
                "--append-output")
REMOTE_SHELLS = {"ssh", "sftp", "mosh", "rsh", "telnet"}
READ_GIT = {"status", "diff", "log", "show", "blame", "rev-parse", "ls-files", "ls-tree", "grep", "describe", "remote",
            "config", "fetch", "add", "branch", "tag", "shortlog", "cat-file", "rev-list", "for-each-ref", "reflog",
            "show-ref", "help", "version", "merge-base", "name-rev", "ls-remote", "check-ignore", "check-attr",
            "count-objects", "diff-tree", "diff-index", "whatchanged", "var", "stripspace", "notes"}
FORGES = {"gh": "pr", "glab": "mr"}
FORGE_WRITES = {"create", "new", "merge", "accept", "close", "reopen", "edit", "update", "update-branch", "ready", "draft",
                "approve", "unapprove", "rebase", "revoke", "revert", "delete", "del", "review", "comment", "note"}
# Releases, workflow runs and the repository itself. Like a merge request, each needs a receipt for the exact command.
FORGE_RUNS = {"gh": {("release", verb) for verb in ("create", "new", "edit", "upload", "delete", "delete-asset")}
              | {("workflow", verb) for verb in ("run", "enable", "disable")}
              | {("repo", verb) for verb in ("edit", "delete", "archive", "unarchive", "rename", "sync")},
              "glab": {("release", verb) for verb in ("create", "upload", "delete")}
              | {("ci", verb) for verb in ("run", "create", "run-trig")}
              | {("repo", verb) for verb in ("update", "delete", "transfer", "mirror", "publish")}}
# Programs that send a package to a registry, with the verb that does it, and programs that can run one of them.
PUBLISHERS = {"twine": "upload", "gem": "push", **dict.fromkeys(
    ("npm", "pnpm", "yarn", "bun", "lerna", "changeset", "uv", "poetry", "pdm", "hatch", "flit", "cargo"), "publish")}
RUNNERS = {"npx", "bunx", "yarn", "pnpm", "uv", "uvx", "pipx", "poetry", "pdm", "hatch"}
API_CLIENTS = {"curl", "wget"}
SERVICES = {"api", *FORGES, *PUBLISHERS, *RUNNERS, *API_CLIENTS}
API_BODY = ("--field", "--raw-field", "--form", "--form-string", "--input", "--data", "--data-raw", "--data-binary",
            "--data-urlencode", "--data-ascii", "--json", "--upload-file", "--post-data", "--post-file", "--body-data",
            "--body-file")
# Calls to a forge's API that stand for a button that a person presses. No receipt opens them.
PERSON_ROUTE = re.compile(
    r"/(?:actions/runs/[^/]+/(?:approve|pending_deployments|deployment_protection_rule)|jobs/[^/]+/play"
    r"|deployments/[^/]+/approval|merge_requests/[^/]+/approve|pulls/[^/]+/reviews/[^/]+/dismissals)(?=$|[?#])", re.I)
REVIEW_ROUTE = re.compile(r"/pulls/[^/]+/reviews(?=$|[/?#])", re.I)
MERGE_ROUTE = re.compile(r"/(?:pulls|merge_requests)/[^/]+/merge(?=$|[?#])|(?:^|/)repos/[^/]+/[^/]+/merges(?=$|[?#])"
                         r"|/merge_trains/merge_requests/", re.I)
PERSON_MUTATION = re.compile(
    r"\bAPPROVE\b|\b(?:approveDeployments|jobPlay|mergeRequest\w*Approv\w*|dismissPullRequestReview)\b")
MERGE_MUTATION = re.compile(
    r"\b(?:mergePullRequest|enablePullRequestAutoMerge|enqueuePullRequest|mergeBranch|mergeRequestAccept)\b")
COMMIT_ID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
PERSON = "approvals, manual jobs, `--admin` and `--auto` are for a person on the forge, and no receipt opens them"
RELEASE = "a receipt covers a command and not the tool of a connector. Use `gh release` or `glab release` instead"
AGAIN = "a receipt covers one run, and this runs the same command more than once. Run it once in each call"
FORGE_NAME = re.compile(r"github|gitlab|gitea|forgejo|bitbucket|codeberg")
WORKING_TREE = "changes history or the working tree, so it is refused to agents"
PIN = "Name the reviewed commit: `gh pr merge N --match-head-commit SHA` or `glab mr merge N --sha SHA`"
REMOTE_PATH = re.compile(r"^(?:[\w.-]+@)?[\w.-]{2,}:(?!//)")


class Repo:
    """A repository that needs receipts, for the operations in `required` or, without them, for the ones that decide() gets."""

    def __init__(self, root, remote=None, required=None):
        self.root, self.remotes, self.required = Path(root).expanduser().resolve(), {remote} - {None}, required

    def __eq__(self, other):
        return isinstance(other, Repo) and self.root == other.root

    def __hash__(self):
        return hash(self.root)


def parse_repo(text, required=None):
    """`PATH` or `PATH=REMOTE`, where REMOTE must appear in one of the repository's remote URLs."""
    path, _, remote = str(text).partition("=")
    return Repo(path, remote or None, required)


def _repo_of(path):
    """The protected repository that holds a path: the inner one, when one lies in another."""
    return max((repo for repo in _REPOS if _inside(path, repo.root)), key=lambda repo: len(repo.root.parts), default=None)


def _identity(repo):
    top = Path(receipts.git(repo.root, "rev-parse", "--show-toplevel").decode().strip()).resolve()
    if top != repo.root:
        return False
    return not repo.remotes or all(text in receipts.git(repo.root, "remote", "-v").decode() for text in repo.remotes)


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


def _split_options(program, arguments, stop=False):
    """Read arguments as getopt does: ([(option, value or None)], operands). `stop` ends the options at the first operand."""
    takes, attached = OPTION_VALUES.get(program, ""), ATTACHED_VALUES.get(program, "")
    long_values = SERVICE_VALUES if program in SERVICES else LONG_VALUES
    options, operands, words = [], [], iter(arguments)
    for word in words:
        if word == "--":
            operands += words
        elif word.startswith("--"):
            name, given, value = word.partition("=")
            options.append((name, value if given else next(words, "") if name in long_values else None))
        elif not word.startswith("-") or word == "-" and not stop:
            operands += [word, *(words if stop else ())]
        else:
            for position, letter in enumerate(word[1:], 2):
                if letter == ":":  # PowerShell also writes -Path:FILE
                    operands.append(word[position:])
                    break
                if letter in takes or letter in attached:
                    options.append((letter, word[position:] or (next(words, "") if letter in takes else "")))
                    break
                options.append((letter, None))
    return options, operands


def _values(options, letters, *names):
    """The values given to any of these options. A long one may be shortened, as getopt allows."""
    return [value for option, value in options if (option in letters if len(option) == 1 else
            len(option) > 2 and any(name.startswith(option) for name in names))]


def _unwrapped(words):
    """Look behind assignments, shell keywords and wrappers such as sudo. Return (the command, what xargs adds to it).

    The second value is None without xargs. With it, it is the placeholder that xargs replaces, or "" when xargs puts what
    it reads at the end of the command.
    """
    words, fed = list(words), None
    while words:
        name = _program(words[0])
        if name in KEYWORDS or re.match(r"[A-Za-z_]\w*=", words[0]):
            words = words[1:]
        elif name in WRAPPERS:
            options, words = _split_options(name, words[1:], stop=True)
            if name == "command" and _values(options, "vV"):
                return [], fed  # it only looks the program up
            if name == "timeout":
                words = words[1:]  # the duration
            elif name == "env":
                for text in _values(options, "S", "--split-string"):
                    words = [*(word.translate(SHOW) for word in _tokens(text) or [text]), *words]
            elif name == "xargs":
                marks = _values(options, "IJi", "--replace")
                fed = marks[-1] or "{}" if marks else ""
        else:
            break
    return words, fed


def _find_changes(arguments):
    """What a `find` changes: files under the folders it starts in, and what the commands it runs name."""
    first = next((i for i, a in enumerate(arguments) if not re.fullmatch(r"-[HLP]|-O\d", a)), len(arguments))
    end = next((i for i, a in enumerate(arguments) if i >= first and a.startswith(("-", "(", "!"))), len(arguments))
    starts, found = arguments[first:end] or ["."], []
    for position, word in enumerate(arguments):
        rest = arguments[position + 1:]
        if word == "-delete":
            found += starts
        elif word in ("-fprint", "-fprint0", "-fprintf", "-fls"):
            found += rest[:1]
        elif word in ("-exec", "-execdir", "-ok", "-okdir"):
            inner, _ = _unwrapped(rest[:next((i for i, a in enumerate(rest) if a in (";", "+")), len(rest))])
            program = _program(inner[0]) if inner else ""
            known = program in WRITE_PROGRAMS | COPY_PROGRAMS | IN_PLACE.keys() | READERS
            for name in _changes(program, inner[1:], "{}") if known else ["."]:
                found += starts if name == "." else [name]
    return found


def _changes(program, arguments, fed=None):
    """The words that name what a command changes. A "." stands for files that it changes without naming them."""
    if arguments[:1] in (["--help"], ["--version"]):
        return []
    if program == "sed":  # macOS and BSD take the backup suffix from the next word, as in `sed -i '' ...`
        arguments = [a for a, before in zip(arguments, ["", *arguments])
                     if not (re.fullmatch(r"-[A-Za-z]*[Ii]", before) and re.fullmatch(r"(?:\.\w+)?", a))]
    options, names = _split_options(program, arguments)
    marked = [value for value in _values(options, CHANGED_SHORT.get(program, ""), *CHANGED_LONG) if value and value != "-"]
    if program == "find":
        names = _find_changes(arguments)
    elif program == "dd":
        names = [a.partition("=")[2] for a in arguments if a.startswith("of=")]
    elif program in IN_PLACE:
        edits = ("inplace" in _values(options, "i", "--include") if program in ("awk", "gawk") else
                 _values(options, "Ii" if program == "sed" else "i", "--in-place"))
        if not edits:
            return []
        if not _values(options, IN_PLACE[program], "--expression", "--file", "--source"):
            names = names[1:]  # the first operand is the program text
    elif program in COPY_PROGRAMS:
        if program == "rsync" and _values(options, "n", "--dry-run"):
            return []
        if program == "install" and _values(options, "d", "--directory"):
            names += marked  # it creates each folder
        elif marked:
            return marked  # -t names the destination, so what xargs adds are sources
        elif fed == "":
            return ["."]
        elif program == "ln" and len(names) == 1:
            names = [re.split(r"[/\\]", names[0].rstrip("/\\"))[-1]]  # the link takes the name of what it points to
        else:
            names = names[-1:]
    elif program in ("curl", "wget"):
        names = marked
        if program == "curl" and _values(options, "O", "--remote-name", "--remote-name-all"):
            names += _values(options, "", "--output-dir") or ["."]
        elif program == "wget" and not _values(options, "O", "--output-document", "--spider"):
            names += _values(options, "P", "--directory-prefix") or ["."]
        return names
    elif program == "patch":
        if _values(options, "", "--dry-run"):
            return []
        # The diff chooses the files, unless the command names one.
        folder = [] if names or _values(options, "do", "--directory", "--output") else ["."]
        names = [*names[:1], *marked, *folder]
    elif program in PERMISSIONS:
        if not _values(options, "Xgorstuwx" if program == "chmod" else "", "--reference"):  # `chmod -w` is a mode too
            names = names[1:]
    elif program in EDITORS:
        names = [name for name in names if not name.startswith("+")] or ["."]
    elif program in WRITE_PROGRAMS:
        names += marked
    else:
        return []
    if fed == "":
        return [*names, "."]
    return ["." if fed and fed in name else name for name in names]


def _goes_by(repo, name):
    """Whether a repository's remotes hold this owner/name path or web address. True when Git cannot list them."""
    try:
        remotes = receipts.git(repo.root, "remote", "-v").decode().lower().splitlines()
    except (OSError, ValueError, subprocess.CalledProcessError):
        return True  # cannot tell, so protect it
    name = "/" + unquote(name).lower().replace(":", "/").removesuffix(".git").strip("/") + "/"
    for line in remotes:
        url = line.partition("\t")[2].rpartition(" ")[0]
        slug = re.sub(r"^(?:[a-z][a-z0-9+.-]*://[^/]+/|(?:[^@/]+@)?[^:/]+:)", "", url).removesuffix(".git").strip("/")
        if slug and (f"/{slug}/" in name or f"/{slug}/".endswith(name)):
            return True
    return False


def _reviewed_commit(program, options, address=""):
    """The full commit ID that a merge is tied to, or None. The forge refuses the merge once the request has moved past it."""
    if program == "api":
        fields = [value[4:] for value in _values(options, "Ff", "--field", "--raw-field") if value.startswith("sha=")]
        fields += re.findall(r"[?&]sha=([^&#]*)", address)
    else:
        fields = _values(options, "", "--match-head-commit" if program == "gh" else "--sha")
    return fields[0] if len(fields) == 1 and COMMIT_ID.fullmatch(fields[0]) else None


def _api_action(program, arguments):
    """Read a call to a web API, by curl or by a forge's own `api` command. The result is the one of `_action`, below."""
    client = program in API_CLIENTS
    options, operands = _split_options(program if client else "api", arguments)
    address = " ".join([*operands, *_values(options, "", "--url")] if client else operands[1:2])
    method = (_values(options, "" if program == "wget" else "X", "--method", "--request") or [""])[-1].upper()
    body = _values(options, {"curl": "FTd", "wget": ""}.get(program, "Ff"), *API_BODY)
    if program == "curl" and _values(options, "G", "--get"):
        body = []  # it becomes part of the address
    if method in ("GET", "HEAD") or not (method or body):
        return None, address, None
    text = " ".join(map(str, body))
    # A file or standard input holds the rest, so the guard cannot tell what it says.
    unseen = bool(re.search(r"(?:^|[ =])@", text) or _values(options, "T" if program == "curl" else "", "--input",
                                                             "--upload-file", "--post-file", "--body-file"))
    if re.search(r"(?:^|/)graphql/?(?=$|[?# ])", address):
        kind = ("person" if PERSON_MUTATION.search(text) else "merge" if MERGE_MUTATION.search(text) else
                "write" if unseen or re.search(r"\bmutation\b", text) else None)
        return kind, address, None
    verdict = re.search(r"\bevent\W{1,5}(\w+)", text) if REVIEW_ROUTE.search(address) else None
    if (PERSON_ROUTE.search(address) or verdict and verdict[1].upper() == "APPROVE"
            or not verdict and unseen and REVIEW_ROUTE.search(address)):
        return "person", address, None
    if MERGE_ROUTE.search(unquote(address)):
        return "merge", address, None if client else _reviewed_commit("api", options, address)
    return "write", address, None


def _publishes(program, arguments):
    """Whether these words send a package to a registry, whatever options stand before the verb.

    An unknown option can take the next word as its value, so that word does not count as the subcommand.
    """
    verb, value = PUBLISHERS.get(program), False
    for word in arguments if verb else ():
        if word.startswith(("-", "+")):  # `cargo +nightly publish`
            value = word.startswith("-") and "=" not in word
        elif len(word) > 2 and verb.startswith(word):  # npm and gem also take the first letters of a command
            return True
        elif value or word == "workspace":  # `yarn workspace NAME publish`
            value = not value
        else:
            return False  # another subcommand, such as `npm install publish`
    return False


def _action(program, arguments):
    """What a command does on a forge or a registry: (kind, the repository it names, the reviewed commit).

    The kind is "merge", "write" for any other change, "person" for what no receipt opens, "tree" for a checkout, or None.
    """
    if program in API_CLIENTS:
        return _api_action(program, arguments)
    if program not in FORGES:
        calls = [(program, arguments)]
        if program in RUNNERS:  # `uv run twine upload`, `yarn npm publish`, `npx npm@11 publish`
            for position, word in enumerate(arguments, 1):
                name = "changeset" if word.startswith("@changesets/cli") else _program(word).partition("@")[0]
                calls.append((name, arguments[position:]))
        publishes = "--dry-run" not in arguments and any(_publishes(name, rest) for name, rest in calls)
        return "write" if publishes else None, "", None
    options, operands = _split_options(program, arguments)
    noun, verb = [*operands, "", ""][:2]
    if noun == "api":
        return _api_action(program, arguments)
    if program == "glab":
        noun = {"pipe": "ci", "pipeline": "ci", "project": "repo"}.get(noun, noun)
    places = operands[2:] if noun == "repo" else [a for a in operands if "://" in a]
    named = " ".join(value for value in [*_values(options, "R", "--repo"), *places] if value)
    if (program, noun, verb) == ("glab", "ci", "trigger"):  # it plays a manual job
        return "person", named, None
    if (noun, verb) in FORGE_RUNS[program]:
        return "write", named, None
    if (noun, verb) == (FORGES[program], "checkout"):
        return "tree", "", None  # it acts on the folder, wherever the request is
    if noun != FORGES[program] or verb not in FORGE_WRITES:
        return None, named, None
    if verb == "approve" or verb == "review" and _values(options, "a", "--approve"):
        return "person", named, None
    if verb not in ("merge", "accept") or _values(options, "", "--disable-auto"):
        return "write", named, None
    for option, value in options:
        # Both go past the review: one skips the rules, and the other also merges what is pushed later.
        if option in ("--admin", "--auto") and str(value).lower() not in ("0", "f", "false"):
            return "person", named, None
    return "merge", named, _reviewed_commit(program, options)


def _acts_on(program, kind, named, arguments, bases):
    """The protected repositories that a command acts on: the one it names, or else the one it runs in."""
    here = {repo for base in bases if (repo := _repo_of(base))}
    if program in PUBLISHERS or program in RUNNERS:
        return here | {repo for word in arguments if len(word) <= MAX_PATH_TEXT for path in _resolved(word, bases)
                       if (repo := _repo_of(path))}
    if program in FORGES and _split_options(program, arguments)[1][:1] != ["api"]:
        return here | {repo for repo in _REPOS if any(_goes_by(repo, name) for name in named.split())}
    route = re.search(r"(?:^|/)(?:repos|repositories|projects)/([^/?# ]+)", named)
    if route and not re.match(r"[{:]|\d+$", route[1]):
        return {repo for repo in _REPOS if _goes_by(repo, named)}
    if kind != "write" and not (route and not route[1].isdigit()):
        return set(_REPOS)  # a merge or an approval that does not say where, or says it with a number
    return set() if program in API_CLIENTS and not (route or "graphql" in named) else here


def _forge_needs(words, bases, environment=()):
    """What a command that reaches a forge or a registry needs: (repository, operation, detail) for each protected one."""
    program, arguments = _program(words[0]), words[1:]
    if re.fullmatch(r"python[\d.]*|py", program):
        options, operands = _split_options("python", arguments, stop=True)
        module = _values(options, "m")
        program, arguments = (module[0], operands) if module else ("", [])
    if program not in SERVICES:
        return []
    kind, named, commit = _action(program, arguments)
    if kind is None:
        return []
    found = _acts_on(program, kind, named, arguments, bases)
    if program == "gh":
        found |= {repo for repo in _REPOS for word in environment
                  if word.startswith("GH_REPO=") and _goes_by(repo, word[8:])}
    if kind in ("person", "tree"):
        reason = PERSON if kind == "person" else f"`{program} {FORGES[program]} checkout` {WORKING_TREE}"
        return [(repo, "refuse", reason) for repo in found]
    exact = None if kind == "merge" and commit is None else [_program(words[0]), *words[1:]]
    return [(repo, "merge-request", exact) for repo in found]


def request_of(words):
    """Read the command that an operator is asked to approve: (what the guard compares, its kind, the reviewed commit)."""
    words = _unwrapped(words)[0] or words
    program = _program(words[0])
    kind, _, commit = _action(program, words[1:]) if program in SERVICES else (None, "", None)
    return [program, *words[1:]], kind, commit


def _forge_tool(name, tool_input):
    """What a connector's tool does on a forge, read from its name and input. Merging and approving stay with a person."""
    last = re.sub(r"(?:merge|pull)[_-]?requests?", "mr", re.split(r"__|[.:/]", name)[-1])
    last = re.sub(r"auto[_-]?merge", "_automerge_", last)
    camel = r"^(merge|accept|approve|create|update|edit|delete|publish|upload)(mr|branch|release)"  # mergeBranch, in lower case
    last = re.sub(camel, r"\1_\2_", last)
    words = set(re.split(r"[_\-\s]+", last))
    if words & {"get", "list", "read", "search", "view", "check", "status", "wait", "watch"}:
        return []
    fields = [(key, value.strip()) for key, value in _entries(tool_input)]
    request = words & {"mr", "pr"}
    forge = request or FORGE_NAME.search(name)  # `merge_cells` of a spreadsheet is no merge
    approves = any(key in VERDICT_KEYS and re.fullmatch(r"approved?", value, re.I) for key, value in fields)
    if (forge and "approve" in words or request and ("dismiss" in words or "review" in words and approves)
            or "automerge" in words and not {w for w in words if w.startswith("disable")}
            or "job" in words and ("play" in words or "pipeline" in words and words & {"save", "run", "trigger"})):
        operation, detail = "refuse", PERSON
    elif forge and "merge" in words or request and words & {"accept", "enqueue"}:
        operation, detail = "merge-request", None
    elif forge and any(word.startswith("release") for word in words) and words & {
            "create", "new", "publish", "update", "edit", "save", "delete", "upload"}:
        operation, detail = "merge-request", RELEASE
    else:
        return []
    given = dict(fields)
    places = [f"{given['owner']}/{given['repo']}"] if {"owner", "repo"} <= given.keys() else [
        value for key, value in fields if "/" in value and re.search(r"url$|^(?:repo(?:sitory)?|project)", key)]
    return [(repo, operation, detail) for repo in _REPOS if not places or any(_goes_by(repo, place) for place in places)]


def _collect(words, bases, outputs=(), piped=(), again=False):
    """Append what this command needs from the operator to _NEEDS. `outputs` are the files that it is redirected to."""
    environment = [word for word in words if re.match(r"[A-Za-z_]\w*=", word)]
    words, fed = _unwrapped(words)
    program, arguments = (_program(words[0]), words[1:]) if words else ("", [])
    changed = []
    if program == "git":
        call = _git_call(words)
        sub = call[0] if call else ""
        for repo in {r for d in _git_dirs(words, bases) if (r := _repo_of(d))}:
            if sub == "commit":
                if "--dry-run" not in arguments:
                    _NEEDS.append((repo, "commit", None))
            elif sub == "push":
                _NEEDS.append((repo, "push", None))
            elif sub and sub not in READ_GIT:
                _NEEDS.append((repo, "refuse", f"`git {sub}` {WORKING_TREE}"))
    elif program and program not in REMOTE_SHELLS:
        for repo, operation, detail in _forge_needs(words, bases, environment):  # a loop and xargs can run it often
            many = operation == "merge-request" and (again or fed is not None)
            _NEEDS.append((repo, operation, AGAIN if many else detail))
        changed = _changes(program, arguments, fed)
    if fed is not None and "." in changed:  # what xargs reads can name files of any repository in the pipeline
        for path in (p for word in piped if 0 < len(word) <= MAX_PATH_TEXT for p in _resolved(word, bases)):
            if (repo := _repo_of(path)):
                _NEEDS.append((repo, "edit", "."))
    for name in dict.fromkeys([*outputs, *changed]):
        if not name or len(name) > MAX_PATH_TEXT or name == "/dev/null":
            continue
        if program in ("scp", "rsync") and REMOTE_PATH.match(name):
            continue  # the other end of a copy lives on another machine
        for path in dict.fromkeys((base / _expand(name, base)).resolve() for base in bases):  # a shell expands ~ and $HOME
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
                return f"Protected repository {repo.root.name}: {detail}. Ask the operator"
            if operation not in (_REQUIRED if repo.required is None else repo.required):
                continue
            if operation == "edit":
                edits.setdefault(repo, set()).add(detail)
            elif operation == "merge-request":
                if isinstance(detail, str):  # why no receipt can open it
                    return f"Protected repository {repo.root.name}: {detail}. Ask the operator"
                if detail is None:
                    return (f"Protected repository {repo.root.name}: a merge needs a merge-request receipt for one reviewed "
                            f"commit. {PIN}")
                if (repo, tuple(detail)) in merged:
                    return f"Protected repository {repo.root.name}: {AGAIN}. Ask the operator"
                merged[(repo, tuple(detail))] = detail
            elif not receipts.peek_any(_STATE, repo.root, operation):
                return f"Protected repository {repo.root.name}: it needs a {operation} receipt from the operator"
        for repo, files in edits.items():
            if "." in files:
                return (f"Protected repository {repo.root.name}: this changes files that it does not name, so no edit receipt "
                        "fits. Name each file")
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


def _redirect_targets(tokens, shell=None):
    """The files that an output redirection such as > or >> writes, also one with a number for a name.

    There is none in `2>&1` and `>&-`, nor in a comparison: `(( a > 5 ))` and `[[ $a > 5 ]]`. A plain `sh` has no such
    comparisons, and there both write a file.
    """
    found, compares, before = set(), "", ""
    if shell in PLAIN_SHELLS:
        tokens = [re.sub(r"\(\(+", "(", token) if token != "[[" else "[" for token in tokens]
    for position, (token, word) in enumerate(zip(tokens, tokens[1:])):
        if compares:
            compares = "" if token.startswith(compares) else compares
        elif token.endswith("(("):  # a `)` that comes alone closes a subshell
            closing = next((later for later in tokens[position + 1:] if ")" in later and not later.strip("();<>|&\n")), "")
            compares = "))" if closing.startswith("))") else ""
        elif token == "[[" and (before in KEYWORDS or not before.strip("();|&\n")):
            compares = "]]" if "]]" in tokens[position:] else ""
        elif re.fullmatch(r"[();<>|&\n]*>[|&]?", token) and not (token.endswith("&") and re.fullmatch(r"\d+-?|-", word)):
            found.add(word.translate(SHOW))
        before = token
    return found


def _handed_on(program, arguments):
    """The words that a Windows shell runs when they are not one quoted text, as in `cmd /c del FILE`."""
    for position, word in enumerate(arguments):
        if program == "cmd" and re.match(r"/[ck]", word, re.I):
            return [*filter(None, [word[2:]]), *arguments[position + 1:]]
        if program in WINDOWS_SHELLS and re.fullmatch(r"-c(?:o(?:m(?:m(?:a(?:n(?:d)?)?)?)?)?)?", word, re.I):
            return arguments[position + 1:]
    return []


def _check_command(tokens, bases, blocked, collect=True, shell=None, again=False):
    """Follow a command line word by word, including its ``cd`` steps and nested shells. `again`: it can run more than once."""
    bases, saved, previous, piped, loops = list(bases), [], [], [], 0
    redirected = _redirect_targets(tokens, shell)
    for separator, words, command in _segments(tokens):
        for symbol in separator:
            if symbol == "(":
                saved.append(bases)
            elif symbol == ")" and saved:
                bases = saved.pop()
        if (command and command[0].startswith("-") and set(separator) <= set("();")
                and any(_program(word) == "find" for word in previous)):
            # An escaped parenthesis or semicolon looks like the end of a `find`, and here its options go on.
            words, command = [*previous, *separator, *words], [*previous, *separator, *command]
        piped = [*piped, *previous] if separator in ("|", "|&") else []
        previous = command
        loops += sum(word in LOOPS for word in command[:1]) - (command[:1] == ["done"])
        if _commit_skips_hooks(words):
            return "Protected command"
        if _POLICY is not None:
            problem = _format_problem(words)
            if problem:
                return problem
        if _REPOS and collect:
            _collect(command, bases, [word for word in words if word in redirected], piped, again or loops > 0)
        for word in dict.fromkeys(words):
            for value in dict.fromkeys((word, word.partition("=")[2])):
                if value and len(value) <= MAX_PATH_TEXT and any(
                        _inside(path, area) for path in _resolved(value, bases) for area in blocked):
                    return "Protected path"
        program, arguments = _command_word(command)
        if any(_hits_parent(target, bases, blocked) for target in _destroyed(program, arguments)):
            return "Protected path"
        if program in SHELLS:
            repeats = again or loops > 0 or _unwrapped(command)[1] is not None  # in a loop, or behind xargs
            # `eval` joins its words and reads them again. `<<<` hands a text to a shell as well.
            texts = [" ".join(arguments)] if program == "eval" else [word for word in words if re.search(r"\s", word)]
            for text in texts:
                if reason := _check_text(text, bases, blocked, collect, program, repeats):
                    return reason
            handed_on = _handed_on(program, arguments)
            if len(handed_on) > 1 and (reason := _check_command(handed_on, bases, blocked, collect, program, repeats)):
                return reason
        if program in ("cd", "pushd", "chdir", "set-location"):
            target = next((a for a in arguments if not a.startswith("-")), None)
            if target is not None:
                moved = [(base / _expand(target, base)).resolve() for base in bases]
                # The step fails when the directory is missing, and the next command still runs here. Each place counts once:
                # in a script that makes a dozen folders, every step would double the work.
                stay = [] if all(path.is_dir() for path in moved) else bases
                bases = list(dict.fromkeys([*stay, *moved]))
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


def _check_text(text, bases, blocked, collect=True, shell=None, again=False):
    """Check the text of a command in both readings of a backslash. Only the one of its own shell says what it changes."""
    text = _without_documents(text)
    tokens = _tokens(text)
    windows = _tokens(text, posix=False) if "\\" in text else None
    separates = bool(windows) and (_WINDOWS if shell in (None, "eval") else shell in WINDOWS_SHELLS)
    inside = _literal(text) if tokens is not None and "$(" in text else None
    if tokens is None:  # unbalanced quotes
        if re.search(r"\bgit\b[^\n;|&]*\bcommit\b[^\n;|&]*\s-[A-Za-z]*n[A-Za-z]*(?!\S)", text):
            return "Protected command"
        tokens = re.sub(r"[\"']", " ", text).replace("\n", " \n ").split(" ")
        tokens = [token for token in tokens if token]
    reason = _check_command(tokens, bases, blocked, collect and not separates, shell, again)
    if not reason and windows:
        reason = _check_command(windows, bases, blocked, collect and separates, shell, again)
    again = again or any(command[:1] and command[0] in LOOPS for _, _, command in _segments(tokens))
    for match in () if reason else re.finditer(r"\$\(([^()]+)\)|`([^`]+)`", text):
        nested = _tokens(match[1] or match[2])
        # Outside quotes, the words of a `$(...)` were among the ones above, and would count twice.
        seen = inside is not None and match[1] and not inside[match.start()]
        reason = reason or (nested and _check_command(nested, bases, blocked, collect and not seen, shell, again))
    return reason or None


def _commands(tool_input):
    """Yield command text, and word lists for clients that split the command themselves."""
    command, arguments = tool_input.get("command"), tool_input.get("args")
    if isinstance(command, str) and isinstance(arguments, list) and arguments and all(isinstance(a, str) for a in arguments):
        yield [*(_tokens(command) or [command]), *arguments]
        tool_input = {key: value for key, value in tool_input.items() if key not in ("command", "args")}
    for key, value in tool_input.items():
        if isinstance(value, list) and value and all(isinstance(item, str) for item in value):
            yield value
        elif isinstance(value, str) and _key(key) not in CWD_KEYS | {"description", "explanation"}:
            yield value
        elif isinstance(value, dict):
            yield from _commands(value)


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
    global _WINDOWS
    _WINDOWS = os.name == "nt" and "bash" not in name
    if _REPOS:
        _NEEDS.extend(_forge_tool(name, tool_input))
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


def _repos(args, cwd=None):
    """The protected repositories with what needs a receipt in each, from the folder that the guard was installed for, the one
    that the client names and the current one.

    Two layers can spell one repository in two ways, and one can lie inside another. What they ask for adds up.
    """
    from . import controls
    from .common import event_folder
    files = getattr(args, "project", None) or controls.project_files(args.root, event_folder({"cwd": cwd}, args.root), None)
    found = {}
    for text, required in controls.effective(files, also=getattr(args, "protect_repo", None) or ())["receipts"].items():
        repo = parse_repo(text, set(required))
        same = found.setdefault(repo.root, repo)
        same.remotes, same.required = same.remotes | repo.remotes, same.required | repo.required
    for repo in found.values():
        repo.required = set().union(*(outer.required for outer in found.values() if _inside(repo.root, outer.root)))
    return list(found.values())


def _reason(args):
    try:
        event = json.load(sys.stdin)
        call = normalize(event)
    except (RecursionError, ValueError):
        call = None
    if call is None:
        return "Unrecognized tool call"
    if call["tool_name"] in READ_ONLY:
        return None  # a read needs none of the settings below, so a mistake in them does not stop it
    try:
        policy = commit_format.load(args.policy) if getattr(args, "policy", None) else None
        repos = _repos(args, call["cwd"])
    except (OSError, RuntimeError, TypeError, ValueError) as error:
        why = str(error)
        return (f"The guard's settings cannot be read, so only reads pass. {why[:1].upper()}{why[1:]}. Ask the operator to fix "
                "them")
    return decide(event, args.root, args.state, args.protect, policy, repos)


def run(args):
    try:
        reason = _reason(args)
    except Exception:  # noqa: BLE001 - a hook that crashes lets the call through, so whatever happens here is a denial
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
