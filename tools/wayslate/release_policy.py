"""Offline release policy shared by the portable CLI and the checkout audit."""
from __future__ import annotations

import ast
from pathlib import Path
import re
import tomllib
from typing import Any

RAW_VERSION_RE = re.compile(r"raw\.githubusercontent\.com/RavenEibu/wayslate/v([^/\s`]+)/")
VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
ENTRY = re.compile(rf"^## ({VERSION})[ \t]*$", re.M)


def check_changelog(text: str, version: str) -> list[str]:
    """Check the newest entry against the preceding recorded version, including historical gaps."""
    headings = list(ENTRY.finditer(text))
    if not headings or headings[0].group(1) != version:
        return [f"CHANGELOG.md must start with a release entry for {version}"]
    if sum(h.group(1) == version for h in headings) != 1:
        return [f"CHANGELOG.md has duplicate entries for {version}"]
    if len(headings) < 2:
        return ["CHANGELOG.md needs a preceding version to verify the increment"]
    entry = text[headings[0].end():headings[1].start()]
    declarations = re.findall(r"^Tipo:([^\n]*)$", entry, re.M)
    if len(declarations) != 1 or declarations[0].strip() not in {"MAYOR", "MENOR", "PARCHE"}:
        return ["CHANGELOG.md needs one Tipo: MAYOR, MENOR or PARCHE for the current version"]
    if not re.sub(r"^Tipo:.*$", "", entry, flags=re.M).strip():
        return ["CHANGELOG.md needs release notes for the current version"]
    previous = headings[1].group(1)
    major, minor, patch = map(int, previous.split("."))
    increments = {
        "MAYOR": f"{major + 1}.0.0",
        "MENOR": f"{major}.{minor + 1}.0",
        "PARCHE": f"{major}.{minor}.{patch + 1}",
    }
    kind = declarations[0].strip()
    if increments[kind] != version:
        return [f"CHANGELOG.md Tipo: {kind} after {previous} requires {increments[kind]}, found {version}"]
    return []


def read_version(root: Path) -> str:
    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    version = data.get("project", {}).get("version")
    if not isinstance(version, str) or not re.fullmatch(VERSION, version):
        raise ValueError("pyproject.toml needs a canonical X.Y.Z [project].version")
    return version.strip()


def _parse_version_constant(path: Path) -> str | None:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "__version__":
                    if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                        return node.value.value
    return None


def _check_raw_url_versions(path: Path, expected: str, label: str, errors: list[str], checked: list[str]) -> None:
    if not path.is_file():
        errors.append(f"missing {label}")
        return
    checked.append(label)
    raw_versions = sorted(set(RAW_VERSION_RE.findall(path.read_text(encoding="utf-8"))))
    if not raw_versions:
        errors.append(f"{label} has no versioned raw.githubusercontent.com URLs")
    elif raw_versions != [expected]:
        errors.append(f"{label} references versions {raw_versions}, expected [{expected!r}]")


def check_release(root: Path) -> dict[str, Any]:
    """Verify single-source version parity across source, docs, changelog and site."""
    root = root.resolve()
    errors: list[str] = []
    checked: list[str] = []

    try:
        expected = read_version(root)
        checked.append("pyproject.toml")
    except (OSError, ValueError, tomllib.TOMLDecodeError) as exc:
        return {"name": "version_parity", "ok": False, "version": None, "checked": checked, "errors": [str(exc)]}

    # tools/wayslate/_version.py
    version_py = root / "tools" / "wayslate" / "_version.py"
    if not version_py.is_file():
        errors.append("missing tools/wayslate/_version.py")
    else:
        checked.append("tools/wayslate/_version.py")
        try:
            parsed = _parse_version_constant(version_py)
        except (OSError, SyntaxError, UnicodeDecodeError) as exc:
            errors.append(f"failed to parse tools/wayslate/_version.py: {type(exc).__name__}: {exc}")
        else:
            if parsed != expected:
                errors.append(f"tools/wayslate/_version.py has __version__={parsed!r}, expected {expected!r}")

    # SKILLS_INDEX.md, START_WITH_AI.md, README.md raw URL pins + README release line
    _check_raw_url_versions(root / "SKILLS_INDEX.md", expected, "SKILLS_INDEX.md", errors, checked)
    _check_raw_url_versions(root / "START_WITH_AI.md", expected, "START_WITH_AI.md", errors, checked)
    _check_raw_url_versions(root / "README.md", expected, "README.md", errors, checked)
    readme_path = root / "README.md"
    if readme_path.is_file():
        readme_text = readme_path.read_text(encoding="utf-8")
        rel_matches = sorted(set(re.findall(r"\*\*Release `(\d+\.\d+\.\d+)`", readme_text)))
        if rel_matches != [expected]:
            errors.append(f"README.md release badge versions {rel_matches}, expected [{expected!r}]")

    # CHANGELOG.md top release heading
    changelog = root / "CHANGELOG.md"
    if not changelog.is_file():
        errors.append("missing CHANGELOG.md")
    else:
        checked.append("CHANGELOG.md")
        changelog_text = changelog.read_text(encoding="utf-8")
        errors.extend(check_changelog(changelog_text, expected))

    # site/index.html
    site_index = root / "site" / "index.html"
    if not site_index.is_file():
        errors.append("missing site/index.html")
    else:
        checked.append("site/index.html")
        text = site_index.read_text(encoding="utf-8")
        byline_versions = sorted(set(re.findall(r">(\d+\.\d+\.\d+)\s*(?:·|&middot;)\s*Apache 2\.0", text)))
        if byline_versions != [expected]:
            errors.append(f"site/index.html release byline versions {byline_versions}, expected [{expected!r}]")

    # site/js/app.js
    app_js = root / "site" / "js" / "app.js"
    if not app_js.is_file():
        errors.append("missing site/js/app.js")
    else:
        checked.append("site/js/app.js")
        text = app_js.read_text(encoding="utf-8")
        m = re.search(r'const\s+setupRef\s*=\s*.*?:\s*"v([^"]+)"', text)
        if not m:
            errors.append("site/js/app.js missing setupRef fallback version")
        elif m.group(1) != expected:
            errors.append(f"site/js/app.js setupRef fallback is v{m.group(1)}, expected v{expected}")

    # site/docs/about.html: the published page, because its source only holds a {{VERSION}} token
    about_html = root / "site" / "docs" / "about.html"
    if not about_html.is_file():
        errors.append("missing site/docs/about.html")
    else:
        checked.append("site/docs/about.html")
        text = about_html.read_text(encoding="utf-8")
        if f"<code>{expected}</code>" not in text:
            errors.append(f"site/docs/about.html does not contain <code>{expected}</code>")

    metadata = root / "site/js/docs-data.js"
    if not metadata.is_file():
        errors.append("missing site/js/docs-data.js")
    else:
        checked.append("site/js/docs-data.js")
        match = re.search(r'window\.WAYSLATE_SITE_META\s*=\s*\{\s*"version":\s*"([^"]+)"',
                          metadata.read_text(encoding="utf-8"))
        if not match or match.group(1) != expected:
            errors.append(f"site/js/docs-data.js metadata should declare {expected}")

    return {
        "name": "version_parity",
        "ok": not errors,
        "version": expected,
        "checked": checked,
        "errors": errors,
    }
