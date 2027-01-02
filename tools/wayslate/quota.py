"""Adaptive multi-agent quota-aware routing (session 5h & weekly 7d windows).

Provider-neutral and cross-platform (Linux, macOS, Windows; stdlib only).
Configuration lives in `$WAYSLATE_HOME/config/quota.toml` (never `config/providers.toml`,
which configures installed AI clients). Ephemeral runtime state lives outside Git in
`$WAYSLATE_HOME/.wayslate-state/quota/`.

Signal tiers (strictly documented, sanctioned sources; never reads credentials):
  Tier 1a: optional `t3 usage limits --log-level none` when `t3_instance_id` is configured
           (account emails and non-allowlisted fields are discarded immediately on parse)
  Tier 1b: optional `<usage_cmd> usage --json` outside T3 (`T3CODE_THREAD_ID` absent)
  Tier 2:  local sliding-window ledger (alone, or on top of the last reading), reservations, and cooldowns
  Tier 3:  manual snapshot calibration (`wayslate quota set`)
"""
from __future__ import annotations

import argparse
import contextlib
import errno
import json
import math
import os
import re
import secrets
import stat
import subprocess
import sys
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from modules.knowledge.secrets import has_secret

from . import common

TYPES = (
    "mechanical",
    "explore",
    "multimodal-web",
    "impl-scoped",
    "debug",
    "impl-broad",
    "design-risk",
    "review",
)
SIZES = ("xs", "small", "medium", "large", "xl")
EFFORTS = ("low", "medium", "high", "xhigh")
EFFORT_OPTION_KEYS = ("effort", "reasoningEffort", "thought_level", "reasoning_effort")
BUCKETS = ("default", "3p")

PROVIDER_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,30}$")
INSTANCE_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,30}:[a-z0-9][a-z0-9._-]{0,30}$")
WINDOW_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
LOCAL_CMD_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,31}$")
REL_DUR_RE = re.compile(r"^\+(?:(\d+)d)?(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?$", re.I)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

POOLS = frozenset({"primary", "shared", "overflow", "dedicated"})
TIERS = frozenset({"default", "fallback", "escalate"})
TOP_KEYS = frozenset({"schema", "defaults", "weights", "effort_multipliers", "instances", "task_routing"})
DEFAULT_KEYS = frozenset({
    "stale_after_mins", "reservation_ttl_mins", "soft_5h_pct", "hard_5h_pct",
    "soft_7d_pct", "hard_7d_pct", "expiring_soon_hours", "pacing_guard",
    "ledger_5h_capacity_units", "ledger_7d_capacity_units",
})
WEIGHT_KEYS = frozenset(SIZES)
EFFORT_KEYS = frozenset(EFFORTS)
INSTANCE_KEYS = frozenset({
    "provider", "t3_instance_id", "local_cmd", "usage_cmd", "owner", "pool",
    "priority", "enabled", "stale_after_mins", "reservation_ttl_mins",
    "soft_5h_pct", "hard_5h_pct", "soft_7d_pct", "hard_7d_pct",
    "ledger_5h_capacity_units", "ledger_7d_capacity_units",
    "windows", "t3_windows", "t3_windows_3p", "models",
})
CANDIDATE_KEYS = frozenset({
    "provider", "model", "options", "high_risk_options",
    "effort_key", "effort_map", "cost_multiplier", "tier", "bucket",
})

BUILTIN_DEFAULTS: dict[str, Any] = {
    "stale_after_mins": 30.0,
    "reservation_ttl_mins": 20.0,
    "soft_5h_pct": 65.0,
    "hard_5h_pct": 85.0,
    "soft_7d_pct": 85.0,
    "hard_7d_pct": 95.0,
    "expiring_soon_hours": 36.0,
    "pacing_guard": True,
    "ledger_5h_capacity_units": 100.0,
    "ledger_7d_capacity_units": 600.0,
}

BUILTIN_WEIGHTS: dict[str, float] = {
    "xs": 1.0,
    "small": 2.5,
    "medium": 5.0,
    "large": 10.0,
    "xl": 18.0,
}

BUILTIN_EFFORT_MULTIPLIERS: dict[str, float] = {
    "low": 0.65,
    "medium": 1.0,
    "high": 1.35,
    "xhigh": 1.75,
}

SCHEMA_ID = "wayslate-quota/v1"


class QuotaError(ValueError):
    """Typed operational error with explicit CLI exit code (never calls sys.exit)."""

    def __init__(self, message: str, code: int = 1) -> None:
        super().__init__(message)
        self.code = code


def contains_sensitive(value: str | None) -> str | None:
    if not value:
        return None
    if has_secret(value):
        return "secret"
    if EMAIL_RE.search(value):
        return "email"
    return None


def check_sensitive_words(words: list[str] | tuple[str, ...]) -> str | None:
    """Inspect raw CLI arguments before argparse can echo invalid values."""
    for word in words:
        kind = contains_sensitive(word)
        if kind == "secret":
            return "REJECTED: input appears to contain a secret value (value omitted)."
        if kind == "email":
            return "REJECTED: input appears to contain an email address (value omitted)."
    return None


def reject_sensitive(*values: str | None) -> None:
    for v in values:
        kind = contains_sensitive(v)
        if kind == "secret":
            raise QuotaError("REJECTED: input appears to contain a secret value (value omitted).", code=3)
        if kind == "email":
            raise QuotaError("REJECTED: input appears to contain an email address (value omitted).", code=3)


def utc_now() -> datetime:
    override = os.environ.get("WAYSLATE_QUOTA_NOW")
    if override:
        return parse_iso(override)
    return datetime.now(timezone.utc)


def fmt_iso(dt: datetime | None, *, precise: bool = False) -> str | None:
    if dt is None:
        return None
    dt_utc = dt.astimezone(timezone.utc)
    if precise:
        return dt_utc.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    return dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(raw: str, *, zone_required: bool = False) -> datetime:
    if not isinstance(raw, str):
        raise ValueError("timestamp must be a string")
    s = raw.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is not None:
            return dt.astimezone(timezone.utc)
    except (ValueError, OverflowError, TypeError) as exc:
        raise ValueError("invalid ISO timestamp") from exc
    if zone_required:
        raise ValueError("a time needs its zone, like 2026-01-31T14:00-03:00 or 2026-01-31T17:00Z. Or say how long from now, like +2h30m")
    return dt.replace(tzinfo=timezone.utc)


def parse_timestamp_or_rel(raw: str, now: datetime) -> datetime:
    m = REL_DUR_RE.fullmatch(raw.strip())
    if m and any(m.groups()):
        try:
            days, hours, mins, secs = (int(g or 0) for g in m.groups())
            delta = timedelta(days=days, hours=hours, minutes=mins, seconds=secs)
            if delta.total_seconds() <= 0:
                raise ValueError("relative duration must be positive")
            return now + delta
        except OverflowError as exc:
            raise ValueError("relative duration out of range") from exc
    return parse_iso(raw, zone_required=True)


def in_t3_runtime() -> bool:
    return "T3CODE_THREAD_ID" in os.environ


def walk_strings(obj: Any, prefix: str = "") -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    if isinstance(obj, str):
        found.append((prefix, obj))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            ks = str(k)
            p = f"{prefix}.{ks}" if prefix else ks
            found.append((p + " (key)", ks))
            found.extend(walk_strings(v, p))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            found.extend(walk_strings(item, f"{prefix}[{idx}]"))
    return found


def _require_finite_num(
    val: Any,
    label: str,
    *,
    min_val: float | None = None,
    max_val: float | None = None,
    strictly_positive: bool = False,
) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise QuotaError(f"invalid config value for {label}: expected number")
    try:
        f = float(val)
    except (OverflowError, ValueError) as exc:
        raise QuotaError(f"invalid config value for {label}: out of float range") from exc
    if not math.isfinite(f):
        raise QuotaError(f"invalid config value for {label}: must be finite")
    if strictly_positive and f <= 0:
        raise QuotaError(f"invalid config value for {label}: must be > 0")
    if min_val is not None and f < min_val:
        raise QuotaError(f"invalid config value for {label}: must be >= {min_val}")
    if max_val is not None and f > max_val:
        raise QuotaError(f"invalid config value for {label}: must be <= {max_val}")
    return f


def _parse_probe_pct(val: Any) -> float | None:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    try:
        f = float(val)
    except (OverflowError, ValueError):
        return None
    if not math.isfinite(f):
        return None
    return max(0.0, min(100.0, f))


def _parse_probe_nonneg_int(val: Any) -> int | None:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    try:
        f = float(val)
    except (OverflowError, ValueError):
        return None
    if not math.isfinite(f) or f < 0 or f > 1_000_000_000:
        return None
    return int(f)


def validate_instance_syntax(name: str) -> str:
    if not isinstance(name, str) or not INSTANCE_RE.fullmatch(name) or ".." in name:
        if isinstance(name, str) and contains_sensitive(name):
            raise QuotaError("invalid instance identifier (sensitive value omitted)", code=3)
        raise QuotaError(f"invalid instance identifier: {name!r} (expected provider:label)")
    return name


def validate_provider_syntax(name: str) -> str:
    if not isinstance(name, str) or not PROVIDER_RE.fullmatch(name) or ".." in name:
        if isinstance(name, str) and contains_sensitive(name):
            raise QuotaError("invalid provider identifier (sensitive value omitted)", code=3)
        raise QuotaError(f"invalid provider identifier: {name!r}")
    return name


def resolve_config_path(explicit: str | Path | None = None) -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    env_cfg = os.environ.get("WAYSLATE_QUOTA_CONFIG")
    if env_cfg:
        return Path(env_cfg).expanduser().resolve()
    return common.home() / "config" / "quota.toml"


def resolve_state_dir(*, create: bool = True) -> Path:
    env_dir = os.environ.get("WAYSLATE_QUOTA_STATE_DIR")
    p = Path(env_dir).expanduser() if env_dir else (common.home() / ".wayslate-state" / "quota")
    if common.is_link(p):
        raise QuotaError(f"ABORT: state directory is a symlink or junction: {p}")
    if create:
        p.mkdir(parents=True, exist_ok=True)
        if os.name != "nt":
            with contextlib.suppress(PermissionError):
                os.chmod(p, 0o700)
    return p


def _validate_thresholds(tbl: dict[str, Any], prefix: str, defaults: dict[str, Any]) -> None:
    s5 = tbl.get("soft_5h_pct", defaults.get("soft_5h_pct"))
    h5 = tbl.get("hard_5h_pct", defaults.get("hard_5h_pct"))
    s7 = tbl.get("soft_7d_pct", defaults.get("soft_7d_pct"))
    h7 = tbl.get("hard_7d_pct", defaults.get("hard_7d_pct"))
    if s5 is not None:
        s5 = _require_finite_num(s5, f"{prefix}.soft_5h_pct", min_val=0.0, max_val=100.0)
    if h5 is not None:
        h5 = _require_finite_num(h5, f"{prefix}.hard_5h_pct", min_val=0.0, max_val=100.0)
    if s5 is not None and h5 is not None and s5 > h5:
        raise QuotaError(f"invalid config: {prefix}.soft_5h_pct > hard_5h_pct")
    if s7 is not None:
        s7 = _require_finite_num(s7, f"{prefix}.soft_7d_pct", min_val=0.0, max_val=100.0)
    if h7 is not None:
        h7 = _require_finite_num(h7, f"{prefix}.hard_7d_pct", min_val=0.0, max_val=100.0)
    if s7 is not None and h7 is not None and s7 > h7:
        raise QuotaError(f"invalid config: {prefix}.soft_7d_pct > hard_7d_pct")

    for pos_key in (
        "stale_after_mins",
        "reservation_ttl_mins",
        "expiring_soon_hours",
        "ledger_5h_capacity_units",
        "ledger_7d_capacity_units",
    ):
        if pos_key in tbl:
            _require_finite_num(tbl[pos_key], f"{prefix}.{pos_key}", strictly_positive=True)


def load_config(path: Path, *, check_email: bool = True) -> dict[str, Any]:
    if not path.is_file():
        raise QuotaError(
            f"quota config not found: {path}. Create it following contracts/quota.schema.json "
            "(see `wayslate help quota` or docs/cli.md)."
        )
    raw = path.read_bytes().decode("utf-8-sig")
    if has_secret(raw):
        raise QuotaError(f"REJECTED: {path.name} appears to contain a secret value.", code=3)
    if check_email and EMAIL_RE.search(raw):
        raise QuotaError(f"REJECTED: {path.name} appears to contain an email address.", code=3)
    try:
        cfg = tomllib.loads(raw)
    except (tomllib.TOMLDecodeError, RecursionError) as exc:
        raise QuotaError(f"invalid TOML in {path.name}: {exc}") from exc

    for _, text in walk_strings(cfg):
        kind = contains_sensitive(text)
        if kind == "secret":
            raise QuotaError(f"REJECTED: decoded config in {path.name} matched a secret pattern (omitted).", code=3)
        if check_email and kind == "email":
            raise QuotaError(f"REJECTED: decoded config in {path.name} contains an email address (omitted).", code=3)

    if cfg.get("schema") != SCHEMA_ID:
        raise QuotaError(f"missing or unsupported schema in {path.name} (expected schema = {SCHEMA_ID!r})")
    unknown_top = set(cfg) - TOP_KEYS
    if unknown_top:
        raise QuotaError(f"{path.name}: unknown top-level key(s): {', '.join(sorted(unknown_top))}")

    defaults = cfg.get("defaults", {})
    if not isinstance(defaults, dict):
        raise QuotaError(f"{path.name}: [defaults] must be a table")
    unknown_def = set(defaults) - DEFAULT_KEYS
    if unknown_def:
        raise QuotaError(f"{path.name}: unknown key(s) in [defaults]: {', '.join(sorted(unknown_def))}")
    if "pacing_guard" in defaults and not isinstance(defaults["pacing_guard"], bool):
        raise QuotaError(f"{path.name}: defaults.pacing_guard must be a boolean")
    _validate_thresholds(defaults, "defaults", BUILTIN_DEFAULTS)
    eff_defaults = {**BUILTIN_DEFAULTS, **defaults}

    weights = cfg.get("weights", {})
    if not isinstance(weights, dict):
        raise QuotaError(f"{path.name}: [weights] must be a table")
    unknown_w = set(weights) - WEIGHT_KEYS
    if unknown_w:
        raise QuotaError(f"{path.name}: unknown key(s) in [weights]: {', '.join(sorted(unknown_w))}")
    for wk, wv in weights.items():
        _require_finite_num(wv, f"weights.{wk}", strictly_positive=True, max_val=100.0)

    effort_mults = cfg.get("effort_multipliers", {})
    if not isinstance(effort_mults, dict):
        raise QuotaError(f"{path.name}: [effort_multipliers] must be a table")
    unknown_e = set(effort_mults) - EFFORT_KEYS
    if unknown_e:
        raise QuotaError(f"{path.name}: unknown key(s) in [effort_multipliers]: {', '.join(sorted(unknown_e))}")
    for ek, ev in effort_mults.items():
        _require_finite_num(ev, f"effort_multipliers.{ek}", strictly_positive=True, max_val=10.0)

    instances = cfg.get("instances")
    if not isinstance(instances, dict) or not instances:
        raise QuotaError(f"{path.name}: missing [instances.*] entries")
    for name, icfg in instances.items():
        validate_instance_syntax(name)
        if not isinstance(icfg, dict) or "provider" not in icfg:
            raise QuotaError(f"{path.name}: invalid instance table {name!r}")
        unknown_i = set(icfg) - INSTANCE_KEYS
        if unknown_i:
            raise QuotaError(f"{path.name}: unknown key(s) in instances.{name}: {', '.join(sorted(unknown_i))}")
        validate_provider_syntax(icfg["provider"])
        if "enabled" in icfg and not isinstance(icfg["enabled"], bool):
            raise QuotaError(f"{path.name}: instances.{name}.enabled must be a boolean")
        if "pool" in icfg and (not isinstance(icfg["pool"], str) or icfg["pool"] not in POOLS):
            raise QuotaError(f"{path.name}: instances.{name}.pool must be one of {sorted(POOLS)}")
        if "owner" in icfg and (not isinstance(icfg["owner"], str) or not icfg["owner"].strip() or len(icfg["owner"]) > 32):
            raise QuotaError(f"{path.name}: invalid owner for {name!r}")
        if "t3_instance_id" in icfg and (not isinstance(icfg["t3_instance_id"], str) or not icfg["t3_instance_id"].strip() or len(icfg["t3_instance_id"]) > 64):
            raise QuotaError(f"{path.name}: invalid t3_instance_id for {name!r}")
        _validate_thresholds(icfg, f"instances.{name}", eff_defaults)
        if "priority" in icfg:
            p_val = icfg["priority"]
            if isinstance(p_val, bool) or not isinstance(p_val, int) or p_val < -1000 or p_val > 1000:
                raise QuotaError(f"{path.name}: instances.{name}.priority must be an integer in [-1000, 1000]")
        if "windows" in icfg:
            win = icfg["windows"]
            if not isinstance(win, dict) or set(win) - {"session_mins", "weekly_mins"}:
                raise QuotaError(f"{path.name}: invalid windows table for {name!r}")
            for wk in ("session_mins", "weekly_mins"):
                if wk in win:
                    wv = win[wk]
                    if isinstance(wv, bool) or not isinstance(wv, int) or wv < 1:
                        raise QuotaError(f"{path.name}: instances.{name}.windows.{wk} must be a positive integer")
        for map_key in ("t3_windows", "t3_windows_3p"):
            if map_key in icfg:
                wm = icfg[map_key]
                if not isinstance(wm, dict) or set(wm) - {"session", "weekly"}:
                    raise QuotaError(f"{path.name}: invalid {map_key} table for {name!r}")
                for wk, wv in wm.items():
                    if not isinstance(wv, str) or not WINDOW_ID_RE.fullmatch(wv):
                        raise QuotaError(f"{path.name}: invalid {map_key}.{wk} for {name!r}")
        if "models" in icfg:
            mods = icfg["models"]
            if not isinstance(mods, list) or not all(isinstance(m, str) and 1 <= len(m) <= 80 for m in mods):
                raise QuotaError(f"{path.name}: instances.{name}.models must be a list of non-empty strings")
        for cmd_key in ("local_cmd", "usage_cmd"):
            if cmd_key in icfg:
                lcmd = icfg[cmd_key]
                if not isinstance(lcmd, str) or not LOCAL_CMD_RE.fullmatch(lcmd):
                    raise QuotaError(f"{path.name}: invalid {cmd_key} for {name!r}")

    task_routing = cfg.get("task_routing")
    if task_routing is not None:
        if not isinstance(task_routing, dict):
            raise QuotaError(f"{path.name}: [task_routing] must be a table")
        for tname, tcfg in task_routing.items():
            if tname not in TYPES:
                raise QuotaError(f"{path.name}: unknown task_routing type {tname!r}")
            if not isinstance(tcfg, dict) or set(tcfg) - {"default_size", "candidates"}:
                raise QuotaError(f"{path.name}: invalid task_routing.{tname} table")
            if "default_size" in tcfg and (not isinstance(tcfg["default_size"], str) or tcfg["default_size"] not in SIZES):
                raise QuotaError(f"{path.name}: invalid task_routing.{tname}.default_size")
            cands = tcfg.get("candidates")
            if not isinstance(cands, list) or not cands:
                raise QuotaError(f"{path.name}: task_routing.{tname}.candidates must be a non-empty list")
            for idx, cand in enumerate(cands):
                if not isinstance(cand, dict):
                    raise QuotaError(f"{path.name}: task_routing.{tname}.candidates[{idx}] must be a table")
                unknown_c = set(cand) - CANDIDATE_KEYS
                if unknown_c:
                    raise QuotaError(f"{path.name}: unknown key(s) in task_routing.{tname}.candidates[{idx}]: {', '.join(sorted(unknown_c))}")
                if "provider" not in cand or "model" not in cand:
                    raise QuotaError(f"{path.name}: task_routing.{tname}.candidates[{idx}] requires provider and model")
                validate_provider_syntax(cand["provider"])
                if not isinstance(cand["model"], str) or not (1 <= len(cand["model"]) <= 80):
                    raise QuotaError(f"{path.name}: invalid model in task_routing.{tname}.candidates[{idx}]")
                if "tier" in cand and (not isinstance(cand["tier"], str) or cand["tier"] not in TIERS):
                    raise QuotaError(f"{path.name}: invalid tier in task_routing.{tname}.candidates[{idx}]")
                if "bucket" in cand and (not isinstance(cand["bucket"], str) or cand["bucket"] not in BUCKETS):
                    raise QuotaError(f"{path.name}: invalid bucket in task_routing.{tname}.candidates[{idx}]")
                for opt_k in ("options", "high_risk_options"):
                    if opt_k in cand:
                        opts = cand[opt_k]
                        if not isinstance(opts, dict) or not all(
                            isinstance(ok, str) and isinstance(ov, (str, bool, int, float)) for ok, ov in opts.items()
                        ):
                            raise QuotaError(f"{path.name}: invalid {opt_k} in task_routing.{tname}.candidates[{idx}]")
                if "effort_key" in cand:
                    ek = cand["effort_key"]
                    if not isinstance(ek, str) or not ek.strip() or len(ek) > 32:
                        raise QuotaError(f"{path.name}: invalid effort_key in task_routing.{tname}.candidates[{idx}]")
                if "effort_map" in cand:
                    emap = cand["effort_map"]
                    if not isinstance(emap, dict) or set(emap) - EFFORT_KEYS or not all(
                        isinstance(ev, str) and ev.strip() and len(ev) <= 32 for ev in emap.values()
                    ):
                        raise QuotaError(f"{path.name}: invalid effort_map in task_routing.{tname}.candidates[{idx}]")
                if "cost_multiplier" in cand:
                    _require_finite_num(
                        cand["cost_multiplier"],
                        f"task_routing.{tname}.candidates[{idx}].cost_multiplier",
                        strictly_positive=True,
                        max_val=10.0,
                    )
    return cfg


# --- Cross-Platform State Store (POSIX O_NOFOLLOW/dir_fd + Windows Safe Fallback) ---


class _StateStore:
    """Locked, symlink-safe state directory access across POSIX and Windows."""

    def __init__(self, state_dir: Path, *, read_only: bool = False) -> None:
        self.state_dir = state_dir
        self.read_only = read_only
        self._dir_fd: int | None = None
        self._exists = True

    def __enter__(self) -> _StateStore:
        if common.is_link(self.state_dir):
            raise QuotaError(f"ABORT: state directory is a symlink or junction: {self.state_dir}")
        if self.read_only and not self.state_dir.exists():
            self._exists = False
            return self
        if os.name != "nt" and hasattr(os, "O_DIRECTORY") and hasattr(os, "O_NOFOLLOW"):
            try:
                self._dir_fd = os.open(str(self.state_dir), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            except FileNotFoundError:
                if self.read_only:
                    self._exists = False
                    return self
                raise QuotaError(f"ABORT: state directory missing: {self.state_dir}") from None
            except OSError as exc:
                if exc.errno == errno.ELOOP:
                    raise QuotaError(f"ABORT: state directory is a symlink: {self.state_dir}") from exc
                raise QuotaError(f"ABORT: cannot open state directory: {exc.strerror}") from exc
            if not stat.S_ISDIR(os.fstat(self._dir_fd).st_mode):
                os.close(self._dir_fd)
                self._dir_fd = None
                raise QuotaError(f"ABORT: state path is not a directory: {self.state_dir}")
        return self

    def __exit__(self, *_exc: Any) -> None:
        if self._dir_fd is not None:
            os.close(self._dir_fd)
            self._dir_fd = None

    @contextlib.contextmanager
    def lock(self):
        if self.read_only:
            # Strictly no writes or lock-file creation in read-only mode.
            yield
            return
        lock_path = self.state_dir / "quota.lock"
        if common.is_link(lock_path):
            raise QuotaError(f"ABORT: refusing to access symlinked lock file: {lock_path.name}")
        lock_mode = 0o600 if os.name != "nt" else None
        with common.locked(lock_path, mode=lock_mode):
            yield

    def _open_posix(self, filename: str, flags: int) -> int:
        assert self._dir_fd is not None
        try:
            fd = os.open(filename, flags | os.O_NOFOLLOW, 0o600, dir_fd=self._dir_fd)
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                raise QuotaError(f"ABORT: refusing to access symlinked state file: {filename}") from exc
            raise
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            os.close(fd)
            raise QuotaError(f"ABORT: state file is not a regular file: {filename}")
        return fd

    def read_text_or_none(self, filename: str) -> str | None:
        if not self._exists:
            return None
        if self._dir_fd is not None:
            try:
                fd = self._open_posix(filename, os.O_RDONLY)
            except FileNotFoundError:
                return None
            except OSError as exc:
                raise QuotaError(f"ABORT: cannot read state file {filename}: {exc.strerror}") from exc
            with os.fdopen(fd, "r", encoding="utf-8", errors="replace") as fh:
                return fh.read()
        target = self.state_dir / filename
        if common.is_link(target):
            raise QuotaError(f"ABORT: refusing to access symlinked state file: {filename}")
        try:
            return target.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise QuotaError(f"ABORT: cannot read state file {filename}: {exc.strerror}") from exc

    def read_json(self, filename: str, default: dict[str, Any], *, fail_on_corrupt: bool = False) -> dict[str, Any]:
        raw = self.read_text_or_none(filename)
        if raw is None:
            return dict(default)
        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("top-level JSON must be object")
            return data
        except (ValueError, json.JSONDecodeError) as exc:
            if fail_on_corrupt:
                raise QuotaError(f"ABORT: corrupted state file {filename}: {exc}") from exc
            return dict(default)

    def atomic_write_text(self, filename: str, content: str) -> None:
        if self._dir_fd is not None:
            try:
                lst = os.lstat(filename, dir_fd=self._dir_fd)
                if stat.S_ISLNK(lst.st_mode):
                    raise QuotaError(f"ABORT: refusing to replace symlinked state file: {filename}")
            except FileNotFoundError:
                pass
            tmp_name = f".{filename}.{os.getpid()}.{secrets.token_hex(6)}.tmp"
            fd = self._open_posix(tmp_name, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                with contextlib.suppress(PermissionError):
                    os.fchmod(fd, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(content)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp_name, filename, src_dir_fd=self._dir_fd, dst_dir_fd=self._dir_fd)
            except Exception:
                with contextlib.suppress(OSError):
                    os.unlink(tmp_name, dir_fd=self._dir_fd)
                raise
            return
        target = self.state_dir / filename
        if common.is_link(target):
            raise QuotaError(f"ABORT: refusing to replace symlinked state file: {filename}")
        common.atomic_write(target, content.encode("utf-8"), mode=0o600 if os.name != "nt" else None)

    def atomic_write_json(self, filename: str, payload: dict[str, Any]) -> None:
        self.atomic_write_text(filename, json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n")

    def append_jsonl(self, filename: str, row: dict[str, Any]) -> None:
        line = json.dumps(row, ensure_ascii=False) + "\n"
        if self._dir_fd is not None:
            fd = self._open_posix(filename, os.O_CREAT | os.O_APPEND | os.O_RDWR)
            with contextlib.suppress(PermissionError):
                os.fchmod(fd, 0o600)
            size = os.fstat(fd).st_size
            if size and os.pread(fd, 1, size - 1) != b"\n":
                line = "\n" + line  # an interrupted write left half a row, which must not swallow this one
            with os.fdopen(fd, "a", encoding="utf-8", newline="\n") as fh:
                fh.write(line)
                fh.flush()
            return
        target = self.state_dir / filename
        if common.is_link(target):
            raise QuotaError(f"ABORT: refusing to access symlinked state file: {filename}")
        if target.exists() and target.stat().st_size:
            with target.open("rb") as fh:
                fh.seek(-1, os.SEEK_END)
                if fh.read(1) != b"\n":
                    line = "\n" + line
        with target.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(line)
            fh.flush()

    def read_events(
        self,
        filename: str = "events.jsonl",
        since: datetime | None = None,
    ) -> tuple[list[dict[str, Any]], int, int]:
        raw = self.read_text_or_none(filename)
        if raw is None:
            return [], 0, 0
        events: list[dict[str, Any]] = []
        skipped = 0
        max_seq = 0
        for line_no, line in enumerate(raw.split("\n"), 1):  # splitlines() would also cut at a U+2028 inside a note
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
                if not isinstance(row, dict) or "ts" not in row or "instance" not in row:
                    raise ValueError("missing fields")
                ts = parse_iso(str(row["ts"]))
                seq_raw = row.get("seq")
                seq = int(seq_raw) if isinstance(seq_raw, int) and not isinstance(seq_raw, bool) else line_no
                if seq > max_seq:
                    max_seq = seq
                if row.get("kind") == "dispatch":
                    row["weight"] = _require_finite_num(row.get("weight"), "weight", strictly_positive=True)
            except (ValueError, TypeError, json.JSONDecodeError):
                skipped += 1
                continue
            if since is not None and ts < since:
                continue
            row["_ts"] = ts
            row["_seq"] = seq
            events.append(row)
        return events, skipped, max_seq


# --- Tier 1 Probes (Strictly Documented, Sanctioned CLIs Only) ---


def _find_program(name: str) -> str | None:
    """A program from an absolute folder of the PATH.

    `shutil.which` also looks in the current folder: first on Windows, and elsewhere when the PATH has a relative
    entry. There, a project could plant a program that runs with the rights of the user.
    """
    endings = [""]
    if os.name == "nt":
        known = [ext for ext in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(";") if ext]
        endings = [""] if name.lower().endswith(tuple(ext.lower() for ext in known)) else known
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        folder = folder.strip('"') if os.name == "nt" else folder
        if not os.path.isabs(folder):
            continue
        for ending in endings:
            path = os.path.join(folder, name + ending)
            if os.path.isfile(path) and os.access(path, os.X_OK):
                return path
    return None


def _program_folder(path: str) -> str | None:
    """Where to run it. A `.cmd` looks for its own programs in the current folder first, which a project controls."""
    return os.path.dirname(path) if os.name == "nt" else None


def probe_t3_limits(timeout: float = 8.0) -> tuple[dict[str, Any] | None, str | None]:
    """Read cached limits via official `t3 usage limits --log-level none`.

    Strictly validates types and discards `email` and all non-allowlisted fields immediately.
    """
    t3_bin = _find_program("t3")
    if not t3_bin:
        return None, "t3 CLI not in PATH"
    try:
        proc = subprocess.run(
            [t3_bin, "usage", "limits", "--log-level", "none"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            check=False,
            cwd=_program_folder(t3_bin),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"t3 usage limits failed: {exc.__class__.__name__}"
    if proc.returncode != 0:
        return None, f"t3 usage limits exited {proc.returncode}"
    try:
        raw = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        return None, "t3 usage limits returned invalid JSON"
    if not isinstance(raw, dict) or not isinstance(raw.get("accounts"), list):
        return None, "t3 usage limits missing accounts list"

    sanitized: dict[str, Any] = {}
    for acct in raw["accounts"]:
        if not isinstance(acct, dict):
            continue
        raw_id = acct.get("id")
        if not isinstance(raw_id, str) or not raw_id:
            continue
        t3_instance_id = raw_id.rsplit(":", 1)[-1]
        if contains_sensitive(t3_instance_id):
            continue
        limits = acct.get("limits")
        if not isinstance(limits, dict):
            continue
        checked_at_raw = limits.get("checkedAt")
        if not isinstance(checked_at_raw, str):
            continue
        try:
            checked_at = parse_iso(checked_at_raw)
        except ValueError:
            continue
        windows_map: dict[str, dict[str, Any]] = {}
        unreadable: list[str] = []
        raw_wins = limits.get("windows")
        if not isinstance(raw_wins, list):
            raw_wins = []
        for w in raw_wins:
            if not isinstance(w, dict):
                continue
            wid = w.get("id")
            kind = w.get("kind") if w.get("kind") in ("session", "weekly") else ""
            if not isinstance(wid, str) or not WINDOW_ID_RE.fullmatch(wid) or contains_sensitive(wid):
                unreadable.append(kind)
                continue
            used = _parse_probe_pct(w.get("usedPercent"))
            if used is None:
                rem = _parse_probe_pct(w.get("remainingPercent"))
                if rem is not None:
                    used = round(100.0 - rem, 4)
            if used is None:
                unreadable.append(kind)
                continue
            resets_at = None
            if isinstance(w.get("resetsAt"), str):
                with contextlib.suppress(ValueError):
                    resets_at = parse_iso(w["resetsAt"])
            win_mins = _parse_probe_nonneg_int(w.get("windowDurationMins")) or 0
            windows_map[wid] = {
                "used_pct": used,
                "resets_at": resets_at,
                "window_mins": win_mins,
                "kind": kind,
            }
        if not windows_map:
            continue  # nothing was measured, so the account counts as not reported
        reset_credits = None
        rc_obj = limits.get("resetCredits")
        if isinstance(rc_obj, dict):
            reset_credits = _parse_probe_nonneg_int(rc_obj.get("availableCount"))
        sanitized[t3_instance_id] = {
            "checked_at": checked_at,
            "windows": windows_map,
            "unreadable": unreadable,
            "reset_credits": reset_credits,
        }
    return sanitized, None


def probe_usage_cli_uncached(
    inst_cfg: dict[str, Any],
    now: datetime,
    timeout: float = 8.0,
) -> tuple[dict[str, Any] | None, str | None]:
    """Invoke official `<usage_cmd> usage --json` outside T3 and strictly sanitize output."""
    cmd_name = inst_cfg.get("usage_cmd")
    if not cmd_name:
        return None, "no usage_cmd configured"
    cmd_path = _find_program(str(cmd_name))
    if not cmd_path:
        return None, f"{cmd_name} not in PATH"
    try:
        proc = subprocess.run(
            [cmd_path, "usage", "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            check=False,
            cwd=_program_folder(cmd_path),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"{cmd_name} usage failed: {exc.__class__.__name__}"
    if proc.returncode != 0:
        return None, f"{cmd_name} usage exited {proc.returncode}"
    try:
        raw = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        return None, f"{cmd_name} usage returned invalid JSON"
    if not isinstance(raw, dict):
        return None, f"{cmd_name} usage invalid JSON root"

    cmd_obj = raw.get("command")
    data_obj = cmd_obj.get("data") if isinstance(cmd_obj, dict) else None
    groups = data_obj.get("groups") if isinstance(data_obj, dict) else None
    if not isinstance(groups, list):
        return None, f"{cmd_name} usage missing groups"
    windows_raw: dict[str, dict[str, Any]] = {}
    for grp in groups:
        if not isinstance(grp, dict) or not isinstance(grp.get("buckets"), list):
            continue
        for b in grp["buckets"]:
            if not isinstance(b, dict):
                continue
            bid = b.get("id")
            if not isinstance(bid, str) or not WINDOW_ID_RE.fullmatch(bid) or contains_sensitive(bid):
                continue
            rf = b.get("remaining_fraction")
            if isinstance(rf, bool) or not isinstance(rf, (int, float)):
                continue
            try:
                rf_f = float(rf)
            except (OverflowError, ValueError):
                continue
            if not math.isfinite(rf_f):
                continue
            used_pct = max(0.0, min(100.0, round((1.0 - rf_f) * 100.0, 2)))
            reset_iso: str | None = None
            if isinstance(b.get("reset_time"), str):
                with contextlib.suppress(ValueError):
                    reset_iso = fmt_iso(parse_iso(b["reset_time"]))
            win_tag = b.get("window") if b.get("window") in ("5h", "weekly") else None
            windows_raw[bid] = {
                "used_pct": used_pct,
                "resets_at": reset_iso,
                "window_mins": 300 if win_tag == "5h" else (10080 if win_tag == "weekly" else 0),
                "kind": "session" if win_tag == "5h" else ("weekly" if win_tag == "weekly" else ""),
            }
    if not windows_raw:
        return None, f"{cmd_name} usage had no valid buckets"
    return {"checked_at": fmt_iso(now, precise=True), "windows": windows_raw}, None


def _table(doc: dict[str, Any], key: str) -> dict[str, Any]:
    """A table of a state file, or an empty one when a damaged file holds another type there."""
    value = doc.get(key)
    return value if isinstance(value, dict) else {}


def _hydrate_cached_usage(entry: dict[str, Any]) -> dict[str, Any] | None:
    if not isinstance(entry, dict) or not isinstance(entry.get("checked_at"), str):
        return None
    try:
        checked_at = parse_iso(entry["checked_at"])
    except ValueError:
        return None
    windows: dict[str, dict[str, Any]] = {}
    for wid, w in _table(entry, "windows").items():
        if not isinstance(wid, str) or not WINDOW_ID_RE.fullmatch(wid) or contains_sensitive(wid) or not isinstance(w, dict):
            continue
        used = _parse_probe_pct(w.get("used_pct"))
        if used is None:
            continue
        resets_at = None
        if isinstance(w.get("resets_at"), str):
            with contextlib.suppress(ValueError):
                resets_at = parse_iso(w["resets_at"])
        windows[wid] = {
            "used_pct": used,
            "resets_at": resets_at,
            "window_mins": _parse_probe_nonneg_int(w.get("window_mins")) or 0,
            "kind": str(w.get("kind") or ""),
        }
    return {"checked_at": checked_at, "windows": windows}


# --- 3-Tier Signal Fusion (Per-Window, Zero Double-Counting) ---


def dispatched_since(
    events: list[dict[str, Any]],
    inst_name: str,
    after_ts: datetime | None,
    after_seq: int | None,
    window_mins: int,
    now: datetime,
    bucket: str = "default",
    *,
    reset_at: datetime | None = None,
) -> float:
    """Work dispatched after a reading and inside its window, finished or not, because that reading cannot include it."""
    if after_ts is None:
        return 0.0
    start = max(after_ts, now - timedelta(minutes=window_mins))
    if reset_at is not None and reset_at <= now:
        start = max(start, reset_at)  # what came before the reset was spent in the window that ended
    total = 0.0
    for ev in events:
        if ev.get("instance") != inst_name or ev.get("kind") != "dispatch" or ev.get("bucket", "default") != bucket:
            continue
        if ev["_ts"] < start or (ev["_ts"] == after_ts and after_seq is not None and ev["_seq"] <= after_seq):
            continue
        total += ev["weight"]
    return total


def ledger_window_pct(
    events: list[dict[str, Any]],
    inst_name: str,
    window_mins: int,
    capacity_units: float,
    now: datetime,
    bucket: str = "default",
) -> float:
    cutoff = now - timedelta(minutes=window_mins)
    total = 0.0
    for ev in events:
        if ev.get("instance") != inst_name or ev.get("kind") != "dispatch":
            continue
        if ev.get("bucket", "default") != bucket:
            continue
        if ev["_ts"] >= cutoff:
            total += ev["weight"]
    if capacity_units <= 0:
        return 0.0
    return max(0.0, min(100.0, (total / capacity_units) * 100.0))


def _window_id(
    windows_map: dict[str, dict[str, Any]],
    configured: str | None,
    kind: str,
    now: datetime,
    unreadable: list[str] | None = None,
) -> tuple[str | None, str | None]:
    """The provider window to read for a kind (`session` or `weekly`), and a problem when the config must name it."""
    if configured:
        if configured in windows_map:
            return configured, None
        return None, f"the provider reports no window {configured!r}, configured as {kind}"
    same = [wid for wid, w in windows_map.items() if w.get("kind") == kind]
    if len(same) == 1:
        return same[0], None
    if same:
        highest = max(same, key=lambda wid: (_extract_window(windows_map, wid, now)[0] or 0.0, wid))
        listed = ", ".join(sorted(same))
        return highest, f"the provider reports {len(same)} {kind} windows ({listed}) and the highest counts. Set {kind} in t3_windows"
    if any(not w.get("kind") for w in windows_map.values()):
        return None, f"no window of the provider is marked as {kind}. Set {kind} in t3_windows"
    if unreadable and (kind in unreadable or "" in unreadable):
        return None, f"the provider reports a {kind} window that cannot be read"
    return None, None  # the provider has no limit of this kind


def _window_keys(inst_cfg: dict[str, Any], bucket: str) -> dict[str, Any]:
    if bucket == "3p" and isinstance(inst_cfg.get("t3_windows_3p"), dict):
        return inst_cfg["t3_windows_3p"]
    return inst_cfg.get("t3_windows") or {}


def _not_in_t3(t3_id: str) -> str:
    return f"T3 reports no usage for {t3_id!r}. Check t3_instance_id"


def _reading_windows(
    inst_cfg: dict[str, Any], entry: dict[str, Any] | None, t3_answered: bool, bucket: str, now: datetime
) -> tuple[dict[str, str | None], dict[str, str]]:
    """The window to read for each kind, and why the ones that should have a reading have none."""
    if entry is None:
        t3_id = inst_cfg.get("t3_instance_id")
        if not (t3_answered and t3_id):
            return {}, {}
        return {}, dict.fromkeys(("session", "weekly"), _not_in_t3(t3_id))
    keys = _window_keys(inst_cfg, bucket)
    found: dict[str, str | None] = {}
    problems: dict[str, str] = {}
    for kind in ("session", "weekly"):
        found[kind], problem = _window_id(entry["windows"], keys.get(kind), kind, now, entry.get("unreadable"))
        if problem:
            problems[kind] = problem
    return found, problems


def _extract_window(
    windows_map: dict[str, dict[str, Any]],
    win_id: str | None,
    now: datetime,
) -> tuple[float | None, datetime | None, bool]:
    if not win_id or win_id not in windows_map:
        return None, None, False
    w = windows_map[win_id]
    if w.get("expired"):  # saved without a reset, and longer ago than its window lasts
        return None, None, False
    resets_at = w.get("resets_at")
    if resets_at is not None and resets_at <= now:
        return 0.0, resets_at, True
    return float(w["used_pct"]), resets_at, False


def _resolve_single_window(
    *,
    t1_source: str | None,
    t1_ts: datetime | None,
    t1_fresh: bool,
    t1_val: float | None,
    t1_reset: datetime | None,
    man_ts: datetime | None,
    man_val: float | None,
    man_reset: datetime | None,
    led_val: float,
    pending_from_t1: float,
    pending_from_man: float,
    delta_scale: float,
    now: datetime,
) -> dict[str, Any]:
    man_valid = man_ts is not None and man_val is not None and (man_reset is None or man_reset > now)
    # The newest reading wins. A probe that went stale is still newer than a snapshot taken before it.
    use_manual = man_valid and (t1_val is None or t1_ts is None or man_ts > t1_ts)

    if use_manual:
        assert man_ts is not None and man_val is not None
        delta = pending_from_man * delta_scale
        eff = min(100.0, max(0.0, man_val + delta))
        src = "manual+ledger" if delta > 0 else "manual"
        return {
            "source": src,
            "anchor_pct": round(man_val, 2),
            "pending_delta": round(delta, 2),
            "effective_pct": round(eff, 2),
            "resets_at": man_reset or t1_reset,
            "age_mins": round(max(0.0, (now - man_ts).total_seconds() / 60.0), 1),
        }

    if t1_ts is not None and t1_val is not None:
        delta = pending_from_t1 * delta_scale
        eff = min(100.0, max(0.0, t1_val + delta))
        src = f"{t1_source}-stale+ledger" if not t1_fresh else f"{t1_source}+ledger" if delta > 0 else str(t1_source)
        return {
            "source": src,
            "anchor_pct": round(t1_val, 2),
            "pending_delta": round(delta, 2),
            "effective_pct": round(eff, 2),
            "resets_at": t1_reset,
            "age_mins": round(max(0.0, (now - t1_ts).total_seconds() / 60.0), 1),
        }

    return {
        "source": "ledger-only",
        "anchor_pct": round(led_val, 2),
        "pending_delta": 0.0,
        "effective_pct": round(led_val, 2),
        "resets_at": None,
        "age_mins": None,
    }


def _instance_local_cmd(inst_cfg: dict[str, Any]) -> str | None:
    cmd = inst_cfg.get("local_cmd")
    return str(cmd) if cmd else None


def compute_instance_state(
    inst_name: str,
    inst_cfg: dict[str, Any],
    defaults: dict[str, Any],
    t3_data: dict[str, Any] | None,
    cli_data: dict[str, Any] | None,
    snapshots_doc: dict[str, Any],
    cooldowns_doc: dict[str, Any],
    events: list[dict[str, Any]],
    now: datetime,
    bucket: str = "default",
    *,
    is_t3: bool,
) -> dict[str, Any]:
    eff_defaults = {**BUILTIN_DEFAULTS, **defaults}
    stale_after = float(inst_cfg.get("stale_after_mins", eff_defaults["stale_after_mins"]))
    cap_5h = float(inst_cfg.get("ledger_5h_capacity_units", eff_defaults["ledger_5h_capacity_units"]))
    cap_7d = float(inst_cfg.get("ledger_7d_capacity_units", eff_defaults["ledger_7d_capacity_units"]))
    win_cfg = inst_cfg.get("windows") or {}
    session_mins = int(win_cfg.get("session_mins", 300))
    weekly_mins = int(win_cfg.get("weekly_mins", 10080))


    t1_source = None
    t1_entry = None
    t3_id = inst_cfg.get("t3_instance_id")
    if t3_data and t3_id and t3_id in t3_data:
        t1_source = "t3-live"
        t1_entry = t3_data[t3_id]
    elif cli_data is not None:
        t1_source = str(cli_data.get("source") or "usage-cli")
        t1_entry = cli_data

    found, problems = _reading_windows(inst_cfg, t1_entry, t3_data is not None, bucket, now)
    if t1_source == "t3-cached" and t3_data is not None:
        problems = dict.fromkeys(("session", "weekly"), _not_in_t3(t3_id))

    t1_ts: datetime | None = None
    t1_fresh = False
    t1_5h = t1_7d = None
    t1_r5h = t1_r7d = None
    assumed_reset_5h = assumed_reset_7d = False
    reset_credits = None
    if t1_entry is not None:
        t1_ts = t1_entry["checked_at"]
        t1_age_mins = max(0.0, (now - t1_ts).total_seconds() / 60.0)
        t1_fresh = t1_age_mins <= stale_after
        t1_5h, t1_r5h, assumed_reset_5h = _extract_window(t1_entry["windows"], found["session"], now)
        t1_7d, t1_r7d, assumed_reset_7d = _extract_window(t1_entry["windows"], found["weekly"], now)
        reset_credits = t1_entry.get("reset_credits")

    manual_key = f"{inst_name}|{bucket}"
    manual_raw = _table(snapshots_doc, "manual").get(manual_key)

    def _parse_manual_win(
        win_key: str,
        legacy_u: str,
        legacy_r: str,
        max_age_mins: int,
        measured: bool,
    ) -> tuple[datetime | None, int | None, float | None, datetime | None]:
        if not isinstance(manual_raw, dict):
            return None, None, None, None
        sub = manual_raw.get(win_key)
        if isinstance(sub, dict):
            ts_raw, seq_raw, u_raw, r_raw = sub.get("ts"), sub.get("events_seq"), sub.get("used"), sub.get("reset_at")
        else:
            ts_raw, seq_raw, u_raw, r_raw = (
                manual_raw.get("ts"),
                manual_raw.get("events_seq"),
                manual_raw.get(legacy_u),
                manual_raw.get(legacy_r),
            )
        if not isinstance(ts_raw, str):
            return None, None, None, None
        try:
            m_ts = parse_iso(ts_raw)
        except ValueError:
            return None, None, None, None
        m_seq = seq_raw if isinstance(seq_raw, int) and not isinstance(seq_raw, bool) else None
        m_reset = None
        if isinstance(r_raw, str):
            with contextlib.suppress(ValueError):
                m_reset = parse_iso(r_raw)
        m_val = _parse_probe_pct(u_raw)
        if m_val is not None:
            if m_reset is not None and m_reset <= now:
                if not measured and (now - m_reset).total_seconds() < max_age_mins * 60:
                    return m_reset, None, 0.0, None  # the window renewed, so count from there
                m_val = None
            elif m_reset is None and (now - m_ts).total_seconds() >= max_age_mins * 60:
                # Without an explicit reset timestamp, expire automatically once a full window elapses.
                m_val = None
        return m_ts, m_seq, m_val, m_reset

    man5_ts, man5_seq, man_5h, man_r5h = _parse_manual_win("w5", "used_5h", "reset_5h", session_mins, t1_5h is not None)
    man7_ts, man7_seq, man_7d, man_r7d = _parse_manual_win("w7", "used_7d", "reset_7d", weekly_mins, t1_7d is not None)

    ratio_7d = (cap_5h / cap_7d) if cap_7d > 0 else (1.0 / 6.0)
    led_5h = ledger_window_pct(events, inst_name, session_mins, cap_5h, now, bucket)
    led_7d = ledger_window_pct(events, inst_name, weekly_mins, cap_7d, now, bucket)
    pending_t1_5h = dispatched_since(events, inst_name, t1_ts, None, session_mins, now, bucket, reset_at=t1_r5h)
    pending_t1_7d = dispatched_since(events, inst_name, t1_ts, None, weekly_mins, now, bucket, reset_at=t1_r7d)
    pending_man5 = dispatched_since(events, inst_name, man5_ts, man5_seq, session_mins, now, bucket)
    pending_man7 = dispatched_since(events, inst_name, man7_ts, man7_seq, weekly_mins, now, bucket)

    w5 = _resolve_single_window(
        t1_source=t1_source,
        t1_ts=t1_ts,
        t1_fresh=t1_fresh,
        t1_val=t1_5h,
        t1_reset=t1_r5h,
        man_ts=man5_ts,
        man_val=man_5h,
        man_reset=man_r5h,
        led_val=led_5h,
        pending_from_t1=pending_t1_5h,
        pending_from_man=pending_man5,
        delta_scale=1.0,
        now=now,
    )
    w7 = _resolve_single_window(
        t1_source=t1_source,
        t1_ts=t1_ts,
        t1_fresh=t1_fresh,
        t1_val=t1_7d,
        t1_reset=t1_r7d,
        man_ts=man7_ts,
        man_val=man_7d,
        man_reset=man_r7d,
        led_val=led_7d,
        pending_from_t1=pending_t1_7d,
        pending_from_man=pending_man7,
        delta_scale=ratio_7d,
        now=now,
    )

    source = w5["source"] if w5["source"] == w7["source"] else f"5h:{w5['source']}/7d:{w7['source']}"
    cache_age_mins = w5["age_mins"] if w5["age_mins"] is not None else w7["age_mins"]

    # Cooldown status (fail closed on any present corrupted/null entry)
    cooldown_active = False
    cooldown_info = None
    cooldown_reset_dt: datetime | None = None
    if inst_name in cooldowns_doc:
        cd_entry = cooldowns_doc[inst_name]
        if not isinstance(cd_entry, dict) or not isinstance(cd_entry.get("reset_at"), str):
            raise QuotaError(f"ABORT: corrupted cooldown entry for {inst_name} in cooldowns.json")
        try:
            cd_reset = parse_iso(cd_entry["reset_at"])
        except ValueError as exc:
            raise QuotaError(f"ABORT: invalid cooldown reset_at for {inst_name} in cooldowns.json") from exc
        if cd_reset > now:
            cooldown_active = True
            cooldown_reset_dt = cd_reset
            cooldown_info = {
                "reset_at": fmt_iso(cd_reset),
                "reason": str(cd_entry.get("reason") or "rate-limit"),
                "task_id": cd_entry.get("task_id"),
                "shared_checkout": bool(cd_entry.get("shared_checkout", False)),
            }

    soft_5h_val = float(inst_cfg.get("soft_5h_pct", eff_defaults["soft_5h_pct"]))
    hard_5h_val = float(inst_cfg.get("hard_5h_pct", eff_defaults["hard_5h_pct"]))
    soft_7d_val = float(inst_cfg.get("soft_7d_pct", eff_defaults["soft_7d_pct"]))
    hard_7d_val = float(inst_cfg.get("hard_7d_pct", eff_defaults["hard_7d_pct"]))

    usable_5h_pct = round(max(0.0, hard_5h_val - w5["effective_pct"]), 2)
    reserve_5h_pct = round(max(0.0, 100.0 - hard_5h_val), 2)

    elapsed_5h_pct: float | None = None
    unused_5h_slack_pct: float | None = None
    if w5["resets_at"] is not None and w5["resets_at"] > now and session_mins > 0:
        rem_5h_mins = (w5["resets_at"] - now).total_seconds() / 60.0
        elapsed_5h_pct = round(max(0.0, min(100.0, 100.0 * (1.0 - rem_5h_mins / session_mins))), 2)
        unused_5h_slack_pct = round(max(0.0, elapsed_5h_pct - w5["effective_pct"]), 2)

    elapsed_7d_pct: float | None = None
    weekly_pace_slack_pct: float | None = None
    pace_status = "untracked"
    if w7["resets_at"] is not None and w7["resets_at"] > now and weekly_mins > 0:
        rem_7d_mins = (w7["resets_at"] - now).total_seconds() / 60.0
        elapsed_7d_pct = round(max(0.0, min(100.0, 100.0 * (1.0 - rem_7d_mins / weekly_mins))), 2)
        weekly_pace_slack_pct = round(elapsed_7d_pct - w7["effective_pct"], 2)
        pace_status = "under_pace" if w7["effective_pct"] <= elapsed_7d_pct else "over_pace"

    local_cmd = _instance_local_cmd(inst_cfg)
    out: dict[str, Any] = {
        "instance": inst_name,
        "provider": inst_cfg["provider"],
        "t3_instance_id": inst_cfg.get("t3_instance_id"),
        "pool": inst_cfg.get("pool", "primary"),
        "priority": int(inst_cfg.get("priority", 10)),
        "enabled": bool(inst_cfg.get("enabled", True)),
        "bucket": bucket,
        "source": source,
        "cache_age_mins": cache_age_mins,
        "anchor_5h_pct": w5["anchor_pct"],
        "anchor_7d_pct": w7["anchor_pct"],
        "pending_delta_5h": w5["pending_delta"],
        "effective_5h_pct": w5["effective_pct"],
        "effective_7d_pct": w7["effective_pct"],
        "usable_5h_pct": usable_5h_pct,
        "reserve_5h_pct": reserve_5h_pct,
        "elapsed_5h_pct": elapsed_5h_pct,
        "unused_5h_slack_pct": unused_5h_slack_pct,
        "elapsed_7d_pct": elapsed_7d_pct,
        "weekly_pace_slack_pct": weekly_pace_slack_pct,
        "pace_status": pace_status,
        "resets_5h_at": fmt_iso(w5["resets_at"]),
        "resets_7d_at": fmt_iso(w7["resets_at"]),
        "_resets_5h_dt": w5["resets_at"],
        "_resets_7d_dt": w7["resets_at"],
        "_measured_5h": w5["source"] != "ledger-only",
        "_measured_7d": w7["source"] != "ledger-only",
        "_cooldown_reset_dt": cooldown_reset_dt,
        "_local_cmd": local_cmd,
        "_session_mins": session_mins,
        "_weekly_mins": weekly_mins,
        "_ratio_7d": ratio_7d,
        "_warnings": [f"{inst_name}: {problem}" for problem in dict.fromkeys(problems.values())],
        "_unknown": any(kind in problems and win["source"] == "ledger-only" for kind, win in (("session", w5), ("weekly", w7))),
        "assumed_reset_5h": assumed_reset_5h,
        "assumed_reset_7d": assumed_reset_7d,
        "reset_credits": reset_credits,
        "cooldown_active": cooldown_active,
        "cooldown": cooldown_info,
        "soft_5h_pct": soft_5h_val,
        "hard_5h_pct": hard_5h_val,
        "soft_7d_pct": soft_7d_val,
        "hard_7d_pct": hard_7d_val,
    }
    if not is_t3:
        out["local_cmd"] = local_cmd
    return out


def _keep_t3_readings(cfg: dict[str, Any], store: _StateStore, t3_data: dict[str, Any]) -> None:
    """Save the last T3 reading of each configured account, for the times that T3 does not answer."""
    mine = {icfg.get("t3_instance_id") for icfg in cfg["instances"].values()}
    fresh = {
        t3_id: {
            "checked_at": fmt_iso(entry["checked_at"], precise=True),
            "windows": {wid: {**w, "resets_at": fmt_iso(w["resets_at"])} for wid, w in entry["windows"].items()},
        }
        for t3_id, entry in t3_data.items()
        if t3_id in mine
    }
    # A damaged file stays as it is, for `doctor` to report. A failed write only loses this copy.
    with contextlib.suppress(QuotaError, OSError), store.lock():
        doc = store.read_json("snapshots.json", {}, fail_on_corrupt=True)
        kept = _table(doc, "_t3_cache")
        if any(kept.get(t3_id) != entry for t3_id, entry in fresh.items()):
            doc["_t3_cache"] = {**kept, **fresh}
            store.atomic_write_json("snapshots.json", doc)


def _last_readings(
    cfg: dict[str, Any], snapshots_doc: dict[str, Any], measured: set[str], now: datetime
) -> dict[str, dict[str, Any]]:
    """The last saved reading of each account that no probe measured now. Without it, a full account would look empty."""
    last: dict[str, dict[str, Any]] = {}
    for name, icfg in cfg["instances"].items():
        win_cfg = icfg.get("windows") or {}
        session_mins, weekly_mins = int(win_cfg.get("session_mins", 300)), int(win_cfg.get("weekly_mins", 10080))
        longest = max(session_mins, weekly_mins)
        for table, key, source in (
            ("_t3_cache", icfg.get("t3_instance_id"), "t3-cached"),
            ("_usage_cache", name if icfg.get("usage_cmd") else None, "usage-cached"),
        ):
            raw = _table(snapshots_doc, table).get(key) if key and name not in measured else None
            entry = _hydrate_cached_usage(raw) if isinstance(raw, dict) else None
            if entry is None or not entry["windows"] or (now - entry["checked_at"]).total_seconds() >= longest * 60:
                continue
            for w in entry["windows"].values():
                mins = {"session": session_mins, "weekly": weekly_mins}.get(w["kind"]) or w["window_mins"] or longest
                w["expired"] = w["resets_at"] is None and (now - entry["checked_at"]).total_seconds() >= mins * 60
            if name not in last or entry["checked_at"] > last[name]["checked_at"]:
                last[name] = {**entry, "source": source}
    return last


def run_external_probes(
    cfg: dict[str, Any],
    store: _StateStore,
    now: datetime,
    *,
    no_probe: bool,
    is_t3: bool,
) -> tuple[dict[str, Any] | None, dict[str, dict[str, Any]], list[str]]:
    warnings: list[str] = []
    t3_data: dict[str, Any] | None = None
    cli_map: dict[str, dict[str, Any]] = {}
    if no_probe:  # run nothing, but use what an earlier probe saved
        with store.lock():
            return None, _last_readings(cfg, store.read_json("snapshots.json", {}), set(), now), warnings

    wants_t3 = any(bool(icfg.get("t3_instance_id")) for icfg in cfg["instances"].values())
    if wants_t3:
        t3_data, t3_err = probe_t3_limits()
        if t3_err:
            warnings.append(t3_err)
        elif t3_data and not store.read_only:
            _keep_t3_readings(cfg, store, t3_data)

    in_t3 = {name for name, icfg in cfg["instances"].items() if t3_data and icfg.get("t3_instance_id") in t3_data}
    wants_cli = [
        (name, icfg)
        for name, icfg in cfg["instances"].items()
        if icfg.get("usage_cmd")
        and not is_t3
        and name not in in_t3
    ]
    with store.lock():
        snapshots_doc = store.read_json("snapshots.json", {})
    cache_map = _table(snapshots_doc, "_usage_cache")

    fresh_writes: dict[str, dict[str, Any]] = {}
    for inst_name, inst_cfg in wants_cli:
        cached_raw = cache_map.get(inst_name)
        hydrated = _hydrate_cached_usage(cached_raw) if isinstance(cached_raw, dict) else None
        if hydrated is not None and (now - hydrated["checked_at"]).total_seconds() <= 60.0:
            cli_map[inst_name] = hydrated
            continue
        entry, err = probe_usage_cli_uncached(inst_cfg, now)
        if err:
            warnings.append(f"{inst_name}: {err}")
        elif entry is not None:
            h = _hydrate_cached_usage(entry)
            if h is not None:
                cli_map[inst_name] = h
                fresh_writes[inst_name] = entry

    if fresh_writes and not store.read_only:
        with store.lock():
            doc = store.read_json("snapshots.json", {})
            doc["_usage_cache"] = {**_table(doc, "_usage_cache"), **fresh_writes}
            store.atomic_write_json("snapshots.json", doc)

    return t3_data, {**_last_readings(cfg, snapshots_doc, {*cli_map, *in_t3}, now), **cli_map}, warnings


def _longest_window(cfg: dict[str, Any] | None) -> timedelta:
    """The longest window that any instance counts, which is as long as the ledger must reach."""
    windows = [icfg.get("windows") or {} for icfg in (cfg or {"instances": {}})["instances"].values()]
    return timedelta(minutes=max([10080, *(int(mins) for win in windows for mins in win.values())]))


def load_states_under_lock(
    cfg: dict[str, Any],
    store: _StateStore,
    t3_data: dict[str, Any] | None,
    cli_map: dict[str, dict[str, Any]],
    now: datetime,
    *,
    bucket: str = "default",
    is_t3: bool,
) -> tuple[dict[str, dict[str, Any]], list[str], int]:
    defaults = cfg.get("defaults") or {}
    warnings: list[str] = []
    snapshots_doc = store.read_json("snapshots.json", {})
    cooldowns_doc = store.read_json("cooldowns.json", {}, fail_on_corrupt=True)
    events, skipped, max_seq = store.read_events("events.jsonl", since=now - _longest_window(cfg))
    if skipped:
        warnings.append(f"skipped {skipped} unreadable row(s) in events.jsonl")

    states: dict[str, dict[str, Any]] = {}
    for inst_name, inst_cfg in cfg["instances"].items():
        states[inst_name] = compute_instance_state(
            inst_name,
            inst_cfg,
            defaults,
            t3_data,
            cli_map.get(inst_name),
            snapshots_doc,
            cooldowns_doc,
            events,
            now,
            bucket,
            is_t3=is_t3,
        )
        if inst_cfg.get("enabled", True):
            warnings.extend(states[inst_name]["_warnings"])
    return states, warnings, max_seq


# --- Sizing, Effort Resolution, & Unified Adaptive Optimizer ---


def files_to_size(files: int) -> str:
    if files <= 2:
        return "xs"
    if files <= 5:
        return "small"
    if files <= 12:
        return "medium"
    if files <= 25:
        return "large"
    return "xl"


def resolve_task_size(
    routing: dict[str, Any],
    risk: str,
    size_override: str | None,
    files: int | None,
) -> tuple[str, bool]:
    if size_override is not None:
        return size_override, True
    base = str(routing.get("default_size") or "medium")
    idx = SIZES.index(base) if base in SIZES else SIZES.index("medium")
    if files is not None:
        idx = max(idx, SIZES.index(files_to_size(files)))
    if risk == "high" and idx < SIZES.index("large"):
        idx += 1
    return SIZES[idx], False


def resolve_candidate_options(
    spec: dict[str, Any],
    risk: str,
    effort_override: str | None,
) -> tuple[dict[str, Any], str, bool]:
    opts = dict(spec.get("options") or {})
    if risk == "high" and isinstance(spec.get("high_risk_options"), dict):
        opts.update(spec["high_risk_options"])

    effort_key = spec.get("effort_key")
    if not isinstance(effort_key, str) or not effort_key:
        effort_key = next((k for k in EFFORT_OPTION_KEYS if k in opts), None)

    raw_eff = str(opts.get(effort_key, "medium")).lower() if effort_key else "medium"
    canon_eff = "xhigh" if raw_eff == "max" else (raw_eff if raw_eff in EFFORTS else "medium")

    if effort_override is not None:
        key_to_set = effort_key or "effort"
        emap = spec.get("effort_map") if isinstance(spec.get("effort_map"), dict) else {}
        opts[key_to_set] = str(emap.get(effort_override, effort_override))
        return opts, effort_override, True
    return opts, canon_eff, False


def _synthesize_model_spec(cfg: dict[str, Any], prov: str, model: str) -> dict[str, Any]:
    """Build a conservative spec for an explicit --model override outside a task's candidate list."""
    best_cost: float | None = None
    best_ek: str | None = None
    best_emap: dict[str, str] = {}
    best_bucket: str | None = None
    for tcfg in (cfg.get("task_routing") or {}).values():
        if not isinstance(tcfg, dict):
            continue
        for cand in tcfg.get("candidates") or []:
            if not isinstance(cand, dict):
                continue
            if cand.get("provider") == prov and cand.get("model") == model:
                cm = float(cand.get("cost_multiplier", 1.0))
                if best_cost is None or cm > best_cost:
                    best_cost = cm
                if best_ek is None:
                    ek = cand.get("effort_key")
                    if isinstance(ek, str) and ek:
                        best_ek = ek
                    else:
                        opts = cand.get("options") if isinstance(cand.get("options"), dict) else {}
                        best_ek = next((k for k in EFFORT_OPTION_KEYS if k in opts), None)
                if not best_emap and isinstance(cand.get("effort_map"), dict):
                    best_emap = dict(cand["effort_map"])
                cand_bucket = cand.get("bucket")
                if cand_bucket == "3p":
                    best_bucket = "3p"
                elif best_bucket is None and isinstance(cand_bucket, str):
                    best_bucket = cand_bucket
    ek = best_ek or "effort"
    cost_mult = best_cost if best_cost is not None else 1.5
    spec: dict[str, Any] = {
        "provider": prov,
        "model": model,
        "options": {ek: "medium"},
        "high_risk_options": {ek: "high"},
        "effort_key": ek,
        "tier": "default",
        "cost_multiplier": cost_mult,
        "bucket": best_bucket or "default",
    }
    if best_emap:
        spec["effort_map"] = best_emap
    return spec


def _lookup_model_cost_multiplier(cfg: dict[str, Any], prov: str, model: str | None, task_type: str | None = None) -> float:
    if not model:
        return 1.0
    task_routing = cfg.get("task_routing") or {}
    if task_type and isinstance(task_routing.get(task_type), dict):
        for cand in task_routing[task_type].get("candidates") or []:
            if isinstance(cand, dict) and cand.get("provider") == prov and cand.get("model") == model:
                return float(cand.get("cost_multiplier", 1.0))
    best: float | None = None
    for tcfg in task_routing.values():
        if not isinstance(tcfg, dict):
            continue
        for cand in tcfg.get("candidates") or []:
            if isinstance(cand, dict) and cand.get("provider") == prov and cand.get("model") == model:
                cm = float(cand.get("cost_multiplier", 1.0))
                if best is None or cm > best:
                    best = cm
    return best if best is not None else 1.0


def score_candidate(
    state: dict[str, Any],
    spec: dict[str, Any],
    defaults: dict[str, Any],
    risk: str,
    now: datetime,
    *,
    is_t3: bool,
    task_weight_5h: float,
    task_weight_7d: float,
    eff_options: dict[str, Any],
    cand_effort: str,
    cost_multiplier: float = 1.0,
    sim_delta_5h: float = 0.0,
    sim_delta_7d: float = 0.0,
    sim_slots: int = 0,
    allow_reserve: bool = False,
    escalate_ok: bool = False,
    user_model_override: bool = False,
    require_local_cmd: bool = False,
) -> dict[str, Any]:
    eff_defaults = {**BUILTIN_DEFAULTS, **defaults}
    cur_5h = round(min(100.0, state["effective_5h_pct"] + sim_delta_5h), 2)
    cur_7d = round(min(100.0, state["effective_7d_pct"] + sim_delta_7d), 2)
    proj_5h = round(min(100.0, cur_5h + task_weight_5h), 2)
    proj_7d = round(min(100.0, cur_7d + task_weight_7d), 2)

    soft_5h = state["soft_5h_pct"]
    hard_5h = state["hard_5h_pct"]
    soft_7d = state["soft_7d_pct"]
    hard_7d = state["hard_7d_pct"]
    reserve_5h_pct = round(max(0.0, 100.0 - hard_5h), 1)
    expiring_hrs = float(eff_defaults["expiring_soon_hours"])
    pacing_guard = bool(eff_defaults["pacing_guard"])
    session_hours = max(0.1, float(state.get("_session_mins", 300)) / 60.0)
    weekly_hours = max(1.0, float(state.get("_weekly_mins", 10080)) / 60.0)

    reasons: list[str] = []
    status = "OK"
    unblock_dts: list[datetime | None] = []  # None: this block has no known end

    def _until(reset: datetime | None) -> datetime | None:
        return reset if reset is not None and reset > now else None

    if state["_unknown"]:
        reasons.append("usage unknown, ranked after measured accounts")
    if not state["enabled"]:
        status = "BLOCKED"
        reasons.append("disabled")
    elif not is_t3 and require_local_cmd and not state.get("_local_cmd"):
        status = "BLOCKED"
        reasons.append("no local launcher configured")
    else:
        if state["cooldown_active"]:
            status = "BLOCKED"
            cd = state["cooldown"]
            reasons.append(f"cooldown until {cd['reset_at']} ({cd['reason']})")
            unblock_dts.append(_until(state["_cooldown_reset_dt"]))
        exhausted_5h = cur_5h >= 100.0
        exhausted_7d = cur_7d >= 100.0
        if exhausted_5h or exhausted_7d:
            status = "BLOCKED"
            if exhausted_5h:
                reasons.append("5h exhausted (100%)")
                unblock_dts.append(_until(state["_resets_5h_dt"]))
            if exhausted_7d:
                reasons.append("7d exhausted (100%)")
                unblock_dts.append(_until(state["_resets_7d_dt"]))
        else:
            over_5h = (cur_5h >= hard_5h) or (proj_5h > hard_5h)
            over_7d = (cur_7d >= hard_7d) or (proj_7d > hard_7d)
            if over_7d:
                status = "BLOCKED"
                if cur_7d >= hard_7d:
                    reasons.append(f"7d {cur_7d:.1f}% >= hard {hard_7d:.0f}%")
                else:
                    reasons.append(f"7d projected {proj_7d:.1f}% > hard {hard_7d:.0f}%")
                unblock_dts.append(_until(state["_resets_7d_dt"]))
            if over_5h:
                if status != "BLOCKED":
                    status = "TIGHT" if allow_reserve else "BLOCKED"
                if cur_5h >= hard_5h:
                    reasons.append(f"5h {cur_5h:.1f}% >= {hard_5h:.0f}% ceiling ({reserve_5h_pct:.0f}% reserve)")
                else:
                    reasons.append(
                        f"5h projected {proj_5h:.1f}% ({cur_5h:.1f}%+{task_weight_5h:.1f}%) > {hard_5h:.0f}% ceiling ({reserve_5h_pct:.0f}% reserve)"
                    )
                if not allow_reserve:
                    unblock_dts.append(_until(state["_resets_5h_dt"]))

    is_measured_5h = bool(state.get("_measured_5h", state["source"] != "ledger-only"))
    is_measured_7d = bool(state.get("_measured_7d", state["source"] != "ledger-only"))
    r7d = state["_resets_7d_dt"]
    elapsed_7d_pct: float | None = None
    weekly_pace_slack: float | None = None
    pace_state = "untracked"
    rem_7d = max(0.0, 100.0 - cur_7d)

    if r7d is not None and r7d > now and pacing_guard:
        hours_left_7d = max(0.01, (r7d - now).total_seconds() / 3600.0)
        elapsed_7d_pct = round(max(0.0, min(100.0, 100.0 * (1.0 - hours_left_7d / weekly_hours))), 2)
        weekly_pace_slack = round(elapsed_7d_pct - cur_7d, 2)
        if proj_7d <= elapsed_7d_pct:
            pace_state = "under_pace"
            score_7d = 50.0 + 0.50 * max(0.0, weekly_pace_slack)
            reasons.append(f"7d-under-pace(+{weekly_pace_slack:.1f}% vs {elapsed_7d_pct:.0f}% wk)")
            if hours_left_7d <= expiring_hrs and weekly_pace_slack > 5.0:
                exp7 = min(
                    20.0,
                    20.0 * min(1.0, weekly_pace_slack / 50.0) * max(0.25, 1.0 - hours_left_7d / (expiring_hrs * 1.2)),
                )
                score_7d = min(105.0, score_7d + exp7)
                reasons.append(f"expiring-7d-surplus(+{exp7:.1f}, {hours_left_7d:.0f}h left)")
        else:
            pace_state = "over_pace"
            over_pace = max(0.0, cur_7d - elapsed_7d_pct)
            score_7d = 0.45 * rem_7d
            reasons.append(f"7d-over-pace(+{over_pace:.1f}% vs {elapsed_7d_pct:.0f}% wk; {rem_7d:.0f}% rem)")
            if cur_7d > soft_7d:
                score_7d -= 1.5 * (cur_7d - soft_7d)
                reasons.append(f"7d>{soft_7d:.0f}%")
    else:
        score_7d = (0.45 * rem_7d + (10.0 if pacing_guard else 0.0)) if is_measured_7d else (0.35 * rem_7d)
        if cur_7d > soft_7d:
            score_7d -= 1.5 * (cur_7d - soft_7d)
            reasons.append(f"7d>{soft_7d:.0f}%")

    usable_5h = max(0.0, hard_5h - cur_5h)
    load_5h = (usable_5h / max(hard_5h, 1.0)) * 100.0
    soft_5h_pen = 0.0
    r5h = state["_resets_5h_dt"]
    hours_left_5h = max(0.01, (r5h - now).total_seconds() / 3600.0) if (r5h is not None and r5h > now) else None
    if cur_5h > soft_5h:
        soft_5h_pen = 1.8 * (cur_5h - soft_5h)
        if hours_left_5h is not None and hours_left_5h < 0.5:
            soft_5h_pen *= 0.7
            reasons.append("5h-reset-imminent")
        reasons.append(f"5h>{soft_5h:.0f}%")

    exp5 = 0.0
    if hours_left_5h is not None and usable_5h >= 10.0 and (pace_state == "under_pace" or cur_7d < soft_7d):
        elapsed_5h = max(0.0, min(100.0, 100.0 * (1.0 - hours_left_5h / session_hours)))
        unused_5h_slack = max(0.0, elapsed_5h - cur_5h)
        if pace_state in ("under_pace", "untracked"):
            exp5 = min(20.0, 0.24 * unused_5h_slack)
            if hours_left_5h <= 1.5 and unused_5h_slack > 15.0:
                exp5 = min(24.0, exp5 + 4.0)
        elif hours_left_5h <= 2.0 and unused_5h_slack > 15.0:
            exp5 = min(18.0, 0.22 * unused_5h_slack)
        else:
            exp5 = min(8.0, 0.10 * unused_5h_slack)
        if exp5 >= 4.0:
            reasons.append(f"unused-5h-expiring(+{exp5:.1f}, {hours_left_5h:.1f}h left)")
    elif (
        is_measured_5h
        and hours_left_5h is None
        and cur_5h == 0.0
        and (pace_state == "under_pace" or (pace_state == "untracked" and cur_7d < soft_7d))
    ):
        exp5 = 6.0
        reasons.append("unused-5h-fresh(+6.0)")

    score_5h = load_5h + exp5 - soft_5h_pen
    burst_pen = 7.0 * sim_slots
    opt_score = 0.52 * score_7d + 0.48 * score_5h - burst_pen

    tier = str(spec.get("tier", "default"))
    requires_user_ok = (tier == "escalate") and not user_model_override
    escalate_rank = 1 if (requires_user_ok and not escalate_ok) else 0
    tier_adj = {"default": 3.0, "fallback": 0.0, "escalate": 2.0 if (risk == "high" and escalate_ok) else -6.0}.get(tier, 0.0)
    effort_adj = {"low": 2.0, "medium": 0.0, "high": -2.0, "xhigh": -4.0}.get(cand_effort, 0.0)
    pool_adj = -(state["priority"] - 10) * 0.1
    tight_pen = -40.0 if status == "TIGHT" else 0.0
    final_score = round(opt_score + tier_adj + effort_adj + pool_adj + tight_pen, 2) if status != "BLOCKED" else -999.0
    unblock_at = max(unblock_dts) if unblock_dts and None not in unblock_dts else None

    cand: dict[str, Any] = {
        "instance": state["instance"],
        "provider": state["provider"],
        "t3_instance_id": state["t3_instance_id"],
        "pool": state["pool"],
        "model": spec["model"],
        "options": eff_options,
        "effort": cand_effort,
        "cost_multiplier": cost_multiplier,
        "tier": tier,
        "requires_user_ok": requires_user_ok,
        "status": status,
        "pace_status": pace_state,
        "score": final_score,
        "weight_5h": task_weight_5h,
        "weight_7d": task_weight_7d,
        "effective_5h_pct": cur_5h,
        "projected_5h_pct": proj_5h,
        "effective_7d_pct": cur_7d,
        "projected_7d_pct": proj_7d,
        "elapsed_7d_pct": elapsed_7d_pct,
        "weekly_pace_slack_pct": weekly_pace_slack,
        "resets_5h_at": state["resets_5h_at"],
        "resets_7d_at": state["resets_7d_at"],
        "source": state["source"],
        "cache_age_mins": state["cache_age_mins"],
        "reasons": reasons,
        "_escalate_rank": escalate_rank,
        "_unknown": state["_unknown"],
        "_unblock_dt": unblock_at,
        "_local_cmd": state.get("_local_cmd"),
    }
    if not is_t3:
        cand["local_cmd"] = state.get("_local_cmd")
    return cand


def runtime_execution_hint(pick: dict[str, Any], is_t3: bool) -> dict[str, Any]:
    if is_t3 and pick.get("t3_instance_id"):
        target = {
            "providerInstanceId": pick["t3_instance_id"],
            "model": pick["model"],
            "options": pick["options"],
        }
        return {
            "runtime": "t3",
            "delegate_task_target": target,
            "t3_thread_configure": {
                "modelSelection": {
                    "instanceId": pick["t3_instance_id"],
                    "model": pick["model"],
                    "options": pick["options"],
                }
            },
        }
    cmd = pick.get("_local_cmd") or pick.get("local_cmd")
    return {
        "runtime": "t3" if is_t3 else "local",
        "local_cmd": None if is_t3 else cmd,
        "note": (
            f"Use instance {pick['instance']} with model {pick['model']}"
            if is_t3 or not cmd
            else f"Launch via local command `{cmd}`"
        ),
    }


def strip_private(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if not k.startswith("_")}


def fmt_reset_short(iso_str: str | None, now: datetime) -> str:
    if not iso_str:
        return "-"
    dt = parse_iso(iso_str)
    secs = int((dt - now).total_seconds())
    if secs <= 0:
        return "now"
    hours, rem = divmod(secs, 3600)
    mins = rem // 60
    if hours >= 48:
        return f"{hours // 24}d{hours % 24}h"
    if hours > 0:
        return f"{hours}h{mins:02d}m"
    return f"{mins}m"


# --- Subcommand Handlers (Stream-Injected for CLI + MCP Thread Safety) ---


def _cmd_status(args: argparse.Namespace, *, out, err) -> int:
    cfg = load_config(resolve_config_path(getattr(args, "config", None)))
    read_only = bool(getattr(args, "read_only", False))
    state_dir = resolve_state_dir(create=not read_only)
    now = utc_now()
    is_t3 = in_t3_runtime()
    with _StateStore(state_dir, read_only=read_only) as store:
        t3_data, cli_map, warnings = run_external_probes(cfg, store, now, no_probe=args.no_probe, is_t3=is_t3)
        with store.lock():
            now = utc_now()
            states, w_lock, _ = load_states_under_lock(
                cfg, store, t3_data, cli_map, now, bucket=args.bucket, is_t3=is_t3
            )
            warnings.extend(w_lock)

    payload = {
        "now": fmt_iso(now),
        "runtime": "t3" if is_t3 else "local",
        "bucket": args.bucket,
        "instances": [strip_private(s) for s in states.values()],
        "warnings": warnings,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2), file=out)
        return 0
    print(f"wayslate quota status ({payload['now']} · runtime={payload['runtime']} · bucket={args.bucket})", file=out)
    print(
        f"{'instance':<16} {'pool':<8} {'5h%':>6} {'avail5h':>7} {'rst5h':>7} {'7d%':>6} {'wkElap':>6} {'pace':>7} {'rst7d':>7} "
        f"{'inflight':>8} {'source':<18} {'note'}",
        file=out,
    )
    for st in states.values():
        note_parts = []
        if not st["enabled"]:
            note_parts.append("DISABLED")
        if st["_unknown"]:
            note_parts.append("USAGE-UNKNOWN")
        if st["cooldown_active"]:
            note_parts.append(f"COOLDOWN({fmt_reset_short(st['cooldown']['reset_at'], now)})")
        if st["cache_age_mins"] is not None:
            note_parts.append(f"age={st['cache_age_mins']:.0f}m")
        if st["effective_5h_pct"] >= st["hard_5h_pct"]:
            note_parts.append(f"5h-RESERVE(<={st['reserve_5h_pct']:.0f}%)")
        elif st["effective_5h_pct"] >= st["soft_5h_pct"]:
            note_parts.append("5h-SOFT")
        if st["pace_status"] == "under_pace":
            note_parts.append("UNDER-PACE")
        elif st["pace_status"] == "over_pace":
            note_parts.append("OVER-PACE")
        if st["effective_7d_pct"] >= st["hard_7d_pct"]:
            note_parts.append("7d-HARD")
        elif st["effective_7d_pct"] >= st["soft_7d_pct"]:
            note_parts.append("7d-SOFT")
        elap_s = f"{st['elapsed_7d_pct']:>5.1f}%" if st["elapsed_7d_pct"] is not None else "     -"
        pace_s = (
            f"{st['weekly_pace_slack_pct']:>+6.1f}%"
            if st["weekly_pace_slack_pct"] is not None
            else "      -"
        )
        print(
            f"{st['instance']:<16} {st['pool']:<8} {st['effective_5h_pct']:>5.1f}% "
            f"{st['usable_5h_pct']:>6.1f}% {fmt_reset_short(st['resets_5h_at'], now):>7} "
            f"{st['effective_7d_pct']:>5.1f}% {elap_s} {pace_s} "
            f"{fmt_reset_short(st['resets_7d_at'], now):>7} "
            f"{'+' + format(st['pending_delta_5h'], '.1f') + '%':>8} "
            f"{st['source']:<18} {' '.join(note_parts)}",
            file=out,
        )
    for w in warnings:
        print(f"warning: {w}", file=err)
    return 0


def _cmd_pick(args: argparse.Namespace, *, out, err) -> int:
    if args.count < 1 or args.count > 50:
        raise QuotaError("--count must be between 1 and 50")
    files = getattr(args, "files", None)
    if files is not None and files < 1:
        raise QuotaError("--files must be >= 1")
    cfg_path = resolve_config_path(getattr(args, "config", None))
    cfg = load_config(cfg_path)
    defaults = cfg.get("defaults") or {}
    weights = {**BUILTIN_WEIGHTS, **(cfg.get("weights") or {})}
    effort_mults = {**BUILTIN_EFFORT_MULTIPLIERS, **(cfg.get("effort_multipliers") or {})}
    routing = (cfg.get("task_routing") or {}).get(args.type)
    if not routing:
        raise QuotaError(f"no [task_routing.{args.type}] configured in {cfg_path.name}")

    size, size_override = resolve_task_size(routing, args.risk, args.size, files)
    base_weight = float(weights.get(size, BUILTIN_WEIGHTS[size]))
    effort_override = getattr(args, "effort", None)
    allow_reserve = bool(getattr(args, "allow_reserve", False) or getattr(args, "allow_tight", False))
    pin_instance = getattr(args, "instance", None)
    pin_model = getattr(args, "model", None)
    read_only = bool(getattr(args, "read_only", False)) and not bool(args.reserve)
    state_dir = resolve_state_dir(create=not read_only)
    now = utc_now()
    is_t3 = in_t3_runtime()

    exclude_providers = {validate_provider_syntax(p) for p in (args.exclude_provider or [])}
    exclude_instances = {validate_instance_syntax(i) for i in (args.exclude_instance or [])}
    if args.provider is not None:
        validate_provider_syntax(args.provider)
    if pin_instance is not None:
        validate_instance_syntax(pin_instance)
        if pin_instance not in cfg["instances"]:
            raise QuotaError(f"unknown --instance: {pin_instance}")
    if args.current_instance is not None:
        validate_instance_syntax(args.current_instance)
        if args.current_instance not in cfg["instances"]:
            raise QuotaError(f"unknown --current-instance: {args.current_instance}")
    if args.pool is not None and not str(args.pool).strip():
        raise QuotaError("invalid --pool: must be non-empty")

    specs = list(routing.get("candidates") or [])
    user_model_override = False
    if pin_model is not None:
        if not str(pin_model).strip():
            raise QuotaError("invalid --model: must be non-empty")
        reject_sensitive(pin_model)
        matched_specs = [s for s in specs if s.get("model") == pin_model]
        if matched_specs:
            specs = matched_specs
            user_model_override = True
        else:
            synth_specs: list[dict[str, Any]] = []
            seen_p: set[str] = set()
            for icfg in cfg["instances"].values():
                prov = icfg["provider"]
                if pin_model in (icfg.get("models") or []) and prov not in seen_p:
                    seen_p.add(prov)
                    synth_specs.append(_synthesize_model_spec(cfg, prov, pin_model))
            if not synth_specs:
                raise QuotaError(f"unknown --model: {pin_model}")
            specs = synth_specs
            user_model_override = True

    needs_3p_any = any(s.get("bucket", "default") == "3p" for s in specs)
    # Only enforce local_cmd presence outside T3 when the config uses local_cmd at all.
    require_local_cmd = any(_instance_local_cmd(icfg) is not None for icfg in cfg["instances"].values())

    with _StateStore(state_dir, read_only=read_only) as store:
        t3_data, cli_map, warnings = run_external_probes(cfg, store, now, no_probe=args.no_probe, is_t3=is_t3)

        with store.lock():
            now = utc_now()
            states_default, w_def, max_seq = load_states_under_lock(
                cfg, store, t3_data, cli_map, now, bucket="default", is_t3=is_t3
            )
            warnings.extend(w_def)
            states_3p: dict[str, dict[str, Any]] | None = None
            if needs_3p_any:
                states_3p, w_3p, _ = load_states_under_lock(
                    cfg, store, t3_data, cli_map, now, bucket="3p", is_t3=is_t3
                )
                warnings.extend(w for w in w_3p if w not in warnings)

            sim_delta_5h: dict[tuple[str, str], float] = {}
            sim_delta_7d: dict[tuple[str, str], float] = {}
            sim_slots: dict[tuple[str, str], int] = {}
            picks: list[dict[str, Any]] = []
            last_ranked: list[dict[str, Any]] = []
            considered_instances: set[str] = set()

            for slot in range(1, args.count + 1):
                scored: list[dict[str, Any]] = []
                for spec in specs:
                    prov = spec["provider"]
                    if prov in exclude_providers:
                        continue
                    if args.provider and prov != args.provider:
                        continue
                    model = spec["model"]
                    bucket = str(spec.get("bucket") or "default")
                    needs_3p = bucket == "3p"
                    st_map = states_3p if needs_3p else states_default
                    assert st_map is not None

                    eff_opts, cand_eff, _ = resolve_candidate_options(spec, args.risk, effort_override)
                    mult = float(effort_mults.get(cand_eff, 1.0))
                    cost_mult = float(spec.get("cost_multiplier", 1.0))
                    task_w5 = round(max(0.5, min(100.0, base_weight * mult * cost_mult)), 2)

                    for inst_name, inst_cfg in cfg["instances"].items():
                        if inst_cfg["provider"] != prov:
                            continue
                        if pin_instance is not None and inst_name != pin_instance:
                            continue
                        if inst_name in exclude_instances:
                            continue
                        if args.pool is not None and inst_cfg.get("pool", "primary") != args.pool:
                            continue
                        models = inst_cfg.get("models") or []
                        if models and model not in models:
                            continue
                        considered_instances.add(inst_name)
                        st = st_map[inst_name]
                        task_w7 = round(task_w5 * float(st.get("_ratio_7d", 1.0 / 6.0)), 2)
                        sc = score_candidate(
                            st,
                            spec,
                            defaults,
                            args.risk,
                            now,
                            is_t3=is_t3,
                            task_weight_5h=task_w5,
                            task_weight_7d=task_w7,
                            eff_options=eff_opts,
                            cand_effort=cand_eff,
                            cost_multiplier=cost_mult,
                            sim_delta_5h=sim_delta_5h.get((inst_name, bucket), 0.0),
                            sim_delta_7d=sim_delta_7d.get((inst_name, bucket), 0.0),
                            sim_slots=sim_slots.get((inst_name, bucket), 0),
                            allow_reserve=allow_reserve,
                            escalate_ok=args.escalate_ok,
                            user_model_override=user_model_override,
                            require_local_cmd=require_local_cmd,
                        )
                        sc["bucket"] = bucket
                        scored.append(sc)

                status_rank = {"OK": 0, "TIGHT": 1, "BLOCKED": 2}
                scored.sort(
                    key=lambda c: (
                        status_rank[c["status"]],
                        c["_escalate_rank"],
                        c["_unknown"],
                        -c["score"],
                        c["instance"],
                        c["model"],
                    )
                )
                last_ranked = scored

                eligible = [c for c in scored if c["status"] != "BLOCKED"]
                if not eligible:
                    break
                chosen = dict(eligible[0])
                chosen["slot"] = slot
                chosen["weight_reserved"] = chosen["weight_5h"]
                chosen["execution"] = runtime_execution_hint(chosen, is_t3)
                picks.append(chosen)
                key = (chosen["instance"], chosen["bucket"])
                sim_delta_5h[key] = sim_delta_5h.get(key, 0.0) + chosen["weight_5h"]
                sim_delta_7d[key] = sim_delta_7d.get(key, 0.0) + chosen["weight_7d"]
                sim_slots[key] = sim_slots.get(key, 0) + 1

            if not considered_instances:
                raise QuotaError(
                    "no candidate matches the requested constraints (check --type, --provider, --instance, --model, --pool, and exclusions)"
                )

            unblock_dts = [
                c["_unblock_dt"]
                for c in last_ranked
                if c["status"] == "BLOCKED" and c.get("_unblock_dt") is not None
            ]
            earliest_reset = fmt_iso(min(unblock_dts)) if unblock_dts else None

            limit_resume_warnings: list[str] = []
            for inst_name in sorted(considered_instances):
                st = states_default[inst_name]
                if st["cooldown_active"] and st["cooldown"]:
                    cd = st["cooldown"]
                    if cd.get("shared_checkout") and cd.get("task_id"):
                        limit_resume_warnings.append(
                            f"{st['instance']} has active cooldown for task {cd['task_id']} in a shared checkout: "
                            "inspect git status or cancel the original task before launching a replacement (auto limit-resume guard)."
                        )

            if not picks:
                action = "wait_for_reset"
            elif any(p["requires_user_ok"] for p in picks) and not args.escalate_ok:
                action = "escalate_needs_ok"
            elif all(p["status"] == "TIGHT" for p in picks):
                action = "throttle"
            elif is_t3 and args.current_instance:
                cur = states_default[args.current_instance]
                cur_cands = [c for c in last_ranked if c["instance"] == args.current_instance]
                cur_blocked = bool(cur_cands) and all(c["status"] == "BLOCKED" for c in cur_cands)
                cur_pressured = (
                    cur["cooldown_active"]
                    or cur_blocked
                    or cur["effective_5h_pct"] >= cur["soft_5h_pct"]
                    or cur["effective_7d_pct"] >= cur["soft_7d_pct"]
                )
                if cur_pressured and picks[0]["instance"] != args.current_instance:
                    action = "reconfigure_thread"
                else:
                    action = "dispatch"
            else:
                action = "dispatch"

            reserved = False
            if args.reserve and picks and action in ("dispatch", "reconfigure_thread", "throttle"):
                next_seq = max_seq
                for p in picks:
                    next_seq += 1
                    res_id = f"res-{secrets.token_hex(6)}"
                    p["reservation_id"] = res_id
                    store.append_jsonl(
                        "events.jsonl",
                        {
                            "seq": next_seq,
                            "ts": fmt_iso(now, precise=True),
                            "kind": "dispatch",
                            "instance": p["instance"],
                            "bucket": p["bucket"],
                            "type": args.type,
                            "size": size,
                            "effort": p["effort"],
                            "weight": p["weight_5h"],
                            "model": p["model"],
                            "task_id": res_id,
                            "runtime": "t3" if is_t3 else "local",
                        },
                    )
                reserved = True

    clean_picks = [strip_private(p) for p in picks]
    clean_candidates = [strip_private(c) for c in last_ranked[:10]]
    primary_weight = clean_picks[0]["weight_5h"] if clean_picks else base_weight
    result = {
        "now": fmt_iso(now),
        "runtime": "t3" if is_t3 else "local",
        "type": args.type,
        "risk": args.risk,
        "size": size,
        "base_weight": base_weight,
        "weight": primary_weight,
        "sizing": {
            "size": size,
            "base_weight_5h": base_weight,
            "auto_sized": not size_override,
            "size_override": size_override,
            "effort_override": effort_override,
            "files": files,
        },
        "overrides": {
            "size": args.size,
            "effort": effort_override,
            "allow_reserve": allow_reserve,
            "instance": pin_instance,
            "model": pin_model,
            "escalate_ok": bool(args.escalate_ok),
        },
        "requested_count": args.count,
        "allocated_count": len(clean_picks),
        "reserved": reserved,
        "action": action,
        "earliest_reset_at": earliest_reset,
        "limit_resume_warnings": limit_resume_warnings,
        "picks": clean_picks,
        "candidates": clean_candidates,
        "warnings": warnings,
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2), file=out)
        return 0

    ov_tags = [k for k, v in result["overrides"].items() if v]
    ov_str = f" · overrides={','.join(ov_tags)}" if ov_tags else ""
    print(
        f"action: {action} · type={args.type} · risk={args.risk} · size={size} (w={primary_weight}%) · "
        f"allocated={len(clean_picks)}/{args.count}{' [RESERVED]' if reserved else ''}{ov_str}",
        file=out,
    )
    if clean_picks:
        for p in clean_picks:
            esc = " [USER OK NEEDED: escalate]" if p["requires_user_ok"] else ""
            why = ", ".join(p["reasons"]) if p["reasons"] else "healthy headroom"
            rid = f" · res={p['reservation_id']}" if p.get("reservation_id") else ""
            print(
                f"  slot {p['slot']}: {p['instance']} · {p['model']} ({p['tier']}, effort={p['effort']}, w={p['weight_5h']}%) · "
                f"score={p['score']} · 5h={p['effective_5h_pct']:.1f}%->{p['projected_5h_pct']:.1f}% · "
                f"7d={p['effective_7d_pct']:.1f}% · [{p['source']}] · {why}{rid}{esc}",
                file=out,
            )
    else:
        print(f"  no eligible candidates · earliest reset: {earliest_reset or 'unknown'}", file=out)
    for lw in limit_resume_warnings:
        print(f"  LIMIT-RESUME GUARD: {lw}", file=out)
    for w in warnings:
        print(f"warning: {w}", file=err)
    return 0


def _cmd_record(args: argparse.Namespace, *, out, err) -> int:
    cfg = load_config(resolve_config_path(getattr(args, "config", None)))
    inst = validate_instance_syntax(args.instance)
    if inst not in cfg["instances"]:
        raise QuotaError(f"unknown instance: {inst}")
    reject_sensitive(args.note, args.task_id, args.model)
    if args.model is not None and not str(args.model).strip():
        raise QuotaError("invalid --model: must be non-empty")
    weights = {**BUILTIN_WEIGHTS, **(cfg.get("weights") or {})}
    effort_mults = {**BUILTIN_EFFORT_MULTIPLIERS, **(cfg.get("effort_multipliers") or {})}
    if args.weight is not None:
        weight = float(args.weight)
    else:
        base = float(weights[args.size])
        mult = float(effort_mults.get(getattr(args, "effort", None) or "medium", 1.0))
        prov = cfg["instances"][inst]["provider"]
        cost_mult = _lookup_model_cost_multiplier(cfg, prov, args.model, args.type)
        weight = round(max(0.5, min(100.0, base * mult * cost_mult)), 2)
    if not math.isfinite(weight) or weight <= 0 or weight > 100:
        raise QuotaError("--weight must be in (0, 100]")

    defaults = {**BUILTIN_DEFAULTS, **(cfg.get("defaults") or {})}
    # Look as far back as the 5h window counts, or the same task would count twice in it.
    session_mins = float((cfg["instances"][inst].get("windows") or {}).get("session_mins", 300))
    ttl_mins = max(session_mins, float(cfg["instances"][inst].get("reservation_ttl_mins", defaults["reservation_ttl_mins"])))
    state_dir = resolve_state_dir()
    task_id = args.task_id or f"res-{secrets.token_hex(6)}"

    with _StateStore(state_dir) as store:
        with store.lock():
            now = utc_now()
            events, _, max_seq = store.read_events("events.jsonl", since=now - timedelta(minutes=ttl_mins))
            if args.task_id:  # a no-op while the task runs. After its `complete`, it is another attempt that spends again
                running = False
                for ev in events:
                    if (
                        ev.get("instance") == inst
                        and ev.get("bucket", "default") == args.bucket
                        and str(ev.get("task_id") or "") == args.task_id
                    ):
                        running = ev.get("kind") == "dispatch" or (running and ev.get("kind") != "complete")
                if running:
                    print(f"already recorded dispatch: {inst} · task={args.task_id} (idempotent no-op)", file=out)
                    return 0
            row = {
                "seq": max_seq + 1,
                "ts": fmt_iso(now, precise=True),
                "kind": "dispatch",
                "instance": inst,
                "bucket": args.bucket,
                "type": args.type,
                "size": args.size,
                "weight": round(weight, 2),
                "model": args.model or "",
                "task_id": task_id,
                "runtime": "t3" if in_t3_runtime() else "local",
                "note": (args.note or "")[:200],
            }
            store.append_jsonl("events.jsonl", row)
    print(f"recorded dispatch: {inst} · {args.type} · weight={row['weight']}% · task={task_id}", file=out)
    return 0


def settle_instance(
    instance: str,
    *,
    task_id: str = "",
    bucket: str = "default",
    tokens: int | None = None,
    config_path: str | Path | None = None,
    out=None,
    err=None,
) -> int:
    ns = argparse.Namespace(
        instance=instance,
        task_id=task_id or None,
        bucket=bucket,
        tokens=tokens,
        config=config_path,
    )
    return _cmd_complete(ns, out=sys.stdout if out is None else out, err=sys.stderr if err is None else err)


def _cmd_complete(args: argparse.Namespace, *, out, err) -> int:
    cfg = load_config(resolve_config_path(getattr(args, "config", None)))
    inst = validate_instance_syntax(args.instance)
    if inst not in cfg["instances"]:
        raise QuotaError(f"unknown instance: {inst}")
    reject_sensitive(args.task_id)
    if args.tokens is not None and args.tokens < 0:
        raise QuotaError("--tokens must be >= 0")

    state_dir = resolve_state_dir()
    with _StateStore(state_dir) as store:
        with store.lock():
            now = utc_now()
            _, _, max_seq = store.read_events("events.jsonl", since=now - timedelta(days=8))
            row = {
                "seq": max_seq + 1,
                "ts": fmt_iso(now, precise=True),
                "kind": "complete",
                "instance": inst,
                "bucket": args.bucket,
                "task_id": args.task_id or "",
                "tokens": args.tokens,
            }
            store.append_jsonl("events.jsonl", row)
    print(
        f"recorded completion: {inst} (bucket={args.bucket})"
        + (f" · task={args.task_id}" if args.task_id else ""),
        file=out,
    )
    return 0


def _cmd_cooldown(args: argparse.Namespace, *, out, err) -> int:
    cfg = load_config(resolve_config_path(getattr(args, "config", None)))
    inst = validate_instance_syntax(args.instance)
    if inst not in cfg["instances"]:
        raise QuotaError(f"unknown instance: {inst}")
    reject_sensitive(args.reason, args.task_id)
    now = utc_now()
    try:
        reset_dt = parse_timestamp_or_rel(args.reset_at, now)
    except ValueError as exc:
        raise QuotaError(f"invalid --reset-at: {exc}") from exc
    if reset_dt <= now:
        raise QuotaError("--reset-at must be in the future")

    state_dir = resolve_state_dir()
    with _StateStore(state_dir) as store:
        with store.lock():
            now_locked = utc_now()
            entry = {
                "recorded_at": fmt_iso(now_locked, precise=True),
                "reset_at": fmt_iso(reset_dt),
                "reason": (args.reason or "rate-limit")[:120],
                "task_id": args.task_id or "",
                "shared_checkout": bool(args.shared_checkout),
            }
            doc = store.read_json("cooldowns.json", {}, fail_on_corrupt=True)
            doc[inst] = entry
            store.atomic_write_json("cooldowns.json", doc)
    print(f"cooldown armed: {inst} until {entry['reset_at']}", file=out)
    if entry["shared_checkout"] and entry["task_id"]:
        print(
            "NOTE: inspect git status or cancel "
            f"{entry['task_id']} before launching a replacement in a shared checkout (auto limit-resume guard).",
            file=out,
        )
    return 0


def _future_iso_or_none(raw: Any, now: datetime) -> str | None:
    if not isinstance(raw, str):
        return None
    try:
        dt = parse_iso(raw)
        return fmt_iso(dt) if dt > now else None
    except ValueError:
        return None


def _cmd_set(args: argparse.Namespace, *, out, err) -> int:
    cfg = load_config(resolve_config_path(getattr(args, "config", None)))
    inst = validate_instance_syntax(args.instance)
    if inst not in cfg["instances"]:
        raise QuotaError(f"unknown instance: {inst}")
    reject_sensitive(args.note)
    if args.used_5h is None and args.used_7d is None:
        raise QuotaError("provide at least one of --used-5h or --used-7d")
    for label, val in (("--used-5h", args.used_5h), ("--used-7d", args.used_7d)):
        if val is not None and (not math.isfinite(val) or val < 0 or val > 100):
            raise QuotaError(f"{label} must be in [0, 100]")

    now_pre = utc_now()
    r5h = r7d = None
    try:
        if args.reset_5h:
            r5h = parse_timestamp_or_rel(args.reset_5h, now_pre)
            if r5h <= now_pre:
                raise QuotaError("--reset-5h must be in the future")
        if args.reset_7d:
            r7d = parse_timestamp_or_rel(args.reset_7d, now_pre)
            if r7d <= now_pre:
                raise QuotaError("--reset-7d must be in the future")
    except ValueError as exc:
        raise QuotaError(f"invalid reset timestamp: {exc}") from exc

    state_dir = resolve_state_dir()
    key = f"{inst}|{args.bucket}"
    with _StateStore(state_dir) as store:
        with store.lock():
            now = utc_now()
            _, _, max_seq = store.read_events("events.jsonl")
            doc = store.read_json("snapshots.json", {})
            manual = doc["manual"] = _table(doc, "manual")
            prev = manual.get(key) if isinstance(manual.get(key), dict) else {}

            win_cfg = cfg["instances"][inst].get("windows") or {}
            session_mins = int(win_cfg.get("session_mins", 300))
            weekly_mins = int(win_cfg.get("weekly_mins", 10080))

            def _renewed(raw: Any, window_mins: int) -> dict[str, Any] | None:
                """The empty window that began at a past reset, while that window lasts. It keeps the reset, so a measurement still beats it."""
                with contextlib.suppress(ValueError):
                    if (now - parse_iso(raw)).total_seconds() < window_mins * 60:
                        return {"ts": raw, "events_seq": None, "used": 0.0, "reset_at": raw}
                return None

            def _keep_window(win_key: str, legacy_u: str, legacy_r: str, max_age_mins: int) -> dict[str, Any] | None:
                sub = prev.get(win_key)
                if isinstance(sub, dict):
                    r_ok = _future_iso_or_none(sub.get("reset_at"), now)
                    if sub.get("reset_at") is not None and r_ok is None:
                        return _renewed(sub["reset_at"], max_age_mins)
                    if sub.get("reset_at") is None and isinstance(sub.get("ts"), str):
                        with contextlib.suppress(ValueError):
                            if (now - parse_iso(sub["ts"])).total_seconds() >= max_age_mins * 60:
                                return None
                    return {
                        "ts": sub.get("ts"),
                        "events_seq": sub.get("events_seq"),
                        "used": sub.get("used"),
                        "reset_at": r_ok,
                    }
                if prev.get(legacy_u) is not None and isinstance(prev.get("ts"), str):
                    r_ok = _future_iso_or_none(prev.get(legacy_r), now)
                    if prev.get(legacy_r) is not None and r_ok is None:
                        return _renewed(prev[legacy_r], max_age_mins)
                    if prev.get(legacy_r) is None:
                        with contextlib.suppress(ValueError):
                            if (now - parse_iso(prev["ts"])).total_seconds() >= max_age_mins * 60:
                                return None
                    return {
                        "ts": prev.get("ts"),
                        "events_seq": prev.get("events_seq"),
                        "used": prev.get(legacy_u),
                        "reset_at": r_ok,
                    }
                return None

            w5 = _keep_window("w5", "used_5h", "reset_5h", session_mins)
            w7 = _keep_window("w7", "used_7d", "reset_7d", weekly_mins)
            now_iso = fmt_iso(now, precise=True)
            if args.used_5h is not None:
                w5 = {
                    "ts": now_iso,
                    "events_seq": max_seq,
                    "used": args.used_5h,
                    "reset_at": fmt_iso(r5h) if r5h is not None else (_future_iso_or_none(w5["reset_at"], now) if w5 else None),
                }
            elif r5h is not None and w5 is not None and w5["ts"] != w5["reset_at"]:  # an empty window has no reading to date
                w5["reset_at"] = fmt_iso(r5h)

            if args.used_7d is not None:
                w7 = {
                    "ts": now_iso,
                    "events_seq": max_seq,
                    "used": args.used_7d,
                    "reset_at": fmt_iso(r7d) if r7d is not None else (_future_iso_or_none(w7["reset_at"], now) if w7 else None),
                }
            elif r7d is not None and w7 is not None and w7["ts"] != w7["reset_at"]:  # an empty window has no reading to date
                w7["reset_at"] = fmt_iso(r7d)

            entry: dict[str, Any] = {"note": (args.note or prev.get("note") or "")[:160]}
            if w5 is not None:
                entry["w5"] = w5
            if w7 is not None:
                entry["w7"] = w7
            manual[key] = entry
            store.atomic_write_json("snapshots.json", doc)

    u5 = (entry.get("w5") or {}).get("used")
    u7 = (entry.get("w7") or {}).get("used")
    print(f"snapshot saved: {inst} (bucket={args.bucket}) · 5h={u5}% · 7d={u7}%", file=out)
    return 0


def _cmd_gc(args: argparse.Namespace, *, out, err) -> int:
    if args.days < 1:
        raise QuotaError("--days must be >= 1")
    cfg_path = resolve_config_path(getattr(args, "config", None))
    longest = _longest_window(load_config(cfg_path) if cfg_path.is_file() else None)
    keep = max(timedelta(days=args.days), longest)
    state_dir = resolve_state_dir()
    now = utc_now()
    cutoff = now - keep
    pruned_events = 0
    pruned_cooldowns = 0
    with _StateStore(state_dir) as store:
        with store.lock():
            events, skipped, _ = store.read_events("events.jsonl")
            kept = []
            for ev in events:
                if ev["_ts"] >= cutoff:
                    kept.append({k: v for k, v in ev.items() if not k.startswith("_")})
                else:
                    pruned_events += 1
            if (state_dir / "events.jsonl").exists():
                content = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept)
                store.atomic_write_text("events.jsonl", content)

            cds = store.read_json("cooldowns.json", {}, fail_on_corrupt=True)
            active_cds = {}
            for k, v in cds.items():
                try:
                    if isinstance(v, dict) and parse_iso(v["reset_at"]) > now:
                        active_cds[k] = v
                    else:
                        pruned_cooldowns += 1
                except (KeyError, TypeError, ValueError):
                    pruned_cooldowns += 1
            if pruned_cooldowns:
                store.atomic_write_json("cooldowns.json", active_cds)
    print(
        f"gc complete: pruned {pruned_events} old events (+{skipped} malformed), {pruned_cooldowns} expired cooldowns",
        file=out,
    )
    if keep > timedelta(days=args.days):
        print(f"kept the last {keep / timedelta(days=1):g} days instead of {args.days}, because a usage window still counts them", file=out)
    return 0


def _state_problem(store: _StateStore, fname: str) -> str | None:
    """What stops or weakens the other commands in a state file, and how to get out of it."""
    if fname == "events.jsonl":
        skipped = store.read_events(fname)[1]
        return f"events.jsonl has {skipped} unreadable row(s), which do not count. `wayslate quota gc` drops them" if skipped else None
    try:
        doc = store.read_json(fname, {}, fail_on_corrupt=True)
    except QuotaError:
        lost = "the active cooldowns" if fname == "cooldowns.json" else "the manual snapshots"
        stops = ", so `quota pick` stops" if fname == "cooldowns.json" else " and is ignored"
        return f"{fname} is corrupted{stops}. Repair it, or delete it and lose {lost}"
    if fname == "snapshots.json":
        wrong = [key for key in ("manual", "_usage_cache", "_t3_cache") if key in doc and not isinstance(doc[key], dict)]
        return f"snapshots.json holds a wrong type in {', '.join(wrong)}, which is ignored" if wrong else None
    bad = 0
    for entry in doc.values():
        try:
            parse_iso(entry["reset_at"])
        except (KeyError, TypeError, ValueError):
            bad += 1
    return f"cooldowns.json has {bad} corrupted entry(ies), so `quota pick` stops. `wayslate quota gc` drops them" if bad else None


def _cmd_doctor(args: argparse.Namespace, *, out, err) -> int:
    issues: list[str] = []
    checks: dict[str, Any] = {}
    cfg_path = resolve_config_path(getattr(args, "config", None))
    cfg = None
    if not cfg_path.is_file():
        issues.append(f"config not found: {cfg_path}")
    else:
        raw_cfg = cfg_path.read_bytes().decode("utf-8-sig")
        if has_secret(raw_cfg):
            issues.append(f"{cfg_path.name} matched secret screening")
        if EMAIL_RE.search(raw_cfg):
            issues.append(f"{cfg_path.name} contains an email-like string; remove PII")
        try:
            cfg = load_config(cfg_path, check_email=False)
        except QuotaError as exc:
            msg = str(exc)
            issues.append(f"{cfg_path.name}: invalid config (sensitive detail omitted)" if contains_sensitive(msg) else msg)
        if cfg is not None:
            for _, text in walk_strings(cfg):
                if EMAIL_RE.search(text):
                    issues.append(f"{cfg_path.name} contains a decoded email-like string (omitted)")
                    break
            for _, text in walk_strings(cfg):
                if has_secret(text):
                    issues.append(f"{cfg_path.name} contains a decoded secret-like string (omitted)")
                    break

    checks["config"] = str(cfg_path)
    checks["instances"] = sorted(cfg["instances"].keys()) if cfg else []

    state_dir = resolve_state_dir(create=False)
    checks["state_dir"] = str(state_dir)
    with _StateStore(state_dir, read_only=True) as store:
        for fname in ("events.jsonl", "cooldowns.json", "snapshots.json"):
            fp = state_dir / fname
            if common.is_link(fp):
                issues.append(f"{fname} is a symlink or junction")
                continue
            if not fp.exists():
                continue
            if os.name != "nt":
                mode = stat.S_IMODE(fp.lstat().st_mode)
                if mode & 0o007:
                    issues.append(f"{fname} is world-accessible ({oct(mode)})")
            try:
                text = store.read_text_or_none(fname) or ""
            except QuotaError as exc:
                issues.append(str(exc))
                continue
            if has_secret(text):
                issues.append(f"{fname} matched secret screening")
            if EMAIL_RE.search(text):
                issues.append(f"{fname} contains an email-like string")
            if problem := _state_problem(store, fname):
                issues.append(problem)

    if args.no_probe:
        t3_data, t3_err = None, "skipped (--no-probe)"
    elif cfg is not None and any(icfg.get("t3_instance_id") for icfg in cfg["instances"].values()):
        t3_data, t3_err = probe_t3_limits()
    else:
        t3_data, t3_err = None, "not configured"
    checks["runtime"] = "t3" if in_t3_runtime() else "local"
    checks["t3_probe"] = "ok" if t3_data is not None else f"unavailable ({t3_err})"
    if t3_data is not None and cfg is not None:
        checks["t3_mapped_instances"] = {
            name: (icfg.get("t3_instance_id") in t3_data)
            for name, icfg in cfg["instances"].items()
            if icfg.get("t3_instance_id")
        }
    for name, icfg in (cfg["instances"] if cfg is not None and not args.no_probe else {}).items():
        if not icfg.get("enabled", True):
            continue
        entry = (t3_data or {}).get(icfg.get("t3_instance_id"))
        if entry is None and icfg.get("usage_cmd") and not in_t3_runtime():
            entry, cli_err = probe_usage_cli_uncached(icfg, utc_now())
            if cli_err:
                issues.append(f"{name}: {cli_err}")
        problems: list[str] = []
        for bucket in BUCKETS if isinstance(icfg.get("t3_windows_3p"), dict) else ("default",):
            problems.extend(_reading_windows(icfg, entry, t3_data is not None, bucket, utc_now())[1].values())
        issues.extend(f"{name}: {problem}" for problem in dict.fromkeys(problems))

    checks["ok"] = len(issues) == 0
    checks["issues"] = issues
    if args.json:
        print(json.dumps(checks, ensure_ascii=False, indent=2), file=out)
    else:
        print(f"wayslate quota doctor: {'OK' if checks['ok'] else 'ISSUES FOUND'}", file=out)
        print(f"  config:    {checks['config']} ({len(checks['instances'])} instances)", file=out)
        print(f"  state_dir: {checks['state_dir']}", file=out)
        print(f"  runtime:   {checks['runtime']} · t3_probe={checks['t3_probe']}", file=out)
        for issue in issues:
            print(f"  ISSUE: {issue}", file=out)
    return 0 if not issues else 1


def run(args: argparse.Namespace, *, out=None, err=None) -> int:
    out = sys.stdout if out is None else out
    err = sys.stderr if err is None else err
    handlers = {
        "status": _cmd_status,
        "pick": _cmd_pick,
        "record": _cmd_record,
        "complete": _cmd_complete,
        "cooldown": _cmd_cooldown,
        "set": _cmd_set,
        "gc": _cmd_gc,
        "doctor": _cmd_doctor,
    }
    try:
        return handlers[args.quota_cmd](args, out=out, err=err)
    except QuotaError as exc:
        print(str(exc), file=err)
        return exc.code


def register(commands) -> None:
    p = commands.add_parser("quota", help="adaptive multi-agent quota-aware routing (5h & 7d windows)")
    sp = p.add_subparsers(dest="quota_cmd", required=True, metavar="<action>")

    def _add_cfg(sub) -> None:
        sub.add_argument("--config", help="path to quota.toml (default: $WAYSLATE_HOME/config/quota.toml)")

    st = sp.add_parser("status", help="show effective 5h and 7d quota pressure per instance")
    _add_cfg(st)
    st.add_argument("--json", action="store_true")
    st.add_argument("--no-probe", action="store_true", help="run no probe and use the last saved readings")
    st.add_argument("--bucket", choices=BUCKETS, default="default")
    st.set_defaults(run=run)

    pk = sp.add_parser("pick", help="rank and allocate candidate instances for a task or parallel wave")
    _add_cfg(pk)
    pk.add_argument("--type", required=True, choices=TYPES)
    pk.add_argument("--risk", required=True, choices=("low", "high"))
    pk.add_argument("--size", choices=SIZES)
    pk.add_argument("--files", type=int)
    pk.add_argument("--effort", choices=EFFORTS)
    pk.add_argument("--count", type=int, default=1)
    pk.add_argument("--exclude-provider", action="append")
    pk.add_argument("--exclude-instance", action="append")
    pk.add_argument("--current-instance")
    pk.add_argument("--pool")
    pk.add_argument("--provider")
    pk.add_argument("--instance")
    pk.add_argument("--model")
    pk.add_argument("--allow-reserve", "--allow-tight", dest="allow_reserve", action="store_true")
    pk.add_argument("--escalate-ok", action="store_true")
    pk.add_argument("--reserve", action="store_true")
    pk.add_argument("--no-probe", action="store_true", help="run no probe and use the last saved readings")
    pk.add_argument("--json", action="store_true")
    pk.set_defaults(run=run)

    rc = sp.add_parser("record", help="record a dispatched task into the local sliding ledger")
    _add_cfg(rc)
    rc.add_argument("--instance", required=True)
    rc.add_argument("--type", required=True, choices=TYPES)
    rc.add_argument("--size", choices=SIZES, default="medium")
    rc.add_argument("--effort", choices=EFFORTS)
    rc.add_argument("--weight", type=float)
    rc.add_argument("--model")
    rc.add_argument("--task-id")
    rc.add_argument("--bucket", choices=BUCKETS, default="default")
    rc.add_argument("--note")
    rc.set_defaults(run=run)

    cp = sp.add_parser("complete", help="record that a dispatched task ended (its work stays counted)")
    _add_cfg(cp)
    cp.add_argument("--instance", required=True)
    cp.add_argument("--task-id")
    cp.add_argument("--bucket", choices=BUCKETS, default="default")
    cp.add_argument("--tokens", type=int)
    cp.set_defaults(run=run)

    cd = sp.add_parser("cooldown", help="block an instance until rate-limit reset_at")
    _add_cfg(cd)
    cd.add_argument("--instance", required=True)
    cd.add_argument("--reset-at", required=True, help="time with its zone (2026-01-31T14:00-03:00, or Z for UTC), or how long from now (+2h30m)")
    cd.add_argument("--reason")
    cd.add_argument("--task-id")
    cd.add_argument("--shared-checkout", action="store_true")
    cd.set_defaults(run=run)

    sv = sp.add_parser("set", help="record a manual Tier-3 quota snapshot")
    _add_cfg(sv)
    sv.add_argument("instance")
    sv.add_argument("--used-5h", type=float)
    sv.add_argument("--reset-5h", help="time with its zone, or how long from now (+2h30m)")
    sv.add_argument("--used-7d", type=float)
    sv.add_argument("--reset-7d", help="time with its zone, or how long from now (+3d4h)")
    sv.add_argument("--bucket", choices=BUCKETS, default="default")
    sv.add_argument("--note")
    sv.set_defaults(run=run)

    gc = sp.add_parser("gc", help="prune old ledger events and expired cooldowns")
    _add_cfg(gc)
    gc.add_argument("--days", type=int, default=14)
    gc.set_defaults(run=run)

    dr = sp.add_parser("doctor", help="validate config/quota.toml, state hygiene, and probes")
    _add_cfg(dr)
    dr.add_argument("--no-probe", action="store_true")
    dr.add_argument("--json", action="store_true")
    dr.set_defaults(run=run)
