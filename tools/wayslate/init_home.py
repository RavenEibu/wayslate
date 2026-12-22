"""Create the standard home layout and starter configuration, seeded from the kit."""
import shutil
import subprocess
import sys
from pathlib import Path

from .common import commit, git, git_root, home, kit_root, locked

SEED = (                                           # (kit source, home destination)
    ("core/CORE_RULES.md", "rules/core.md"),
    ("core/PROACTIVE_LOOP.md", "rules/proactive-loop.md"),
    ("modules/skills-learning/skills", "skills"),
    ("modules/team/skills", "skills"),
    ("modules/skills-learning/catalog", "catalog"),
    ("modules/skills-learning/library.md", "library.md"),
)

CONFIG = {
    "config/humans.toml": '[default]\nlanguage = "auto"\n',
    "config/knowledge.toml": """# Additional source repositories, relative to this home.
# [roots.manual]
# path = "../manual"
# visibility = "shared"
# include = ["*.md"]
# exclude = ["drafts/*"]
""",
    "config/providers.toml": """# Defaults are built in. Override them under [providers.<name>].
# [providers.claude]
# skills_dir = "~/.claude/skills"
# session_log_dirs = ["~/.claude/projects"]
# enabled = true
""",
    "config/autonomy.toml": """# Every automatic learning and review trigger is on by default.
# List the ones you want to run only on request. Core rules and your own rules always apply.
# [autonomy]
# disabled_triggers = ["agent-retro", "audit"]
""",
    "rules/AGENTS.md": """# Global agent rules

Read `rules/core.md` (universal Wayslate baseline) and `rules/user.md` (rules grown and approved for you) first.
`rules/proactive-loop.md` explains the per-turn loop and the automatic triggers. Read it when you need the details.
When a project repository defines stricter rules in its own `AI_BOOTSTRAP.md`, the stricter rule wins.
""",
    "rules/user.md": """# User rules

Personal standing rules approved by you (confirmed directly in solo mode, or distilled via `/learn` -> `/improve` -> `wayslate apply`).
Add only short, durable preferences and workflow rules that apply across your projects; keep project-specific rules inside each project's `RULES.md`.
""",
    ".gitignore": "/.wayslate-state/\n",
}


def register(commands):
    p = commands.add_parser("init-home", help="create the home layout and seed skills, catalog and library")
    p.add_argument("--no-seed", action="store_true", help="only create folders and starter configuration")
    p.set_defaults(run=run)


def seed(root):
    """Copy the kit's skills, catalog and library into the home; never overwrite existing entries."""
    kit = kit_root()
    copied = []
    for src_rel, dst_rel in SEED:
        src = kit / src_rel
        if not src.exists():
            continue
        if src.is_file():
            dst = root / dst_rel
            if not dst.exists() and not dst.is_symlink():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst); copied.append(dst.relative_to(root).as_posix())
            continue
        for entry in sorted(src.iterdir()):
            if entry.name.startswith(".") or entry.name == "README.md" and dst_rel == "skills":
                continue
            if dst_rel == "skills" and (root / "catalog" / "retired" / entry.name).exists():
                continue
            dst = root / dst_rel / entry.name
            if dst.exists() or dst.is_symlink():
                continue
            if entry.is_dir():
                shutil.copytree(entry, dst)
            else:
                shutil.copy2(entry, dst)
            copied.append(dst.relative_to(root).as_posix())
    return copied


def _ensure_git_repo(root: Path, created) -> None:
    """Ensure WAYSLATE_HOME is its own Git worktree with an initial baseline commit."""
    try:
        if git_root(root) != root:
            git(root, "init", "-q")
        if created:
            # A personal gitignore often lists names such as AGENTS.md. These files belong to the home anyway.
            git(root, "add", "-f", "--", *created)
            if git(root, "diff", "--cached", "--name-only", "--", *created).stdout:
                commit(root, "init: wayslate home", *created)
    except (FileNotFoundError, OSError, subprocess.CalledProcessError) as exc:
        print(f"warning: could not initialize Git repository in {root} ({exc})", file=sys.stderr)


def run(args):
    root = home()
    with locked(root / ".wayslate-state" / "home.lock"):
        _initialize(root, args)


def _initialize(root, args):
    created = []
    for directory in ("rules", "skills", "catalog", "learning/inbox", "learning/applied", "learning/proposals", "learning/decisions", "config"):
        (root / directory).mkdir(parents=True, exist_ok=True)
    for name, contents in CONFIG.items():
        try:
            with (root / name).open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(contents)
                created.append(name)
        except FileExistsError:
            pass
    if not getattr(args, "no_seed", False):
        seeded = seed(root)
        created.extend(seeded)
        print(f"seeded {len(seeded)} entries from {kit_root()}")
        from .upgrade import STAMP_FILE, record_seed_manifest
        if record_seed_manifest(root):
            created.append(STAMP_FILE)
    _ensure_git_repo(root, created)
    print(root)
