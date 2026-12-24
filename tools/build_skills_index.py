#!/usr/bin/env python3
"""Generate SKILLS_INDEX.md (active skills) and the catalog's README.md (optional skills), with raw URL patterns.

SKILLS_INDEX.md is one of the three files a web chat reads in its first reply, so the optional catalog has its own page.

Allows cloud web chats without CLI/MCP to discover all active skills and load
any specific SKILL.md or deep core reference on demand. Each URL pattern appears once
instead of one URL per row, which leaves room for whole descriptions: their last clause
says when to use the skill, so cutting them removes the trigger.
"""
from __future__ import annotations

from pathlib import Path
import re
import tomllib

ROOT = Path(__file__).resolve().parent.parent
_VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
RAW_BASE = f"https://raw.githubusercontent.com/RavenEibu/wayslate/v{_VERSION}"
SKILLS_BASE = "modules/skills-learning/skills"
CATALOG_BASE = "modules/skills-learning/catalog"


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
                desc = line.split(":", 1)[1].strip()
                if len(desc) > 1 and desc[0] == desc[-1] and desc[0] in "\"'":
                    desc = desc[1:-1]
    if not desc:
        for line in lines:
            s = line.strip()
            if s and not s.startswith("#") and s != "---":
                desc = s
                break
    return name, desc.replace("\u2014", ":").replace("|", "/").strip()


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


def _summarize_catalog(catalog_root: Path) -> tuple[int, list[tuple[str, int, str]], list[tuple[str, str]]]:
    if not catalog_root.is_dir():
        return 0, [], []
    packs: list[tuple[str, int, str]] = []
    first_party: list[tuple[str, str]] = []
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
        packs.append((pack_dir.name, len(mds), _catalog_pack_license(pack_dir, mds)))
        if pack_dir.name == "wayslate":
            for md in mds:
                first_party.append((md.parent.relative_to(catalog_root).as_posix(), _extract_meta(md)[1]))
    return total, packs, first_party


def build_index() -> str:
    active: list[tuple[str, str]] = []
    exceptions: list[str] = []
    for base_rel in (SKILLS_BASE, "modules/team/skills"):
        base = ROOT / base_rel
        if not base.is_dir():
            continue
        for child in sorted(base.iterdir()):
            md = child / "SKILL.md"
            if not (child.is_dir() and md.is_file()):
                continue
            name, desc = _extract_meta(md)
            active.append((name, desc))
            if base_rel != SKILLS_BASE or name != child.name:
                exceptions.append(f"`{name}` is at `{RAW_BASE}/{md.relative_to(ROOT).as_posix()}`")
    active.sort()

    catalog_count = _summarize_catalog(ROOT / CATALOG_BASE)[0]
    core_docs = sorted(
        p.name for p in (ROOT / "core").glob("*.md")
        if p.name not in ("README.md", "CORE_RULES.md")
    )

    out = [
        "# Wayslate Skills & Core Index",
        "",
        "Generated index of Wayslate's active skills and on-demand core specs. Read a skill's purpose here, then load its full `SKILL.md` only when a task needs it.",
        "",
        "**In web chats (no CLI, no MCP):** build the raw URL from the pattern in each section. Many web chats block links the user did not paste, so if you cannot fetch it, give the user the exact URL to paste.",
        "",
        f"## Active Skills ({len(active)} portable `SKILL.md` modules)",
        "",
        f"Raw URL pattern: `{RAW_BASE}/{SKILLS_BASE}/<skill>/SKILL.md`",
        "",
    ]
    if exceptions:
        out.extend([f"Exception: {'; '.join(exceptions)}.", ""])
    out.extend(["| Skill | Purpose and when to use it |", "|---|---|"])
    out.extend(f"| `{name}` | {desc} |" for name, desc in active)

    out.extend([
        "",
        f"## Optional Skill Catalog ({catalog_count} inactive skills)",
        "",
        f"Nothing in it loads until someone activates it. List: `{RAW_BASE}/{CATALOG_BASE}/README.md`",
    ])
    out.extend([
        "",
        "## On-Demand Core Specifications",
        "",
        f"Raw URL pattern: `{RAW_BASE}/core/<spec>`",
        "",
    ])
    out.extend(f"- `{name}`" for name in core_docs)
    out.append("")
    return "\n".join(out)


def build_catalog_readme() -> str:
    count, packs, first_party = _summarize_catalog(ROOT / CATALOG_BASE)
    out = [
        f"# Skill catalog ({count} optional, inactive skills)",
        "",
        "Generated by `tools/build_skills_index.py`. No agent loads anything here until you activate it: "
        "`wayslate skills list --catalog` shows every path, and `wayslate skills activate <id>` writes a patch for you to review.",
        "",
        "| Pack | Skills | License | Provenance |",
        "|---|---|---|---|",
    ]
    for name, size, license_text in packs:
        source = ROOT / CATALOG_BASE / name / "SOURCE.md"
        origin = "Maintained directly in Wayslate"
        if source.is_file():
            repository = re.search(r"^- Repository: (\S+)", source.read_text(encoding="utf-8"), re.M)[1]
            origin = f"{repository}, pinned commit in `{name}/SOURCE.md`"
        out.append(f"| `{name}/` | {size} | {license_text} | {origin} |")
    out.extend([
        "",
        "Third-party packs keep their original text and MIT license. Adapted active versions of selected skills live in `../skills/` with credit lines.",
        "",
        "## First-party optional skills (Apache-2.0)",
        "",
        f"Raw URL pattern: `{RAW_BASE}/{CATALOG_BASE}/<catalog-id>/SKILL.md`",
        "",
        "| Catalog ID | Purpose and when to use it |",
        "|---|---|",
    ])
    out.extend(f"| `{catalog_id}` | {description} |" for catalog_id, description in first_party)
    return "\n".join(out) + "\n"


def main() -> int:
    for relative, text in (("SKILLS_INDEX.md", build_index()), (f"{CATALOG_BASE}/README.md", build_catalog_readme())):
        target = ROOT / relative
        target.write_text(text, encoding="utf-8")
        print(f"OK: wrote {target} ({target.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
