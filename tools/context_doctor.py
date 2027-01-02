"""Read-only semantic diagnostics for a project, storage connectors, team state, or Wayslate home."""
import argparse
import ast
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tomllib
import unicodedata
import zipfile
from contextlib import closing
from pathlib import Path

if __package__:
    from . import context_lint as lint
    from . import storage_connector
    from . import upstream_lock
else:
    if str(Path(__file__).resolve().parent) not in sys.path:  # `python -I` leaves the script's own folder out
        sys.path.append(str(Path(__file__).resolve().parent))
    import context_lint as lint
    import storage_connector
    import upstream_lock

try:
    if __package__:
        from . import profile_fit
    else:
        import profile_fit
except ImportError:  # an isolated copy without the sibling just skips the advice
    profile_fit = None

try:
    from wayslate.common import missing_companion, workspace_root
    from wayslate.lang import identities
except ModuleNotFoundError:
    def workspace_root(directory: Path) -> Path:
        return directory.expanduser().resolve()

    def missing_companion(directory: Path) -> str:
        return ""

    def identities(humans):
        if not isinstance(humans, dict):
            raise ValueError("[humans] must be a table")
        result = {}
        for login, entry in humans.items():
            if not isinstance(entry, dict) or entry.get("login", login) != login:
                raise ValueError(f"invalid login for humans.{login}")
            aliases = entry.get("aliases", [])
            if not isinstance(aliases, list):
                raise ValueError(f"humans.{login}.aliases must be an array")
            names = [entry[key] for key in ("name", "display_name") if key in entry]
            for name in (login, *names, *aliases):
                if not isinstance(name, str) or not name.strip():
                    raise ValueError("human names and aliases must be non-empty strings")
                key = " ".join(unicodedata.normalize("NFKC", name).casefold().split())
                if result.setdefault(key, login) != login:
                    raise ValueError(f"human alias collision: {name!r} ({result[key]}, {login})")
        return result

CONNECTOR_FILENAMES = {"storage-connector.json", "connector.json"}
HOME_GOVERNED = ("rules", "skills", "library.md")
TRIGGERS_HEADING = "## Automatic triggers"  # Repeated from wayslate.floor because this file also runs alone.
TEAM_HOOKS = ("pre-commit", "pre-push", "post-checkout")
TEAM_HOOK_MARKER = "# Wayslate team guard"


def records(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from records(child)
    elif isinstance(value, list):
        for child in value:
            yield from records(child)


# `open` in these modules never takes text: archives, compressed bytes unless asked otherwise, and descriptors.
BINARY_OPENERS = frozenset({"tarfile", "zipfile", "gzip", "bz2", "lzma", "os"})
COMPRESSED = frozenset({"gzip", "bz2", "lzma"})
UTF8_NAMES = frozenset({"utf-8", "utf8", "utf-8-sig", "utf8-sig"})


def encoding_gaps(source):
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "attr", getattr(node.func, "id", ""))
        if name not in ("open", "read_text", "write_text"):
            continue
        module = node.func.value.id if (isinstance(node.func, ast.Attribute)
                                        and isinstance(node.func.value, ast.Name)) else ""
        if name == "open" and module in BINARY_OPENERS:
            keywords = {kw.arg: kw.value for kw in node.keywords}
            mode = keywords.get("mode", node.args[1] if len(node.args) > 1 else None)
            text = module in COMPRESSED and isinstance(mode, ast.Constant) and "t" in str(mode.value)
            if text and str(getattr(keywords.get("encoding"), "value", "")).lower().replace("_", "-") not in UTF8_NAMES:
                yield node.lineno
            continue
        offset = int(isinstance(node.func, ast.Name) or module in {"io", "builtins"})
        keywords = {kw.arg: kw.value for kw in node.keywords}
        if name == "open":
            mode = keywords.get("mode", node.args[offset] if len(node.args) > offset else None)
            if isinstance(mode, ast.Constant) and "b" in str(mode.value):
                continue
        index = offset + 2 if name == "open" else int(name == "write_text")
        encoding = keywords.get("encoding", node.args[index] if len(node.args) > index else None)
        if (not isinstance(encoding, ast.Constant)
                or str(encoding.value).lower().replace("_", "-") not in UTF8_NAMES):
            yield node.lineno


def digest_file(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def indexed_home_files(root):
    """Use the index's own selection rules. The import stays lazy so this file runs alone."""
    try:
        from modules.knowledge.store import home_files
    except ModuleNotFoundError:
        bundle = Path(__file__).resolve().parents[1]
        if not (bundle / "modules/knowledge/store.py").is_file() or str(bundle) in sys.path:
            raise
        sys.path.append(str(bundle))
        from modules.knowledge.store import home_files
    return home_files(root)


def embedding_problems(config):
    """What `ask` would refuse in [embeddings] of config/knowledge.toml. Without the knowledge module, `ask` is missing too."""
    if "embeddings" not in config:
        return []
    bundle = str(Path(__file__).resolve().parents[1])
    if bundle not in sys.path:
        sys.path.append(bundle)
    try:
        from modules.knowledge.embeddings import setting_problems
    except ModuleNotFoundError:
        return []
    return setting_problems(config["embeddings"])


def journal_problems(config):
    """What the journal would ignore in config/journal.toml. Without the wayslate package, there is no journal either."""
    try:
        if __package__:
            from .wayslate import journal
        else:
            from wayslate import journal
    except ImportError:
        return []
    return journal.config_problems(config)


def check_index(root, report):
    index = root / ".wayslate-state/index.sqlite"
    if not index.is_file():
        return
    try:
        if not index.resolve().is_relative_to(root):
            raise ValueError
        if any(Path(str(index) + suffix).exists() for suffix in ("-wal", "-journal")):
            report("INDEX_UNVERIFIED", "index", index, "Pending database journal", "retry when idle")
            return
        indexed = set()
        external = set()
        with closing(sqlite3.connect(index.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            rows = db.execute("SELECT DISTINCT repo, path, digest FROM chunks ORDER BY repo, path")
            for repo, rel, digest in rows:
                if repo != "home":
                    external.add(str(repo))
                    continue
                indexed.add(rel)
                file = root / rel
                if (not file.resolve().is_relative_to(root) or not file.is_file()
                        or digest_file(file) != digest):
                    report("STALE_INDEX", "index", index, "Indexed source missing or changed", rel)
        kit_base = str(Path(__file__).resolve().parents[1])
        if kit_base not in sys.path:
            sys.path.insert(0, kit_base)
        from modules.knowledge.store import MAX_BYTES, files, has_secret, roots, sections

        cfg = root / "config/knowledge.toml"
        config = tomllib.loads(cfg.read_text(encoding="utf-8-sig")) if cfg.is_file() else {}
        sources = roots(root, config, "home")
        registered = {source.name for source in sources[1:]}
        for repo in sorted(external):
            report("INDEX_UNVERIFIED", "index", index, "External source outside check scope", repo,
                   "INFO" if repo in registered else "WARN")
        for rel in indexed_home_files(root):
            file = root / rel
            if rel in indexed or not file.resolve().is_relative_to(root) or file.stat().st_size > MAX_BYTES:
                continue
            try:
                text = file.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            if "\0" not in text and any(not has_secret(body) for _, _, body in sections(text.splitlines(True))):
                report("STALE_INDEX", "index", index, "Home source absent from index", rel)
    except ModuleNotFoundError:
        report("INDEX_UNVERIFIED", "index", index, "Cannot verify index coverage", "knowledge module unavailable")
    except (OSError, sqlite3.Error, ValueError, TypeError, RuntimeError, ImportError):
        report("INDEX_UNVERIFIED", "index", index, "Cannot verify index", "invalid or unavailable database")


def check_lock(root, report):
    try:
        found = upstream_lock.find_lockfiles(root)
    except upstream_lock.UpstreamLockError as exc:
        report("BROKEN_UPSTREAM_LOCK", "genealogy", root / upstream_lock.CANONICAL_LOCK_PATH,
               "Check revision, ancestry and file digests", str(exc), "ERROR")
        return
    if not found:
        return
    primary_path = found[0][1]
    try:
        doc = upstream_lock.load_lock(root, check_files=True, check_blobs=False)
    except upstream_lock.UnsupportedLockVersionError as exc:
        report("UPSTREAM_LOCK_VERSION", "genealogy", primary_path,
               "Upstream lock uses a newer schema version than this Wayslate release", str(exc), "WARN")
        return
    except upstream_lock.UpstreamLockConflictError as exc:
        report("BROKEN_UPSTREAM_LOCK", "genealogy", primary_path,
               "Conflicting duplicate upstream lockfiles", str(exc), "ERROR")
        return
    except (upstream_lock.UpstreamLockError, OSError, ValueError, TypeError, AttributeError, RuntimeError) as exc:
        report("BROKEN_UPSTREAM_LOCK", "genealogy", primary_path,
               "Check revision, ancestry and file digests", str(exc) or "inconsistent upstream lock", "ERROR")
        return
    if doc is not None:
        for dest_rel, reason in upstream_lock.check_blob_drift(root, doc.data):
            report("MANAGED_BLOB_DRIFT", "genealogy", root / dest_rel,
                   "Managed file differs from upstream lock", reason, "WARN")


def _is_connector_candidate(rel_parts, filename):
    """Names reserved for connector manifests. A deeper `connectors/` folder can belong to the application."""
    return filename in CONNECTOR_FILENAMES or (len(rel_parts) == 2 and rel_parts[0] == "connectors")


def check_storage_connectors(root, report):
    """Validate BYO-Storage connector manifests against storage-connector.schema.json."""
    skip_dirs = {".wayslate-state", "contracts"}
    schema = None
    for path in sorted(lint.walk_files(root)):
        if path.suffix != ".json":
            continue
        rel = path.relative_to(root)
        parts = rel.parts
        if any(part in skip_dirs for part in parts):
            continue
        if parts[:3] == ("modules", "skills-learning", "catalog") or parts[:1] == ("catalog",):
            continue
        if parts[:2] == ("tests", "replay_fixtures"):
            continue
        candidate_by_name = _is_connector_candidate(parts, path.name)
        try:
            raw = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            if candidate_by_name:
                report("STORAGE_CONNECTOR_PARSE", "storage", path,
                       "Cannot read storage connector manifest", "unreadable UTF-8", "ERROR")
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            if candidate_by_name:
                report("STORAGE_CONNECTOR_PARSE", "storage", path,
                       "Invalid JSON in storage connector manifest", str(exc.msg), "ERROR")
            continue
        is_declared = isinstance(data, dict) and (
            data.get("schema_version") == "wayslate-storage-connector/v1"
            or ("connector_id" in data and len(parts) >= 2 and parts[-2] == "connectors"))
        if not candidate_by_name and not is_declared:
            continue
        if schema is None:
            try:
                schema = storage_connector.load_schema()
            except (OSError, json.JSONDecodeError):
                report("STORAGE_CONNECTOR_UNVERIFIED", "storage", path,
                       "Storage connector schema unavailable", "storage-connector.schema.json", "WARN")
                return
        for secret_hit in storage_connector.detect_inline_secrets(data):
            report("STORAGE_CONNECTOR_SECRET", "storage", path,
                   "Inline secret detected in storage connector manifest", secret_hit, "ERROR")
        for err in storage_connector.validate_schema(data, schema):
            report("STORAGE_CONNECTOR_INVALID", "storage", path,
                   "Storage connector manifest violates schema", err, "ERROR")


def _git_readonly(root, *args, strip=True):
    try:
        proc = subprocess.run(
            ["git", "--no-optional-locks", "-c", "gc.auto=0", "--literal-pathspecs", "-C", str(root), *args],
            capture_output=True, encoding="utf-8", errors="replace", check=False, env=lint.clean_git_env(),
        )
    except FileNotFoundError:
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() if strip else proc.stdout


def check_team_state(root, report):
    """Read-only diagnostics for multi-user cooperative repos with .git/wayslate-team.toml."""
    if not (root / ".git").exists():
        return
    raw_git_dir = _git_readonly(root, "rev-parse", "--git-dir")
    if not raw_git_dir:
        return
    git_dir = Path(raw_git_dir)
    if not git_dir.is_absolute():
        git_dir = (root / git_dir).resolve()
    raw_common = _git_readonly(root, "rev-parse", "--git-common-dir")
    git_common = Path(raw_common) if raw_common else git_dir
    if not git_common.is_absolute():
        git_common = (root / git_common).resolve()

    config_path = git_dir / "wayslate-team.toml"
    if not config_path.is_file():
        config_path = git_common / "wayslate-team.toml"
    if not config_path.is_file():
        return

    config_rel = Path(".git/wayslate-team.toml")
    try:
        config = tomllib.loads(config_path.read_text(encoding="utf-8-sig"))
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError, RecursionError) as exc:
        report("TEAM_CONFIG_INVALID", "team", root / config_rel,
               "Invalid team configuration TOML", str(exc), "ERROR")
        return

    branch_prefix = config.get("branch_prefix")
    target_branch = config.get("target_branch")
    remote = config.get("remote")
    if not all(isinstance(v, str) and v.strip() for v in (branch_prefix, target_branch, remote)):
        report("TEAM_CONFIG_INVALID", "team", root / config_rel,
               "Team configuration requires branch_prefix, target_branch, and remote",
               "missing required keys", "ERROR")
        return

    custom_hooks = _git_readonly(root, "config", "--get", "core.hooksPath")
    if custom_hooks:
        hooks_dir = Path(custom_hooks)
        if not hooks_dir.is_absolute():
            hooks_dir = (root / hooks_dir).resolve()
    else:
        hooks_dir = git_common / "hooks"

    for hook_name in TEAM_HOOKS:
        hook_file = hooks_dir / hook_name
        ok = False
        if hook_file.is_file() and not hook_file.is_symlink():
            try:
                content = hook_file.read_text(encoding="utf-8", errors="replace")
                executable = os.name == "nt" or os.access(hook_file, os.X_OK)
                ok = executable and TEAM_HOOK_MARKER in content
            except OSError:
                ok = False
        if not ok:
            report("TEAM_HOOK_MISSING", "team", root / ".git" / "hooks" / hook_name,
                   "Cooperative team hook is missing or not installed by Wayslate", hook_name, "WARN")

    branch = _git_readonly(root, "symbolic-ref", "--short", "HEAD")
    if branch is None:
        report("TEAM_BRANCH_DETACHED", "team", root / config_rel,
               "Detached HEAD in cooperative team repository", f"expected {branch_prefix}*", "WARN")
    elif branch == target_branch or not branch.startswith(branch_prefix):
        report("TEAM_BRANCH_MISMATCH", "team", root / config_rel,
               "Active branch does not match contributor prefix",
               f"{branch} (expected {branch_prefix}*)", "WARN")

    wt_out = _git_readonly(root, "worktree", "list", "--porcelain")
    if wt_out:
        worktrees = []
        current_wt = {}
        for line in wt_out.splitlines():
            if not line.strip():
                if current_wt:
                    worktrees.append(current_wt)
                    current_wt = {}
                continue
            if line.startswith("worktree "):
                current_wt["path"] = line[len("worktree "):].strip()
            elif line.startswith("prunable"):
                current_wt["prunable"] = True
        if current_wt:
            worktrees.append(current_wt)
        if len(worktrees) > 1:
            for extra in worktrees[1:]:
                wt_name = Path(extra.get("path", "")).name or "worktree"
                suffix = " (prunable)" if extra.get("prunable") else ""
                report("TEAM_EXTRA_WORKTREE", "team", root / config_rel,
                       "Extra Git worktree detected in single-checkout team repository",
                       f"{wt_name}{suffix}", "WARN")


def check_rule_copies(home_dir, report):
    """Find copies of the person's rules that no longer say what the rules say."""
    try:
        if __package__:
            from .wayslate import rule_copies
        else:
            from wayslate import rule_copies
    except ImportError:
        return  # check_providers says that the package is unavailable
    try:
        late = [(name, state) for name, _, state in rule_copies.files(home_dir) if state in rule_copies.BEHIND]
        old = [name for name, _, is_old in rule_copies.pasted(home_dir) if is_old]
    except (OSError, ValueError) as exc:
        report("RULE_COPIES_UNVERIFIED", "home", "home/.wayslate-state", "Cannot check the copies of your rules", str(exc), "WARN")
        return
    for name, state in late:
        report("RULE_COPY_BEHIND", "home", f"copy/{Path(name).name}",
               "An AI client reads an older copy of your rules. Run `wayslate sync --rules`", f"{state}: {name}", "WARN")
    for name in old:
        report("RULE_COPY_PASTED_OLD", "home", f"pasted/{name}",
               "You pasted an older version of your rules there. See `wayslate rules copies`", name, "WARN")


def check_providers(home_dir, report):
    """Find dangling skill links in the clients that `wayslate sync` manages."""
    try:
        # Imported here because isolated runs ship this file without the wayslate package.
        if __package__:
            from .wayslate import common
        else:
            from wayslate import common
    except ImportError:
        report("PROVIDERS_UNVERIFIED", "home", "home/config/providers.toml",
               "Cannot check provider links", "the wayslate package is unavailable", "WARN")
        return
    try:
        config = tomllib.loads((home_dir / "config" / "providers.toml").read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        config = {}
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError, RecursionError):
        return  # diagnose_home already reports an unreadable configuration
    try:
        configured = common.resolve_providers(home_dir, config.get("providers", {}))
    except ValueError as exc:
        report("HOME_CONFIG_INVALID", "home", "home/config/providers.toml",
               "Invalid providers.toml configuration", str(exc), "ERROR")
        return
    directories = {}
    for name, provider in configured.items():
        if provider.skills_dir is not None:
            directories.setdefault(provider.skills_dir, name)
    if "antigravity" in configured:
        directories.setdefault(common.antigravity_legacy_skills(), "antigravity")
    skills_source = (home_dir / "skills").resolve()
    for skills_dir, provider_name in directories.items():
        if not skills_dir.is_dir():
            continue
        for entry in sorted(skills_dir.iterdir()):
            if not entry.is_symlink() or entry.exists():
                continue
            try:
                raw_target = os.readlink(entry)
                resolved_target = (entry.parent / raw_target).resolve()
            except (OSError, RuntimeError):
                raw_target = "<unreadable>"
                resolved_target = None
            if resolved_target is not None and resolved_target.parent == skills_source:
                report("BROKEN_PROVIDER_SKILL_LINK", "home",
                       f"provider/{provider_name}/{entry.name}",
                       "Dangling skill symlink pointing into Wayslate home",
                       f"{provider_name}: {entry.name} (run wayslate sync)", "WARN")
            else:
                report("BROKEN_PROVIDER_SKILL_LINK", "home",
                       f"provider/{provider_name}/{entry.name}",
                       "Dangling skill symlink in provider directory",
                       f"{provider_name}: {raw_target}", "WARN")


def check_hooks(home_dir, report, workspace=None):
    """Say whether each client file Wayslate edited is connected, and through the portable or the installed command."""
    try:
        entries = json.loads((home_dir / "config" / "hooks-installed.json").read_text(encoding="utf-8"))["entries"]
    except (OSError, ValueError, KeyError, TypeError):
        return
    try:
        if __package__:
            from .wayslate import hooks
        else:
            from wayslate import hooks
    except ImportError:
        return
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict) or entry.get("client") not in hooks.CLIENTS or not isinstance(entry.get("path"), str):
            continue
        try:
            result = hooks.status(entry["client"], Path(entry["path"]), workspace=workspace)
        except (hooks.HookError, OSError):
            result = {"state": "unreadable", "hooks": {}}
        modes = "/".join(sorted({v["mode"] for v in result["hooks"].values()})) or "none"
        others = sorted({v["home"] for v in result["hooks"].values() if "home" in v and Path(v["home"]) != home_dir})
        if result["state"] == "connected" and others:
            gone = "" if Path(others[0]).is_dir() else " It is gone, so the guard refuses every call"
            report("HOOKS_OTHER_HOME", "home", f"home/hooks/{entry['client']}",
                   f"The hooks of this client read another Wayslate home: {others[0]}.{gone}",
                   f"run wayslate hooks install --client {entry['client']} again with the options you used before, and "
                   "--dry-run first", "WARN")
        elif result["state"] == "connected":
            report("HOOKS_CONNECTED", "home", f"home/hooks/{entry['client']}",
                   f"Connected through the {modes} launcher", entry["client"], "INFO")
        elif result["state"] == "installed-but-outdated":
            report("HOOKS_OUTDATED", "home", f"home/hooks/{entry['client']}",
                   "A hook runs where this client gives its text to nobody, so the rules do not reach the model",
                   f"run wayslate hooks install --client {entry['client']} again with the options you used before, and "
                   "--dry-run first", "WARN")
        else:
            report("HOOKS_NOT_CONNECTED", "home", f"home/hooks/{entry['client']}",
                   f"Hooks are {result['state']}; the {modes} launcher may be missing",
                   f"run wayslate hooks status, then wayslate hooks install --client {entry['client']} --dry-run", "WARN")


def check_home_learning(home_dir, report):
    """Report lessons nobody reviewed and edits that block or bypass `wayslate apply`."""
    inbox = home_dir / "learning" / "inbox"
    if inbox.is_dir() and not inbox.is_symlink():
        pending = sum(1 for path in inbox.glob("*.md") if path.is_file() and not path.is_symlink())
        if pending:
            report("HOME_PENDING_LESSONS", "home", "home/learning/inbox",
                   f"{pending} pending {'lesson waits' if pending == 1 else 'lessons wait'} for review",
                   "run the improve skill, or wayslate review list --inbox", "INFO")
    top = _git_readonly(home_dir, "rev-parse", "--show-toplevel")
    if not top or Path(top).resolve() != home_dir:
        return
    status = _git_readonly(home_dir, "-c", "core.fsmonitor=false", "status", "--porcelain", "-z", "--no-renames",
                           "--", *HOME_GOVERNED, strip=False)
    edited = sorted({entry[3:] for entry in (status or "").split("\0") if entry})
    if edited:
        shown = ", ".join(edited[:5]) + (f" and {len(edited) - 5} more" if len(edited) > 5 else "")
        report("HOME_UNCOMMITTED_EDITS", "home", "home",
               "Rules, skills or library.md have uncommitted edits, so wayslate apply may refuse to run. "
               "Review and commit them", shown, "WARN")


def diagnose_home(home_path=None, *, workspace=None):
    """Read-only diagnostics for $WAYSLATE_HOME (rules, config, connectors, index, provider symlinks)."""
    if home_path is None:
        home_path = Path(os.environ.get("WAYSLATE_HOME") or "~/.wayslate").expanduser()
    home_dir = Path(home_path).expanduser().resolve()
    findings = []

    def report_rel(code, category, rel_path, message, evidence, severity="WARN"):
        findings.append(dict(id=code, severity=severity, category=category,
                             path=rel_path, message=message, evidence=evidence))

    def report_path(code, category, path, message, evidence, severity="WARN"):
        try:
            rel = "home/" + path.relative_to(home_dir).as_posix()
        except ValueError:
            rel = "home/" + path.name
        report_rel(code, category, rel, message, evidence, severity)

    if not home_dir.is_dir():
        report_rel("HOME_MISSING", "home", "home", "Wayslate home directory does not exist",
                   "run wayslate init-home", "ERROR")
        return findings

    required_files = (
        ("rules/core.md", "HOME_CORE_RULES_MISSING", "Universal core rules file is missing"),
        ("rules/user.md", "HOME_USER_RULES_MISSING", "User rules file is missing"),
        ("config/humans.toml", "HOME_HUMANS_CONFIG_MISSING", "Human language configuration is missing"),
    )
    for rel_str, code, msg in required_files:
        target = home_dir / rel_str
        if not target.is_file():
            report_rel(code, "home", f"home/{rel_str}", msg, "run wayslate init-home", "WARN")

    humans_file = home_dir / "config" / "humans.toml"
    if humans_file.is_file():
        try:
            humans_data = tomllib.loads(humans_file.read_text(encoding="utf-8-sig"))
            if not isinstance(humans_data, dict):
                raise ValueError("humans.toml must be a TOML table")
            default_cfg = humans_data.get("default")
            if default_cfg is not None:
                if not isinstance(default_cfg, dict) or (
                    "language" in default_cfg and (not isinstance(default_cfg["language"], str) or not default_cfg["language"].strip())
                ):
                    raise ValueError("[default].language must be a non-empty string")
            humans_tbl = humans_data.get("humans")
            if humans_tbl is not None:
                if not isinstance(humans_tbl, dict):
                    raise ValueError("[humans] must be a table")
                identities(humans_tbl)
                for login, entry in humans_tbl.items():
                    if not isinstance(entry, dict):
                        raise ValueError(f"[humans.{login}] must be a table")
                    if "language" in entry and (not isinstance(entry["language"], str) or not entry["language"].strip()):
                        raise ValueError(f"[humans.{login}].language must be a non-empty string")
        except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError, ValueError, RecursionError) as exc:
            report_rel("HOME_HUMANS_CONFIG_INVALID", "home", "home/config/humans.toml",
                       "Invalid humans.toml configuration", str(exc), "ERROR")

    for cfg_name in ("providers.toml", "knowledge.toml", "autonomy.toml", "journal.toml"):
        cfg_file = home_dir / "config" / cfg_name
        if cfg_file.is_file():
            try:
                config = tomllib.loads(cfg_file.read_text(encoding="utf-8-sig"))
            except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError, RecursionError) as exc:  # the last for deep nesting
                report_rel("HOME_CONFIG_INVALID", "home", f"home/config/{cfg_name}",
                           f"Invalid {cfg_name} configuration", str(exc), "ERROR")
                continue
            for problem in embedding_problems(config) if cfg_name == "knowledge.toml" else ():
                report_rel("HOME_EMBEDDINGS_INVALID", "home", f"home/config/{cfg_name}",
                           "Invalid [embeddings] table, so wayslate ask stops", problem, "ERROR")
            for problem in journal_problems(config) if cfg_name == "journal.toml" else ():
                report_rel("HOME_JOURNAL_INVALID", "home", f"home/config/{cfg_name}",
                           "Invalid setting of the work journal, so it is ignored", problem, "ERROR")

    check_storage_connectors(home_dir, report_path)
    check_index(home_dir, report_path)

    check_providers(home_dir, report_rel)
    check_rule_copies(home_dir, report_rel)
    check_hooks(home_dir, report_rel, workspace)
    check_home_learning(home_dir, report_rel)

    return sorted(findings, key=lambda f: (f["path"], f["id"], str(f["evidence"])))


def diagnose(root):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError("repository directory required")
    findings = []

    def report(code, category, path, message, evidence, severity="WARN"):
        findings.append(dict(id=code, severity=severity, category=category,
                             path=path.relative_to(root).as_posix(), message=message, evidence=evidence))

    for check, category in [(lint.check_links, "links"), (lint.check_context_budgets, "budget"),
                            (lint.check_state_structure, "structure"),
                            (lint.check_conflict_markers, "structure"),
                            (lint.check_decisions, "decisions")]:
        for issue in check(root):
            report(issue["code"], category, Path(issue["path"]), issue["message"],
                   check.__name__, issue["level"])

    seen = {}
    current = {}
    superseded = set()

    def register(kind, value, path, table=""):
        if isinstance(value, str) and value.strip():
            key = kind, table, " ".join(value.casefold().split())
            if key in seen:
                report("DUPLICATE_" + kind, "duplicates", path, "Repeated " + kind.lower(),
                       seen[key].relative_to(root).as_posix())
            seen[key] = path

    def inspect(item, path, *, source=False, table=""):
        key = item.get("id")
        register("ID", key, path, table)
        register("RULE", item.get("rule"), path)
        if isinstance(key, str) and (item.get("current") is True or
                                     str(item.get("status")).lower() in ("current", "active")):
            current[key] = path
            if (item.get("superseded_by") or item.get("superseded")
                    or str(item.get("status")).lower() == "superseded"):
                superseded.add(key)
        prior = item.get("supersedes", [])
        if isinstance(prior, str):
            prior = [prior]
        if isinstance(prior, list):
            superseded.update(v for v in prior if isinstance(v, str))
        for field in ("evidence", "evidence_path", "file", "path", "startup", "readme", "context"):
            values = item.get(field, [])
            for value in values if isinstance(values, list) else [values]:
                if not isinstance(value, str) or "://" in value:
                    continue
                if field == "evidence" and not re.search(r"[/\.]", value):
                    continue
                target = path.parent / value.split("#")[0]
                if source and field == "path":
                    if not target.exists():
                        report("SOURCE_MISSING", "links", path, "Registered source unavailable", value)
                    continue
                if not target.resolve().is_relative_to(root) or not target.exists():
                    report("DANGLING_REFERENCE", "links", path, "Missing local reference", value)

    registry = root / "CONTEXT.toml"
    bootstrap = root / "AI_BOOTSTRAP.md"
    # `wayslate start` adds the section when it adopts a portable workspace, which has no registry yet.
    if registry.is_file() and bootstrap.is_file() and TRIGGERS_HEADING not in lint.read(bootstrap):
        report("BOOTSTRAP_TRIGGERS_MISSING", "autonomy", bootstrap,
               "Learning skills will not start on their own here. Copy the Automatic triggers section "
               "from core/AI_BOOTSTRAP.template.md", TRIGGERS_HEADING, "INFO")

    if registry.is_file():
        data, errors = lint.load_registry(root)
        for error in errors:
            report(error["code"], "registry", registry, error["message"], "TOML", "ERROR")
        sources = data.get("sources", []) if data else []
        source_ids = {id(s) for s in sources} if isinstance(sources, list) else set()
        # A project, its source and its specialist may share an ID, because each is looked up in its own table.
        tables = {id(item): name for name in ("projects", "sources", "specialists") for item in records((data or {}).get(name))}
        for item in records(data):
            inspect(item, registry, source=id(item) in source_ids, table=tables.get(id(item), ""))
            if isinstance(item.get("rules"), list):
                for rule in item["rules"]:
                    register("RULE", rule, registry)
            if isinstance(item.get("routes"), dict):
                inspect({"file": list(item["routes"].values())}, registry)

    for path in sorted(lint.iter_text_files(root)):
        if path.suffix != ".md":
            continue
        rel_parts = path.relative_to(root).parts
        if rel_parts[:3] == ("modules", "skills-learning", "catalog") or rel_parts[:1] == ("catalog",):
            continue
        text = lint.read(path)
        if rel_parts[:2] in (("learning", "inbox"), ("learning", "applied")):
            body = text.partition("\n---\n")[2] if text.startswith("---\n") else text
            register("LEARNING", body, path)
        item = {}
        fenced = False
        for line in text.splitlines():
            if line.lstrip().startswith(("```", "~~~")):
                fenced = not fenced
            if fenced:
                continue
            if line.startswith("#") and item:
                inspect(item, path)
                item = {}
            label = re.match(r"^#+\s+((?:RULE|FACT|ID|R|F)-[a-z0-9_-]+)\b", line, re.I)
            if label:
                item["id"] = label.group(1)
            match = re.match(r"^(?:#+\s+)?(id|rule|status|superseded_by|supersedes|evidence|file):\s*(.+)", line, re.I)
            if match:
                field, value = match.groups()
                if field.lower() in item:
                    inspect(item, path)
                    item = {}
                item[field.lower()] = value.strip(" `")
        inspect(item, path)

    for key in sorted(current.keys() & superseded):
        report("SUPERSEDED_CURRENT", "freshness", current[key], "Superseded fact remains current", key)
    check_index(root, report)
    check_lock(root, report)
    check_storage_connectors(root, report)
    check_team_state(root, report)
    if profile_fit is not None:
        findings.extend(profile_fit.assess(root))
    for path in sorted(lint.walk_files(root / "tools")):
        if path.suffix not in (".py", ".sh", ".ps1", ""):
            continue
        raw = path.read_bytes()
        if b"\r\n" in raw:
            report("CRLF", "portability", path, "Use LF line endings", "CRLF")
        if path.suffix == ".py":
            try:
                for line in encoding_gaps(raw):
                    report("MISSING_UTF8", "portability", path, "Specify UTF-8 for text I/O", line)
            except (UnicodeError, SyntaxError):
                report("TOOL_PARSE", "portability", path, "Cannot parse tool", "Python syntax")
    return sorted(findings, key=lambda f: (f["path"], f["id"], str(f["evidence"])))


def connection_summary(root, home_dir, findings):
    """Separate files on disk, the running distribution and registered hook launchers."""
    copied = any((root / name).is_file() for name in
                 ("framework/core/CORE_RULES.md", "framework/wayslate.pyz", "wayslate.pyz"))
    if home_dir is None and not copied:
        return None
    archive = getattr(globals().get("__loader__"), "archive", None)
    portable = bool(archive and zipfile.is_zipfile(archive))
    package = getattr(sys.modules.get("wayslate"), "__file__", "") or ""
    installed = bool({"site-packages", "dist-packages"} & set(Path(package).parts))
    runtime = "portable" if portable else "installed" if installed else "source"
    if home_dir is None:
        # Never open personal client configurations without --home.
        home = Path(os.environ.get("WAYSLATE_HOME") or "~/.wayslate").expanduser()
        connected = None if (home / "config/hooks-installed.json").exists() else False
    else:
        connected = any(item["id"] == "HOOKS_CONNECTED" for item in findings)
    launcher = "python3 wayslate.pyz" if portable else "wayslate"
    return {
        "copied": copied,
        "runtime": runtime,
        "connected": connected,
        "next": (f"{launcher} doctor --home" if connected is None else
                 "" if connected else f"{launcher} hooks install --client CLIENT --dry-run"),
    }


def configure(parser):
    parser.add_argument("repo", type=Path, nargs="?", default=Path.cwd())
    parser.add_argument("--home", action="store_true",
                        help="also diagnose $WAYSLATE_HOME health, configs, connectors, and provider skill symlinks")
    parser.add_argument("--home-dir", type=Path, default=None,
                        help="explicit Wayslate home directory to diagnose (implies --home)")
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(run=run)


def run(args, out=None):
    extra_findings = []
    try:
        target_repo = workspace_root(args.repo)
        if problem := missing_companion(args.repo):
            extra_findings.append({
                "severity": "WARN",
                "id": "COMPANION_MISSING",
                "category": "home",
                "path": "home/.wayslate-state/companions.toml",
                "message": "The context folder of this repository is gone, so the tool guard refuses all but reads",
                "evidence": problem,
            })
    except (OSError, ValueError, tomllib.TOMLDecodeError, RecursionError) as exc:
        target_repo = args.repo.expanduser().resolve()
        extra_findings.append({
            "severity": "ERROR",
            "id": "COMPANION_CONFIG_INVALID",
            "category": "home",
            "path": "home/.wayslate-state/companions.toml",
            "message": str(exc),
            "evidence": "companion resolution failed; fell back to requested repo",
        })
    findings = extra_findings + diagnose(target_repo)
    check_home = getattr(args, "home", False) or getattr(args, "home_dir", None) is not None
    home_dir = None
    if check_home:
        home_dir = (args.home_dir or Path(os.environ.get("WAYSLATE_HOME") or "~/.wayslate")).expanduser().resolve()
        findings = sorted(findings + diagnose_home(home_dir, workspace=target_repo),
                          key=lambda f: (f["path"], f["id"], str(f["evidence"])))
    connection = connection_summary(target_repo, home_dir, findings)
    if args.json:
        payload = {"findings": findings}
        if connection is not None:
            payload["connection"] = connection
        if home_dir is not None:
            payload["home"] = str(home_dir)
        print(json.dumps(payload), file=out)
    else:
        if connection is not None:
            label = {None: "not checked", False: "no", True: "yes"}
            print(f"Kit copied: {label[connection['copied']]} | Runtime: {connection['runtime']} | "
                  f"Connected: {label[connection['connected']]}", file=out)
            if connection["next"]:
                print(f"Next: {connection['next']}", file=out)
        for item in findings:
            print("{severity} {id} {path} {message} ({evidence})".format(**item), file=out)
        print(len(findings), "findings", file=out)
    return int(any(f["severity"] == "ERROR" for f in findings))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    configure(parser)
    raise SystemExit(run(parser.parse_args()))
