"""Attach Wayslate to a project repository: bootstrap, thin adapters, routing registry."""
import hashlib
import json
import re
from pathlib import Path

from . import floor
from ._version import __version__
from .common import is_portable, kit_root, workspace_entries

TEAM_MODE = "GIT_REVIEWED_TEAM"
ADAPTER = "# Adapter\n\nRead `AI_BOOTSTRAP.md` first and follow it. Do not add rules here.\n"
# Claude Code expands an @import again after it compacts a conversation. A plain mention would be summarized away.
CLAUDE_ADAPTER = (
    "# Adapter\n\n@AI_BOOTSTRAP.md\n\n"
    "Follow `AI_BOOTSTRAP.md`, imported above. Do not add rules here.\n"
)
CURSOR_MDC_ADAPTER = (
    "---\n"
    "description: Wayslate project bootstrap adapter\n"
    "alwaysApply: true\n"
    "---\n\n"
    "Read `AI_BOOTSTRAP.md` first and follow it. Do not duplicate rules here.\n"
)
EXTRA_ADAPTERS = {
    "copilot": (".github/copilot-instructions.md", ADAPTER),
    "cursor": (".cursor/rules/wayslate.mdc", CURSOR_MDC_ADAPTER),
    "windsurf": (".windsurf/rules/wayslate.md", ADAPTER),
}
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
readme = "README.md"
context = "{state}"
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
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--minimal", action="store_true", help="use the default lean solo setup")
    group.add_argument("--full", action="store_true", help="include deployment.json and templates")


def register(commands):
    p = commands.add_parser("init", help="attach Wayslate to a project repository")
    p.add_argument("repo", type=Path, help="path to the project repository (created if missing)")
    p.add_argument("--name", required=True, help="project name")
    p.add_argument("--owner", required=True, help="owner shown in AI_BOOTSTRAP.md")
    p.add_argument("--language", default="auto", help="language of the project's own files (BCP 47 tag or auto)")
    p.add_argument("--entry", action="append", default=[], help="extra entry file (repeatable)")
    p.add_argument(
        "--adapters",
        default="core",
        help="thin adapter files to generate: core (AGENTS/CLAUDE/GEMINI), all, or comma list (copilot,cursor,windsurf)",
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


def surfaces(repo):
    names = workspace_entries(repo, creating=True)
    state = names.get("context.md", "context.md")
    routes = {"rules": names.get("rules.md", "RULES.md")}
    for key in ("skills", "proposals", "tasks"):
        if key in names and (repo / names[key]).is_dir():
            routes[key] = names[key] + "/"
        if key != "tasks" and key + ".md" in names:
            routes[key + "_index"] = names[key + ".md"]
    return state, routes


def existing_mode(repo):
    """Return "solo" or "team" when the workspace already declares one, else None."""
    from .standing_rules import _context_toml_is_team

    try:
        if (repo / "CONTEXT.toml").is_file() and _context_toml_is_team(repo / "CONTEXT.toml"):
            return "team"
    except ValueError:
        pass  # `wayslate check` reports an unreadable registry
    try:
        data = json.loads((repo / "deployment.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    # Another tool can own a file with this name, so only Wayslate's own values count.
    mode = data.get("mode") if isinstance(data, dict) else None
    return {"INDIVIDUAL_WORK": "solo", TEAM_MODE: "team"}.get(mode) if isinstance(mode, str) else None


def require_mode(repo, mode, *, minimal=False):
    """Stop before writing when the requested mode would not be the one the rule gates apply."""
    current = existing_mode(repo)
    if current and current != mode:
        raise ValueError(f"{repo} already declares {current} mode in deployment.json or CONTEXT.toml, so --mode {mode} "
                         f"would contradict it. Use --mode {current}, or change that file first")
    if (mode == "team" and not current and (repo / "CONTEXT.toml").is_file()
            and (minimal or (repo / "deployment.json").exists())):
        raise ValueError(f'{repo / "CONTEXT.toml"} already exists and does not declare team mode, so rules would skip '
                         f'team review. Add `mode = "{TEAM_MODE}"` above its first table, then retry')


def registry_text(name, owner, language, slug, state, routes, mode=""):
    values = dict(name=name, owner=owner, language=language, slug=slug)
    text = CONTEXT.format(version=__version__, state=state, mode=f"mode = {json.dumps(mode)}\n" if mode else "",
                          **{k: json.dumps(v, ensure_ascii=False) for k, v in values.items()})
    if "tasks" in routes:
        text += f'task_glob = "{routes["tasks"]}*/current.md"\n'
    return text + "\n[projects.routes]\n" + "".join(
        f"{key} = {json.dumps(value, ensure_ascii=False)}\n" for key, value in routes.items())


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


def run(args):
    repo = args.repo.expanduser().resolve()
    team = (getattr(args, "mode", None) or existing_mode(repo) or "solo") == "team"
    require_mode(repo, "team" if team else "solo", minimal=getattr(args, "minimal", False))
    slug = slugify(args.name)
    state, routes = surfaces(repo)
    rules = routes["rules"]
    entries = ["AI_BOOTSTRAP.md", rules, "CONTEXT.toml", state, *args.entry]
    kit = kit_root()
    template = (kit / "core" / "AI_BOOTSTRAP.template.md").read_text(encoding="utf-8")
    bootstrap = (template.replace("context.md", state).replace("RULES.md", rules)
                 .replace("{{project_name}}", args.name).replace("{{owner}}", args.owner)
                 .replace("{{language}}", args.language).replace("{{entry_files}}", "\n".join(entries)))
    if team:
        bootstrap += PERSONAL_METHODS
    goal = getattr(args, "goal", "")
    existing_names = {p.name for p in repo.iterdir()} if repo.is_dir() else set()
    if "AI_BOOTSTRAP.md" in existing_names and (repo / "AI_BOOTSTRAP.md").is_file() and "CONTEXT.toml" not in existing_names:
        adopt_bootstrap(repo, state, rules)
    written = []
    files_to_write = [
        ("README.md", README_MD.format(name=args.name, owner=args.owner, state=state)),
        ("AI_BOOTSTRAP.md", bootstrap),
        ("AGENTS.md", ADAPTER),
        ("CLAUDE.md", CLAUDE_ADAPTER),
        ("GEMINI.md", ADAPTER),
        ("CONTEXT.toml", registry_text(args.name, args.owner, args.language, slug, state, routes,
                                       mode=TEAM_MODE if team else "")),
        (state, CONTEXT_MD.format(slug=slug, goal=f"\n{goal}\n" if goal else "")),
        (rules, RULES_MD),
    ]
    adapters_spec = str(getattr(args, "adapters", "core") or "core").strip().lower()
    if adapters_spec == "all":
        extra_keys = list(EXTRA_ADAPTERS)
    elif adapters_spec == "core":
        extra_keys = []
    else:
        extra_keys = [part.strip() for part in adapters_spec.split(",") if part.strip() in EXTRA_ADAPTERS]
    for key in extra_keys:
        files_to_write.append(EXTRA_ADAPTERS[key])
    for rel, text in files_to_write:
        if write_new(repo / rel, text):
            written.append(rel)
    if (team or getattr(args, "full", False)) and not getattr(args, "minimal", False):
        from onboarding import deployment

        data = deployment(dict(project=slug, user_id=slugify(args.owner), language=args.language,
                               mode=TEAM_MODE if team else "INDIVIDUAL_WORK"), state)
        if write_new(repo / "deployment.json", json.dumps(data, indent=2, ensure_ascii=False) + "\n"):
            written.append("deployment.json")
        for template_file in sorted((kit / "templates").glob("*.md")):
            if template_file.name != "README.md" and write_new(repo / "templates" / template_file.name, template_file.read_text(encoding="utf-8")):
                written.append(f"templates/{template_file.name}")
    print(f"{repo}: wrote {len(written)} files" + (f" ({', '.join(written)})" if written else ", nothing new"))
    return 0
