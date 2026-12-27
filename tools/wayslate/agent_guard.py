"""Tool-call guard for agent sessions: keep the gate's own surface read-only.

Best-effort layer. The operating system must still deny the agent write access
to the approval state, Git hooks and workspace settings.
"""
import copy
import fnmatch
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unicodedata
from contextlib import suppress
from functools import lru_cache
from urllib.parse import unquote

from . import commit_format, receipts, shell_reader
from .hook_clients import MARKERS
from .shell_reader import CLOSERS, KEYWORDS, WINDOWS_SHELLS, Operator, Word

# Which environment variables and workspace files belong to which agent client is data: see hook_clients.MARKERS.
AGENT_ENV = {name for marker in MARKERS.values() for name in marker.get("env", ())}
AGENT_ENV_PREFIXES = tuple(prefix for marker in MARKERS.values() for prefix in marker.get("env_prefixes", ()))
# Settings people export in their own shell profile. They say nothing about a running session.
# Match exact names only: an unknown prefixed variable still counts as a session.
STATIC_CONFIG_ENV = {name for marker in MARKERS.values() for name in marker.get("static_env", ())}
# Directories and files that configure agents or hooks inside a workspace.
SETTINGS = tuple(dict.fromkeys(name for marker in MARKERS.values() for name in marker.get("settings", ())))
READ_ONLY = {"read", "grep", "glob", "ls", "list", "view", "search", "websearch", "webfetch", "find",
             "read_file", "read_many_files", "list_directory", "list_dir", "grep_search", "search_file_content",
             "find_by_name", "view_file", "view_file_outline", "view_code_item", "web_fetch", "search_web",
             "google_web_search", "read_mcp_resource", "list_mcp_resources", "read_resource", "list_resources",
             "view_image", "lsp", "reportfindings"}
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
# What an editing tool with one name for all its steps has in `command`.
EDIT_STEPS = {"create", "write", "insert", "str_replace", "undo_edit", "rename", "delete"}
# Text a tool writes or sends. It may mention any path, so it is not read as a path itself.
CONTENT_KEYS = {"content", "contents", "text", "oldstring", "newstring", "oldstr", "newstr", "oldtext", "newtext",
                "filetext", "codecontent", "newsource", "replacement", "targetcontent", "replacementcontent",
                "description", "prompt", "message", "query", "pattern", "instruction", "instructions", "explanation"}
# Where a review tool takes its verdict.
VERDICT_KEYS = {"method", "event", "verdict", "action", "state", "decision"}
SOURCE_KEYS = {"source", "sourcepath", "src", "from", "folder", "directory", "dirpath"}
DESTINATION_KEYS = {"destination", "newpath", "to", "target"}
# Git also accepts any unambiguous abbreviation of --no-verify.
DANGEROUS_COMMAND = re.compile(
    r"\bgate\s+approve\b|hookspath|--no-veri|\.git/hooks|core\.hooks", re.IGNORECASE
)
PATCHERS = {"apply_patch", "applypatch"}  # a client can take these out of a shell command and apply them by itself
# `git commit` with -n in a text whose quotes do not match, so that nobody can tell which word is the value of an option. Each
# part is looked for once. While a pattern tries every way to match, the clock that refuses a late answer stands still.
UNSURE_COMMIT = re.compile(r"(?:^|[\n;|&])(?>[^\n;|&]*?\bgit\b)(?>[^\n;|&]*?\bcommit\b)"
                           r"[^\n;|&]*?\s-(?=[A-Za-z]*n)[A-Za-z]+(?!\S)")
PATCH_HEADER = r"\*\*\* (?:(?:Add|Update|Delete) File|Move(?: File)? to):"  # any kind of space can stand in front of it
APPLY_PATH = re.compile(rf"^[^\S\n]*{PATCH_HEADER}[ \t]*([^\t\r\n]+)", re.IGNORECASE | re.MULTILINE)
PATCH_PATH = re.compile(rf"^[^\S\n]*(?:{PATCH_HEADER}|(?:\+\+\+|---) (?:[ab]/)?|rename (?:from|to) )[ \t]*([^\t\r\n]+)",
                        re.IGNORECASE | re.MULTILINE)
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish", "pwsh", "powershell", "cmd", "eval"}
LOOPS, WINDOWS_LOOPS = {"for", "while", "until", "select"}, {"for", "foreach", "foreach-object", "%", "while", "do"}
OPENERS = LOOPS | {"{", "if", "case"}
FOLDER_STEPS = {"cd", "chdir", "sl", "set-location", "pushd", "push-location", "popd", "pop-location"}
NOWHERE = ([], [], ())  # the place of what cannot run
FOLLOWED = 32  # folders in which one command can run
WRAPPERS = {"sudo", "doas", "env", "command", "builtin", "exec", "nohup", "time", "nice", "timeout", "xargs", "busybox",
            "setsid", "stdbuf"}
REMOVERS = {"rm", "rmdir", "unlink", "shred", "del", "erase", "rd", "ri", "remove-item"}
MOVERS = {"mv", "move", "move-item"}
PERMISSIONS = {"chmod", "chown", "chgrp"}
# A search with one of these deletes selected files, not the whole tree.
FIND_FILTERS = {"-name", "-iname", "-path", "-ipath", "-wholename", "-regex", "-iregex"}
# What makes a word more than a name for the shell that gets it.
SCRIPT = re.compile(r"[\s<>;|&()`$]")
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


def _spelled(word, base):
    """A word as the command gets it. What stands in single quotes stays as it is written, also a `$HOME`."""
    if not getattr(word, "exact", False):
        return _expand(word, base)
    return re.sub(r"^~(?=[/\\]|$)", lambda _: str(Path.home()), word) if word.signs[:1] == "~" else str(word)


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


def _entries(value, key="", *, edit_tool=False):
    """Yield (normalized key, string) at any depth: batched edits nest their targets."""
    if isinstance(value, str):
        yield key, value
    elif isinstance(value, dict):
        keys = {_key(name) for name in value}
        target_is_text = (edit_tool and "replacement" in keys and not (keys & SOURCE_KEYS)
                          and ((key == "" and bool(keys & PATH_KEYS))
                               or (key in ("edits", "replacementchunks") and not (keys & PATH_KEYS))))
        for name, item in value.items():
            name = _key(name)
            if name == "target" and target_is_text:
                name = "targetcontent"
            # A path field keeps its meaning for whatever it holds.
            yield from _entries(item, key if key in PATH_KEYS and name not in CONTENT_KEYS else name, edit_tool=edit_tool)
    elif isinstance(value, list):
        for item in value:
            yield from _entries(item, key, edit_tool=edit_tool)


def _segments(tokens):
    """Return [(separator before it, all its words, its words without redirections, the files it is redirected to)] for each
    simple command. A file can have a number for a name. The 1 of `2>&1` and the - of `>&-` are no files."""
    found, separator, words, command, outputs, sign = [], "", [], [], [], ""
    for token in tokens:
        if not isinstance(token, Operator):
            words.append(token)
            if not sign:
                command.append(token)
            elif ">" in sign and not (sign == ">&" and re.fullmatch(r"\d+-?|-", token)):
                outputs.append(token)
            sign = ""
        elif "<" in token or ">" in token:
            sign = token
        elif token != "\n" or words or separator in ("", ")"):  # behind a `|` or `&&`, a new line ends nothing
            found.append((separator, words, command, outputs))
            separator, words, command, outputs, sign = token, [], [], [], ""
    return [*found, (separator, words, command, outputs)]


def _program(word):
    name = re.split(r"[/\\]", word)[-1].lower()
    return name[:-4] if name.endswith(".exe") else name


def _commit_skips_hooks(words):
    """Whether these words run ``git commit`` with -n, alone or inside a cluster such as -nm."""
    if not any(re.match("-[A-Za-z]*n", word) for word in words):
        return False
    calls = (_git_call(words[start:]) for start, word in enumerate(words) if _program(word) == "git")
    return any(call and call[0] == "commit" and ("n", None) in _split_options("git commit", call[1])[0] for call in calls)


_POLICY = None  # the project's commit format while decide() runs
# Options with which `git branch NAME` creates nothing: it lists, configures, removes or renames. `-v NAME` does create one, and
# so do `--sort KEY NAME` and `--format TEXT NAME`.
BRANCH_KEEPS = re.compile(r"-[A-Za-z]*[acdlmruCDM][A-Za-z]*|-u.+|--(?:delete|move|copy|list|all|remotes|show-current|edit-description"
                          r"|unset-upstream|(?:set-upstream-to|(?:no-)?contains|(?:no-)?merged|points-at)(?:=.*)?)")


def _git_call(words):
    """Return (subcommand, its arguments, [(option, value)] before it) of the first git command in these words, or None."""
    for start, word in enumerate(words):
        if _program(word) != "git":
            continue
        rest, before = iter(words[start + 1:]), []
        for option in rest:
            if not option.startswith("-"):
                return option.lower(), list(rest), before
            name, given, value = option.partition("=")
            before.append((name, value if given else next(rest, "") if name in GIT_VALUES else ""))
    return None


def _format_problem(words):
    """Check a branch creation or a commit message against the project's format."""
    call = _git_call(words)
    if call is None:
        return None
    sub, arguments, _ = call
    try:
        if sub in ("checkout", "switch", "branch"):
            flags = {"checkout": ("-b", "-B"), "switch": ("-c", "-C", "--create", "--force-create"), "branch": ()}[sub]
            names = [a for before, a in zip(["", *arguments], arguments)
                     if not a.startswith("-") and before not in ("--sort", "--format")]
            if sub == "branch" and names and not any(BRANCH_KEEPS.fullmatch(a) for a in arguments):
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
_ELSEWHERE = {}  # for each forge program, the repositories that this call names in a variable
# Programs whose every path argument is something they change.
WRITE_PROGRAMS = {"mv", "rm", "rmdir", "unlink", "touch", "mkdir", "tee", "truncate", "chmod", "chown", "chgrp",
                  "patch", "ed", "ex", "vi", "vim", "nvim", "nano", "emacs", "shred", "del", "erase", "move",
                  "rd", "md", "ren", "ni", "sc", "ac"}
# Programs that only change their last argument, or the directory named by -t.
COPY_PROGRAMS = {"cp", "install", "ln", "rsync", "scp", "copy"}
# PowerShell writes an option with one dash, in any order, shortened, and with a space or a colon before its value. These are
# its commands that change files, with their short names, and then the options that take no value and the ones that take one.
CMDLETS = {name: cmdlet for cmdlet, names in {
    "set-content": "sc", "add-content": "ac", "clear-content": "clc", "out-file": "", "tee-object": "tee",
    "export-csv": "epcsv", "new-item": "ni md mkdir", "remove-item": "ri rm rmdir rd del erase", "move-item": "mi mv move",
    "copy-item": "cpi cp copy", "rename-item": "rni ren", "invoke-webrequest": "iwr", "invoke-restmethod": "irm",
}.items() for name in (cmdlet, *names.split())}
SWITCHES = tuple(f"--{name}" for name in (
    "append asbytestream cf confirm container db debug force noclobber nonewline nooverwrite notypeinformation nti passthru "
    "recurse useculture usebasicparsing vb verbose whatif wi").split())
CMDLET_VALUES = tuple(f"--{name}" for name in (
    "path literalpath pspath lp filepath outfile destination newname name value target itemtype type encoding filter include "
    "exclude credential width inputobject delimiter variable fromsession tosession uri method headers body contenttype infile "
    "erroraction ea warningaction wa informationaction infa progressaction proga errorvariable ev warningvariable wv "
    "informationvariable iv outvariable ov outbuffer ob pipelinevariable pv").split())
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
    "gh": "AFRbt", "glab": "Rm", "api": "FHRXfpqt", "npm": "Cw", "pnpm": "CF", "poetry": "CP", "python": "WXcm",
    "sudo": "CDRTUacghprtu", "doas": "Cau", "env": "CPSu", "timeout": "ks", "nice": "n", "xargs": "EIJLPRSadns",
    "exec": "a", "time": "fo", "stdbuf": "ioe", "git commit": "mFCct", "git push": "o", "git grep": "ABCefm"}
# Options whose value can only be in the same word, such as the backup suffix of `sed -i.bak`.
ATTACHED_VALUES = {"sed": "Ii", "perl": "CDFMVdimx", "ruby": "FKTWix", "xargs": "eil", "git commit": "uS", "git grep": "O"}
LONG_VALUES = {f"--{name}" for name in (
    "target-directory suffix group mode owner strip-program date reference time size iterations random-source from "
    "directory input output strip reject-file fuzz ifdef prefix basename-prefix version-control reject-format "
    "expression file line-length source include assign field-separator load "
    "exclude filter exclude-from include-from files-from rsh chmod chown temp-dir partial-dir log-file "
    "dump-header cookie-jar output-dir trace trace-ascii etag-save stderr output-document output-file append-output "
    "directory-prefix "
    "user host prompt chdir chroot role type close-from command-timeout other-user unset split-string signal kill-after "
    "adjustment arg-file delimiter max-args max-chars max-procs process-slot-var format error").split()}
SERVICE_VALUES = {f"--{name}" for name in (
    "repo match-head-commit sha author-email body body-file subject message squash-message title "
    "method field raw-field form input header jq template preview cache hostname "
    "request data data-raw data-binary data-urlencode data-ascii json form-string upload-file url user "
    "post-data post-file body-data output dump-header cookie-jar trace trace-ascii etag-save stderr output-dir "
    "output-document output-file append-output directory-prefix "
    "prefix workspace filter registry tag access otp cwd dir directory project "
    "userconfig globalconfig loglevel scope auth-type provenance-file publish-branch").split()}
# The same for git. The subcommands that only read, such as `diff`, `log` and `blame`, write to the file of `--output`.
GIT_LONG = {"git push": {"--push-option"}, "git commit": {f"--{name}" for name in (
    "message file author date template reuse-message reedit-message fixup squash trailer cleanup pathspec-from-file").split()}}
# Options before the subcommand of git whose value can be the next word.
GIT_VALUES = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env", "--attr-source"}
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
# The parts of a forge that a receipt covers, and what leaves each of them as it is. Any other verb there changes something,
# also one that a later version of the program adds. `create` and `fork` of a repository make another one.
FORGE_READS = {
    "gh": {"pr": "list ls status view checks diff", "release": "list ls view download verify verify-asset",
           "run": "list ls view watch download", "workflow": "list ls view", "cache": "list ls", "secret": "list ls",
           "variable": "list ls get",
           "repo": "list ls view clone create new fork gitignore license read-dir read-file set-default"},
    "glab": {"mr": "list ls view show diff issues approvers subscribe unsubscribe todo", "release": "list ls view download",
             "ci": "list ls view status get stats trace lint config artifact push", "schedule": "list ls",
             "variable": "list ls get export", "deploy-key": "list get", "securefile": "list get download", "stack": "list",
             "token": "list ls", "deploy-token": "list ls get", "packages": "list ls download",
             "repo": "list ls view search find clone create fork archive contributors users remote prune"}}
FORGE_NAMES = {"pipe": "ci", "pipeline": "ci", "project": "repo", "sched": "schedule", "skd": "schedule", "var": "variable"}
FORGE_GROUPS = {"deploy-key", "autolink", "members"}  # `gh repo deploy-key list`: these have verbs of their own
# Programs that send a package to a registry, with the verb that does it, and programs that can run one of them.
PUBLISHERS = {"twine": "upload", "gem": "push", **dict.fromkeys(
    ("npm", "pnpm", "yarn", "bun", "lerna", "changeset", "uv", "poetry", "pdm", "hatch", "flit", "cargo"), "publish")}
REHEARSE = {"npm", "pnpm", "bun", "uv", "poetry", "cargo"}  # these know `--dry-run` and `--help`. Others may publish anyway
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
# The variable that names the repository when no option does, however a shell or a client sets it.
FORGE_VARIABLE = re.compile(r"\b(GH|GITLAB)_REPO\b[\"']?[\s:=]{1,3}[\"']?([\w.:/~%-]+)", re.I)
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


def _git_dirs(options, bases):
    """The folders a git command works in: the bases, moved by each -C in order, and the ones that it names in another way."""
    dirs = list(bases)
    for name, value in options:
        if name == "-C":
            dirs = [(d / _spelled(value, d)).resolve() for d in dirs]
    named = [value for name, value in options if name in ("--git-dir", "--work-tree")]
    return dirs + [(d / _spelled(value, d)).resolve() for value in named for d in dirs]


def _git_writes(sub, arguments):
    """What a git command changes in the folder, although it only reads the repository."""
    options, _ = _split_options("git " + sub, arguments)
    shown = ["."] if sub == "grep" and _values(options, "O", "--open-files-in-pager") else []  # it runs a program on them
    return shown + [value for name, value in options if name == "--output" and value]


def _split_options(program, arguments, stop=False):
    """Read arguments as getopt does: ([(option, value or None)], operands). `stop` ends the options at the first operand."""
    takes, attached = OPTION_VALUES.get(program, ""), ATTACHED_VALUES.get(program, "")
    git = program.startswith("git ")  # `git commit` and so on. It also takes the first letters of a long option
    long_values = GIT_LONG.get(program, {"--output"}) if git else SERVICE_VALUES if program in SERVICES else LONG_VALUES
    options, operands, words = [], [], iter(arguments)
    for word in words:
        if word == "--":
            operands += words
        elif word.startswith("--"):
            name, given, _ = word.partition("=")
            takes_next = name in long_values or git and any(known.startswith(name) for known in long_values)
            options.append((name, word.part(len(name) + 1) if given else next(words, "") if takes_next else None))
        elif CMDLETS.get(program) == program and re.match(r"-[A-Za-z]", word):
            name, given, _ = word.partition(":")
            value, name = word.part(len(name) + 1), "-" + name.lower()
            takes_next = given or not any(known.startswith(name) for known in SWITCHES) and any(
                known.startswith(name) for known in CMDLET_VALUES)
            options.append((name, value or (next(words, "") if takes_next else None)))
        elif not word.startswith("-") or word == "-" and not stop:
            operands += [word, *(words if stop else ())]
        else:
            for position, letter in enumerate(word[1:], 2):
                if letter == ":":  # PowerShell also writes -Path:FILE
                    operands.append(word.part(position))
                    break
                if letter in takes or letter in attached:
                    options.append((letter, word.part(position) or (next(words, "") if letter in takes else "")))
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
        if name in KEYWORDS | CLOSERS or re.match(r"[A-Za-z_]\w*=", words[0]):  # PowerShell needs no `;` behind a `}`
            words = words[1:]
        elif name in WRAPPERS:
            options, words = _split_options(name, words[1:], stop=True)
            if name == "command" and _values(options, "vV"):
                return [], fed  # it only looks the program up
            if name == "timeout":
                words = words[1:]  # the duration
            elif name == "env":
                for text in _values(options, "S", "--split-string"):
                    words = [*_split(text), *words]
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


def _cmdlet_changes(program, options, names):
    """The same as _changes, for a command of PowerShell. What it gets from a pipe names no file here."""
    def given(*wanted):
        return [name for value in _values(options, "", *wanted) if value for name in value.items()]

    if program.startswith("invoke-"):
        return given("--outfile")
    names = [word.items() for word in names]
    named = given("--path", "--literalpath", "--pspath", "--lp", "--filepath")
    # The first word is the path when no option names it, and the next one is where it goes. For the others, that is a text.
    first, second = ([], names[:1]) if named else (names[:1], names[1:2])
    places, to = named or sum(first, []), given("--destination", "--newname") or sum(second, [])
    if program == "new-item":  # `-Path FOLDER -Name FILE`
        inner = given("--name")
        return [os.path.join(place, inner[0]) if inner else place for place in places] or inner or ["."]
    if program == "rename-item":
        return [*places, *(os.path.join(os.path.dirname(place), name) for place in places for name in to)] or ["."]
    if program in ("copy-item", "move-item"):
        to = to or [_last_part(place) for place in places]  # it goes to the current folder
        return [*(places or ["."] if program == "move-item" else ()), *to] or ["."]
    if program == "remove-item":
        return [*named, *sum(names, [])] or ["."]
    return places or ([] if _values(options, "", "--variable") else ["."])


def _last_part(name):
    """The last part of a path, under which a copy or a link of it stands in another folder."""
    return name.part(1 + max(name.rstrip("/\\").rfind(sign) for sign in "/\\"))


def _changes(program, arguments, fed=None):
    """The words that name what a command changes. A "." stands for files that it changes without naming them."""
    if arguments[:1] in (["--help"], ["--version"]):
        return []
    if CMDLETS.get(program) == program:
        arguments = shell_reader.joined(arguments)
    if program == "sed":  # macOS and BSD take the backup suffix from the next word, as in `sed -i '' ...`
        arguments = [a for a, before in zip(arguments, ["", *arguments])
                     if not (re.fullmatch(r"-[A-Za-z]*[Ii]", before) and re.fullmatch(r"(?:\.\w+)?", a))]
    options, names = _split_options(program, arguments)
    marked = [value for value in _values(options, CHANGED_SHORT.get(program, ""), *CHANGED_LONG) if value and value != "-"]
    if program == "find":
        names = _find_changes(arguments)
    elif CMDLETS.get(program) == program:
        names = _cmdlet_changes(program, options, names)
    elif program == "dd":
        names = [a.part(3) for a in arguments if a.startswith("of=")]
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
            names = [_last_part(names[0])]  # the link takes the name of what it points to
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
            return not _rehearses(program, arguments)
        elif value or word == "workspace":  # `yarn workspace NAME publish`
            value = not value
        else:
            return False  # another subcommand, such as `npm install publish`
    return False


def _only_prints(arguments):
    """Whether `--help` makes a program print how it is used. Behind another option, the word can be the value of that one, and
    behind a `--` it is a name."""
    ahead = arguments[:[*arguments, "--"].index("--")]
    return any(word == "--help" and (before[:1] != "-" or "=" in before) for before, word in zip(ahead, ahead[1:]))


def _rehearses(program, arguments):
    """Whether a publication is only tried out. A `--dry-run` that is the value of another option says nothing."""
    options, operands = _split_options(program, arguments)
    given = [value for name, value in options if name == "--dry-run"]
    tried = bool(given) and set(given) <= {None, "true"} and "false" not in operands and "--no-dry-run" not in dict(options)
    return program in REHEARSE and (tried or _only_prints(arguments))


def _on(options, *names):
    """What each of these flags was set to, every time that it is given."""
    return [str(value).lower() not in ("0", "f", "false") for name, value in options if name in names]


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
        return "write" if any(_publishes(name, rest) for name, rest in calls) else None, "", None
    if _only_prints(arguments):
        return None, "", None
    options, operands = _split_options(program, arguments)
    noun, verb, part = [*operands, "", "", ""][:3]
    if noun == "api":
        return _api_action(program, arguments)
    request = FORGES[program]
    if program == "glab":
        noun = FORGE_NAMES.get(noun, noun)
    elif noun == "co" or (noun, verb) == ("pr", "co"):
        noun, verb = "pr", "checkout"
    places = operands[2:] if noun == "repo" else [a for a in operands if "://" in a]
    named = " ".join(value for value in [*_values(options, "R", "--repo"), *places] if value)
    if (noun, verb) == ("ci", "trigger"):  # it plays a manual job
        return "person", named, None
    if (noun, verb) == (request, "checkout"):
        return "tree", "", None  # it acts on the folder, wherever the request is
    reads = FORGE_READS[program].get(noun)
    if not verb or reads is None or verb in reads.split() or verb in FORGE_GROUPS and part in ("list", "ls", "view"):
        return None, named, None
    if noun != request:
        return "write", named, None
    if verb == "approve" or verb == "review" and _values(options, "a", "--approve"):
        return "person", named, None
    if verb in ("merge", "accept"):
        # Both go past the review: `--admin` skips the rules, and on GitHub `--auto` also merges what is pushed later.
        if any(_on(options, "--admin", "--auto")):
            return "person", named, None
        stops = _on(options, "--disable-auto")
        return ("write", named, None) if stops and all(stops) else ("merge", named, _reviewed_commit(program, options))
    # GitLab can also merge a new request by itself later, and then nobody has named the commit.
    return "merge" if program == "glab" and any(_on(options, "--auto-merge")) else "write", named, None


def _acts_on(program, kind, named, arguments, bases):
    """The protected repositories that a command acts on: the one it names, or else the one it runs in."""
    here = {repo for base in bases if (repo := _repo_of(base))}
    if program in PUBLISHERS or program in RUNNERS:
        # The folder can be a word, or stand behind its option, as in `--prefix=DIR` and `-CDIR`.
        words = {text for word in arguments if len(word) <= MAX_PATH_TEXT for text in (word, word.partition("=")[2], word[2:])}
        return here | {repo for word in words if word for path in _resolved(word, bases) if (repo := _repo_of(path))}
    if program in FORGES and _split_options(program, arguments)[1][:1] != ["api"]:
        return here | {repo for repo in _REPOS if any(_goes_by(repo, name) for name in named.split())}
    route = re.search(r"(?:^|/)(?:repos|repositories|projects)/([^/?# ]+)", named)
    if route and not re.match(r"[{:]|\d+$", route[1]):
        return {repo for repo in _REPOS if _goes_by(repo, named)}
    if kind != "write" and not (route and not route[1].isdigit()):
        return set(_REPOS)  # a merge or an approval that does not say where, or says it with a number
    return set() if program in API_CLIENTS and not (route or "graphql" in named) else here


def _forge_needs(words, bases):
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
    if program in FORGES:
        elsewhere = [*_ELSEWHERE.get(program, ()), *_values(_split_options(program, arguments)[0], "R", "--repo")]
        found |= {repo for repo in _REPOS if any(_goes_by(repo, name) for name in elsewhere if name)}
    if kind in ("person", "tree"):
        reason = PERSON if kind == "person" else f"`{program} {FORGES[program]} checkout` {WORKING_TREE}"
        return [(repo, "refuse", reason) for repo in found]
    exact = None if kind == "merge" and commit is None else [_program(words[0]), *words[1:]]
    return [(repo, "merge-request", exact) for repo in found]


def request_of(words):
    """Read the command that an operator is asked to approve: (what the guard compares, its kind, the reviewed commit)."""
    words = [*map(Word, words)]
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


def _named(program, shell):
    """The full name of a command that PowerShell also knows by a short one, such as `rm`."""
    return CMDLETS.get(program, program) if shell in ("powershell", "pwsh") else program


def _patched(text):
    """The files that a patch names. In a Begin/End Patch block, only its own headers do: there, `--- old` takes a line out of a file."""
    before, _, patch = text.partition("*** Begin Patch")
    patch, whole, after = patch.partition("\n*** End Patch")
    own = APPLY_PATH.findall(patch) if whole else []
    return [name.strip() for name in own + PATCH_PATH.findall(f"{before}\n{after}" if own else text)]


def _collect(words, bases, shell, outputs, around, piped, again, texts, places):
    """Append what this command needs from the operator to _NEEDS. `outputs` are the files that it is redirected to, from the
    folders in `around`, `texts` what a `<<EOF` hands to it, and `places` the names of its folders in the shell."""
    words, fed = _unwrapped(words)
    program, arguments = (_program(words[0]), words[1:]) if words else ("", [])
    changed = []
    if program == "git":
        sub, arguments, options = _git_call(words) or ("", [], [])
        places = _git_dirs(options, bases)
        for repo in {r for d in places if (r := _repo_of(d))}:
            if sub == "commit":
                given = [name for name, value in _split_options("git commit", arguments)[0] if value is None]
                if "--dry-run" not in given or any(name.startswith("--no-d") for name in given):
                    _NEEDS.append((repo, "commit", None))
            elif sub == "push":
                _NEEDS.append((repo, "push", None))
                given = _values(_split_options("git push", arguments)[0], "o", "--push-option")
                given += [re.sub(r"(?i)^push\.pushoption=", "", value) for name, value in options if name == "-c"]
                asked = [text for text in given if text.startswith("merge_request.")]  # then GitLab opens a request, or merges
                if asked:
                    merges = any(re.search(r"auto_merge|merge_when", text) for text in asked)
                    _NEEDS.append((repo, "merge-request", None if merges else ["git", *words[1:]]))
            elif sub and sub not in READ_GIT:
                _NEEDS.append((repo, "refuse", f"`git {sub}` {WORKING_TREE}"))
        changed = _git_writes(sub, arguments) if sub in READ_GIT else []
    elif program and program not in REMOTE_SHELLS:
        for repo, operation, detail in _forge_needs(words, bases):  # a loop and xargs can run it any number of times
            many = operation == "merge-request" and (again or fed is not None)
            _NEEDS.append((repo, operation, AGAIN if many else detail))
        changed = _changes(_named(program, shell), arguments, fed)
        if program in PATCHERS:  # the patch names its files, as it is written
            changed = [Word(name) for text in (*arguments, *texts, *piped) for name in _patched(text)] or ["."]
    if fed is not None and "." in changed:  # what xargs reads can name files of any repository in the pipeline
        for path in (p for word in piped if 0 < len(word) <= MAX_PATH_TEXT for p in _resolved(word, bases)):
            if (repo := _repo_of(path)):
                _NEEDS.append((repo, "edit", "."))
    for name, folders in [*((name, around) for name in outputs), *((name, places) for name in changed)]:
        literal = getattr(name, "exact", False)
        if not name or len(name) > MAX_PATH_TEXT or name.startswith(("<(", ">(")) or name.lower() in (
                "/dev/null", "nul" if shell in WINDOWS_SHELLS else "", "" if literal else "$null"):
            continue
        if program in ("scp", "rsync") and REMOTE_PATH.match(name):
            continue  # the other end of a copy lives on another machine
        # A shell expands ~ and $HOME. What another variable or a command says is no name, and neither is the folder that
        # `cd $DIR` leads to. In single quotes, a `$` is a letter, and a folder can have one in its name.
        ways = {folder / _spelled(name, folder): folder for folder in folders}
        if shell in WINDOWS_SHELLS:  # there, `..` also leads back over a link in the name of a file
            ways |= {Path(os.path.normpath(way)): folder for way, folder in ways.items()}
        for path, folder in {way.resolve(): folder for way, folder in ways.items()}.items():
            if (repo := _repo_of(path)):
                inside = path.relative_to(repo.root).as_posix()
                known = literal and (folder.is_dir() or not re.search("[$`]", str(folder)))
                _NEEDS.append((repo, "edit", inside if known or not re.search("[$`]", inside) else "."))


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
        name, after = _program(word), words[position + 1:position + 2]
        if word == "-p" and position or name in ("builtin", "command", "time") and after and (
                after == ["-p"] or not after[0].startswith("-")):
            continue  # the shell itself still runs what follows
        if name in WRAPPERS:
            # Wrapper options can take values, so look for a command that matters further on.
            for later in range(position + 1, len(words)):
                name = _program(words[later])
                if name in REMOVERS | MOVERS | PERMISSIONS | SHELLS | {"find", "rsync"}:
                    return name, words[later + 1:]
            return "", []
        if name not in KEYWORDS | CLOSERS and not re.match(r"[A-Za-z_]\w*=", word):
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


def _scripts(program, words, arguments):
    """The texts that a shell gets to run. What ran inside a word before, such as `$(...)`, is no part of them."""
    if program == "eval":
        return [" ".join(word.rest for word in arguments)]  # it joins its words and reads them again
    for position, word in enumerate(arguments):  # and so does a Windows shell, as in `cmd /c del FILE`
        if program == "cmd" and re.match(r"/[ck]", word, re.I):
            return [" ".join([word[2:], *(word.rest for word in arguments[position + 1:])])]
        if program in WINDOWS_SHELLS and re.fullmatch(r"-c(?:o(?:m(?:m(?:a(?:n(?:d)?)?)?)?)?)?", word, re.I):
            return [" ".join(word.rest for word in arguments[position + 1:])]
    # `<<<` hands a text to a shell as well.
    return [word.rest for word, option in zip(words, ["", *words])
            if SCRIPT.search(word.rest) or re.fullmatch(r"-[A-Za-z]*c", option)]


class _Walk:
    """Where each command of a line runs. It follows the `cd` steps through groups, branches, pipes and what `&&` and `||` skip.

    A place is (the folders where a command can run, the ones of the step before it, what `pushd` keeps). It holds more than one
    folder when a step can fail, or stands in a branch that may not run. Each has the name that the shell gives it: after
    `cd LINK`, a `cd ..` leads back to where the link stands.
    """

    def __init__(self, bases, shell):
        self.shell, self.windows, self.one_process = shell, shell in WINDOWS_SHELLS, shell in ("powershell", "pwsh")
        self.known = True  # whether `cd` and `exit` do what their names say
        self.made, self.maybe = set(), set()  # the folders that this line makes, and the ones that it can make in a branch
        self.loops = {}  # for each loop, by the number of its first command: the folders in which a round started
        self.targets = {}  # where folders really are, behind every link
        self.first = list(bases)
        self.start((self.first, self.first, ()))

    def start(self, place, loop=None):
        """Begin in this place, for the whole line or for one more round of a loop."""
        self.place = self.before = self.miss = place  # of the next command, the last one, and after it failed
        self.piped = self.behind_or = self.negated = self.loop = False
        self.last = []  # the words of the last command
        self.open = []  # what waits behind each `(`, and behind each group that a word such as `if` or `{` opened
        self.of, self.round = loop, None  # the loop that this follows, and a walk for the next round of one that just ended
        self.begin()

    def begin(self):
        """Start a list, such as `a && b || c`: where it began, where it failed so far, where it went on without its next part,
        and whether what runs now stands behind the `||` of a `cd` that cannot fail."""
        self.list = {"begun": self.place, "failed": NOWHERE, "passed": NOWHERE, "idle": False}

    def real(self, folder):
        return self.targets.get(folder) or self.targets.setdefault(folder, folder.resolve())

    def few(self, folders):
        """Each of these folders once, and no more than the guard can follow. A `cd` into one that is not there yet can double the
        number, and a loop can go on forever. Of the ones left out, only the repository counts, and their files have no name."""
        folders = list(dict.fromkeys(folders))
        if len(folders) <= FOLLOWED:
            return folders
        folders.sort(key=lambda folder: not folder.is_dir())
        kept, out = folders[:FOLLOWED], {*map(self.real, folders[FOLLOWED:])}
        lost = {repo.root / "$folder" for folder in out.difference(map(self.real, kept)) if (repo := _repo_of(folder))}
        return [*kept, *sorted(lost.difference(kept))]

    def both(self, *places):
        """The place of a command that can run in any of these."""
        return (*(self.few(folder for place in places for folder in place[part]) for part in (0, 1)),
                max((place[2] for place in places), key=len))

    def enter(self, number, separator, command):
        """Go on to this command of the line. Return the folders where the shell opens the files that it is redirected to."""
        head = command[0] if command else ""
        self.piped, self.behind_or, self.round = separator in ("|", "|&"), separator == "||", None
        defined = command[1:] if head in ("alias", "enable", "function") else self.last if separator == "(" else []
        if {word.partition("=")[0] for word in defined} & {*FOLDER_STEPS, "exit"}:
            self.known = False
            self.place = self.before if separator == "(" else self.place  # `exit() {` does not run it
        self.last = command
        self.go_on(separator)
        group = self.open[-1] if self.open and self.open[-1]["word"] != "(" else None
        if group and (head in ("elif", "else") or separator in (";;", ";&", ";;&")):
            # The next branch starts where the first one did.
            group["ends"], self.place = self.both(group["ends"], self.place), group["start"]
            self.begin()
        elif group and head in ("then", "do"):
            group["start"], group["body"] = self.both(group["start"], self.place), True
        for word in self.opened(command):
            self.opens(number, word, command, separator)
        self.before = self.place
        if group and head in CLOSERS:
            self.open.pop()
            self.before, self.list = group["start"], group["list"]
            if group["word"] in LOOPS:
                self.goes_round(group, self.place)
            elif group["optional"]:
                self.place = self.both(self.place, group["ends"], group["start"])
            if self.windows:  # the next command can follow without a `;`, and a file that it writes is its own
                self.before = self.both(self.before, self.place)
        first = next((word for word in command if word == "!" or word not in KEYWORDS), "")  # behind a `{` or a `then`
        self.miss, self.negated = self.place, first == "!"
        return self.before[0]

    def opens(self, number, word, command, separator):
        """Open the group of a word such as `if`, `{` or `for`."""
        group = self.open[-1] if self.open and self.open[-1]["word"] != "(" else None
        header = bool(group) and not group["body"]  # no `then` or `do` came yet
        if header and word == "{" and group["word"] in ("for", "select"):
            group["body"] = True  # `for ((...)) { ...; }`: this one is its `do`
            return
        # `f() {` only says what `f` is. A Windows shell puts a block behind its `if` and its loops, and so can zsh.
        optional = word != "{" or self.piped or self.windows or separator == ")" or command[0] == "function" or header
        self.open.append({"word": word, "start": self.place, "ends": self.place, "list": self.list, "optional": optional,
                          "body": self.windows or word in ("{", "case"), "number": number, "rounds": self.rounds(command)})
        if word in LOOPS and not (self.of and self.of["number"] == number):
            # It can stand in another loop. A round that starts where an earlier one did tells nothing new.
            begun = self.loops.setdefault(number, {})
            self.place = ([folder for folder in self.place[0] if folder not in begun], *self.place[1:])
            begun |= dict.fromkeys(self.place[0])
        self.begin()

    def rounds(self, command):
        """How often a loop runs at most: `for x in a b` twice, unless it stands in another loop."""
        words = command[command.index("for") + 2:] if "for" in command else []
        if words[:1] != ["in"] or self.repeats() or any(not w.exact or re.search(r"[*?\[{]", w.signs) for w in words):
            return float("inf")
        return len(words) - 1

    def goes_round(self, loop, place):
        """A round of this loop ended in this place. The next one starts there, in the folders where none did yet."""
        begun = self.loops[loop["number"]]
        loop["ends"], loop["rounds"] = self.both(loop["ends"], place, loop["start"]), loop["rounds"] - 1
        fresh = [folder for folder in self.few([*begun, *loop["ends"][0]]) if folder not in begun]
        self.place = self.miss = loop["ends"]
        self.round = None
        if fresh and loop["rounds"] > 0:
            begun |= dict.fromkeys(fresh)
            self.round = copy.copy(self)
            self.round.start((fresh, *loop["ends"][1:]), loop)
        elif loop["rounds"] > 0:  # in an earlier round of the loop around it, this one may have gone further
            self.place = self.miss = self.both(loop["ends"], ([*begun], [], ()))

    def went_round(self, walk):
        """This walk followed one more round of a loop."""
        self.goes_round(walk.of, self.both(walk.end(), *(group[part] for group in walk.open for part in ("start", "ends"))))

    def end(self):
        """The place behind the last command."""
        self.enter(None, ";", [])
        return self.place

    def go_on(self, separator):
        """Leave the last command by this sign."""
        so_far, here, miss = self.list, self.place, self.miss
        if so_far["idle"]:
            here = miss = NOWHERE
        if self.piped:  # each part runs in a process of its own, and a `cd` ends there. In PowerShell, they share one
            self.place = self.both(here, miss) if self.one_process else self.before
        elif separator == "&&":
            so_far["failed"] = self.both(so_far["failed"], miss)
            self.place = self.both(so_far["passed"], here)
            so_far.update(passed=NOWHERE, idle=False)
        elif separator == "||":
            so_far["passed"] = self.both(so_far["passed"], here)
            failed = self.both(so_far["failed"], miss)
            self.place = failed if failed[0] else self.before
            so_far.update(failed=NOWHERE, idle=not failed[0])
        elif separator == "(":
            self.open.append({"word": "(", "start": self.place, "ends": self.place, "list": so_far})
            self.begin()
        elif separator == ")":
            while any(group["word"] == "(" for group in self.open):
                group = self.open.pop()
                if group["word"] == "(":  # a Windows shell needs no new process for it, so a `cd` in there goes on
                    self.place = self.both(self.place, group["start"]) if self.windows else group["start"]
                    self.list = group["list"]
                    break
        elif separator == "&" and self.shell != "cmd":
            # The list goes to the background: all of it or, in zsh, only its last part.
            self.place = so_far["begun"] if self.shell in ("sh", "dash") else self.both(so_far["begun"], self.before)
            self.begin()
        else:  # the list ends. A `cd` behind an `&&` may not have run, so the folders from before it count too
            self.place = self.both(here, miss, so_far["passed"], so_far["failed"])
            self.begin()

    def opened(self, command):
        """The words that open a group in front of a command, such as `if`, `{` and `for`, behind others such as `then`."""
        if self.windows:
            block, loop = command[:1] == ["{"], self.loop
            first = next((word for word in command if word not in ("{", "}")), "")
            self.loop = _program(first) in WINDOWS_LOOPS and command[:2] != ["}", "while"] or loop and not block
            return ["for" if loop else "{"] if block else []
        found = []
        for word in command[2:] if command[:1] == ["function"] else command:
            found += [word] if word in OPENERS else []
            if word not in KEYWORDS | {"time", "-p"}:
                break
        return found

    def repeats(self):
        return any(group["word"] in LOOPS for group in self.open)

    def there(self, path):
        return path.is_dir() or self.real(path) in self.made

    def makes(self, arguments):
        """Follow a `mkdir`. A later `cd` finds the folders that it makes, and what stands behind its `&&` runs."""
        unsure = self.behind_or or self.list["failed"][0] or any(group.get("optional") for group in self.open)
        parents, works = any(re.match("-[a-z]*p|--parents", a) for a in arguments), not unsure and "--help" not in arguments
        for path in ((base / _spelled(name, base)).resolve() for name in arguments for base in self.place[0] if name[:1] != "-"):
            around = next((folder for folder in path.parents if self.there(folder)), None)
            can = (around and not path.is_file() and (around == path.parent or parents or self.windows)
                   and (around in self.made or os.access(around, os.W_OK)))
            works = works and can and (parents or not self.there(path))
            (self.maybe if unsure else self.made).update((path, *path.parents) if can else ())
        self.miss = NOWHERE if works else self.miss

    def step(self, program, arguments):
        """Follow a `cd`, `pushd` or `popd`. An `exit` ends the shell, and a `break` leaves the loop."""
        bases, last, kept = self.place
        if program in ("break", "continue"):
            for loop in (group for group in self.open if group["word"] in LOOPS):
                loop["ends"] = self.both(loop["ends"], self.place)
            return
        if program == "exit":  # in zsh, `command exit` looks for a program of that name, and `exit 1 2` goes on
            if self.known and not self.piped and "command" not in self.last and len(arguments) < 2:
                self.place = self.miss = NOWHERE
            return
        target = next((a for a in arguments if a == "-" or not a.startswith("-")
                       and not (self.shell == "cmd" and re.fullmatch("/d", a, re.I))), None)
        stuck = []  # the folders in which the step fails, and the next command still runs there
        if program.startswith("pop") and not arguments:
            moved, stuck, kept = kept[-1] if kept else bases, bases if not kept else [], kept[:-1]
        elif target in ("-", "~-", "$OLDPWD", "${OLDPWD}"):
            moved, stuck = last, [base for base in bases if base in self.first]  # it fails when there was no step yet
        elif target is None or program.startswith("pop") or program == "pushd" and (target[0] == "+" or "-n" in arguments):
            # Home, or some other folder of the ones so far.
            moved = [*bases, *last, *(base for each in kept for base in each), Path.home()]
        else:
            # A `..` leads back over a link. With `-P`, or where nothing is there, it leads to what is above the link's target.
            ways = {base: base / _spelled(target, base) for base in bases}
            steps = {base: (Path(os.path.normpath(way)), self.real(way)) for base, way in ways.items()}
            stuck = [base for base, (path, _) in steps.items() if not self.there(path)]
            # A folder that is nowhere yet may still be made. One that is there from some places is not made for the others.
            found = [path for base, both in steps.items() for path in both
                     if self.there(path) or self.real(path) in self.maybe or not self.there(base)]
            moved = found or [path for both in steps.values() for path in both]
            if program.startswith("push"):
                kept = (*kept, list(dict.fromkeys([*bases, *(kept[-1] if stuck and kept else ())])))
        # In a pipe, only some shells keep the step. Behind a `!`, `&&` goes on when it failed. zsh looks for a program behind
        # `command`, and dash has no `pushd`, `popd` and `builtin`. In PowerShell, what follows a `}` can be a list of arguments.
        plain, before = self.shell in ("sh", "dash"), {"builtin", "time"} & {*self.last}
        if (self.piped or self.negated or not self.known or not plain and "command" in self.last or self.last[:1] == ["}"]
                or plain and (before or program in ("pushd", "popd"))):
            stuck, moved = bases, [*bases, *moved]
        self.miss = (stuck, last, self.place[2]) if stuck else NOWHERE
        self.place = (self.few(moved), bases, kept)


def _check_command(segments, bases, blocked, collect=True, shell="bash", again=False):
    """Follow a command line word by word, including its ``cd`` steps, nested shells and the commands inside its words. `again`:
    it can run more than once."""
    return _follow(segments, range(len(segments)), _Walk(bases, shell), blocked, collect, again)


def _follow(segments, numbers, walk, blocked, collect, again):
    """Check the commands with these numbers, each in the folders where the walk finds it."""
    previous, piped, texts, shell = [], [], [], walk.shell
    for number in numbers:
        separator, words, command, outputs = segments[number]
        around = walk.enter(number, separator, command)
        while inner := walk.round:  # the loop that ends here starts again in other folders
            if reason := _follow(segments, range(inner.of["number"], number), inner, blocked, collect, True):
                return reason
            walk.went_round(inner)
        command = command[2:] if command[:1] == ["function"] else command  # `function f { git push; }`
        repeats = again or walk.repeats()
        piped = [*piped, *previous] if separator in ("|", "|&") else []
        previous = command
        for run in (_segments(run) for word in words for run in word.runs):
            inner = _Walk(walk.place[0], shell)
            if reason := _follow(run, range(len(run)), inner, blocked, collect, repeats):
                return reason
            if walk.one_process:  # so a `cd` in there counts for what follows
                walk.place = walk.both(walk.place, inner.end())
        folders = walk.place[0]
        bases = list(dict.fromkeys(map(walk.real, folders)))  # for all that is no name of a file here, and no `cd`
        # A shell further on in the line can get the text of a `<<EOF`: through a pipe, or as a file that it runs.
        texts = [*(texts if separator != "\n" else ()), *(word.rest for word in words if word.document)]
        words = [word for word in words if not word.document]
        if collect and _commit_skips_hooks(words):
            return "Protected command"
        if collect and _POLICY is not None:
            problem = _format_problem(words)
            if problem:
                return problem
        if _REPOS and collect:
            # The shell opens the file of `{ cd DIR; } > FILE` before it runs what is inside.
            _collect(command, bases, shell, outputs, around, piped, repeats, texts, folders)
        for word in dict.fromkeys(words):
            for value in dict.fromkeys((word, word.partition("=")[2])):
                if value and len(value) <= MAX_PATH_TEXT and any(
                        _inside(path, area) for path in _resolved(value, bases) for area in blocked):
                    return "Protected path"
        program, arguments = _command_word(command)
        if any(_hits_parent(target, bases, blocked) for target in _destroyed(program, arguments)):
            return "Protected path"
        # `setsid bash <<EOF`: any word of the command can be the shell that gets the text.
        inner = next((name for word in command if (name := _program(word)) in SHELLS), "") if texts else ""
        if program in SHELLS or inner and program not in REMOTE_SHELLS:
            repeats = repeats or _unwrapped(command)[1] is not None  # behind xargs
            scripts = _scripts(program, words, arguments) if program in SHELLS else []
            inner = shell if program == "eval" else inner or program
            for text in (*scripts, *texts):
                if reason := _check_text(text, folders, blocked, collect, inner, repeats):
                    return reason
        if program in ("mkdir", "md", "new-item"):
            walk.makes(arguments)
        elif program in FOLDER_STEPS or program in ("exit", "break", "continue"):
            walk.step(program, arguments)
    return None


def _split(text, shell="bash"):
    """The words and operators of a text that arguments follow, such as the `command` of a client that has `args` as well."""
    try:
        return shell_reader.read(text, shell) or [Word(text)]
    except ValueError:
        return [Word(text)]


def _check_text(text, bases, blocked, collect=True, shell="bash", again=False):
    """Check the text of a command as its own shell reads it. With a backslash in it, the other kind of shell can see other
    paths, so those are checked too."""
    try:
        tokens = shell_reader.read(text, shell)
    except ValueError:  # unbalanced quotes
        if UNSURE_COMMIT.search(text):
            return "Protected command"
        tokens = shell_reader.read_loosely(text, shell)
    reason = _check_command(_segments(tokens), bases, blocked, collect, shell, again)
    if not reason and "\\" in text and (shell in WINDOWS_SHELLS or os.name == "nt"):
        with suppress(ValueError):
            other = "bash" if shell in WINDOWS_SHELLS else "cmd"
            reason = _check_command(_segments(shell_reader.read(text, other)), bases, blocked, False, other, again)
    return reason


def _commands(tool_input):
    """Yield command text, and word lists for clients that split the command themselves."""
    command, arguments = tool_input.get("command"), tool_input.get("args")
    if isinstance(command, str) and isinstance(arguments, list) and arguments and all(isinstance(a, str) for a in arguments):
        if re.match(r"[\"']?(?:[A-Za-z]:|\.{0,2})\\", command):  # a program of Windows, whose path can have spaces in it
            yield [command, *arguments]
            yield [*_split(command, "powershell"), *arguments]
        else:
            yield [*_split(command), *arguments]
        tool_input = {key: value for key, value in tool_input.items() if key not in ("command", "args")}
    for key, value in tool_input.items():
        if isinstance(value, list) and value and all(isinstance(item, str) for item in value):
            yield value
        elif isinstance(value, str) and _key(key) not in CWD_KEYS | {"description", "explanation"}:
            yield value
        elif isinstance(value, dict):
            yield from _commands(value)


def _without_edits(name, tool_input):
    """Give `command` another name where an editing tool has no shell command in it: a patch, or a step such as `create` next
    to a path. Then the tool counts as one that edits files."""
    if any(hint in name for hint in SHELL_HINTS):
        return tool_input
    placed = any(_key(key) in PATH_KEYS for key in tool_input)
    return {f"edit_{key}" if _key(key) in COMMAND_KEYS and isinstance(value, str) and (
        "patch" in name and "*** Begin Patch" in value or placed and value in EDIT_STEPS) else key: value
        for key, value in tool_input.items()}


def normalize(event):
    """Return {tool_name, tool_input, cwd} from any supported client shape, or None if ambiguous."""
    if not isinstance(event, dict):
        return None
    nested = event.get("toolCall")
    if nested is not None and not isinstance(nested, dict):
        return None
    names = [event[key] for key in NAME_KEYS if key in event]
    inputs = [event[key] for key in INPUT_KEYS if key in event]
    if nested is not None:
        if names or inputs:
            return None
        if "name" in nested:
            names = [nested["name"]]
        if "args" in nested:
            inputs = [nested["args"]]
    if len(names) != 1 or len(inputs) > 1:
        return None
    cwd = event.get("cwd")
    if (cwd is None or (isinstance(cwd, str) and not cwd.strip())) and isinstance(event.get("workspacePaths"), list) and event["workspacePaths"]:
        cwd = event["workspacePaths"][0]
    event = {"tool_name": names[0], "tool_input": inputs[0] if inputs else None, "cwd": cwd}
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
    if _key(event["tool_name"]) == "callmcptool":
        raw_items = [(_key(k), v) for k, v in event["tool_input"].items()]
        raw_keys = [k for k, _ in raw_items]
        if len(raw_keys) != len(set(raw_keys)):
            return None
        fields = dict(raw_items)
        server_keys = [k for k in ("servername", "server") if k in fields]
        tool_keys = [k for k in ("toolname", "tool") if k in fields]
        arg_keys = [k for k in ("arguments", "args", "input") if k in fields]
        if (len(server_keys) != 1 or len(tool_keys) != 1 or len(arg_keys) != 1
                or set(fields) - set(server_keys + tool_keys + arg_keys)):
            return None
        server, tool = fields[server_keys[0]], fields[tool_keys[0]]
        if not (isinstance(server, str) and server.strip() and isinstance(tool, str) and tool.strip()):
            return None
        raw_args = fields[arg_keys[0]]
        if raw_args is None:
            raw_args = {}
        elif isinstance(raw_args, str):
            try:
                raw_args = json.loads(raw_args) if raw_args.strip() else {}
            except ValueError:
                return None
        if not isinstance(raw_args, dict):
            return None
        event["tool_name"] = f"mcp__{server.strip().lower()}__{tool.strip().lower()}"
        event["tool_input"] = raw_args
    event["tool_input"] = _without_edits(event["tool_name"], event["tool_input"])
    return event


def decide(event, root, state, extra=(), policy=None, repos=(), required=receipts.OPERATIONS):
    """Return a denial reason, or None when the call may proceed."""
    global _POLICY, _REPOS, _REQUIRED, _STATE, _NEEDS, _ELSEWHERE
    _POLICY, _REPOS, _REQUIRED, _STATE = policy, tuple(repos), tuple(required), Path(state).resolve()
    _NEEDS, _ELSEWHERE = [], {}
    try:
        reason = _decide(event, root, state, extra)
        if reason is None and _NEEDS:
            reason = _enforce()
        return reason
    finally:
        _POLICY, _REPOS, _REQUIRED, _STATE, _NEEDS, _ELSEWHERE = None, (), receipts.OPERATIONS, None, [], {}


def _decide(event, root, state, extra=()):
    event = normalize(event)
    if event is None:
        return "Unrecognized tool call"
    name = event["tool_name"]
    if name in READ_ONLY:
        return None
    root, tool_input = Path(root).resolve(), event["tool_input"]
    dialect = "powershell" if os.name == "nt" and "bash" not in name or re.search(r"powershell|pwsh", name) else "bash"
    if _REPOS:
        _NEEDS.extend(_forge_tool(name, tool_input))
    blocked = protected_paths(root, state, extra)
    # Some clients put the directory inside the tool input. The agent controls that one,
    # so it adds a reading of each relative path and never replaces the event's own.
    bases = [root / _expand(event["cwd"] or ".")]
    keys = {_key(key) for key in tool_input}
    send_input = (any(_key(k) == "action" and isinstance(v, str) and _key(v) == "sendinput" for k, v in tool_input.items())
                  and any(_key(k) == "input" and isinstance(v, str) for k, v in tool_input.items()))
    shell = any(hint in name for hint in SHELL_HINTS) or not COMMAND_KEYS.isdisjoint(keys) or send_input
    for key, value in tool_input.items():
        if _key(key) in CWD_KEYS and isinstance(value, str):
            bases.append(bases[0] / _expand(value))
    if shell and any(_inside(base.resolve(), area) for base in bases for area in blocked):
        return "Protected path"
    removes, moves = (any(word in name for word in group) for group in (REMOVING_TOOLS, MOVING_TOOLS))
    # A move may put a file into a parent directory. Only its source is at risk.
    at_risk = PATH_KEYS | SOURCE_KEYS | DESTINATION_KEYS if removes else (PATH_KEYS | SOURCE_KEYS) - DESTINATION_KEYS
    edit_tool = _key(name) in {"edit", "editfile", "replacefilecontent", "multireplacefilecontent"}
    entries = list(_entries(tool_input, edit_tool=edit_tool))
    for key, text in entries:
        explicit = [path.strip("\"'") for path in (_patched(text) if key not in CONTENT_KEYS or "patch" in name else ())]
        paths = [*explicit]
        if key in PATH_KEYS or (key not in CONTENT_KEYS and "\n" not in text and len(text) <= MAX_PATH_TEXT):
            paths.append(text)
        for raw in paths:
            if any(_inside(path, area) for path in _resolved(raw, bases) for area in blocked):
                return "Protected path"
        if _REPOS and not shell:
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
        for key, text in entries:
            given = [(key[:-4], text)] if key in ("ghrepo", "gitlabrepo") else []  # as a field of its own
            for name, value in [*FORGE_VARIABLE.findall(text), *given]:
                _ELSEWHERE.setdefault("gh" if name.lower() == "gh" else "glab", []).append(value)
        for text in texts:
            if DANGEROUS_COMMAND.search(text):
                return "Protected command"
            if any(n.search(text) for n in names):
                return "Protected path"
        for command in _commands(tool_input):
            if isinstance(command, list):
                reason = _check_command(_segments(shell_reader.typed(command)), bases, blocked, True, dialect)
            else:
                reason = _check_text(command, bases, blocked, True, dialect)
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
        user_files()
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
        if getattr(args, "format", "exit") == "json-decision":
            print(json.dumps({"decision": "deny", "reason": f"{reason} The call did not run. Say so in your reply."}))
            return 0
        print(f"{reason}\nThe call did not run. Say so in your reply.", file=sys.stderr)
        return 2
    if getattr(args, "format", "exit") == "json-decision":
        print(json.dumps({"decision": "allow"}))
    return 0


def add_arguments(parser):
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--protect", type=Path, action="append", default=[])
    parser.add_argument("--policy", type=Path, help="TOML file with [commit_format]: check branch names and commit subjects")
    parser.add_argument("--protect-repo", action="append", metavar="PATH[=REMOTE]",
                        help="repository that needs the operator's receipt to write, commit, push or open a merge request")
    parser.add_argument("--project", type=Path, help="CONTEXT.toml with [controls] (default: the workspace's)")
    parser.add_argument("--format", choices=("exit", "json-decision"), default="exit",
                        help="exit denies with code 2 on stderr; json-decision exits 0 with a JSON decision object on stdout")
