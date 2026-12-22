#!/usr/bin/env python3
"""manifest_check: validate MANIFEST.toml and scan the tree for secrets or custom private markers.

Usage:
  python3 tools/manifest_check.py
  WAYSLATE_PRIVATE_MARKERS="host1|company" python3 tools/manifest_check.py
  WAYSLATE_PRIVATE_MARKERS_FILE="$HOME/.wayslate/private-markers.txt" python3 tools/manifest_check.py

Exit 0 when the manifest is well formed and no forbidden marker is found.
"""
import argparse
import os
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DISPOSITIONS = {"candidate", "decided", "core", "module", "adapter", "dev-tool", "history", "deferred", "excluded"}
LAYERS = {"core", "contracts", "module", "tools", "templates", "clients", "examples"}
# Generic secret/credential patterns that must never appear in tracked kit files.
BUILTIN_FORBIDDEN = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\b(?:ghp_[A-Za-z0-9]{20,}|ya29\.[A-Za-z0-9._-]{10,}|AKIA[0-9A-Z]{16})\b"),
)
# Kit-only structural leaks: they describe the shape of a private inventory, never a real private name
# (owner-supplied names belong in WAYSLATE_PRIVATE_MARKERS_FILE).
_PRIVATE_CELL = r"[`*_]*private[`*_]*"
KIT_MARKDOWN_FORBIDDEN = (
    (
        "private repository inventory row",
        re.compile(rf"\|\s*{_PRIVATE_CELL}\s*\||^\s*\|.*\|\s*{_PRIVATE_CELL}\s*$", re.I),
    ),
    (
        "private origin reference",  # `**Origin:** repo:path`; URLs and plain in-kit paths are allowed
        re.compile(r"\*\*Origin(?::\*\*|\*\*:).*?(?<![\w./-])\w[\w./-]*:(?!//)[^\s`]", re.I),
    ),
)
SKIP = {"manifest_check.py", ".git", "catalog", "__pycache__"}  # catalog = vendored third-party text


def _is_wayslate_kit(root: Path) -> bool:
    """True only for the Wayslate source tree, not for a user repository that has its own MANIFEST.toml."""
    if not (root / "tools" / "wayslate" / "__init__.py").is_file():
        return False
    try:
        project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8")).get("project")
    except (OSError, ValueError):
        return False
    return isinstance(project, dict) and project.get("name") == "wayslate"


def _load_custom_patterns():
    """Load optional owner-local private markers from env or an out-of-repo file."""
    patterns = []
    raw_env = os.environ.get("WAYSLATE_PRIVATE_MARKERS", "").strip()
    if raw_env:
        terms = [re.escape(t.strip()) for t in re.split(r"[\n,|]+", raw_env) if t.strip()]
        if terms:
            patterns.append(re.compile(r"\b(" + "|".join(terms) + r")\b", re.I))
    markers_file = os.environ.get("WAYSLATE_PRIVATE_MARKERS_FILE", "").strip()
    if markers_file:
        path = Path(markers_file).expanduser()
        if path.is_file():
            terms = [
                re.escape(line.strip())
                for line in path.read_text(encoding="utf-8").splitlines()
                if line.strip() and not line.lstrip().startswith("#")
            ]
            if terms:
                patterns.append(re.compile(r"\b(" + "|".join(terms) + r")\b", re.I))
    return patterns


def check_root(root: Path) -> tuple[int, str]:
    root = Path(root).expanduser().resolve()
    errors = []
    manifest_path = root / "MANIFEST.toml"
    if not manifest_path.is_file():
        return 1, f"missing MANIFEST.toml in {root}"
    try:
        m = tomllib.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return 1, f"invalid MANIFEST.toml: {exc}"
    for group in ("surface", "gen10"):
        rows = m.get(group, [])
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            return 1, f"{group} must be an array of tables"
        for row in rows:
            for key in ("id", "layer", "target", "disposition"):
                if key in row and not isinstance(row[key], str):
                    return 1, f"{group}.{key} must be a string"
            target = row.get("target")
            if target and not (root / target).resolve().is_relative_to(root):
                return 1, f"{group}.target outside repository"
    ids = set()
    for s in m.get("surface", []):
        sid = s.get("id", "?")
        if sid in ids:
            errors.append(f"duplicate surface id: {sid}")
        ids.add(sid)
        for key in ("layer", "source", "target", "disposition"):
            if not s.get(key):
                errors.append(f"{sid}: missing {key}")
        if s.get("disposition") not in DISPOSITIONS:
            errors.append(f"{sid}: unknown disposition {s.get('disposition')!r}")
        if s.get("layer") not in LAYERS:
            errors.append(f"{sid}: unknown layer {s.get('layer')!r}")
        if s.get("disposition") != "excluded" and s.get("target") and not (root / s["target"]).exists():
            errors.append(f"{sid}: missing target on disk: {s['target']}")
    gen10 = m.get("gen10", [])
    if gen10:
        if len(gen10) != 57:
            errors.append(f"gen10: expected 57 surfaces, found {len(gen10)}")
        for g in gen10:
            if g.get("disposition") not in DISPOSITIONS:
                errors.append(f"gen10 {g.get('path')}: unknown disposition {g.get('disposition')!r}")
            if g.get("disposition") != "excluded" and not g.get("target"):
                errors.append(f"gen10 {g.get('path')}: missing target")
            elif g.get("disposition") != "excluded" and g.get("target") and not (root / g["target"]).exists():
                errors.append(f"gen10 {g.get('path')}: missing target on disk: {g['target']}")

    custom_patterns = _load_custom_patterns()
    is_kit = _is_wayslate_kit(root)
    for f in root.rglob("*"):
        if f.is_symlink() or not f.is_file() or any(part in SKIP for part in f.relative_to(root).parts):
            continue
        is_test = f.relative_to(root).parts[:1] == ("tests",)
        active_patterns = custom_patterns if is_test else [*BUILTIN_FORBIDDEN, *custom_patterns]
        kit_patterns = KIT_MARKDOWN_FORBIDDEN if is_kit and not is_test and f.suffix.lower() == ".md" else ()
        if not active_patterns and not kit_patterns:
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if any(pat.search(line) for pat in active_patterns):
                errors.append(f"private or secret marker: {f.relative_to(root)}:{n}")
            for label, pat in kit_patterns:
                if pat.search(line):
                    errors.append(f"{label}: {f.relative_to(root)}:{n}")
    lines = list(errors)
    lines.append(f"{'FAIL' if errors else 'OK'}: {len(ids)} surfaces, {len(m.get('gen10', []))} gen10 dispositions, {len(errors)} problems")
    return (1 if errors else 0), "\n".join(lines)


def main(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(description="Validate MANIFEST.toml and scan for forbidden markers.")
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root containing MANIFEST.toml")
    args = parser.parse_args(argv)
    rc, output = check_root(args.root)
    print(output)
    sys.exit(rc)


if __name__ == "__main__":
    main()
