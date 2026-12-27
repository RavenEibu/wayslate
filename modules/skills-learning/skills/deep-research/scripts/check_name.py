#!/usr/bin/env python3
"""Deterministic, stdlib-only multi-registry & domain collision checker.

Checks candidate project/brand/package names in parallel across:
  - Package registries: PyPI, npm, crates.io, RubyGems, Homebrew (formula + cask)
  - Code forges: GitHub (repo search + user/org handle), GitLab.com, Codeberg
  - Domains (DNS + HTTP probe): .com, .dev, .io, .ai, .org, .app, get<name>.com, use<name>.com

Zero third-party dependencies. Never treats errors or rate limits as FREE:
unresolved checks are explicitly reported as UNCHECKED.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Callable

UA = "deep-research-check-name/1.0 (+https://github.com/RavenEibu/wayslate)"
TIMEOUT = 7.0
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")


@dataclass
class CheckResult:
    candidate: str
    category: str
    source: str
    status: str  # FREE | TAKEN | HIT | UNCHECKED
    detail: str
    url: str


def _http_json(url: str) -> tuple[int, object | None, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw), ""
            except json.JSONDecodeError:
                return resp.status, None, "non-json response"
    except urllib.error.HTTPError as exc:
        return exc.code, None, str(exc.reason)
    except Exception as exc:
        return 0, None, f"{type(exc).__name__}: {exc}"


def _check_pypi(name: str) -> CheckResult:
    url = f"https://pypi.org/pypi/{urllib.parse.quote(name)}/json"
    code, data, err = _http_json(url)
    if code == 404:
        return CheckResult(name, "registry", "PyPI", "FREE", "404 Not Found", url)
    if code == 200 and isinstance(data, dict):
        info = data.get("info") or {}
        ver = info.get("version") or "?"
        summary = (info.get("summary") or "").strip()[:80]
        return CheckResult(name, "registry", "PyPI", "TAKEN", f"v{ver}: {summary}", f"https://pypi.org/project/{name}/")
    return CheckResult(name, "registry", "PyPI", "UNCHECKED", f"HTTP {code} ({err})", url)


def _check_npm(name: str) -> CheckResult:
    url = f"https://registry.npmjs.org/{urllib.parse.quote(name)}"
    code, data, err = _http_json(url)
    if code == 404:
        return CheckResult(name, "registry", "npm", "FREE", "404 Not Found", url)
    if code == 200 and isinstance(data, dict):
        desc = (data.get("description") or "").strip()[:80]
        latest = (data.get("dist-tags") or {}).get("latest", "?")
        return CheckResult(name, "registry", "npm", "TAKEN", f"v{latest}: {desc}", f"https://www.npmjs.com/package/{name}")
    return CheckResult(name, "registry", "npm", "UNCHECKED", f"HTTP {code} ({err})", url)


def _check_crates(name: str) -> CheckResult:
    url = f"https://crates.io/api/v1/crates/{urllib.parse.quote(name)}"
    code, data, err = _http_json(url)
    if code == 404:
        return CheckResult(name, "registry", "crates.io", "FREE", "404 Not Found", url)
    if code == 200 and isinstance(data, dict):
        crate = data.get("crate") or {}
        dl = crate.get("downloads", 0)
        desc = (crate.get("description") or "").strip()[:70]
        return CheckResult(name, "registry", "crates.io", "TAKEN", f"downloads={dl}: {desc}", f"https://crates.io/crates/{name}")
    return CheckResult(name, "registry", "crates.io", "UNCHECKED", f"HTTP {code} ({err})", url)


def _check_rubygems(name: str) -> CheckResult:
    url = f"https://rubygems.org/api/v1/gems/{urllib.parse.quote(name)}.json"
    code, data, err = _http_json(url)
    if code == 404:
        return CheckResult(name, "registry", "RubyGems", "FREE", "404 Not Found", url)
    if code == 200 and isinstance(data, dict):
        ver = data.get("version", "?")
        info = (data.get("info") or "").strip()[:70]
        return CheckResult(name, "registry", "RubyGems", "TAKEN", f"v{ver}: {info}", f"https://rubygems.org/gems/{name}")
    return CheckResult(name, "registry", "RubyGems", "UNCHECKED", f"HTTP {code} ({err})", url)


def _check_homebrew(name: str) -> CheckResult:
    f_url = f"https://formulae.brew.sh/api/formula/{urllib.parse.quote(name)}.json"
    c_url = f"https://formulae.brew.sh/api/cask/{urllib.parse.quote(name)}.json"
    fc, fd, fe = _http_json(f_url)
    if fc == 200 and isinstance(fd, dict):
        return CheckResult(name, "registry", "Homebrew", "TAKEN", f"formula: {(fd.get('desc') or '')[:70]}", f_url)
    cc, cd, ce = _http_json(c_url)
    if cc == 200 and isinstance(cd, dict):
        return CheckResult(name, "registry", "Homebrew", "TAKEN", f"cask: {(cd.get('desc') or '')[:70]}", c_url)
    if fc == 404 and cc == 404:
        return CheckResult(name, "registry", "Homebrew", "FREE", "no formula or cask", f_url)
    return CheckResult(name, "registry", "Homebrew", "UNCHECKED", f"formula={fc} ({fe}), cask={cc} ({ce})", f_url)


def _check_github_user(name: str) -> CheckResult:
    url = f"https://api.github.com/users/{urllib.parse.quote(name)}"
    code, data, err = _http_json(url)
    if code == 404:
        return CheckResult(name, "forge", "GitHub handle", "FREE", "404 Not Found", f"https://github.com/{name}")
    if code == 200 and isinstance(data, dict):
        kind = data.get("type", "User")
        repos = data.get("public_repos", 0)
        return CheckResult(name, "forge", "GitHub handle", "TAKEN", f"{kind}, public_repos={repos}", data.get("html_url") or f"https://github.com/{name}")
    return CheckResult(name, "forge", "GitHub handle", "UNCHECKED", f"HTTP {code} ({err})", url)


def _check_github_repos(name: str) -> CheckResult:
    q = urllib.parse.quote(f"{name} in:name")
    url = f"https://api.github.com/search/repositories?q={q}&sort=stars&per_page=5"
    code, data, err = _http_json(url)
    if code == 200 and isinstance(data, dict):
        items = data.get("items") or []
        total = data.get("total_count", len(items))
        if total == 0 and data.get("incomplete_results"):  # the search ran out of time, so it proves nothing
            return CheckResult(name, "forge", "GitHub repos", "UNCHECKED", "GitHub did not finish the search", f"https://github.com/search?q={q}&type=repositories")
        if total == 0:
            return CheckResult(name, "forge", "GitHub repos", "FREE", "0 matches", f"https://github.com/search?q={q}&type=repositories")
        top = ", ".join(f"{it.get('full_name')} ({it.get('stargazers_count', 0)}*)" for it in items[:3])
        return CheckResult(name, "forge", "GitHub repos", "HIT", f"{total} total; top: {top}", f"https://github.com/search?q={q}&type=repositories")
    return CheckResult(name, "forge", "GitHub repos", "UNCHECKED", f"HTTP {code} ({err})", url)


def _check_gitlab(name: str) -> CheckResult:
    q = urllib.parse.quote(name)
    url = f"https://gitlab.com/api/v4/projects?search={q}&per_page=5&order_by=star_count&sort=desc"
    code, data, err = _http_json(url)
    if code == 200 and isinstance(data, list):
        exact = [p for p in data if name in (p.get("path") or "").lower() or name in (p.get("name") or "").lower()]
        if not exact:
            return CheckResult(name, "forge", "GitLab.com", "FREE", "0 name matches", f"https://gitlab.com/explore/projects?name={q}")
        top = ", ".join(f"{p.get('path_with_namespace')} ({p.get('star_count', 0)}*)" for p in exact[:3])
        return CheckResult(name, "forge", "GitLab.com", "HIT", f"{len(exact)} matches: {top}", f"https://gitlab.com/explore/projects?name={q}")
    return CheckResult(name, "forge", "GitLab.com", "UNCHECKED", f"HTTP {code} ({err})", url)


def _check_codeberg(name: str) -> CheckResult:
    q = urllib.parse.quote(name)
    url = f"https://codeberg.org/api/v1/repos/search?q={q}&limit=5"
    code, data, err = _http_json(url)
    if code == 200 and isinstance(data, dict):
        items = data.get("data") or []
        if not items:
            return CheckResult(name, "forge", "Codeberg", "FREE", "0 matches", f"https://codeberg.org/explore/repos?q={q}")
        top = ", ".join(f"{it.get('full_name')} ({it.get('stars_count', 0)}*)" for it in items[:3])
        return CheckResult(name, "forge", "Codeberg", "HIT", f"{len(items)} matches: {top}", f"https://codeberg.org/explore/repos?q={q}")
    return CheckResult(name, "forge", "Codeberg", "UNCHECKED", f"HTTP {code} ({err})", url)


def _check_domain(name: str, domain: str) -> CheckResult:
    url = f"https://{domain}"
    try:
        infos = socket.getaddrinfo(domain, 443, type=socket.SOCK_STREAM)
        ips = sorted({info[4][0] for info in infos})
    except socket.gaierror as exc:
        if exc.errno not in (socket.EAI_NONAME, getattr(socket, "EAI_NODATA", socket.EAI_NONAME)):
            # No network or a failing resolver says nothing about the name.
            return CheckResult(name, "domain", domain, "UNCHECKED", f"DNS error: {exc.strerror or exc.errno}", url)
        # NXDOMAIN or no A/AAAA records; verify via RDAP/WHOIS before buying
        return CheckResult(name, "domain", domain, "FREE", f"no DNS record ({exc.strerror or exc.errno}; verify registrar/RDAP)", url)
    except Exception as exc:
        return CheckResult(name, "domain", domain, "UNCHECKED", f"DNS error: {exc}", url)

    # DNS resolves -> probe HTTP title/status
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            snippet = resp.read(4096).decode("utf-8", errors="replace")
            m = re.search(r"<title[^>]*>(.*?)</title>", snippet, re.I | re.S)
            title = re.sub(r"\s+", " ", m.group(1)).strip()[:60] if m else ""
            detail = f"HTTP {resp.status} ({ips[0]})" + (f" title={title!r}" if title else "")
            return CheckResult(name, "domain", domain, "TAKEN", detail, resp.geturl())
    except urllib.error.HTTPError as exc:
        return CheckResult(name, "domain", domain, "TAKEN", f"DNS resolves ({ips[0]}), HTTP {exc.code}", url)
    except Exception:
        return CheckResult(name, "domain", domain, "TAKEN", f"DNS resolves ({ips[0]}), HTTPS unreachable", url)


def run_checks(name: str) -> list[CheckResult]:
    domains = [
        f"{name}.com",
        f"{name}.dev",
        f"{name}.io",
        f"{name}.ai",
        f"{name}.org",
        f"{name}.app",
        f"get{name}.com",
        f"use{name}.com",
    ]
    tasks: list[Callable[[], CheckResult]] = [
        lambda: _check_pypi(name),
        lambda: _check_npm(name),
        lambda: _check_crates(name),
        lambda: _check_rubygems(name),
        lambda: _check_homebrew(name),
        lambda: _check_github_user(name),
        lambda: _check_github_repos(name),
        lambda: _check_gitlab(name),
        lambda: _check_codeberg(name),
        *[lambda d=dom: _check_domain(name, d) for dom in domains],
    ]
    results: list[CheckResult] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        futs = [pool.submit(fn) for fn in tasks]
        for fut in futs:
            results.append(fut.result())
    return results


def format_markdown(all_results: dict[str, list[CheckResult]]) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [f"# Namespace & Collision Check ({now})", ""]
    for name, rows in all_results.items():
        taken = sum(1 for r in rows if r.status == "TAKEN")
        hits = sum(1 for r in rows if r.status == "HIT")
        unchecked = sum(1 for r in rows if r.status == "UNCHECKED")
        free = sum(1 for r in rows if r.status == "FREE")
        lines.append(f"## Candidate: `{name}` (FREE={free}, TAKEN={taken}, HIT={hits}, UNCHECKED={unchecked})")
        lines.append("")
        lines.append("| Category | Source | Status | Detail |")
        lines.append("|---|---|---|---|")
        for r in rows:
            detail = r.detail.replace("|", "/")
            lines.append(f"| {r.category} | `{r.source}` | **{r.status}** | {detail} |")
        lines.append("")
        lines.append(
            "Explicit gaps (manual checks still required before trademark/legal commitment): "
            "USPTO (tmsearch.uspto.gov), EUIPO (euipo.europa.eu), WIPO Global Brand DB, "
            "registrar RDAP/WHOIS for DNS-empty domains, and exact-match web queries across self-hosted Forgejo/Gitea instances."
        )
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check candidate names across package registries, forges, and domains.")
    parser.add_argument("names", nargs="+", help="One or more lowercase candidate names (letters, digits, hyphens).")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit structured JSON output.")
    args = parser.parse_args(argv)

    cleaned: list[str] = []
    for raw in args.names:
        norm = raw.strip().lower()
        if not NAME_RE.fullmatch(norm):
            print(f"error: invalid candidate name {raw!r} (expected lowercase letters, digits, hyphens)", file=sys.stderr)
            return 2
        cleaned.append(norm)

    all_results = {name: run_checks(name) for name in cleaned}
    if args.as_json:
        payload = {k: [asdict(r) for r in v] for k, v in all_results.items()}
        print(json.dumps(payload, indent=2))
    else:
        print(format_markdown(all_results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
