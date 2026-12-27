#!/usr/bin/env python3
"""Build a self-contained single-file Python zipapp (wayslate.pyz).

Needs Python 3.11+ and nothing else: no installation, no runtime dependency
and no network. Tried on a normal account and on an isolated Linux machine
with an empty home and no network. Nobody has recorded a run inside the
sandbox of a chat product, so none is named here.
"""
from __future__ import annotations

import argparse
import importlib.util
import shutil
import tempfile
import zipapp
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# An older Python has to be able to read this much. A client lets a tool call through unless its guard exits with 2.
ENTRY = '''import sys
guard = "tool-guard" in sys.argv or "guard" in sys.argv
json_deny = guard and ("--format=json-decision" in sys.argv or any(
    a == "--format" and b == "json-decision" for a, b in zip(sys.argv, sys.argv[1:])))
if sys.version_info < (3, 11):
    msg = "wayslate needs Python 3.11 or newer, and this one is %d.%d" % sys.version_info[:2]
    if json_deny:
        sys.stdout.write('{"decision": "deny", "reason": "%s. The call did not run."}\\n' % msg)
        raise SystemExit(0)
    sys.stderr.write(msg + "\\n")
    raise SystemExit(2 if guard else 1)
try:
    from wayslate.__main__ import main
except Exception:
    if not guard:
        raise
    msg = "wayslate: the guard could not start, because this file is damaged"
    if json_deny:
        sys.stdout.write('{"decision": "deny", "reason": "%s. The call did not run."}\\n' % msg)
        raise SystemExit(0)
    sys.stderr.write(msg + "\\n")
    raise SystemExit(2)
raise SystemExit(main())
'''

_spec = importlib.util.spec_from_file_location("wayslate_packaging", Path(__file__).with_name("packaging.py"))
packaging = importlib.util.module_from_spec(_spec)  # by its path, because setuptools has a library with this name
_spec.loader.exec_module(packaging)


def build_zipapp(output: Path) -> Path:
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "stage"
        stage.mkdir()

        for place, source in packaging.archive_files(ROOT).items():
            target = stage / place
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / source, target)
        (stage / "modules" / "__init__.py").write_text("", encoding="utf-8")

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
