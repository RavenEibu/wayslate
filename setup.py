"""Collect kit assets into share/wayslate for non-editable wheel, pipx, and uv tool installs."""
from pathlib import Path
from setuptools import setup

ROOT = Path(__file__).resolve().parent
ASSET_TREES = (
    "core",
    "contracts",
    "templates",
    "modules/skills-learning",
    "modules/product-guard",
    "modules/team/skills",
    "tests/replay_fixtures",
)
EXTRA_FILES = (
    "CHANGELOG.md",
    "LICENSE",
    "NOTICE.md",
    "THIRD_PARTY_NOTICES.md",
    "START_WITH_AI.md",
    "SKILLS_INDEX.md",
    "modules/private-state/reconcile.py",
    "modules/private-state/README.md",
    "modules/private-state/acl_gateway.py",
    "modules/private-state/seat_state.py",
)


def collect_data_files():
    grouped = {}
    for tree in ASSET_TREES:
        base = ROOT / tree
        if not base.is_dir():
            continue
        for file in sorted(base.rglob("*")):
            if not file.is_file() or file.is_symlink() or "__pycache__" in file.parts:
                continue
            rel = file.relative_to(ROOT)
            dest = (Path("share/wayslate") / rel.parent).as_posix()
            grouped.setdefault(dest, []).append(rel.as_posix())
    # Bundle standalone runtime tools and modules under share/wayslate so site-packages
    # stays clean (only top-level `wayslate` package is installed).
    for py_file in sorted((ROOT / "tools").glob("*.py")):
        if py_file.name in ("build_zipapp.py", "build_skills_index.py"):
            continue
        rel = py_file.relative_to(ROOT)
        grouped.setdefault("share/wayslate/tools", []).append(rel.as_posix())
    for mod_dir in ("modules/knowledge", "modules/team"):
        base = ROOT / mod_dir
        if base.is_dir():
            for py_file in sorted(base.glob("*.py")):
                rel = py_file.relative_to(ROOT)
                dest = (Path("share/wayslate") / rel.parent).as_posix()
                grouped.setdefault(dest, []).append(rel.as_posix())
    for rel_str in EXTRA_FILES:
        file = ROOT / rel_str
        if file.is_file():
            rel = file.relative_to(ROOT)
            dest = (Path("share/wayslate") / rel.parent).as_posix()
            grouped.setdefault(dest, []).append(rel.as_posix())
    return sorted(grouped.items())


setup(data_files=collect_data_files())
