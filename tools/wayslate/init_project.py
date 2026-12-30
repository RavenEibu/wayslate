"""Attach Wayslate to a project repository: bootstrap, thin adapters, routing registry."""
import hashlib
import json
import re
import tomllib
from pathlib import Path

from . import floor
from ._version import __version__
from .common import (TEAM_MODE, is_portable, kit_root, own_workspace, replace_text_file, workspace_entries,
                     workspace_profile)
from .hook_clients import CORE_ADAPTER_CLIENTS, EXTRA_ADAPTER_FILES, canonical

ADAPTER = "# Adapter\n\nRead `AI_BOOTSTRAP.md` first and follow it. Do not add rules here.\n"
# Claude Code expands an @import again after it compacts a conversation. A plain mention would be summarized away.
CLAUDE_ADAPTER = (
    "# Adapter\n\n@AI_BOOTSTRAP.md\n\n"
    "Follow `AI_BOOTSTRAP.md`, imported above. Do not add rules here.\n"
)
# Gemini CLI also expands an import. The sentence is for other clients that read this file name.
GEMINI_ADAPTER = (
    "# Adapter\n\n@./AI_BOOTSTRAP.md\n\n"
    "Follow `AI_BOOTSTRAP.md`, imported above. If you do not see its text, read it first. Do not add rules here.\n"
)
CURSOR_MDC_ADAPTER = (
    "---\n"
    "description: Wayslate project bootstrap adapter\n"
    "alwaysApply: true\n"
    "---\n\n"
    "Read `AI_BOOTSTRAP.md` first and follow it. Do not duplicate rules here.\n"
)
EXTRA_ADAPTERS = {name: (path, CURSOR_MDC_ADAPTER if name == "cursor" else ADAPTER)
                  for name, path in EXTRA_ADAPTER_FILES.items()}
CONTEXT = """# Routing registry: a map, not the truth. Each project owns its truth.
version = 1
project = {name}
owner = {owner}
language = {language}
{mode}
[framework]
name = "wayslate"
version = "{version}"

[[projects]]
id = {slug}
label = {name}
{readme}context = "{state}"
"""
CONTEXT_MD = """---
project: {slug}
status: active
---

# Current state

## GOAL
{goal}
## CURRENT

## CONSTRAINTS

## NEXT
"""


README_LINE = 'readme = "README.md"\n'
README_MD = """# {name}

Owner: {owner}
Entry point for AI agents: `AI_BOOTSTRAP.md` (state in `{state}`, routing in `CONTEXT.toml`).
"""


RULES_MD = """# Project rules

Keep private data and secrets out of shared files. Ask before publishing or
making destructive changes. Record approved project decisions here.
"""

PERSONAL_METHODS = """
## Personal methods (optional)

Consult only the authenticated user's optional `rules/personal.toml` through
their seat adapter. Apply compatible choices and fall back to project rules
when invalid. Recheck on user or revision changes.
"""


def scaffold_flags(parser):
    parser.add_argument("--profile", choices=floor.PROFILES,
                        help="full, or lite: four short files for one person (default: full, or what the workspace "
                             "already uses). --profile full upgrades a Lite workspace and keeps your rules and notes")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--minimal", action="store_true", help="use the default lean solo setup")
    group.add_argument("--full", action="store_true", help="include deployment.json and templates")


def register(commands):
    p = commands.add_parser("init", aliases=["init-project"], help="attach Wayslate to a project repository")
    p.add_argument("repo", type=Path, help="path to the project repository (created if missing)")
    p.add_argument("--name", required=True, help="project name")
    p.add_argument("--owner", required=True, help="owner shown in AI_BOOTSTRAP.md")
    p.add_argument("--language", default="auto", help="language of the project's own files (BCP 47 tag or auto)")
    p.add_argument("--entry", action="append", default=[], help="extra entry file (repeatable)")
    p.add_argument(
        "--adapters",
        help="thin adapter files to generate: core (AGENTS/CLAUDE/GEMINI), all, or comma list (copilot,cursor,windsurf). "
             "Default: core, or none with --profile lite",
    )
    p.add_argument("--mode", choices=("solo", "team"),
                   help="solo or team (default: what the workspace already declares, else solo)")
    scaffold_flags(p)
    p.set_defaults(run=run)


def slugify(text):
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    if not slug:
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]
        slug = f"project-{digest}"
    if slug == "home":
        slug = "home-project"
    return slug


def write_new(path, text):
    """Create a file only if it does not exist; return True if written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        return True
    except FileExistsError:
        return False


def surfaces(repo, profile="full"):
    names = workspace_entries(repo, creating=True)
    state = names.get("context.md", "CONTEXT.md" if profile == "lite" else "context.md")
    routes = {"rules": names.get("rules.md", "RULES.md")}
    for key in ("skills", "proposals", "tasks"):
        if key in names and (repo / names[key]).is_dir():
            routes[key] = names[key] + "/"
        if key != "tasks" and key + ".md" in names:
            routes[key + "_index"] = names[key + ".md"]
    return state, routes


def existing_mode(repo):
    """Return "solo" or "team" when the workspace already declares one, else None, exactly as `rules add` sees it."""
    from .standing_rules import declared_mode

    return declared_mode(repo)


def require_mode(repo, mode, *, minimal=False):
    """Stop before writing when the requested mode would not be the one the rule gates apply."""
    current = existing_mode(repo)
    if current and current != mode:
        raise ValueError(f"{repo} already declares {current} mode in deployment.json, CONTEXT.toml or "
                         f".git/wayslate-team.toml, so --mode {mode} would contradict it. Use --mode {current}, "
                         "or change that file first")
    if (mode == "team" and not current and own_workspace(repo)
            and (minimal or (repo / "deployment.json").exists())):
        raise ValueError(f'{repo / "CONTEXT.toml"} already exists and does not declare team mode, so rules would skip '
                         f'team review. Add `mode = "{TEAM_MODE}"` above its first table, then retry')


def resolve_profile(repo, requested=None, *, full=False, team=False):
    """Choose the profile before anything is written. A workspace keeps its own unless the person names another."""
    current = workspace_profile(repo)
    if requested == "lite" and current == "full":
        raise ValueError(f"{repo} already uses the full profile, and Lite would not remove its files. "
                         "Use a new folder for a Lite workspace")
    profile = requested or ("full" if full else current) or "full"
    if profile == "lite" and (full or team):
        raise ValueError("a Lite workspace is for one person and has no templates or team review. "
                         "Use --profile full for " + ("--mode team" if team else "--full"))
    return profile


def registry_text(name, owner, language, slug, state, routes, mode="", profile="full"):
    values = dict(name=name, owner=owner, language=language, slug=slug)
    settings = (f"mode = {json.dumps(mode)}\n" if mode else "") + ('profile = "lite"\n' if profile == "lite" else "")
    text = CONTEXT.format(version=__version__, state=state, mode=settings,
                          readme="" if profile == "lite" else README_LINE,
                          **{k: json.dumps(v, ensure_ascii=False) for k, v in values.items()})
    if "tasks" in routes:
        text += f'task_glob = "{routes["tasks"]}*/current.md"\n'
    return text + "\n[projects.routes]\n" + "".join(
        f"{key} = {json.dumps(value, ensure_ascii=False)}\n" for key, value in routes.items())


def with_settings(registry, settings):
    """Put a new registry around the settings that a CONTEXT.toml had. They stay as they were written.

    What stands above the first table has to stay above every table, or it would become a part of the last one.
    """
    expected = {**tomllib.loads(registry), **tomllib.loads(settings)}
    lines = settings.splitlines(keepends=True)
    for top in [0, *(n for n, line in enumerate(lines) if line.lstrip().startswith("[")), len(lines)]:
        text = "\n".join(filter(None, ("".join(lines[:top]), registry, "".join(lines[top:]))))
        try:
            if tomllib.loads(text) == expected:
                return text
        except ValueError:
            pass  # that line is inside a list or a text
    raise ValueError("cannot add a registry to CONTEXT.toml. Write its settings as tables, such as [controls], and retry")


def update_lite_bootstrap(repo, body, state, rules, heading=""):
    """Replace what Wayslate wrote in a Lite bootstrap with body and keep every line a person added."""
    path = repo / "AI_BOOTSTRAP.md"
    if path.is_symlink():
        raise ValueError("refusing to update a symlinked AI_BOOTSTRAP.md")
    parts = floor.split_lite_bootstrap(path.read_text(encoding="utf-8-sig"), state, rules)
    if parts is None or parts[0] == body.splitlines():
        return False  # not generated by Wayslate, or already up to date
    kept = f"\n{heading}{parts[1]}\n" if parts[1] else ""
    replace_text_file(path, (body + kept).encode("utf-8"))
    return True


def upgraded_registry(text):
    """Return a Lite CONTEXT.toml as a Full one, leaving every other line as it was."""
    if text.startswith("\ufeff"):  # the byte order mark of some Windows editors, which TOML does not allow
        return "\ufeff" + upgraded_registry(text[1:])
    expected = tomllib.loads(text)
    del expected["profile"]
    lines = text.splitlines(keepends=True)
    top = next((n for n, line in enumerate(lines) if line.lstrip().startswith("[")), len(lines))
    lines = [line for n, line in enumerate(lines) if n >= top or not re.match(r"\s*profile\s*=", line)]
    upgraded = "".join(lines)
    try:
        if tomllib.loads(upgraded) != expected:
            raise ValueError
    except ValueError:
        raise ValueError("cannot upgrade CONTEXT.toml: remove its `profile` line and retry") from None
    # Full workspaces also route to the README that the upgrade adds.
    projects = expected.get("projects")
    if isinstance(projects, list) and len(projects) == 1 and "readme" not in projects[0]:
        projects[0]["readme"] = "README.md"
        for number, line in enumerate(lines):
            if re.match(r"context\s*=", line):
                ending = "\r\n" if line.endswith("\r\n") else "\n"
                readme_line = f'readme = "README.md"{ending}'
                candidate = "".join([*lines[:number], readme_line, *lines[number:]])
                try:
                    if tomllib.loads(candidate) == expected:
                        return candidate
                except ValueError:
                    pass
    return upgraded


# Lines of the Lite prompt that a release worded in another way. Chats saved them, so they still count as that text.
_EARLIER_STARTER_LINES = {
    "- before commit: `review-change`":  # to 0.29.0
        "- a person or agent finishes a piece of work, or before commit: `review-change`",
}


def _meaningful_lines(text):
    """Drop what a chat or an editor adds around a saved file, and the release that its links name."""
    text = re.sub(r"(?<=/RavenEibu/wayslate/)v[^/\s]+(?=/)", "RELEASE", text)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if lines and re.fullmatch(r"(?:#+\s*)?AI[ _]BOOTSTRAP(?:\.md)?:?", lines[0], re.I):
        lines = lines[1:]
    return lines


def is_portable_starter(text):
    """Whether a bootstrap is exactly the text that the Lite prompt in START_WITH_AI.md tells a chat to save."""
    try:
        page = (kit_root() / "START_WITH_AI.md").read_text(encoding="utf-8")
    except OSError:
        return False
    lines = [_EARLIER_STARTER_LINES.get(line, line) for line in _meaningful_lines(text)]
    return any(lines == _meaningful_lines(prompt.split("\nAI_BOOTSTRAP:\n", 1)[1])
               for prompt in re.findall(r"^```text\n(.*?)^```", page, re.S | re.M) if "\nAI_BOOTSTRAP:\n" in prompt)


def adopt_lite_bootstrap(repo, body, state, rules):
    """Shorten an untouched Portable bootstrap to the Lite one. A person's own text stays as it is."""
    path = repo / "AI_BOOTSTRAP.md"
    if not path.is_symlink() and is_portable_starter(path.read_text(encoding="utf-8-sig", errors="replace")):
        replace_text_file(path, body.encode("utf-8"))
        return
    adopt_bootstrap(repo, state, rules)
    print(f"Note: {path} has text of its own, so it was kept and only missing sections were added. It is "
          f"{path.stat().st_size} bytes long, and the Lite one has at most {floor.LITE_MAX_BYTES}. To use the short one, "
          f"move your lines to {rules}, delete the file and run this command again.")


def adopt_bootstrap(repo, state, rules):
    """Keep portable instructions intact, adding only missing CLI entry guidance."""
    path = repo / "AI_BOOTSTRAP.md"
    if path.is_symlink():
        raise ValueError("refusing to update a symlinked AI_BOOTSTRAP.md")
    text = path.read_text(encoding="utf-8")
    additions = []
    if any(name not in text for name in ("CONTEXT.toml", state, rules)):
        additions.append(f"Read `{rules}` and `{state}`. Use `CONTEXT.toml` for routing.")
    if "MODE = READ_ONLY" not in text and "MODE = AUDIT" not in text:
        additions.append("Start in `MODE = READ_ONLY` (formerly `MODE = AUDIT`).")
    if "EVIDENCE != AUTHORIZATION" not in text:
        additions.append("EVIDENCE != AUTHORIZATION")
    if "wayslate rules list" not in text:
        additions.append("Core and user rules: run `wayslate rules list`, or read `$WAYSLATE_HOME/rules/core.md` "
                         "and `$WAYSLATE_HOME/rules/user.md`. Reread them after context compaction.")
    sections = []
    if additions:
        sections.append("## Wayslate entry points\n\n" + "\n".join(additions) + "\n")
    if floor.TRIGGERS_HEADING not in text:
        sections.append(floor.bootstrap_section(state))
    if sections:
        with path.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write("\n\n" + "\n".join(sections))


def extra_adapters(spec):
    """The adapters that --adapters adds to the core ones. A misspelled name must not pass for one that was written."""
    names = [canonical(part.strip()) for part in spec.lower().split(",") if part.strip()]
    unknown = [name for name in names if name not in ("all", "core", *EXTRA_ADAPTERS, *CORE_ADAPTER_CLIENTS)]
    if unknown:
        raise ValueError(f"unknown adapter: {', '.join(unknown)}. Choose from all, core, {', '.join(EXTRA_ADAPTERS)}. "
                         "Nothing was written")
    return [name for name in EXTRA_ADAPTERS if name in names or "all" in names]


def planned(args):
    """The files that run() would create or complete, without a write."""
    return run(args, dry_run=True)


def run(args, dry_run=False):
    repo = args.repo.expanduser().resolve()
    adapters_spec = str(getattr(args, "adapters", None) or "").strip()
    extra_keys = extra_adapters(adapters_spec)
    team = (getattr(args, "mode", None) or existing_mode(repo) or "solo") == "team"
    profile = resolve_profile(repo, getattr(args, "profile", None), full=getattr(args, "full", False), team=team)
    lite = profile == "lite"
    upgrading = not lite and workspace_profile(repo) == "lite"
    require_mode(repo, "team" if team else "solo", minimal=getattr(args, "minimal", False))
    slug = slugify(args.name)
    state, routes = surfaces(repo, profile)
    rules = routes["rules"]
    entries = ["AI_BOOTSTRAP.md", rules, "CONTEXT.toml", state, *args.entry]
    kit = kit_root()
    template = (kit / "core" / "AI_BOOTSTRAP.template.md").read_text(encoding="utf-8")
    bootstrap = (template.replace("context.md", state).replace("RULES.md", rules)
                 .replace("{{project_name}}", args.name).replace("{{owner}}", args.owner)
                 .replace("{{language}}", args.language).replace("{{entry_files}}", "\n".join(entries)))
    if team:
        bootstrap += PERSONAL_METHODS
    if lite:
        bootstrap = floor.lite_bootstrap(state, rules, disabled=floor.disabled_triggers(repo))
    registry = repo / "CONTEXT.toml"
    # Prepare the new registry first, so a file that needs a person's attention stops the upgrade before any write.
    new_registry = upgraded_registry(registry.read_bytes().decode("utf-8")) if upgrading else None
    # A CONTEXT.toml with only settings, such as [pr_check], stays below the new registry.
    settings = registry.read_bytes().decode("utf-8-sig") if registry.is_file() and not own_workspace(repo) else None
    context = registry_text(args.name, args.owner, args.language, slug, state, routes, mode=TEAM_MODE if team else "",
                            profile=profile)
    context = context if settings is None else with_settings(context, settings)
    goal = getattr(args, "goal", "")
    existing_names = {p.name for p in repo.iterdir()} if repo.is_dir() else set()
    if dry_run:
        pass
    elif "AI_BOOTSTRAP.md" in existing_names and (repo / "AI_BOOTSTRAP.md").is_file() and not own_workspace(repo):
        if lite:
            adopt_lite_bootstrap(repo, bootstrap, state, rules)
        else:
            adopt_bootstrap(repo, state, rules)
    written = []
    if not dry_run and (upgrading or lite) and "AI_BOOTSTRAP.md" in existing_names:
        if update_lite_bootstrap(repo, bootstrap, state, rules, "" if lite else "## Kept from Lite\n\n"):
            written.append("AI_BOOTSTRAP.md")
    adapters = [("AGENTS.md", ADAPTER), ("CLAUDE.md", CLAUDE_ADAPTER), ("GEMINI.md", GEMINI_ADAPTER)]
    files_to_write = [
        *([] if lite else [("README.md", README_MD.format(name=args.name, owner=args.owner, state=state))]),
        ("AI_BOOTSTRAP.md", bootstrap),
        *([] if lite and not adapters_spec else adapters),
        ("CONTEXT.toml", context),
        (state, CONTEXT_MD.format(slug=slug, goal=f"\n{goal}\n" if goal else "")),
        (rules, RULES_MD),
    ]
    files_to_write += [EXTRA_ADAPTERS[key] for key in extra_keys]
    if (team or getattr(args, "full", False)) and not getattr(args, "minimal", False):
        from onboarding import deployment

        data = deployment(dict(project=slug, user_id=slugify(args.owner), language=args.language,
                               mode=TEAM_MODE if team else "INDIVIDUAL_WORK"), state)
        files_to_write.append(("deployment.json", json.dumps(data, indent=2, ensure_ascii=False) + "\n"))
        files_to_write += [(f"templates/{template_file.name}", template_file.read_text(encoding="utf-8"))
                           for template_file in sorted((kit / "templates").glob("*.md")) if template_file.name != "README.md"]
    if dry_run:
        return [rel for rel, _ in files_to_write if not (repo / rel).exists() or rel == "CONTEXT.toml" and (
            settings is not None or upgrading)]
    created = []
    try:
        # The registry makes the folder a workspace. It comes last, so all of it is there by then.
        for rel, text in sorted(files_to_write, key=lambda file: file[0] == "CONTEXT.toml"):
            if rel == "CONTEXT.toml" and settings is not None:
                replace_text_file(registry, text.encode("utf-8"))
                written.append(rel)
            elif write_new(repo / rel, text):
                created.append(rel)
    except BaseException:  # a full disk, or Ctrl+C
        for rel in created:
            (repo / rel).unlink(missing_ok=True)
        raise
    written += [rel for rel, _ in files_to_write if rel in created]
    shown = getattr(args, "shown", repo)
    if upgrading:  # last, so an interrupted upgrade can simply run again
        replace_text_file(registry, new_registry.encode("utf-8"))
        written.append("CONTEXT.toml")
        print(f"{shown}: upgraded from Lite to Full. {rules} and {state} were not changed")
    print(f"{shown}: wrote {len(written)} files" + (f" ({', '.join(written)})" if written else ", nothing new"))
    return 0
