#!/usr/bin/env python3
"""Build a self-contained single-file Python zipapp (wayslate.pyz).

Needs Python 3.11+ and nothing else: no installation, no runtime dependency
and no network. Tried on a normal account and on an isolated Linux machine
with an empty home and no network. Nobody has recorded a run inside the
sandbox of a chat product, so none is named here.
"""
from __future__ import annotations

import argparse
import shutil
import tempfile
import zipapp
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# An older Python has to be able to read this much. A client lets a tool call through unless its guard exits with 2.
ENTRY = '''import sys
guard = "tool-guard" in sys.argv or "guard" in sys.argv
if sys.version_info < (3, 11):
    sys.stderr.write("wayslate needs Python 3.11 or newer, and this one is %d.%d\\n" % sys.version_info[:2])
    raise SystemExit(2 if guard else 1)
try:
    from wayslate.__main__ import main
except Exception:
    if not guard:
        raise
    sys.stderr.write("wayslate: the guard could not start, because this file is damaged\\n")
    raise SystemExit(2)
raise SystemExit(main())
'''

# Top-level modules from tools/ copied into archive root
TOOL_PACKAGES = ("wayslate", "init")
ASSET_TREES = (
    "core",
    "contracts",
    "templates",
    "modules/skills-learning",
    "modules/product-guard",
    "modules/team/skills",
    "tests/replay_fixtures",
)
EXTRA_ASSETS = (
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


def _copy_tree(src: Path, dst: Path) -> None:
    for item in sorted(src.rglob("*")):
        if not item.is_file() or item.is_symlink() or "__pycache__" in item.parts or item.suffix == ".pyc":
            continue
        rel = item.relative_to(src)
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, target)


def build_zipapp(output: Path) -> Path:
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "stage"
        stage.mkdir()

        # 1. Python code from tools/ (packages + standalone .py modules)
        tools_dir = ROOT / "tools"
        for pkg in TOOL_PACKAGES:
            pkg_src = tools_dir / pkg
            if pkg_src.is_dir():
                _copy_tree(pkg_src, stage / pkg)
        for py_file in sorted(tools_dir.glob("*.py")):
            if py_file.name in ("build_zipapp.py", "build_skills_index.py"):
                continue
            shutil.copy2(py_file, stage / py_file.name)

        # 2. Runtime modules
        modules = stage / "modules"
        modules.mkdir()
        (modules / "__init__.py").write_text("", encoding="utf-8")
        for name in ("knowledge", "team"):
            dest = modules / name
            dest.mkdir()
            for source in sorted((ROOT / "modules" / name).glob("*.py")):
                shutil.copy2(source, dest / source.name)

        # 3. Bundled kit assets under share/wayslate/
        share_root = stage / "share" / "wayslate"
        for tree in ASSET_TREES:
            src = ROOT / tree
            if src.is_dir():
                _copy_tree(src, share_root / tree)
        for rel in EXTRA_ASSETS:
            src = ROOT / rel
            if src.is_file():
                dst = share_root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)

        # 4. Entrypoint __main__.py
        (stage / "__main__.py").write_text(
            ENTRY,
            encoding="utf-8",
        )

        zipapp.create_archive(
            stage,
            target=output,
            interpreter="/usr/bin/env python3",
            compressed=True,
        )
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build single-file wayslate.pyz zipapp.")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "dist" / "wayslate.pyz",
        help="Destination path for the zipapp (default: dist/wayslate.pyz)",
    )
    args = parser.parse_args(argv)
    out = build_zipapp(args.output)
    size_kb = out.stat().st_size / 1024
    print(f"OK: built {out} ({size_kb:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
