#!/usr/bin/env python3
"""Maintainer checkout/CI release audit gate for Wayslate.

Lives under tools/dev/ so it is excluded from wheels, sdists, and wayslate.pyz.
Verifies deterministically from a repository checkout:
  1. Single-source version parity across code, CLI, MCP, upgrade, docs, SKILLS_INDEX, and site.
  2. Packaging leak gate (wayslate.pyz, MANIFEST.in/sdist, and real .whl + .tar.gz archives).
  3. Isolated zipapp smoke checks with whole-account immutability & enabled-provider --no-sync guard.
  4. All example workspaces under examples/* pass `wayslate check` without unexpected warnings.
  5. All contracts/*.schema.json pass JSON Schema checks and README listing.
  6. Static site build check (`tools/site/build.py --check`) and `tools/manifest_check.py`.
  7. Ceilings on what a model reads first: the rules floor, the Lite bootstrap, the Portable starter, the Lite Web
     prompt, and whole descriptions in SKILLS_INDEX.md.
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
EXPECTED_EXAMPLES = ("architecture", "creative", "individual", "personal-gdrive", "personal-lite", "team")
FORBIDDEN_ANYWHERE_PREFIXES = ("tools/dev/", "docs/batches/", "tools/site/")
FORBIDDEN_ROOT_PREFIXES = ("dev/",)
FORBIDDEN_PACKAGE_NAMES = {"release_audit.py", "context_budget_probe.py"}
STAGE_SKIP_DIRS = {".git", "build", "dist", ".cache", "__pycache__", ".wayslate-state"}
# The portable example has no CONTEXT.toml until `wayslate start` adopts it, so this one warning is expected.
EXPECTED_EXAMPLE_WARNINGS = {"personal-gdrive": re.compile(r"WARN CRITICAL_MARKER_MISSING .*'CONTEXT\.toml'$")}
# Literal limits on purpose: raising a constant in the product must not raise the release ceiling with it.
FLOOR_MAX_BYTES = 1_200
LITE_BOOTSTRAP_MAX_BYTES = 1_000
PORTABLE_TURN_1_MAX_BYTES = 32_000
LITE_WEB_PROMPT_MAX_BYTES = 10_000
PORTABLE_STARTER_FILES = ["START_WITH_AI.md", "core/CORE_RULES.md", "SKILLS_INDEX.md"]
RAW_FILE_RE = re.compile(r"https://raw\.githubusercontent\.com/RavenEibu/wayslate/v[^/\s]+/([\w./-]+)")
SKILL_ROW_RE = re.compile(r"^\| `([^`]+)` \| (.*) \|$")
RAW_VERSION_RE = re.compile(r"raw\.githubusercontent\.com/RavenEibu/wayslate/v([^/\s`]+)/")


def _isolated_env(
    tmp_dir: Path,
    *,
    wayslate_home: Path | None = None,
    enable_providers: tuple[str, ...] = (),
) -> dict[str, str]:
    """Build an isolated environment matching tests/_env.isolated_env without touching real $HOME."""
    repo_root = str(ROOT)
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    try:
        from tests._env import isolated_env  # noqa: PLC0415

        return isolated_env(tmp_dir, wayslate_home=wayslate_home, enable_providers=enable_providers)
    except ImportError:
        base = Path(tmp_dir).resolve()
        account = base / "account"
        account.mkdir(parents=True, exist_ok=True)
        home = Path(wayslate_home).resolve() if wayslate_home else base / "home"
        config = home / "config" / "providers.toml"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(
            "".join(
                f"[providers.{name}]\nenabled = {str(name in enable_providers).lower()}\n"
                for name in ("claude", "codex", "gemini")
            ),
            encoding="utf-8",
        )
        keep = ("PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT")
        env = {key: os.environ[key] for key in keep if key in os.environ}
        env.update(
            HOME=str(account),
            USERPROFILE=str(account),
            CODEX_HOME=str(account / "codex"),
            USER="sam",
            USERNAME="sam",
            WAYSLATE_HOME=str(home),
            WAYSLATE_HUMAN="sam",
            APPDATA=str(account / "AppData/Roaming"),
            LOCALAPPDATA=str(account / "AppData/Local"),
            XDG_CONFIG_HOME=str(account / ".config"),
            XDG_CACHE_HOME=str(account / ".cache"),
            XDG_DATA_HOME=str(account / ".local/share"),
            TMPDIR=str(base),
            TEMP=str(base),
            TMP=str(base),
            PYTHONUTF8="1",
            PYTHONNOUSERSITE="1",
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_AUTHOR_NAME="Wayslate Audit",
            GIT_AUTHOR_EMAIL="audit@example.invalid",
            GIT_COMMITTER_NAME="Wayslate Audit",
            GIT_COMMITTER_EMAIL="audit@example.invalid",
        )
        return env


def _read_expected_version(root: Path) -> str:
    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    version = data.get("project", {}).get("version")
    if not isinstance(version, str) or not version.strip():
        raise ValueError("pyproject.toml missing [project].version")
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


def _run_subprocess(
    argv: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    input_text: str | None = None,
    timeout: int = 120,
) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            argv,
            cwd=str(cwd),
            env=env,
            input=input_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        return subprocess.CompletedProcess(
            args=argv,
            returncode=124,
            stdout=exc.stdout if isinstance(exc.stdout, str) else "",
            stderr=f"TimeoutExpired after {timeout}s",
        )
    except OSError as exc:
        return subprocess.CompletedProcess(
            args=argv,
            returncode=127,
            stdout="",
            stderr=f"OSError: {exc}",
        )


def _snapshot_tree(directory: Path) -> dict[str, tuple[str, str]]:
    """Return a deterministic byte-level snapshot of a directory tree."""
    snap: dict[str, tuple[str, str]] = {}
    if not directory.exists():
        return snap
    for path in sorted(directory.rglob("*")):
        rel = path.relative_to(directory).as_posix()
        if path.is_symlink():
            snap[rel] = ("symlink", os.readlink(path))
        elif path.is_dir():
            snap[rel] = ("dir", "")
        elif path.is_file():
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            snap[rel] = ("file", digest)
    return snap


def unexpected_account_changes(
    before: dict[str, tuple[str, str]],
    after: dict[str, tuple[str, str]],
    *,
    allowed_prefixes: tuple[str, ...] = (".cache/wayslate-zipapp",),
) -> list[str]:
    """Compare full account/ snapshots and flag any mutation outside allowed cache prefixes."""
    allowed_parents: set[str] = set()
    for prefix in allowed_prefixes:
        parts = prefix.strip("/").split("/")
        for idx in range(1, len(parts)):
            allowed_parents.add("/".join(parts[:idx]))

    def is_allowed_new_path(rel: str, kind: str) -> bool:
        if any(rel == p or rel.startswith(p + "/") for p in allowed_prefixes):
            return True
        return kind == "dir" and rel in allowed_parents

    violations: list[str] = []
    for rel in sorted(set(before) | set(after)):
        b = before.get(rel)
        a = after.get(rel)
        if b == a:
            continue
        if b is None and a is not None:
            if is_allowed_new_path(rel, a[0]):
                continue
            violations.append(f"added:{rel}")
        elif a is None and b is not None:
            violations.append(f"removed:{rel}")
        else:
            if a is not None and is_allowed_new_path(rel, a[0]):
                continue
            violations.append(f"modified:{rel}")
    return violations


def _build_temp_zipapp(root: Path, output: Path) -> Path:
    proc = _run_subprocess(
        [sys.executable, str(root / "tools" / "build_zipapp.py"), "--output", str(output)],
        cwd=root,
        env=dict(os.environ, PYTHONUTF8="1"),
        timeout=120,
    )
    if proc.returncode != 0 or not output.is_file():
        raise RuntimeError(f"build_zipapp.py failed (exit {proc.returncode}): {proc.stdout}\n{proc.stderr}")
    return output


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


def check_version_parity(root: Path) -> dict[str, Any]:
    """Verify single-source version parity across code, CLI, MCP, upgrade, docs, SKILLS_INDEX, and site."""
    root = root.resolve()
    errors: list[str] = []
    checked: list[str] = []

    try:
        expected = _read_expected_version(root)
        checked.append("pyproject.toml")
    except (OSError, ValueError, tomllib.TOMLDecodeError) as exc:
        return {"name": "version_parity", "ok": False, "version": None, "checked": checked, "errors": [str(exc)]}

    # 1. tools/wayslate/_version.py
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

    with tempfile.TemporaryDirectory() as td:
        env = _isolated_env(Path(td))

        # 2. CLI --version
        cli_bin = root / "tools" / "bin" / "wayslate"
        if not cli_bin.is_file():
            errors.append("missing tools/bin/wayslate")
        else:
            checked.append("cli:--version")
            res = _run_subprocess([sys.executable, str(cli_bin), "--version"], cwd=root, env=env)
            if res.returncode != 0 or res.stdout.strip() != f"wayslate {expected}":
                errors.append(
                    f"CLI --version returned exit={res.returncode} stdout={res.stdout.strip()!r}, "
                    f"expected 'wayslate {expected}'"
                )

        # 3. MCP server version & 4. upgrade.py version binding
        probe = (
            "import json, sys; sys.path.insert(0, sys.argv[1]); "
            "import wayslate; wayslate._ensure_runtime_paths(); "
            "from wayslate import mcp_server, upgrade; "
            "print(json.dumps({"
            "'mcp_server': mcp_server.SERVER_VERSION, "
            "'upgrade_version': upgrade.__version__, "
            "'upgrade_home_default': upgrade.upgrade_home.__kwdefaults__.get('kit_version'), "
            "'record_seed_default': upgrade.record_seed_manifest.__defaults__[0]"
            "}))"
        )
        res = _run_subprocess([sys.executable, "-I", "-c", probe, str(root / "tools")], cwd=root, env=env)
        checked.extend(["tools/wayslate/mcp_server.py", "tools/wayslate/upgrade.py"])
        if res.returncode != 0:
            errors.append(f"failed to inspect mcp_server/upgrade versions: {res.stderr.strip()}")
        else:
            try:
                info = json.loads(res.stdout)
                for key, actual in info.items():
                    if actual != expected:
                        errors.append(f"{key} version is {actual!r}, expected {expected!r}")
            except json.JSONDecodeError as exc:
                errors.append(f"invalid version probe JSON: {exc}")

    # 5. SKILLS_INDEX.md, START_WITH_AI.md, README.md raw URL pins + README release line
    _check_raw_url_versions(root / "SKILLS_INDEX.md", expected, "SKILLS_INDEX.md", errors, checked)
    _check_raw_url_versions(root / "START_WITH_AI.md", expected, "START_WITH_AI.md", errors, checked)
    _check_raw_url_versions(root / "README.md", expected, "README.md", errors, checked)
    readme_path = root / "README.md"
    if readme_path.is_file():
        readme_text = readme_path.read_text(encoding="utf-8")
        rel_matches = sorted(set(re.findall(r"\*\*Release `(\d+\.\d+\.\d+)`", readme_text)))
        if rel_matches != [expected]:
            errors.append(f"README.md release badge versions {rel_matches}, expected [{expected!r}]")

    # 6. CHANGELOG.md top release heading
    changelog = root / "CHANGELOG.md"
    if not changelog.is_file():
        errors.append("missing CHANGELOG.md")
    else:
        checked.append("CHANGELOG.md")
        changelog_text = changelog.read_text(encoding="utf-8")
        headings = re.findall(r"^##\s+(\d+\.\d+\.\d+)\b", changelog_text, re.M)
        if not headings:
            errors.append("CHANGELOG.md has no versioned '## X.Y.Z' heading")
        elif headings[0] != expected:
            errors.append(f"CHANGELOG.md top release heading is '## {headings[0]}', expected '## {expected}'")

    # 7. site/index.html
    site_index = root / "site" / "index.html"
    if not site_index.is_file():
        errors.append("missing site/index.html")
    else:
        checked.append("site/index.html")
        text = site_index.read_text(encoding="utf-8")
        byline_versions = sorted(set(re.findall(r">(\d+\.\d+\.\d+)\s*(?:·|&middot;)\s*Apache 2\.0", text)))
        if byline_versions != [expected]:
            errors.append(f"site/index.html release byline versions {byline_versions}, expected [{expected!r}]")

    # 8. site/js/app.js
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

    # 9. site/src/pages/about.html
    about_html = root / "site" / "src" / "pages" / "about.html"
    if not about_html.is_file():
        errors.append("missing site/src/pages/about.html")
    else:
        checked.append("site/src/pages/about.html")
        text = about_html.read_text(encoding="utf-8")
        if f"<code>{expected}</code>" not in text:
            errors.append(f"site/src/pages/about.html does not contain <code>{expected}</code>")

    return {
        "name": "version_parity",
        "ok": not errors,
        "version": expected,
        "checked": checked,
        "errors": errors,
    }


def resolve_manifest_in_files(root: Path, manifest_text: str) -> set[str]:
    """Evaluate MANIFEST.in directives against files under root to simulate sdist contents."""
    all_files = {
        p.relative_to(root).as_posix()
        for p in root.rglob("*")
        if p.is_file() and not p.is_symlink() and ".git" not in p.parts
    }
    included: set[str] = set()

    for raw_line in manifest_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        cmd, rest = parts[0], parts[1:]
        if cmd == "include":
            for pattern in rest:
                included.update(f for f in all_files if fnmatch.fnmatch(f, pattern))
        elif cmd == "exclude":
            for pattern in rest:
                included.difference_update({f for f in included if fnmatch.fnmatch(f, pattern)})
        elif cmd == "recursive-include" and len(rest) >= 2:
            prefix = rest[0].rstrip("/") + "/"
            patterns = rest[1:]
            for f in all_files:
                if f.startswith(prefix):
                    name = Path(f).name
                    if any(fnmatch.fnmatch(name, pat) or fnmatch.fnmatch(f[len(prefix):], pat) for pat in patterns):
                        included.add(f)
        elif cmd == "recursive-exclude" and len(rest) >= 2:
            prefix = rest[0].rstrip("/") + "/"
            patterns = rest[1:]
            included.difference_update(
                {
                    f
                    for f in included
                    if f.startswith(prefix)
                    and any(fnmatch.fnmatch(Path(f).name, pat) or fnmatch.fnmatch(f[len(prefix):], pat) for pat in patterns)
                }
            )
        elif cmd == "graft" and rest:
            prefix = rest[0].rstrip("/") + "/"
            included.update(f for f in all_files if f.startswith(prefix))
        elif cmd == "prune" and rest:
            prefix = rest[0].rstrip("/") + "/"
            included.difference_update({f for f in included if f.startswith(prefix)})
        elif cmd == "global-exclude":
            for pattern in rest:
                included.difference_update(
                    {f for f in included if fnmatch.fnmatch(Path(f).name, pattern) or fnmatch.fnmatch(f, pattern)}
                )
    return included


def is_forbidden_packaged_path(rel_path: str) -> bool:
    """Return True for dev/internal paths that must never leak into shipped artifacts.

    Matches `tools/dev/`, `docs/batches/`, and `tools/site/` anywhere, but matches
    `dev/` only at the archive root (so skill folders like `.../catalog/foo/dev/SKILL.md`
    are never falsely flagged).
    """
    norm = rel_path.replace("\\", "/").lstrip("./")
    if any(norm.startswith(prefix) or f"/{prefix}" in norm for prefix in FORBIDDEN_ANYWHERE_PREFIXES):
        return True
    if any(norm.startswith(prefix) for prefix in FORBIDDEN_ROOT_PREFIXES):
        return True
    return Path(norm).name in FORBIDDEN_PACKAGE_NAMES


def _strip_sdist_root(member_name: str) -> str:
    norm = member_name.replace("\\", "/").lstrip("./")
    if "/" in norm:
        return norm.split("/", 1)[1]
    return norm


def inspect_dist_archives(dist_dir: Path) -> dict[str, Any]:
    """Inspect real .whl and .tar.gz archives under dist_dir for forbidden leaked paths."""
    dist_dir = dist_dir.resolve()
    errors: list[str] = []
    wheel_entries = 0
    sdist_archive_entries = 0

    if not dist_dir.is_dir():
        return {
            "ok": False,
            "wheels": [],
            "sdists": [],
            "wheel_entries": 0,
            "sdist_archive_entries": 0,
            "errors": [f"dist directory does not exist: {dist_dir}"],
        }

    wheels = sorted(dist_dir.glob("*.whl"))
    sdists = sorted(dist_dir.glob("*.tar.gz"))
    if not wheels:
        errors.append(f"no .whl archive found in {dist_dir}")
    if not sdists:
        errors.append(f"no .tar.gz sdist archive found in {dist_dir}")

    for whl in wheels:
        try:
            with zipfile.ZipFile(whl) as zf:
                names = zf.namelist()
                wheel_entries += len(names)
                leaked = sorted(n for n in names if is_forbidden_packaged_path(n))
                if leaked:
                    errors.append(f"{whl.name} leaked forbidden files: {', '.join(leaked)}")
        except (OSError, zipfile.BadZipFile) as exc:
            errors.append(f"failed to read wheel {whl.name}: {type(exc).__name__}: {exc}")

    for sdist in sdists:
        try:
            with tarfile.open(sdist, "r:gz") as tf:
                members = [m.name for m in tf.getmembers() if m.isfile() or m.issym()]
                sdist_archive_entries += len(members)
                leaked = sorted(m for m in members if is_forbidden_packaged_path(_strip_sdist_root(m)))
                if leaked:
                    errors.append(f"{sdist.name} leaked forbidden files: {', '.join(leaked)}")
        except (OSError, tarfile.TarError) as exc:
            errors.append(f"failed to read sdist {sdist.name}: {type(exc).__name__}: {exc}")

    return {
        "ok": not errors,
        "wheels": [p.name for p in wheels],
        "sdists": [p.name for p in sdists],
        "wheel_entries": wheel_entries,
        "sdist_archive_entries": sdist_archive_entries,
        "errors": errors,
    }


def _stage_checkout_for_build(root: Path, dst: Path) -> None:
    """Copy checkout into a temp directory so setuptools never writes build/ or egg-info into root."""
    for item in sorted(root.iterdir()):
        if item.name in STAGE_SKIP_DIRS or item.name.endswith(".egg-info"):
            continue
        target = dst / item.name
        if item.is_symlink():
            continue
        if item.is_dir():
            shutil.copytree(
                item,
                target,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "*.egg-info", ".DS_Store"),
                symlinks=False,
            )
        elif item.is_file():
            shutil.copy2(item, target)


def build_dist_archives(root: Path, out_dir: Path) -> tuple[str, str]:
    """Build real wheel and sdist into out_dir via setuptools.build_meta without dirtying root."""
    try:
        spec = importlib.util.find_spec("setuptools.build_meta")
    except ModuleNotFoundError:
        spec = None
    if spec is None:
        return "SKIPPED", "setuptools.build_meta is unavailable"

    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        stage = Path(td) / "src"
        stage.mkdir()
        _stage_checkout_for_build(root, stage)
        script = (
            "import sys; from setuptools import build_meta; "
            "out = sys.argv[1]; "
            "print(build_meta.build_sdist(out)); "
            "print(build_meta.build_wheel(out))"
        )
        env = dict(os.environ, PYTHONUTF8="1", TMPDIR=td, TEMP=td, TMP=td)
        res = _run_subprocess([sys.executable, "-c", script, str(out_dir)], cwd=stage, env=env, timeout=180)
        if res.returncode != 0:
            return "ERROR", f"setuptools.build_meta failed (exit {res.returncode}): {res.stderr.strip() or res.stdout.strip()}"
    return "OK", ""


def check_packaging_leaks(
    root: Path,
    *,
    zipapp_path: Path | None = None,
    dist_dir: Path | None = None,
    strict_dist: bool = False,
) -> dict[str, Any]:
    """Verify wayslate.pyz, MANIFEST.in, and real .whl/.tar.gz archives exclude tools/dev/ and docs/batches/."""
    root = root.resolve()
    errors: list[str] = []
    zipapp_entries = 0
    sdist_entries = 0
    wheel_entries = 0
    sdist_archive_entries = 0
    dist_status = "UNCHECKED"

    with tempfile.TemporaryDirectory() as td:
        pyz = zipapp_path
        if pyz is None:
            try:
                pyz = _build_temp_zipapp(root, Path(td) / "wayslate.pyz")
            except RuntimeError as exc:
                return {
                    "name": "packaging_leaks",
                    "ok": False,
                    "zipapp_entries": 0,
                    "sdist_entries": 0,
                    "wheel_entries": 0,
                    "sdist_archive_entries": 0,
                    "dist_status": "FAIL",
                    "errors": [str(exc)],
                }
        try:
            with zipfile.ZipFile(pyz) as zf:
                names = zf.namelist()
                zipapp_entries = len(names)
                leaked_zip = sorted(n for n in names if is_forbidden_packaged_path(n))
                if leaked_zip:
                    errors.append(f"wayslate.pyz leaked forbidden files: {', '.join(leaked_zip)}")
        except (OSError, zipfile.BadZipFile) as exc:
            errors.append(f"failed to inspect zipapp {pyz}: {type(exc).__name__}: {exc}")

        manifest_in = root / "MANIFEST.in"
        if not manifest_in.is_file():
            errors.append("missing MANIFEST.in")
        else:
            manifest_text = manifest_in.read_text(encoding="utf-8")
            lines = [line.strip() for line in manifest_text.splitlines() if line.strip() and not line.strip().startswith("#")]
            if "prune tools/dev" not in lines:
                errors.append("MANIFEST.in must explicitly contain 'prune tools/dev'")
            if any(
                re.match(r"^(?:include|recursive-include|graft)\s+docs(?:/batches)?(?:\s|$)", line)
                for line in lines
            ) and "prune docs/batches" not in lines:
                errors.append("MANIFEST.in includes docs/ without pruning docs/batches")
            sdist_files = resolve_manifest_in_files(root, manifest_text)
            sdist_entries = len(sdist_files)
            leaked_sdist = sorted(f for f in sdist_files if is_forbidden_packaged_path(f))
            if leaked_sdist:
                errors.append(f"MANIFEST.in/sdist file list leaked forbidden files: {', '.join(leaked_sdist)}")

        # Real wheel + sdist inspection
        if dist_dir is not None:
            dist_res = inspect_dist_archives(dist_dir)
            wheel_entries = dist_res["wheel_entries"]
            sdist_archive_entries = dist_res["sdist_archive_entries"]
            dist_status = "OK" if dist_res["ok"] else "FAIL"
            errors.extend(dist_res["errors"])
        else:
            temp_dist = Path(td) / "dist"
            status, detail = build_dist_archives(root, temp_dist)
            if status == "SKIPPED":
                dist_status = "SKIPPED"
                if strict_dist:
                    errors.append(f"real wheel/sdist build skipped (--strict-dist): {detail}")
            elif status == "ERROR":
                dist_status = "FAIL"
                errors.append(detail)
            else:
                dist_res = inspect_dist_archives(temp_dist)
                wheel_entries = dist_res["wheel_entries"]
                sdist_archive_entries = dist_res["sdist_archive_entries"]
                dist_status = "OK" if dist_res["ok"] else "FAIL"
                errors.extend(dist_res["errors"])

    return {
        "name": "packaging_leaks",
        "ok": not errors,
        "zipapp_entries": zipapp_entries,
        "sdist_entries": sdist_entries,
        "wheel_entries": wheel_entries,
        "sdist_archive_entries": sdist_archive_entries,
        "dist_status": dist_status,
        "errors": errors,
    }


def check_zipapp_smoke(
    root: Path,
    expected_version: str | None = None,
    *,
    zipapp_path: Path | None = None,
) -> dict[str, Any]:
    """Run isolated zipapp smoke checks while proving the entire account/ stays untouched."""
    root = root.resolve()
    errors: list[str] = []
    steps: list[str] = []
    decoy_unchanged = False

    try:
        version = expected_version or _read_expected_version(root)
    except (OSError, ValueError, tomllib.TOMLDecodeError) as exc:
        return {
            "name": "zipapp_smoke",
            "ok": False,
            "decoy_unchanged": False,
            "steps": steps,
            "errors": [f"cannot determine expected version: {exc}"],
        }

    with tempfile.TemporaryDirectory() as td:
        base = Path(td).resolve()
        pyz = zipapp_path
        if pyz is None:
            try:
                pyz = _build_temp_zipapp(root, base / "wayslate.pyz")
            except RuntimeError as exc:
                return {
                    "name": "zipapp_smoke",
                    "ok": False,
                    "decoy_unchanged": False,
                    "steps": steps,
                    "errors": [str(exc)],
                }

        env = _isolated_env(base)
        account = Path(env["HOME"])
        decoy_files = [
            account / ".claude" / "CLAUDE.md",
            account / ".claude" / "skills" / "decoy-skill" / "SKILL.md",
            account / ".codex" / "skills" / "decoy-skill" / "SKILL.md",
            account / "codex" / "skills" / "decoy-skill" / "SKILL.md",
            account / ".gemini" / "GEMINI.md",
            account / ".gemini" / "antigravity-cli" / "skills" / "decoy-skill" / "SKILL.md",
        ]
        for idx, decoy in enumerate(decoy_files):
            decoy.parent.mkdir(parents=True, exist_ok=True)
            decoy.write_text(f"decoy-canary-{idx}\n", encoding="utf-8")

        before_account = _snapshot_tree(account)

        # 1. --version
        ver = _run_subprocess([sys.executable, str(pyz), "--version"], cwd=base, env=env)
        if ver.returncode == 0 and ver.stdout.strip() == f"wayslate {version}":
            steps.append("--version")
        else:
            errors.append(f"zipapp --version failed: rc={ver.returncode} out={ver.stdout.strip()!r}")

        # 2. fresh start --yes --no-sync + check + doctor --home --json (0 ERROR/WARN)
        proj = base / "smoke-project"
        proj.mkdir()
        started = _run_subprocess(
            [
                sys.executable,
                str(pyz),
                "start",
                str(proj),
                "--name",
                "Smoke Project",
                "--owner",
                "Sam",
                "--language",
                "auto",
                "--mode",
                "solo",
                "--yes",
                "--no-sync",
            ],
            cwd=base,
            env=env,
        )
        if started.returncode == 0 and "WAYSLATE_CHECK=PASS" in started.stdout:
            steps.append("start")
        else:
            errors.append(f"zipapp start failed: rc={started.returncode} {started.stdout} {started.stderr}")

        checked = _run_subprocess([sys.executable, str(pyz), "check", str(proj)], cwd=base, env=env)
        if checked.returncode == 0 and "WAYSLATE_CHECK=PASS" in checked.stdout:
            steps.append("check")
        else:
            errors.append(f"zipapp check failed: rc={checked.returncode} {checked.stdout} {checked.stderr}")

        doc_home = _run_subprocess(
            [sys.executable, str(pyz), "doctor", str(proj), "--home", "--json"],
            cwd=base,
            env=env,
        )
        if doc_home.returncode != 0:
            errors.append(f"zipapp doctor --home failed: rc={doc_home.returncode} {doc_home.stdout} {doc_home.stderr}")
        else:
            try:
                findings = json.loads(doc_home.stdout).get("findings", [])
                bad = [f for f in findings if f.get("severity") in ("ERROR", "WARN")]
                if bad:
                    errors.append(f"zipapp doctor --home reported ERROR/WARN findings: {bad}")
                else:
                    steps.append("doctor --home")
            except json.JSONDecodeError as exc:
                errors.append(f"zipapp doctor --home invalid JSON: {exc}")

        # 2b. start --yes --no-sync with providers ENABLED in providers.toml (proves --no-sync is obeyed)
        enabled_home = base / "home-providers-enabled"
        env_enabled = _isolated_env(
            base,
            wayslate_home=enabled_home,
            enable_providers=("claude", "codex", "gemini"),
        )
        proj_nosync = base / "smoke-nosync-enabled"
        proj_nosync.mkdir()
        nosync_res = _run_subprocess(
            [
                sys.executable,
                str(pyz),
                "start",
                str(proj_nosync),
                "--name",
                "NoSync Providers",
                "--owner",
                "Sam",
                "--language",
                "auto",
                "--mode",
                "solo",
                "--yes",
                "--no-sync",
            ],
            cwd=base,
            env=env_enabled,
        )
        if nosync_res.returncode == 0 and "WAYSLATE_CHECK=PASS" in nosync_res.stdout:
            steps.append("start --no-sync (providers enabled)")
        else:
            errors.append(
                f"zipapp start --no-sync with enabled providers failed: rc={nosync_res.returncode} "
                f"{nosync_res.stdout} {nosync_res.stderr}"
            )

        # 3. storage-connector.json schema validation (valid + invalid)
        gdrive_example = root / "examples" / "personal-gdrive"
        valid_conn = _run_subprocess(
            [sys.executable, str(pyz), "doctor", str(gdrive_example), "--json"],
            cwd=base,
            env=env,
        )
        invalid_dir = base / "invalid-connector"
        invalid_dir.mkdir()
        (invalid_dir / "storage-connector.json").write_text(
            json.dumps({"schema_version": "wayslate-storage-connector/v1", "connector_id": "broken"}) + "\n",
            encoding="utf-8",
        )
        invalid_conn = _run_subprocess(
            [sys.executable, str(pyz), "doctor", str(invalid_dir), "--json"],
            cwd=base,
            env=env,
        )
        try:
            valid_findings = json.loads(valid_conn.stdout).get("findings") if valid_conn.returncode == 0 else None
        except json.JSONDecodeError:
            valid_findings = None
        valid_ok = (
            valid_conn.returncode == 0
            and "STORAGE_CONNECTOR_UNVERIFIED" not in (valid_conn.stdout + valid_conn.stderr)
            and valid_findings == []
        )
        invalid_ok = invalid_conn.returncode == 1 and "STORAGE_CONNECTOR_INVALID" in invalid_conn.stdout
        if valid_ok and invalid_ok:
            steps.append("storage-connector")
        else:
            errors.append(
                f"zipapp storage-connector check failed: valid_rc={valid_conn.returncode} "
                f"invalid_rc={invalid_conn.returncode}"
            )

        # 4. rollout --check-update
        consumer = base / "consumer"
        consumer.mkdir()
        (consumer / "upstream.lock.json").write_text('{"framework_version":"0.1.0"}\n', encoding="utf-8")
        update = _run_subprocess(
            [sys.executable, str(pyz), "rollout", "--check-update", str(consumer), "--json"],
            cwd=base,
            env=env,
        )
        if update.returncode != 0:
            errors.append(f"zipapp rollout --check-update failed: rc={update.returncode} {update.stderr}")
        else:
            try:
                info = json.loads(update.stdout)
                if info.get("status") == "UPDATE_AVAILABLE" and info.get("latest_version") == version:
                    steps.append("rollout --check-update")
                else:
                    errors.append(f"zipapp rollout --check-update unexpected payload: {info}")
            except json.JSONDecodeError as exc:
                errors.append(f"zipapp rollout --check-update invalid JSON: {exc}")

        # 5. mcp initialize serverInfo version == __version__
        mcp_req = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n"
        mcp = _run_subprocess([sys.executable, str(pyz), "mcp"], cwd=base, env=env, input_text=mcp_req)
        if mcp.returncode != 0:
            errors.append(f"zipapp mcp initialize failed: rc={mcp.returncode} {mcp.stderr}")
        else:
            try:
                reply = json.loads(mcp.stdout.splitlines()[0])
                srv_ver = reply.get("result", {}).get("serverInfo", {}).get("version")
                if srv_ver == version:
                    steps.append("mcp initialize")
                else:
                    errors.append(f"zipapp mcp serverInfo.version={srv_ver!r}, expected {version!r}")
            except (IndexError, json.JSONDecodeError) as exc:
                errors.append(f"zipapp mcp initialize invalid JSON: {exc}")

        # 6. replay 8/8
        rep = _run_subprocess([sys.executable, str(pyz), "replay"], cwd=base, env=env)
        if rep.returncode == 0 and "OK: 8/8 replay cases passed" in rep.stdout:
            steps.append("replay 8/8")
        else:
            errors.append(f"zipapp replay failed: rc={rep.returncode} {rep.stdout} {rep.stderr}")

        after_account = _snapshot_tree(account)
        account_violations = unexpected_account_changes(before_account, after_account)
        decoy_unchanged = not account_violations
        if not decoy_unchanged:
            errors.append(
                "isolated account/ directory had unexpected mutations: " + ", ".join(account_violations)
            )

    return {
        "name": "zipapp_smoke",
        "ok": not errors,
        "decoy_unchanged": decoy_unchanged,
        "steps": steps,
        "errors": errors,
    }


def check_examples(root: Path) -> dict[str, Any]:
    """Verify all example workspaces under examples/* pass `wayslate check`."""
    root = root.resolve()
    examples_dir = root / "examples"
    errors: list[str] = []
    checked: list[str] = []
    if not examples_dir.is_dir():
        return {"name": "examples", "ok": False, "examples": [], "errors": ["missing examples/ directory"]}

    dirs = sorted(p for p in examples_dir.iterdir() if p.is_dir())
    names = {p.name for p in dirs}
    missing = sorted(set(EXPECTED_EXAMPLES) - names)
    if missing:
        errors.append(f"missing expected example directories: {', '.join(missing)}")

    cli_bin = root / "tools" / "bin" / "wayslate"
    with tempfile.TemporaryDirectory() as td:
        env = _isolated_env(Path(td))
        for example_dir in dirs:
            checked.append(example_dir.name)
            res = _run_subprocess([sys.executable, str(cli_bin), "check", str(example_dir)], cwd=root, env=env)
            if res.returncode != 0 or "WAYSLATE_CHECK=PASS" not in res.stdout:
                errors.append(f"examples/{example_dir.name} failed wayslate check (exit {res.returncode}): {res.stdout.strip()}")
                continue
            expected = EXPECTED_EXAMPLE_WARNINGS.get(example_dir.name)
            for line in map(str.strip, res.stdout.splitlines()):
                if line.startswith(("WARN ", "ERROR ")) and not (expected and expected.match(line)):
                    errors.append(f"examples/{example_dir.name} is not clean: {line}")

    return {
        "name": "examples",
        "ok": not errors,
        "examples": checked,
        "errors": errors,
    }


def check_contracts(
    root: Path,
    *,
    check_readme: bool = True,
    require_jsonschema: bool = False,
) -> dict[str, Any]:
    """Validate all contracts/*.schema.json structurally and verify contracts/README.md listing."""
    root = root.resolve()
    contracts_dir = root / "contracts"
    errors: list[str] = []
    missing_from_readme: list[str] = []

    validator_cls = None
    try:
        from jsonschema import Draft202012Validator  # noqa: PLC0415

        validator_cls = Draft202012Validator
    except ImportError:
        validator_cls = None

    validator_name = "jsonschema" if validator_cls is not None else "stdlib-structural"
    if require_jsonschema and validator_cls is None:
        errors.append("jsonschema package is required (--require-jsonschema) but not installed")

    if not contracts_dir.is_dir():
        return {
            "name": "contracts",
            "ok": False,
            "schema_count": 0,
            "validator": validator_name,
            "check_readme": check_readme,
            "missing_from_readme": [],
            "errors": [*errors, "missing contracts/ directory"],
        }

    schemas = sorted(contracts_dir.glob("*.schema.json"))
    if not schemas:
        errors.append("no *.schema.json files found in contracts/")

    for schema_path in schemas:
        try:
            data = json.loads(schema_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            errors.append(f"{schema_path.name}: invalid JSON ({exc})")
            continue
        if not isinstance(data, dict):
            errors.append(f"{schema_path.name}: schema root must be a JSON object")
            continue
        schema_uri = data.get("$schema")
        if not isinstance(schema_uri, str) or not schema_uri.strip():
            errors.append(f"{schema_path.name}: missing string '$schema'")
        if not any(k in data for k in ("type", "$defs", "properties", "oneOf", "anyOf", "allOf")):
            errors.append(f"{schema_path.name}: missing schema structure ('type'/'properties'/'$defs')")
        if "properties" in data and not isinstance(data["properties"], dict):
            errors.append(f"{schema_path.name}: 'properties' must be an object")
        if "required" in data and (
            not isinstance(data["required"], list) or not all(isinstance(x, str) for x in data["required"])
        ):
            errors.append(f"{schema_path.name}: 'required' must be an array of strings")
        if validator_cls is not None:
            try:
                validator_cls.check_schema(data)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{schema_path.name}: Draft 2020-12 schema check failed ({exc})")

    if check_readme:
        readme_path = contracts_dir / "README.md"
        if not readme_path.is_file():
            errors.append("missing contracts/README.md")
        else:
            readme_text = readme_path.read_text(encoding="utf-8")
            missing_from_readme = [p.name for p in schemas if p.name not in readme_text]
            if missing_from_readme:
                errors.append(
                    f"contracts/README.md does not list {len(missing_from_readme)} schema(s): "
                    + ", ".join(missing_from_readme)
                )

    return {
        "name": "contracts",
        "ok": not errors,
        "schema_count": len(schemas),
        "validator": validator_name,
        "check_readme": check_readme,
        "missing_from_readme": missing_from_readme,
        "errors": errors,
    }


def _measure_floor(root: Path) -> dict[str, int]:
    """Return the largest floor and Lite bootstrap that any combination of opt-outs can produce."""
    probe = (
        "import json, sys; from itertools import combinations; sys.path.insert(0, sys.argv[1]); "
        "import wayslate; wayslate._ensure_runtime_paths(); from wayslate import floor; "
        "off = [c for n in range(len(floor.SKILLS) + 1) for c in combinations(floor.SKILLS, n)]; "
        "size = lambda text: len(text.encode('utf-8')); "
        "print(json.dumps({'floor': max(size(floor.render(disabled=c)) for c in off), "
        "'lite_bootstrap': max(size(floor.lite_bootstrap(disabled=c)) for c in off)}))"
    )
    with tempfile.TemporaryDirectory() as td:
        res = _run_subprocess([sys.executable, "-I", "-c", probe, str(root / "tools")], cwd=root,
                              env=_isolated_env(Path(td)))
    if res.returncode != 0:
        raise RuntimeError(f"could not measure floor.py: {res.stderr.strip()}")
    return json.loads(res.stdout)


def _skill_descriptions(root: Path) -> dict[str, str]:
    """Map every name used in SKILLS_INDEX.md to the whole description in its SKILL.md."""
    tools_dir = str(ROOT / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    from build_skills_index import _extract_meta  # noqa: PLC0415

    found = dict(_extract_meta(path) for path in sorted(root.glob("modules/*/skills/*/SKILL.md")))
    catalog = root / "modules" / "skills-learning" / "catalog"
    for path in sorted((catalog / "wayslate").rglob("SKILL.md")):
        found[path.parent.relative_to(catalog).as_posix()] = _extract_meta(path)[1]
    return found


def check_ceilings(root: Path) -> dict[str, Any]:
    """Keep the text a model reads first inside its budget, and keep every skill description whole."""
    root = root.resolve()
    errors: list[str] = []
    measured: dict[str, int] = {}

    def limit(name: str, size: int, maximum: int) -> None:
        measured[name] = size
        if size > maximum:
            errors.append(f"{name} is {size} bytes, over the {maximum}-byte ceiling")

    try:
        sizes = _measure_floor(root)
        limit("floor.render()", sizes["floor"], FLOOR_MAX_BYTES)
        limit("floor.lite_bootstrap()", sizes["lite_bootstrap"], LITE_BOOTSTRAP_MAX_BYTES)
    except (RuntimeError, ValueError, KeyError) as exc:
        errors.append(str(exc))

    try:
        start = (root / "START_WITH_AI.md").read_text(encoding="utf-8")
        prompts = re.findall(r"```text\n(.*?)```", start, re.S)
        if len(prompts) != 2:
            errors.append(f"START_WITH_AI.md has {len(prompts)} copyable prompts, expected Portable and Lite Portable")
        else:
            portable, lite = prompts
            files = RAW_FILE_RE.findall(portable)
            if files != PORTABLE_STARTER_FILES:
                errors.append(f"the Portable starter opens {files}, expected {PORTABLE_STARTER_FILES}")
            limit("Portable starter turn 1", len(portable.encode("utf-8"))
                  + sum((root / name).stat().st_size for name in files), PORTABLE_TURN_1_MAX_BYTES)
            limit("Lite Web prompt", len(lite.encode("utf-8")), LITE_WEB_PROMPT_MAX_BYTES)
    except (OSError, UnicodeDecodeError) as exc:
        errors.append(f"could not measure the Portable starter: {exc}")

    try:
        index = (root / "SKILLS_INDEX.md").read_text(encoding="utf-8")
        whole = _skill_descriptions(root)
        rows = dict(match.groups() for match in map(SKILL_ROW_RE.match, index.splitlines()) if match)
        described = {name: text for name, text in rows.items() if not name.endswith("/")}  # `pack/` rows hold counts
        measured["SKILLS_INDEX.md descriptions"] = len(described)
        for name in sorted(whole.keys() - described.keys()):
            errors.append(f"SKILLS_INDEX.md does not list {name}")
        for name, text in described.items():
            # A description may quote an ellipsis ("keep going until..."), so compare with the source, not only the end.
            if text.endswith(("...", "\u2026")) or text != whole.get(name):
                errors.append(f"SKILLS_INDEX.md has a truncated or outdated description for {name}; "
                              "run tools/build_skills_index.py")
    except (OSError, UnicodeDecodeError) as exc:
        errors.append(f"could not check SKILLS_INDEX.md: {exc}")

    return {"name": "ceilings", "ok": not errors, "measured": measured, "errors": errors}


def check_site_and_manifest(root: Path) -> dict[str, Any]:
    """Run `tools/site/build.py --check` and `tools/manifest_check.py --root <root>`."""
    root = root.resolve()
    errors: list[str] = []

    with tempfile.TemporaryDirectory() as td:
        env = _isolated_env(Path(td))
        site_res = _run_subprocess([sys.executable, str(root / "tools" / "site" / "build.py"), "--check"], cwd=root, env=env)
        if site_res.returncode != 0:
            errors.append(f"tools/site/build.py --check failed (exit {site_res.returncode}): {site_res.stdout} {site_res.stderr}".strip())

        manifest_res = _run_subprocess(
            [sys.executable, str(root / "tools" / "manifest_check.py"), "--root", str(root)],
            cwd=root,
            env=env,
        )
        if manifest_res.returncode != 0:
            errors.append(f"tools/manifest_check.py failed (exit {manifest_res.returncode}): {manifest_res.stdout} {manifest_res.stderr}".strip())

    return {
        "name": "site_and_manifest",
        "ok": not errors,
        "errors": errors,
    }


def _safe_check(name: str, fn, *args, **kwargs) -> dict[str, Any]:
    try:
        return fn(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001
        return {
            "name": name,
            "ok": False,
            "errors": [f"{type(exc).__name__}: {exc}"],
        }


def run_audit(
    root: Path = ROOT,
    *,
    skip_contracts_readme: bool = False,
    dist_dir: Path | None = None,
    strict_dist: bool = False,
    require_jsonschema: bool = False,
) -> dict[str, Any]:
    """Execute all 7 release audit checks deterministically from a repo checkout."""
    root = root.resolve()
    checks: list[dict[str, Any]] = []

    version_result = _safe_check("version_parity", check_version_parity, root)
    checks.append(version_result)
    expected_version = version_result.get("version")

    with tempfile.TemporaryDirectory() as td:
        shared_pyz: Path | None = None
        try:
            shared_pyz = _build_temp_zipapp(root, Path(td) / "wayslate.pyz")
        except Exception:  # noqa: BLE001
            shared_pyz = None

        checks.append(
            _safe_check(
                "packaging_leaks",
                check_packaging_leaks,
                root,
                zipapp_path=shared_pyz,
                dist_dir=dist_dir,
                strict_dist=strict_dist,
            )
        )
        checks.append(
            _safe_check(
                "zipapp_smoke",
                check_zipapp_smoke,
                root,
                expected_version=expected_version,
                zipapp_path=shared_pyz,
            )
        )

    checks.append(_safe_check("examples", check_examples, root))
    checks.append(
        _safe_check(
            "contracts",
            check_contracts,
            root,
            check_readme=not skip_contracts_readme,
            require_jsonschema=require_jsonschema,
        )
    )
    checks.append(_safe_check("site_and_manifest", check_site_and_manifest, root))
    checks.append(_safe_check("ceilings", check_ceilings, root))

    return {
        "root": str(root),
        "version": expected_version,
        "status": "PASS" if all(c.get("ok") for c in checks) else "FAIL",
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Wayslate checkout/CI maintainer release audit gate.")
    parser.add_argument("--root", type=Path, default=ROOT, help="Wayslate repository checkout root")
    parser.add_argument(
        "--dist",
        type=Path,
        default=None,
        help="directory containing built .whl and .tar.gz archives to inspect (default: build in a temp dir via setuptools.build_meta)",
    )
    parser.add_argument(
        "--strict-dist",
        action="store_true",
        help="fail if real wheel/sdist build is skipped because setuptools.build_meta is unavailable",
    )
    parser.add_argument(
        "--require-jsonschema",
        action="store_true",
        help="fail if the jsonschema package is not installed for Draft 2020-12 schema validation",
    )
    parser.add_argument(
        "--skip-contracts-readme",
        action="store_true",
        help="validate all contracts/*.schema.json structurally without requiring contracts/README.md to list every schema",
    )
    parser.add_argument("--json", action="store_true", help="emit JSON report")
    args = parser.parse_args(argv)

    report = run_audit(
        args.root,
        skip_contracts_readme=args.skip_contracts_readme,
        dist_dir=args.dist,
        strict_dist=args.strict_dist,
        require_jsonschema=args.require_jsonschema,
    )
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"RELEASE_AUDIT={report['status']} (version {report['version']})")
        for check in report["checks"]:
            mark = "OK" if check["ok"] else "FAIL"
            extra = ""
            if check["name"] == "packaging_leaks" and check.get("dist_status"):
                extra = f" (dist={check['dist_status']})"
            elif check["name"] == "contracts" and check.get("validator"):
                extra = f" (validator={check['validator']})"
            print(f"- {check['name']}: {mark}{extra}")
            for name, size in check.get("measured", {}).items():
                print(f"  {name}: {size}")
            for err in check["errors"]:
                print(f"  ERROR: {err}")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
