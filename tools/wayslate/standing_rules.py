"""Standing rules in plain Markdown: a workspace's RULES.md and the user's own rules/user.md."""
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from . import floor, rule_blocks
from .common import (TEAM_MODE, author, commit, companion_for, git, git_root, home, is_link, locked, own_workspace,
                     read_toml, replace_text_file, require_working_companion, warn_missing_companion, workspace_entries,
                     workspace_profile)

from modules.knowledge.secrets import has_secret

PROJECT_HEADER = "# Project rules\n\nStanding rules approved for this workspace.\n"
_MARKER = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")


def read(path):
    return path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n")


def show(workspace, *, global_only):
    root = home()
    directory = None if global_only else project_directory(workspace)
    if directory is not None:
        warn_missing_companion(Path.cwd() if workspace is None else workspace)
    sections = []
    if directory is not None:
        sections.append(("Project rules", rules_path(directory)))
    sections += [("User rules (every project)", root / "rules" / "user.md"),
                 ("Core rules (Wayslate baseline)", root / "rules" / "core.md")]
    for index, (label, path) in enumerate(sections):
        print(f"{chr(10) if index else ''}=== {label}: {path} ===\n")
        print(read(path).strip() if path.is_file() else "(none)")
    print(f"\n=== Automatic triggers (opt out in {root / floor.CONFIG_FILE}) ===\n")
    profile = (workspace_profile(directory) or "full") if directory is not None else "full"
    print("\n".join(floor.trigger_lines(floor.disabled_triggers(directory, root), profile=profile)))
    return 0


def rules_path(directory, *, writing=False):
    """The workspace's rules file under the name it already has, such as Rules.md or rules.md."""
    try:
        return directory / workspace_entries(directory).get("rules.md", "RULES.md")
    except ValueError as error:
        if writing:
            raise
        print(f"warning: {error}", file=sys.stderr)  # listing rules must still work
        return directory / "RULES.md"


def nearest_workspace(directory):
    """Climb to the folder that holds CONTEXT.toml or a portable AI_BOOTSTRAP.md, never past a Git root.

    A CONTEXT.toml with only settings, such as [pr_check], does not hide a workspace above it.
    """
    settings = None
    for candidate in (directory, *directory.parents):
        if own_workspace(candidate) or (candidate / "AI_BOOTSTRAP.md").is_file():
            return candidate
        if settings is None and (candidate / "CONTEXT.toml").is_file():
            settings = candidate
        if (candidate / ".git").exists():
            break
    return settings


def advising_workspace(directory, err=None):
    """The workspace whose rules and cards apply in a folder: a code repository's companion, or the nearest one.

    What it finds only advises, so a mistake in the list of companions warns, and never stops a session or a prompt. ``err`` is
    the stream for that warning (default: standard error).
    """
    try:
        warn_missing_companion(directory, err)
        match = companion_for(directory)
        return match[1] if match else nearest_workspace(directory)
    except (OSError, ValueError) as error:
        print(f"warning: {error}", file=sys.stderr if err is None else err)
        return nearest_workspace(directory)


def project_directory(workspace, *, writing=False):
    """Find the workspace that owns the rules for a folder: its companion, or the nearest CONTEXT.toml."""
    directory = Path.cwd().resolve() if workspace is None else workspace.expanduser().resolve()
    if not directory.is_dir():
        raise ValueError(f"workspace is not a directory: {directory}")
    if writing:
        require_working_companion(directory)
    match = companion_for(directory)
    if match is not None:
        return match[1]
    found = nearest_workspace(directory)
    if found is not None:
        return found
    if workspace is None and not rules_path(directory).is_file():
        return git_root(directory) or directory
    return directory


def normalized(text):
    """Compare rules without list markers, case, spacing, or a final period."""
    return " ".join(_MARKER.sub("", text).split()).casefold().rstrip(".")


def recorded_in(path, rule):
    if not path.is_file():
        return False
    return any(normalized(line) == normalized(rule) for line in read(path).splitlines())


MODES = {"INDIVIDUAL_WORK": "solo", TEAM_MODE: "team"}
# Keys that only Wayslate's own deployment.json has. Kubernetes and other tools use the same file name.
DEPLOYMENT_KEYS = frozenset({"deployment_id", "context_registry", "framework_root", "work_contexts"})


def _unknown_mode(path):
    return ValueError(f"cannot tell whether this is a team workspace: invalid {path}")


def _context_toml_is_team(context_path):
    try:
        data = read_toml(context_path)
    except (OSError, ValueError):
        raise _unknown_mode(context_path) from None
    top_mode = data.get("mode")
    if isinstance(top_mode, str) and top_mode.strip().upper() not in ("INDIVIDUAL_WORK", "SOLO"):
        return True
    if data.get("team") or data.get("team_module"):
        return True
    projects = data.get("projects")
    entries = projects if isinstance(projects, list) else (list(projects.values()) if isinstance(projects, dict) else [])
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        if entry.get("team_module"):
            return True
        proj_mode = entry.get("mode")
        if isinstance(proj_mode, str) and proj_mode.strip().upper() not in ("INDIVIDUAL_WORK", "SOLO"):
            return True
    return False


def _deployment_mode(path):
    """Return the mode a Wayslate deployment.json declares, or None for a missing file or another tool's."""
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        raise _unknown_mode(path) from None
    if not isinstance(data, dict):
        return None
    mode = data.get("mode")
    if isinstance(mode, str) and mode in MODES:
        return MODES[mode]
    if DEPLOYMENT_KEYS & data.keys() or (isinstance(mode, str) and "team" in mode.casefold()):
        raise _unknown_mode(path)
    return None


def declared_mode(directory):
    """Return "team" or "solo" when the workspace declares it, else None. Setup and `rules add` both ask here.

    Unreadable metadata stops the command instead of guessing, because a wrong guess skips the team's review.
    """
    directory = Path(directory)
    top = git_root(directory) if directory.is_dir() else None
    if top:
        for option in ("--git-dir", "--git-common-dir"):
            located = git(directory, "rev-parse", option).stdout.decode("utf-8").strip()
            if (directory / located / "wayslate-team.toml").exists():
                return "team"
    modes = set()
    for folder in dict.fromkeys((directory, top or directory)):
        modes.add(_deployment_mode(folder / "deployment.json"))
        context_toml = folder / "CONTEXT.toml"
        if context_toml.is_file() and _context_toml_is_team(context_toml):
            modes.add("team")
    return "team" if "team" in modes else "solo" if "solo" in modes else None


def is_team(directory):
    """Whether shared rules need review here."""
    return declared_mode(directory) == "team"


def confirm(rule, destination, confirmed, *, removing=False):
    """Ask in the terminal, or trust --yes. The same check applies whoever runs the command."""
    print(f"Rule: {rule}\n{'From' if removing else 'To'}: {destination}")
    if confirmed:
        return True
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise ValueError("no terminal to confirm in. Show the human this exact rule, and pass --yes once they agree")
    try:
        answer = input(f"{'Remove' if removing else 'Save'} this rule? [y/N]: ").strip().lower()
    except EOFError:
        answer = ""
    if answer in ("y", "yes"):
        return True
    print(f"aborted: the rule was not {'removed' if removing else 'saved'}", file=sys.stderr)
    return False


def append_rule(path, rule, header):
    """Append one bullet, keeping the file's BOM, line endings, and mode."""
    data = path.read_bytes() if path.exists() else header.encode("utf-8")
    data.decode("utf-8")
    newline = rule_blocks.newline_of(data)
    lines = data.decode("utf-8-sig").splitlines()
    separator = b"" if not data or data.endswith(b"\n") else newline
    if lines and lines[-1].strip() and not re.match(r"\s*[-*+]\s", lines[-1]):
        separator += newline
    replace_text_file(path, data + separator + f"- {rule}".encode("utf-8") + newline)


def add(text, *, workspace, confirmed):
    if has_secret(text):
        print("REJECTED: possible secret value in the rule. Remove the value and retry.", file=sys.stderr)
        return 3
    rule = " ".join(_MARKER.sub("", text).split())
    if not rule:
        raise ValueError("provide a nonempty rule")
    if "wayslate:rules:" in rule:
        raise ValueError("a rule cannot contain a managed block marker")
    if workspace is None:
        return add_global(rule, confirmed)
    directory = project_directory(workspace, writing=True)
    root = home()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    destination = _workspace_destination(directory, rule, stamp)
    if destination is None:
        return 0
    # Ask before taking the lock: an open question must not hold up every other Wayslate command.
    if not confirm(rule, destination.shown, confirmed):
        return 2
    with home_lock(root):
        current = _workspace_destination(directory, rule, stamp)
        if current is None:
            return 0
        _require_unchanged(destination, current)
        if destination.proposal:
            _propose(destination, rule, stamp)
            return 0
        append_rule(destination.path, rule, PROJECT_HEADER)
        print(f"saved: {destination.path} (not committed)")
    if (root / ".wayslate-state" / "index.sqlite").is_file():
        from .index import after_change

        after_change()
    return 0


def home_lock(root):
    return locked(root / ".wayslate-state" / "home.lock") if root.is_dir() else nullcontext()


@dataclass(frozen=True)
class Destination:
    """Where an approved rule goes: the rules file, or one proposal file about it."""
    path: Path
    target: str = "RULES.md"
    proposal: bool = False

    @property
    def shown(self):
        return f"{self.path} (proposal for team review)" if self.proposal else self.path


def _require_unchanged(destination, current):
    if current != destination:
        raise ValueError(f"the rule would now go to {current.shown}, not to {destination.shown}. "
                         "Nothing was saved. Run the command again")


def _workspace_destination(directory, rule, stamp):
    """Decide where the rule goes, or return None when it is already recorded or proposed there."""
    path = rules_path(directory, writing=True)
    if is_link(path):
        raise ValueError(f"{path} is a symbolic link. Add the rule to its source")
    if recorded_in(path, rule):
        print(f"NOOP: this rule is already in {path}")
        return None
    if not is_team(directory):
        return Destination(path, path.name)
    folder = directory / "learning" / "proposals"
    if folder.resolve() != folder:
        raise ValueError(f"{folder} crosses a symbolic link")
    key = hashlib.sha256(normalized(rule).encode("utf-8")).hexdigest()[:12]
    pending = next(iter(sorted(folder.glob(f"*-rule-{key}.md"))), None)
    if pending:
        print(f"NOOP: this rule is already proposed in {pending}")
        return None
    return Destination(folder / f"{stamp}-rule-{key}.md", path.name, proposal=True)


def _propose(destination, rule, stamp):
    """Leave shared rules alone and write one reviewable file per proposed rule."""
    path, target = destination.path, destination.target
    path.parent.mkdir(parents=True, exist_ok=True)
    replace_text_file(path, (
        f"# Proposed team rule\n\n- **Status:** PENDING\n- **Proposed by:** {author()}\n- **Proposed at:** {stamp}\n"
        f"- **Target:** `{target}`\n\nAfter review, add this line to `{target}`:\n\n```markdown\n- {rule}\n```\n"
    ).encode("utf-8"))
    print(f"proposal: {path}\nThis is a team workspace, so {target} was not changed. Submit the proposal for review.")


def add_global(rule, confirmed):
    root = home()
    path = root / "rules" / "user.md"
    if not path.parent.is_dir():
        raise ValueError(f"{path.parent} does not exist. Run `wayslate init-home`")
    def recorded():
        if is_link(path) or path.parent.resolve() != path.parent:
            raise ValueError(f"{path} crosses a symbolic link. Add the rule to its source")
        for existing in (path, root / "rules" / "core.md"):
            if recorded_in(existing, rule):
                print(f"NOOP: this rule is already in {existing}")
                return True
        return False

    if recorded():
        return 0
    if not confirm(rule, path, confirmed):
        return 2
    with home_lock(root):
        if recorded():  # by another session, while this one waited for the answer
            return 0
        from .init_home import CONFIG

        append_rule(path, rule, CONFIG["rules/user.md"])
        print(f"saved: {path}")
        _user_rules_changed(root, "rules: add a user rule")
    return 0


def _user_rules_changed(root, message):
    """Commit rules/user.md, bring every copy in a file up to date, and name the pasted ones that a person has to replace."""
    from . import rule_copies

    commit_user_rules(root, message)
    try:
        if rule_blocks.refresh_recorded(root):
            print("warning: some copied rules were not refreshed", file=sys.stderr)
    except (OSError, ValueError) as error:
        print(f"warning: copied rules need `wayslate sync --rules` ({error})", file=sys.stderr)
    rule_copies.tell_old(root)
    if (root / ".wayslate-state" / "index.sqlite").is_file():
        from .index import after_change

        after_change(["rules/user.md"])


def _without(path, rule):
    """Return (the rule as the file has it, the file's bytes without it). Everything else keeps its bytes.

    A rule goes with its continuation lines. A rule that stands there twice, or only as part of another one, is refused.
    """
    try:
        data = path.read_bytes()
        lines = data.decode("utf-8-sig").splitlines(keepends=True)
    except FileNotFoundError:
        lines = []
    marker, wanted, spans, fence, position = rule_blocks.FENCE, normalized(rule), [], None, 0
    while position < len(lines):
        line, end = lines[position], position + 1
        found = marker.match(line)
        if fence or found:  # a code block is an example, and never a rule
            if fence and found and found[1][0] == fence and not line.strip().strip(fence):
                fence = None
            elif not fence:
                fence = found[1][0]
            position = end
            continue
        if rule_blocks.RULE_START.match(line):
            ahead = end
            while ahead < len(lines) and (not lines[ahead].strip() or lines[ahead][0].isspace()):
                ahead += 1  # indented lines continue the rule, also after an empty one
                end = ahead if lines[ahead - 1].strip() else end
            whole = " ".join(part.strip() for part in lines[position:end])
            if wanted in (normalized(line), normalized(whole)):
                spans.append((position, end))
        position = end
    if not spans:
        raise ValueError(f"this rule is not a list item in {path}. `wayslate rules list` prints the rules as they are written")
    if len(spans) > 1:
        raise ValueError(f"{path} has this rule {len(spans)} times. Remove the extra ones by hand")
    (start, end), = spans
    kept = "".join(lines[:start] + lines[end:]).encode("utf-8")
    return "".join(lines[start:end]).strip(), (rule_blocks.BOM if data.startswith(rule_blocks.BOM) else b"") + kept


def remove(text, *, workspace, confirmed):
    """Retire one rule after a person agreed, and take it out of every copy that Wayslate can reach."""
    rule = " ".join(_MARKER.sub("", text).split())
    if not rule:
        raise ValueError("name the rule to remove")
    root = home()
    directory = None if workspace is None else project_directory(workspace, writing=True)
    path = root / "rules" / "user.md" if directory is None else rules_path(directory, writing=True)
    if is_link(path) or directory is None and path.parent.resolve() != path.parent:
        raise ValueError(f"{path} crosses a symbolic link. Remove the rule from its source")
    found, _ = _without(path, rule)
    if directory is not None and is_team(directory):
        raise ValueError(f"this is a team workspace, so {path.name} changes only after a review. Take the line out on a branch and "
                         "open a pull request")
    if not confirm(found, path, confirmed, removing=True):
        return 2
    with home_lock(root):
        again, data = _without(path, rule)  # another session may have changed the file while the question was open
        if again != found:
            raise ValueError("the rule changed while the question was open. Nothing was removed. Run the command again")
        replace_text_file(path, data)
        print(f"removed: {path}{'' if directory is None else ' (not committed)'}")
        if directory is None:
            _user_rules_changed(root, "rules: remove a user rule")
            return 0
    if (root / ".wayslate-state" / "index.sqlite").is_file():
        from .index import after_change

        after_change()
    return 0


def commit_user_rules(root, message):
    """Commit rules/user.md alone. Anything else staged or edited in the home stays as it was."""
    relative = "rules/user.md"
    if git_root(root) != root:
        return
    added = False
    try:
        if not git(root, "ls-files", "--", relative).stdout:
            git(root, "add", "-f", "--", relative)
            added = True
        commit(root, message, relative)
    except (OSError, subprocess.CalledProcessError) as error:
        if added:
            git(root, "rm", "-q", "--cached", "--", relative, check=False)
        detail = (getattr(error, "stderr", None) or b"").decode("utf-8", errors="replace").strip()
        print(f"warning: rule saved without a Git commit{f' ({detail})' if detail else ''}", file=sys.stderr)
