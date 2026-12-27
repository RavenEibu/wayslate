"""What ships: the one list that the wheel, the source archive's check and wayslate.pyz are built from.

setup.py and build_zipapp.py take their files from here, and dev/release_audit.py compares the finished archives with it, so a
file cannot reach one of them and miss another. MANIFEST.in cannot import anything. The audit reads it and names what it lacks.

Load this file by its path, as those three do. setuptools has a library with the same name, and tools/ is often the first
folder on the import path: see the end of this file.
"""
from pathlib import Path

# Folders that ship whole, and files of folders that do not. In the wheel and in the archive they are below share/wayslate.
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
PACKAGE = "tools/wayslate"
# Only the top level of these. Their tests and the copied team tools stay in the repository.
CODE_FOLDERS = ("tools", "modules/knowledge", "modules/team")
# Scripts that build a release and do nothing in one.
BUILD_SCRIPTS = ("build_skills_index.py", "build_zipapp.py", "packaging.py")
# Only in wayslate.pyz, and nothing there uses it. It goes in 0.27, after the notice in 0.26.
ARCHIVE_ONLY = ("tools/init",)
SHARE = "share/wayslate"


def _tree(root, folder):
    return [file.relative_to(root).as_posix() for file in sorted((root / folder).rglob("*"))
            if file.is_file() and not file.is_symlink() and "__pycache__" not in file.parts and file.suffix != ".pyc"]


def assets(root):
    """The rules, formats, templates, skills and notices, as paths below the root of the repository."""
    return [*(path for tree in ASSET_TREES for path in _tree(root, tree)),
            *(path for path in EXTRA_FILES if (root / path).is_file())]


def scripts(root):
    """The Python files outside the package: the engines in tools/, and the modules that commands import."""
    return [file.relative_to(root).as_posix() for folder in CODE_FOLDERS for file in sorted((root / folder).glob("*.py"))
            if not (folder == "tools" and file.name in BUILD_SCRIPTS)]


def wheel_data(root):
    """setuptools' data_files: [(folder in the installation, its files)]. The package itself comes from pyproject.toml."""
    grouped = {}
    for path in [*assets(root), *scripts(root)]:
        grouped.setdefault(f"{SHARE}/{path}".rpartition("/")[0], []).append(path)
    return sorted(grouped.items())


def wheel_files(root):
    """Every file of the wheel, except for its own metadata."""
    package = [path.removeprefix("tools/") for path in _tree(root, PACKAGE) if path.endswith(".py")]
    return {*package, *(f"{folder}/{path.rpartition('/')[2]}" for folder, paths in wheel_data(root) for path in paths)}


def archive_files(root):
    """{place in wayslate.pyz: path in the repository}. The builder adds __main__.py and modules/__init__.py."""
    code = [path for folder in (PACKAGE, *ARCHIVE_ONLY) for path in _tree(root, folder)]
    return {**{path.removeprefix("tools/"): path for path in [*code, *scripts(root)]},
            **{f"{SHARE}/{path}": path for path in assets(root)}}


def source_files(root):
    """What the source archive needs, so that a wheel can be built from it."""
    return {*assets(root), *scripts(root), *(path for path in _tree(root, PACKAGE) if path.endswith(".py")),
            "tools/packaging.py", "setup.py", "pyproject.toml"}


def _hand_over():
    """Put the real library in the place of this file, for whoever asked for it by name."""
    import importlib.util
    from importlib.machinery import PathFinder
    import sys

    here = Path(__file__).resolve().parent
    spec = PathFinder.find_spec("packaging", [entry for entry in sys.path if Path(entry).resolve() != here])
    if spec is None or spec.loader is None:
        raise ModuleNotFoundError("No module named 'packaging'", name="packaging")
    sys.modules["packaging"] = library = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(library)


if __name__ == "packaging":  # nothing in Wayslate imports it like this, and `import setuptools` does
    _hand_over()
