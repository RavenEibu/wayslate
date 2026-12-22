"""Attach Wayslate to a project repository: bootstrap, thin adapters, routing registry."""
import hashlib
import json
import re
from pathlib import Path

from .common import kit_root

ADAPTER = "# Adapter\n\nRead `AI_BOOTSTRAP.md` first and follow it. Do not add rules here.\n"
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

[[projects]]
id = {slug}
label = {name}
readme = "README.md"
context = "context.md"
"""
CONTEXT_MD = """---
project: {slug}
status: active
---

# Current state

## GOAL

## CURRENT

## CONSTRAINTS

## NEXT
"""


README_MD = """# {name}

Owner: {owner}
Entry point for AI agents: `AI_BOOTSTRAP.md` (state in `context.md`, routing in `CONTEXT.toml`).
"""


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
    p.add_argument("--minimal", action="store_true", help="omit extra templates/*.md files")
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
        with path.open("x", encoding="utf-8") as stream:
            stream.write(text)
        return True
    except FileExistsError:
        return False


def run(args):
    repo = args.repo.expanduser().resolve()
    slug = slugify(args.name)
    entries = ["AI_BOOTSTRAP.md", "CONTEXT.toml", "context.md", *args.entry]
    kit = kit_root()
    template = (kit / "core" / "AI_BOOTSTRAP.template.md").read_text(encoding="utf-8")
    bootstrap = (template.replace("{{project_name}}", args.name).replace("{{owner}}", args.owner)
                 .replace("{{language}}", args.language).replace("{{entry_files}}", "\n".join(entries)))
    toml_values = {k: json.dumps(v, ensure_ascii=False) for k, v in dict(name=args.name, owner=args.owner, language=args.language, slug=slug).items()}
    written = []
    files_to_write = [
        ("README.md", README_MD.format(name=args.name, owner=args.owner)),
        ("AI_BOOTSTRAP.md", bootstrap),
        ("AGENTS.md", ADAPTER),
        ("CLAUDE.md", ADAPTER),
        ("GEMINI.md", ADAPTER),
        ("CONTEXT.toml", CONTEXT.format(**toml_values)),
        ("context.md", CONTEXT_MD.format(slug=slug)),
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
    if not getattr(args, "minimal", False):
        for template_file in sorted((kit / "templates").glob("*.md")):
            if template_file.name != "README.md" and write_new(repo / "templates" / template_file.name, template_file.read_text(encoding="utf-8")):
                written.append(f"templates/{template_file.name}")
    print(f"{repo}: wrote {len(written)} files" + (f" ({', '.join(written)})" if written else ", nothing new"))
    return 0
