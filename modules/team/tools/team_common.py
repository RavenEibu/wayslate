"""Shared configuration, Git inspection and local state helpers."""

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import tomllib
from urllib.parse import urlsplit


class Blocked(ValueError):
    """An unmet prerequisite for the next action."""


LOGIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
OID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
# What shows that an AI agent started this process. The same names as in tools/wayslate/hook_clients.py, which this module
# cannot import, because teams copy it into other repositories. A test keeps both lists equal.
AGENT_ENV = {"WAYSLATE_AGENT_SESSION", "CLAUDECODE", "GEMINI_CLI", "PI_CODING_AGENT", "T3CODE_THREAD_ID"}
AGENT_PREFIXES = ("CLAUDE_CODE_", "CODEX_", "ANTIGRAVITY_", "T3CODE_")
NOT_A_SESSION = {"CODEX_HOME", "ANTIGRAVITY_CLI_ALIAS", *(f"CLAUDE_CODE_{name}" for name in (
    "USE_BEDROCK", "USE_VERTEX", "USE_FOUNDRY", "API_KEY_HELPER_TTL_MS", "DISABLE_NONESSENTIAL_TRAFFIC",
    "DISABLE_TERMINAL_TITLE", "EFFORT_LEVEL", "ENABLE_TELEMETRY", "GIT_BASH_PATH", "MAX_OUTPUT_TOKENS", "OAUTH_TOKEN",
    "SHELL", "SUBAGENT_MODEL"))}


def in_agent_session(environ=None):
    environ = os.environ if environ is None else environ
    return any(name in AGENT_ENV or (name.startswith(AGENT_PREFIXES) and name not in NOT_A_SESSION) for name in environ)


def git(root, *args, allowed=(0,)):
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *args], capture_output=True, text=True,
            encoding="utf-8", errors="surrogateescape", timeout=20, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Blocked("Git is unavailable.") from exc
    if result.returncode not in allowed:
        raise Blocked(f"Git inspection failed ({args[0]}).")
    return result.stdout


def valid_path(value):
    return (
        isinstance(value, str)
        and not any(char in value for char in "\\:\0")
        and not any(ord(char) < 32 or ord(char) == 127 for char in value)
        and all(part and part == part.rstrip(" .") and part.casefold() != ".git"
                for part in value.split("/"))
    )


def under(path, prefix):
    path, prefix = path.casefold(), prefix.casefold()
    return path == prefix or path.startswith(prefix + "/")


def local_path(root, relative):
    """Refuse symlinks along every component of a checkout-relative path."""
    if not valid_path(relative):
        raise Blocked("Expected a repository-relative path.")
    path = root
    for part in relative.split("/"):
        path = path / part
        if path.is_symlink():
            raise Blocked("A checkout path traverses a symlink.")
    return path


def git_dir(root):
    path = git(root, "rev-parse", "--absolute-git-dir").removesuffix("\n")
    return Path(path).resolve(strict=True)


@dataclass(frozen=True)
class Config:
    branch_prefix: str
    target_branch: str
    remote: str
    fetch_url: str
    push_url: str
    provider: str
    api_url: str
    repository: str
    token_env: str
    reviewers: tuple
    protected_paths: tuple
    governance_paths: tuple
    writable_paths: tuple
    receipt_dir: str
    task_root: str
    task_status_file: str
    own_task_paths: tuple = ()

    def own_branch(self, login):
        if not isinstance(login, str) or not LOGIN.fullmatch(login):
            raise Blocked("Provider login is invalid.")
        branch = self.branch_prefix + login
        if branch == self.target_branch:
            raise Blocked("The contributor branch overlaps the integration branch.")
        return branch


def load_config(root, path=None):
    path = path or git_dir(root) / "wayslate-team.toml"
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    list_keys = ("reviewers", "protected_paths", "governance_paths", "writable_paths", "own_task_paths")
    for key, value in data.items():
        if key in list_keys:
            if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
                raise Blocked(f"Configuration requires a string array for {key}.")
            data[key] = tuple(value)
        elif not isinstance(value, str) or not value or value.strip() != value:
            raise Blocked(f"Configuration requires a nonempty string for {key}.")
    try:
        config = Config(**data)
    except TypeError as exc:
        raise Blocked("Configuration keys must match config.example.toml.") from exc
    prefix = config.branch_prefix
    if (not prefix.endswith("/") or prefix.startswith("-")
            or config.target_branch.startswith("-") or config.target_branch.startswith(prefix)):
        raise Blocked("The branch prefix and integration branch must be distinct.")
    for branch in (prefix + "example", config.target_branch):
        git(root, "check-ref-format", "refs/heads/" + branch)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", config.remote):
        raise Blocked("Invalid Git remote name.")
    if config.provider not in ("github", "gitlab"):
        raise Blocked("Configure a GitHub or GitLab provider.")
    url = urlsplit(config.api_url)
    if (url.scheme != "https" or not url.hostname or url.username is not None
            or url.password is not None or url.query or url.fragment
            or any(char.isspace() or char == "\\" for char in config.api_url)):
        raise Blocked("Use an HTTPS API URL without credentials, query or fragment.")
    parts = config.repository.split("/")
    if (len(parts) < 2 or (config.provider == "github" and len(parts) != 2)
            or not all(LOGIN.fullmatch(part) and part not in {".", ".."} for part in parts)):
        raise Blocked("Configure the full provider repository path.")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", config.token_env):
        raise Blocked("Invalid token environment variable name.")
    if not config.reviewers or not all(LOGIN.fullmatch(login) for login in config.reviewers):
        raise Blocked("Configure at least one designated reviewer login.")
    paths = (*config.protected_paths, *config.governance_paths, *config.writable_paths, *config.own_task_paths,
             config.receipt_dir, config.task_root, config.task_status_file)
    if not all(valid_path(path) for path in paths):
        raise Blocked("Policy paths must be literal repository-relative paths.")
    if any(under(config.receipt_dir, path) or under(path, config.receipt_dir)
           for path in (*config.protected_paths, *config.governance_paths)):
        raise Blocked("The receipt directory overlaps a protected or governance path.")
    for own in config.own_task_paths:
        # Self-service paths must be writable and can never reach protected or governance ones.
        if (not any(under(own, path) for path in config.writable_paths)
                or any(under(own, path) or under(path, own)
                       for path in (*config.protected_paths, *config.governance_paths))):
            raise Blocked("Own-task paths must sit inside writable paths and outside protected or governance paths.")
    return config


def argument_parser(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--config", type=Path, help="Trusted TOML file; defaults to Git metadata.")
    return parser


def report(operation):
    try:
        result = operation()
    except (ValueError, OSError, RuntimeError) as exc:
        print(json.dumps({"decision": "DENY", "reason": str(exc)}))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 2 if result.get("decision") == "DENY" else 0


def read_json(raw):
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise Blocked("JSON contains a duplicate key.")
            result[key] = value
        return result

    def invalid_constant(_):
        raise Blocked("JSON contains a non-finite value.")

    return json.loads(raw, object_pairs_hook=unique_pairs, parse_constant=invalid_constant)


def canonical(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n").encode()


def atomic_write(path, data):
    fd, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


@contextmanager
def state_lock(path):
    try:
        with path.open("x"):
            pass
    except FileExistsError as exc:
        raise Blocked("State is locked. Verify the owning operation has stopped before recovery.") from exc
    try:
        yield
    finally:
        path.unlink()
