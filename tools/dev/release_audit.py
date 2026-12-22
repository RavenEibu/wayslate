#!/usr/bin/env python3
"""Maintainer checkout/CI release audit gate for Wayslate.

Lives under tools/dev/ so it is excluded from wheels, sdists, and wayslate.pyz.
Verifies deterministically from a repository checkout:
  1. Single-source version parity across code, CLI, MCP, upgrade, SKILLS_INDEX, and site.
  2. Packaging leak gate (zipapp and MANIFEST.in/sdist exclude tools/dev/ and docs/batches/).
  3. Isolated zipapp smoke checks with decoy provider-directory immutability guard.
  4. All example workspaces under examples/* pass `wayslate check`.
  5. All contracts/*.schema.json pass JSON Schema structural checks and README listing.
  6. Static site build check (`tools/site/build.py --check`) and `tools/manifest_check.py`.
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
EXPECTED_EXAMPLES = ("architecture", "creative", "individual", "personal-gdrive", "team")
FORBIDDEN_PACKAGE_PREFIXES = ("tools/dev/", "dev/", "docs/batches/", "tools/site/")
FORBIDDEN_PACKAGE_NAMES = {"release_audit.py", "context_budget_probe.py"}


def _isolated_env(tmp_dir: Path, *, wayslate_home: Path | None = None) -> dict[str, str]:
    """Build an isolated environment matching tests/_env.isolated_env without touching real $HOME."""
    repo_root = str(ROOT)
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    try:
        from tests._env import isolated_env  # noqa: PLC0415

        return isolated_env(tmp_dir, wayslate_home=wayslate_home)
    except ImportError:
        base = Path(tmp_dir).resolve()
        account = base / "account"
        account.mkdir(parents=True, exist_ok=True)
        home = Path(wayslate_home).resolve() if wayslate_home else base / "home"
        config = home / "config" / "providers.toml"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(
            "".join(f"[providers.{name}]\nenabled = false\n" for name in ("claude", "codex", "gemini")),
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


def _build_temp_zipapp(root: Path, output: Path) -> Path:
    proc = subprocess.run(
        [sys.executable, str(root / "tools" / "build_zipapp.py"), "--output", str(output)],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    if proc.returncode != 0 or not output.is_file():
        raise RuntimeError(f"build_zipapp.py failed (exit {proc.returncode}): {proc.stdout}\n{proc.stderr}")
    return output


def check_version_parity(root: Path) -> dict[str, Any]:
    """Verify single-source version parity across code, CLI, MCP, upgrade, SKILLS_INDEX, and site."""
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
        parsed = _parse_version_constant(version_py)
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

    # 5. SKILLS_INDEX.md
    skills_index = root / "SKILLS_INDEX.md"
    if not skills_index.is_file():
        errors.append("missing SKILLS_INDEX.md")
    else:
        checked.append("SKILLS_INDEX.md")
        raw_versions = sorted(set(re.findall(r"raw\.githubusercontent\.com/RavenEibu/wayslate/v([^/\s`]+)/", skills_index.read_text(encoding="utf-8"))))
        if not raw_versions:
            errors.append("SKILLS_INDEX.md has no versioned raw.githubusercontent.com URLs")
        elif raw_versions != [expected]:
            errors.append(f"SKILLS_INDEX.md references versions {raw_versions}, expected [{expected!r}]")

    # 6. site/index.html
    site_index = root / "site" / "index.html"
    if not site_index.is_file():
        errors.append("missing site/index.html")
    else:
        checked.append("site/index.html")
        text = site_index.read_text(encoding="utf-8")
        byline_versions = sorted(set(re.findall(r">(\d+\.\d+\.\d+)\s*(?:·|&middot;)\s*Apache 2\.0", text)))
        if byline_versions != [expected]:
            errors.append(f"site/index.html release byline versions {byline_versions}, expected [{expected!r}]")

    # 7. site/js/app.js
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

    # 8. site/src/pages/about.html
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


def _is_forbidden_packaged_path(rel_path: str) -> bool:
    norm = rel_path.lstrip("./")
    if any(norm.startswith(prefix) or f"/{prefix}" in norm for prefix in FORBIDDEN_PACKAGE_PREFIXES):
        return True
    return Path(norm).name in FORBIDDEN_PACKAGE_NAMES


def check_packaging_leaks(root: Path, *, zipapp_path: Path | None = None) -> dict[str, Any]:
    """Verify neither wayslate.pyz nor MANIFEST.in/sdist leaks tools/dev/ or docs/batches/."""
    root = root.resolve()
    errors: list[str] = []
    zipapp_entries = 0
    sdist_entries = 0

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
                    "errors": [str(exc)],
                }
        with zipfile.ZipFile(pyz) as zf:
            names = zf.namelist()
            zipapp_entries = len(names)
            leaked_zip = sorted(n for n in names if _is_forbidden_packaged_path(n))
            if leaked_zip:
                errors.append(f"wayslate.pyz leaked forbidden files: {', '.join(leaked_zip)}")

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
        leaked_sdist = sorted(f for f in sdist_files if _is_forbidden_packaged_path(f))
        if leaked_sdist:
            errors.append(f"MANIFEST.in/sdist file list leaked forbidden files: {', '.join(leaked_sdist)}")

    return {
        "name": "packaging_leaks",
        "ok": not errors,
        "zipapp_entries": zipapp_entries,
        "sdist_entries": sdist_entries,
        "errors": errors,
    }


def check_zipapp_smoke(
    root: Path,
    expected_version: str | None = None,
    *,
    zipapp_path: Path | None = None,
) -> dict[str, Any]:
    """Run isolated zipapp smoke checks while proving decoy provider directories stay untouched."""
    root = root.resolve()
    version = expected_version or _read_expected_version(root)
    errors: list[str] = []
    steps: list[str] = []
    decoy_unchanged = False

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
        decoy_roots = [
            account / ".claude",
            account / ".codex",
            account / "codex",
            account / ".gemini",
        ]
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

        before_decoys = {str(d): _snapshot_tree(d) for d in decoy_roots}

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
        valid_ok = (
            valid_conn.returncode == 0
            and "STORAGE_CONNECTOR_UNVERIFIED" not in (valid_conn.stdout + valid_conn.stderr)
            and json.loads(valid_conn.stdout).get("findings") == []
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

        after_decoys = {str(d): _snapshot_tree(d) for d in decoy_roots}
        decoy_unchanged = before_decoys == after_decoys
        if not decoy_unchanged:
            errors.append("decoy inherited provider directories were modified during isolated zipapp smoke checks")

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

    return {
        "name": "examples",
        "ok": not errors,
        "examples": checked,
        "errors": errors,
    }


def check_contracts(root: Path, *, check_readme: bool = True) -> dict[str, Any]:
    """Validate all contracts/*.schema.json structurally and verify contracts/README.md listing."""
    root = root.resolve()
    contracts_dir = root / "contracts"
    errors: list[str] = []
    missing_from_readme: list[str] = []

    if not contracts_dir.is_dir():
        return {
            "name": "contracts",
            "ok": False,
            "schema_count": 0,
            "check_readme": check_readme,
            "missing_from_readme": [],
            "errors": ["missing contracts/ directory"],
        }

    schemas = sorted(contracts_dir.glob("*.schema.json"))
    if not schemas:
        errors.append("no *.schema.json files found in contracts/")

    validator_cls = None
    try:
        from jsonschema import Draft202012Validator  # noqa: PLC0415

        validator_cls = Draft202012Validator
    except ImportError:
        validator_cls = None

    for schema_path in schemas:
        try:
            data = json.loads(schema_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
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
        "check_readme": check_readme,
        "missing_from_readme": missing_from_readme,
        "errors": errors,
    }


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


def run_audit(root: Path = ROOT, *, skip_contracts_readme: bool = False) -> dict[str, Any]:
    """Execute all 6 release audit checks deterministically from a repo checkout."""
    root = root.resolve()
    checks: list[dict[str, Any]] = []

    version_result = check_version_parity(root)
    checks.append(version_result)
    expected_version = version_result.get("version")

    with tempfile.TemporaryDirectory() as td:
        shared_pyz: Path | None = None
        try:
            shared_pyz = _build_temp_zipapp(root, Path(td) / "wayslate.pyz")
        except RuntimeError:
            shared_pyz = None

        checks.append(check_packaging_leaks(root, zipapp_path=shared_pyz))
        checks.append(check_zipapp_smoke(root, expected_version=expected_version, zipapp_path=shared_pyz))

    checks.append(check_examples(root))
    checks.append(check_contracts(root, check_readme=not skip_contracts_readme))
    checks.append(check_site_and_manifest(root))

    return {
        "root": str(root),
        "version": expected_version,
        "status": "PASS" if all(c["ok"] for c in checks) else "FAIL",
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Wayslate checkout/CI maintainer release audit gate.")
    parser.add_argument("--root", type=Path, default=ROOT, help="Wayslate repository checkout root")
    parser.add_argument(
        "--skip-contracts-readme",
        action="store_true",
        help="validate all contracts/*.schema.json structurally without requiring contracts/README.md to list every schema",
    )
    parser.add_argument("--json", action="store_true", help="emit JSON report")
    args = parser.parse_args(argv)

    report = run_audit(args.root, skip_contracts_readme=args.skip_contracts_readme)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"RELEASE_AUDIT={report['status']} (version {report['version']})")
        for check in report["checks"]:
            mark = "OK" if check["ok"] else "FAIL"
            print(f"- {check['name']}: {mark}")
            for err in check["errors"]:
                print(f"  ERROR: {err}")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
