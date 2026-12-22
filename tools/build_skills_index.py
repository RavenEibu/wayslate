#!/usr/bin/env python3
"""Generate SKILLS_INDEX.md with direct raw GitHub URLs for every active Wayslate skill and core spec.

Allows cloud web chats without CLI/MCP to discover all active skills and load
any specific SKILL.md or deep core reference on demand via explicit raw URLs.
"""
from __future__ import annotations

from pathlib import Path
import tomllib

ROOT = Path(__file__).resolve().parent.parent
_VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
RAW_BASE = f"https://raw.githubusercontent.com/RavenEibu/wayslate/v{_VERSION}"


def _extract_meta(skill_md: Path) -> tuple[str, str]:
    text = skill_md.read_text(encoding="utf-8", errors="replace")
    name = skill_md.parent.name
    desc = ""
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for line in lines[1:35]:
            if line.strip() == "---":
                break
            if line.lower().startswith("name:"):
                name = line.split(":", 1)[1].strip().strip("\"'") or name
            elif line.lower().startswith("description:"):
                desc = line.split(":", 1)[1].strip().strip("\"'")
    if not desc:
        for line in lines:
            s = line.strip()
            if s and not s.startswith("#") and s != "---":
                desc = s
                break
    desc = desc.replace("\u2014", ":").replace("|", "/").strip()
    if len(desc) > 130:
        desc = desc[:127].rstrip() + "..."
    return name, desc


def _catalog_pack_license(pack_dir: Path, skill_mds: list[Path]) -> str:
    if pack_dir.name == "wayslate":
        return "Apache-2.0 (Wayslate first-party)"
    frontmatter_licenses: set[str] = set()
    for md in skill_mds:
        lines = md.read_text(encoding="utf-8", errors="replace").splitlines()
        if lines and lines[0].strip() == "---":
            for line in lines[1:35]:
                if line.strip() == "---":
                    break
                if line.lower().startswith("license:"):
                    lic = line.split(":", 1)[1].strip().strip("\"'")
                    if lic:
                        frontmatter_licenses.add(lic)
    if len(frontmatter_licenses) == 1:
        return next(iter(frontmatter_licenses))
    license_file = pack_dir / "LICENSE"
    if license_file.is_file():
        head = license_file.read_text(encoding="utf-8", errors="replace")[:400].lower()
        if "mit license" in head or "permission is hereby granted, free of charge" in head:
            return f"MIT (third-party; `{pack_dir.name}/LICENSE`)"
        if "apache license" in head:
            return f"Apache-2.0 (third-party; `{pack_dir.name}/LICENSE`)"
        return f"See `{pack_dir.name}/LICENSE`"
    return "See pack directory"


def _summarize_catalog(catalog_root: Path) -> tuple[int, list[tuple[str, int, str]], list[tuple[str, str, str]]]:
    if not catalog_root.is_dir():
        return 0, [], []
    packs: list[tuple[str, int, str]] = []
    first_party: list[tuple[str, str, str]] = []
    pack_dirs = sorted(
        (d for d in catalog_root.iterdir() if d.is_dir() and d.name != "retired"),
        key=lambda d: (0 if d.name == "wayslate" else 1, d.name),
    )
    total = 0
    for pack_dir in pack_dirs:
        mds = sorted(pack_dir.rglob("SKILL.md"))
        if not mds:
            continue
        total += len(mds)
        lic = _catalog_pack_license(pack_dir, mds)
        packs.append((pack_dir.name, len(mds), lic))
        if pack_dir.name == "wayslate":
            for md in mds:
                rel_id = md.parent.relative_to(catalog_root).as_posix()
                _, desc = _extract_meta(md)
                rel_repo = md.relative_to(ROOT).as_posix()
                first_party.append((rel_id, desc, f"{RAW_BASE}/{rel_repo}"))
    return total, packs, first_party


def build_index() -> str:
    active: list[tuple[str, str, str]] = []
    for base_rel in ("modules/skills-learning/skills", "modules/team/skills"):
        base = ROOT / base_rel
        if not base.is_dir():
            continue
        for child in sorted(base.iterdir()):
            md = child / "SKILL.md"
            if child.is_dir() and md.is_file():
                name, desc = _extract_meta(md)
                rel = md.relative_to(ROOT).as_posix()
                active.append((name, desc, f"{RAW_BASE}/{rel}"))
    active.sort(key=lambda item: item[0])

    catalog_root = ROOT / "modules" / "skills-learning" / "catalog"
    catalog_count, catalog_packs, first_party_catalog = _summarize_catalog(catalog_root)

    core_docs = sorted(
        p.relative_to(ROOT).as_posix()
        for p in (ROOT / "core").glob("*.md")
        if p.name not in ("README.md", "CORE_RULES.md", "PROACTIVE_LOOP.md", "STORAGE_CONNECTORS.md")
    )

    out = [
        "# Wayslate Skills & Core Index (Raw URL Directory)",
        "",
        "Generated index of Wayslate's active skills and on-demand core specs with direct `raw.githubusercontent.com` URLs.",
        "",
        "- **In CLI (`pipx install wayslate`) or MCP (`wayslate mcp`):** all active skills and tools load automatically (`wayslate skills list`, `wayslate_skill_read`).",
        "- **In single-file Python sandboxes (`wayslate.pyz`):** run `python3 wayslate.pyz skills list` or `python3 wayslate.pyz mcp` with zero install.",
        "- **In pure web chats (no CLI, no MCP):** paste the raw URL of any skill below when a task needs it (many web chats block crawling secondary links automatically, so ask the user to paste the exact raw URL if you cannot fetch it directly).",
        "",
        f"## Active Skills ({len(active)} portable `SKILL.md` modules)",
        "",
        "| Skill | Purpose | Direct raw URL |",
        "|---|---|---|",
    ]
    for name, desc, url in active:
        out.append(f"| `{name}` | {desc} | `{url}` |")

    out.extend([
        "",
        f"## Inactive Skill Catalog ({catalog_count} optional skills)",
        "",
        f"Wayslate also bundles **{catalog_count} optional catalog skills** under `modules/skills-learning/catalog/` (zero context cost until activated via `wayslate skills activate <id>`):",
        "",
        "| Pack | Skills | License |",
        "|---|---|---|",
    ])
    for pack_name, count, lic in catalog_packs:
        out.append(f"| `{pack_name}/` | {count} | {lic} |")

    if first_party_catalog:
        out.extend([
            "",
            "### First-Party Optional Catalog Skills (Apache-2.0)",
            "",
            "| Catalog ID | Purpose | Direct raw URL |",
            "|---|---|---|",
        ])
        for rel_id, desc, url in first_party_catalog:
            out.append(f"| `{rel_id}` | {desc} | `{url}` |")

    out.extend([
        "",
        "## On-Demand Core Specifications",
        "",
        "| Spec | Direct raw URL |",
        "|---|---|",
    ])
    for rel in core_docs:
        out.append(f"| `{rel}` | `{RAW_BASE}/{rel}` |")

    out.append("")
    return "\n".join(out)


def main() -> int:
    target = ROOT / "SKILLS_INDEX.md"
    target.write_text(build_index(), encoding="utf-8")
    print(f"OK: wrote {target} ({target.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
