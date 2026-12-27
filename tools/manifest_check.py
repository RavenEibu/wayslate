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
_PRIVATE_VISIBILITY_RE = re.compile(r"\bprivate\b", re.I)
_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$")
_ORIGIN_LINE_RE = re.compile(r"(?:^|\s)(?:\*\*)?Origin(?::\*\*|\*\*:|:)", re.I)
_ORIGIN_REPO_PATH_RE = re.compile(
    r"(?<![\w./-])(?P<left>[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?):(?!/)(?P<right>[^\s`,;)]+)"
)
_LOCAL_FILE_EXT_RE = re.compile(r"\.[A-Za-z0-9]{1,8}$")
_LINE_RANGE_RE = re.compile(r"^L?\d+(?:-L?\d+)?$", re.I)
_URL_SCHEMES = {"http", "https", "mailto", "ftp", "file", "ssh", "git"}
SKIP = {"manifest_check.py", ".git", "catalog", "__pycache__"}  # catalog = vendored third-party text


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def _has_private_origin(line: str) -> bool:
    m = _ORIGIN_LINE_RE.search(line)
    if not m:
        return False
    tail = line[m.end():]
    for ref in _ORIGIN_REPO_PATH_RE.finditer(tail):
        left = ref.group("left")
        right = ref.group("right").rstrip(".,;:")
        if left.lower() in _URL_SCHEMES or right.startswith("//"):
            continue
        # Allow local file:line references such as `docs/guide.md:42` or `README.md:L10-L20`.
        if _LOCAL_FILE_EXT_RE.search(left) and _LINE_RANGE_RE.fullmatch(right):
            continue
        return True
    return False


def _scan_kit_markdown(rel: Path, lines: list[str]) -> list[str]:
    findings: list[str] = []
    vis_col: int | None = None
    pending_vis_col: int | None = None
    for n, line in enumerate(lines, 1):
        if _has_private_origin(line):
            findings.append(f"private origin reference: {rel}:{n}")
        if "|" in line:
            if pending_vis_col is not None and _TABLE_SEP_RE.match(line):
                vis_col = pending_vis_col
                pending_vis_col = None
                continue
            cells = _split_table_row(line)
            if vis_col is not None:
                if vis_col < len(cells) and _PRIVATE_VISIBILITY_RE.search(cells[vis_col]):
                    findings.append(f"private repository inventory row: {rel}:{n}")
                continue
            pending_vis_col = next(
                (i for i, cell in enumerate(cells) if re.sub(r"[`*_]", "", cell).strip().lower() == "visibility"),
                None,
            )
        else:
            vis_col = None
            pending_vis_col = None
    return findings


def _is_wayslate_kit(root: Path) -> bool:
    """True only for the Wayslate source tree, not for a user repository that has its own MANIFEST.toml."""
    if not (root / "tools" / "wayslate" / "__init__.py").is_file():
        return False
    try:
        project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8")).get("project")
    except (OSError, ValueError):
        return False
    return isinstance(project, dict) and project.get("name") == "wayslate"


def _marker_pattern(terms: list[str]) -> re.Pattern[str]:
    # `\b` counts "_" as a word character and needs one next to a marker such as "@name".
    joined = "|".join(re.escape(term) for term in sorted(terms, key=len, reverse=True))
    return re.compile(rf"(?<![A-Za-z0-9])(?:{joined})(?![A-Za-z0-9])", re.I)


def _load_custom_patterns():
    """Load optional owner-local private markers from env or an out-of-repo file.

    Raises ValueError when a marker file is configured but cannot be read, so the scan never passes without it.
    """
    patterns = []
    raw_env = os.environ.get("WAYSLATE_PRIVATE_MARKERS", "").strip()
    if raw_env:
        terms = [t.strip() for t in re.split(r"[\n,|]+", raw_env) if t.strip()]
        if terms:
            patterns.append(_marker_pattern(terms))
    markers_file = os.environ.get("WAYSLATE_PRIVATE_MARKERS_FILE", "").strip()
    if markers_file:
        try:
            lines = Path(markers_file).expanduser().read_text(encoding="utf-8-sig").splitlines()
        except (OSError, RuntimeError, UnicodeDecodeError) as exc:
            raise ValueError(
                f"WAYSLATE_PRIVATE_MARKERS_FILE is set but cannot be read ({type(exc).__name__})") from exc
        terms = [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]
        if terms:
            patterns.append(_marker_pattern(terms))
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
    for group in ("surface", "baseline"):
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
    baseline = m.get("baseline", [])
    if baseline:
        if len(baseline) != 57:
            errors.append(f"baseline: expected 57 surfaces, found {len(baseline)}")
        for g in baseline:
            if g.get("disposition") not in DISPOSITIONS:
                errors.append(f"baseline {g.get('path')}: unknown disposition {g.get('disposition')!r}")
            if g.get("disposition") != "excluded" and not g.get("target"):
                errors.append(f"baseline {g.get('path')}: missing target")
            elif g.get("disposition") != "excluded" and g.get("target") and not (root / g["target"]).exists():
                errors.append(f"baseline {g.get('path')}: missing target on disk: {g['target']}")

    try:
        custom_patterns = _load_custom_patterns()
    except ValueError as exc:
        return 1, "\n".join([*errors, f"FAIL: {exc}"])
    is_kit = _is_wayslate_kit(root)
    for f in root.rglob("*"):
        rel = f.relative_to(root)
        if any(part in SKIP for part in rel.parts) or not (f.is_symlink() or f.is_file()):
            continue
        is_test = rel.parts[:1] == ("tests",)
        active_patterns = custom_patterns if is_test else [*BUILTIN_FORBIDDEN, *custom_patterns]
        shown = rel.as_posix()
        for pat in active_patterns:
            shown = pat.sub("***", shown)
        if shown != rel.as_posix():
            errors.append(f"private or secret marker in file path: {shown}")
        if f.is_symlink():
            continue
        check_kit_md = is_kit and not is_test and f.suffix.lower() == ".md"
        if not active_patterns and not check_kit_md:
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        file_lines = text.splitlines()
        for n, line in enumerate(file_lines, 1):
            if any(pat.search(line) for pat in active_patterns):
                errors.append(f"private or secret marker: {shown}:{n}")
        if check_kit_md:
            errors.extend(_scan_kit_markdown(Path(shown), file_lines))
    lines = list(errors)
    lines.append(f"{'FAIL' if errors else 'OK'}: {len(ids)} surfaces, {len(m.get('baseline', []))} baseline dispositions, {len(errors)} problems")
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
