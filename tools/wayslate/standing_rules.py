"""Standing rules in plain Markdown: a workspace's RULES.md and the user's own rules/user.md."""
from contextlib import nullcontext
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from . import floor, rule_blocks
from .common import (author, commit, companion_for, git, git_root, home, is_link, locked, replace_text_file,
                     require_working_companion, workspace_entries, workspace_profile)

from modules.knowledge.secrets import has_secret

PROJECT_HEADER = "# Project rules\n\nStanding rules approved for this workspace.\n"
_MARKER = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")


def read(path):
    return path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n")


def show(workspace, *, global_only):
    root = home()
    directory = None if global_only else project_directory(workspace)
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
    """Climb to the folder that holds CONTEXT.toml or a portable AI_BOOTSTRAP.md, never past a Git root."""
    for candidate in (directory, *directory.parents):
        if (candidate / "CONTEXT.toml").is_file() or (candidate / "AI_BOOTSTRAP.md").is_file():
            return candidate
        if (candidate / ".git").exists():
            break
    return None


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


def _context_toml_is_team(context_path):
    import tomllib
    try:
        data = tomllib.loads(context_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        raise ValueError(f"cannot tell whether this is a team workspace: invalid {context_path}") from None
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


def is_team(directory):
    """Whether shared rules need review here. Unreadable metadata stops the command instead of guessing."""
    top = git_root(directory)
    if top:
        for option in ("--git-dir", "--git-common-dir"):
            located = git(directory, "rev-parse", option).stdout.decode("utf-8").strip()
            if (directory / located / "wayslate-team.toml").exists():
                return True
    for folder in dict.fromkeys((directory, top or directory)):
        deployment = folder / "deployment.json"
        if deployment.is_file():
            try:
                mode = json.loads(deployment.read_text(encoding="utf-8"))["mode"]
            except (ValueError, KeyError, TypeError):
                raise ValueError(f"cannot tell whether this is a team workspace: invalid {deployment}") from None
            if mode != "INDIVIDUAL_WORK":
                return True
        context_toml = folder / "CONTEXT.toml"
        if context_toml.is_file() and _context_toml_is_team(context_toml):
            return True
    return False


def confirm(rule, destination, confirmed):
    """Ask in the terminal, or trust --yes. The same check applies whoever runs the command."""
    print(f"Rule: {rule}\nTo: {destination}")
    if confirmed:
        return True
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise ValueError("no terminal to confirm in. Show the human this exact rule, and pass --yes once they agree")
    try:
        answer = input("Save this rule? [y/N]: ").strip().lower()
    except EOFError:
        answer = ""
    if answer in ("y", "yes"):
        return True
    print("aborted: the rule was not saved", file=sys.stderr)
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
    with locked(root / ".wayslate-state" / "home.lock") if root.is_dir() else nullcontext():
        code, saved = _save_to_workspace(directory, rule, confirmed)
    if saved and (root / ".wayslate-state" / "index.sqlite").is_file():
        from .index import after_change

        after_change()
    return code


def add_to_workspace(directory, rule, confirmed):
    code, _ = _save_to_workspace(directory, rule, confirmed)
    return code


def _save_to_workspace(directory, rule, confirmed):
    path = rules_path(directory, writing=True)
    if is_link(path):
        raise ValueError(f"{path} is a symbolic link. Add the rule to its source")
    if recorded_in(path, rule):
        print(f"NOOP: this rule is already in {path}")
        return 0, False
    if is_team(directory):
        return propose(directory, rule, confirmed, path.name), False
    if not confirm(rule, path, confirmed):
        return 2, False
    append_rule(path, rule, PROJECT_HEADER)
    print(f"saved: {path} (not committed)")
    return 0, True


def propose(directory, rule, confirmed, target="RULES.md"):
    """Leave shared rules alone and write one reviewable file per proposed rule."""
    folder = directory / "learning" / "proposals"
    if folder.resolve() != folder:
        raise ValueError(f"{folder} crosses a symbolic link")
    key = hashlib.sha256(normalized(rule).encode("utf-8")).hexdigest()[:12]
    pending = next(iter(sorted(folder.glob(f"*-rule-{key}.md"))), None)
    if pending:
        print(f"NOOP: this rule is already proposed in {pending}")
        return 0
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = folder / f"{stamp}-rule-{key}.md"
    if not confirm(rule, f"{path} (proposal for team review)", confirmed):
        return 2
    path.parent.mkdir(parents=True, exist_ok=True)
    replace_text_file(path, (
        f"# Proposed team rule\n\n- **Status:** PENDING\n- **Proposed by:** {author()}\n- **Proposed at:** {stamp}\n"
        f"- **Target:** `{target}`\n\nAfter review, add this line to `{target}`:\n\n```markdown\n- {rule}\n```\n"
    ).encode("utf-8"))
    print(f"proposal: {path}\nThis is a team workspace, so {target} was not changed. Submit the proposal for review.")
    return 0


def add_global(rule, confirmed):
    root = home()
    path = root / "rules" / "user.md"
    if not path.parent.is_dir():
        raise ValueError(f"{path.parent} does not exist. Run `wayslate init-home`")
    with locked(root / ".wayslate-state" / "home.lock"):
        if is_link(path) or path.parent.resolve() != path.parent:
            raise ValueError(f"{path} crosses a symbolic link. Add the rule to its source")
        for existing in (path, root / "rules" / "core.md"):
            if recorded_in(existing, rule):
                print(f"NOOP: this rule is already in {existing}")
                return 0
        if not confirm(rule, path, confirmed):
            return 2
        from .init_home import CONFIG

        append_rule(path, rule, CONFIG["rules/user.md"])
        print(f"saved: {path}")
        commit_user_rules(root)
        try:
            if rule_blocks.refresh_recorded(root):
                print("warning: some copied rules were not refreshed", file=sys.stderr)
        except (OSError, ValueError) as error:
            print(f"warning: copied rules need `wayslate sync --rules` ({error})", file=sys.stderr)
    if (root / ".wayslate-state" / "index.sqlite").is_file():
        from .index import after_change

        after_change(["rules/user.md"])
    return 0


def commit_user_rules(root):
    """Commit rules/user.md alone. Anything else staged or edited in the home stays as it was."""
    relative = "rules/user.md"
    if git_root(root) != root:
        return
    added = False
    try:
        if not git(root, "ls-files", "--", relative).stdout:
            git(root, "add", "-f", "--", relative)
            added = True
        commit(root, "rules: add a user rule", relative)
    except (OSError, subprocess.CalledProcessError) as error:
        if added:
            git(root, "rm", "-q", "--cached", "--", relative, check=False)
        detail = (getattr(error, "stderr", None) or b"").decode("utf-8", errors="replace").strip()
        print(f"warning: rule saved without a Git commit{f' ({detail})' if detail else ''}", file=sys.stderr)
