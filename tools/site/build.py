#!/usr/bin/env python3
"""Deterministic stdlib-only static site generator for Wayslate documentation.

Reads authored page fragments under site/src/ (nav.json + pages/<id>.html),
computes live CLI/skill/catalog counts and version from the repository, and
generates:
  - site/docs/<id>.html    (pre-rendered standalone HTML per section)
  - site/docs/<id>.md      (clean Markdown alternate per section)
  - site/docs.html         (pre-rendered general index + 3-form legacy redirects)
  - site/llms.txt          (concise AI index, <= 8,000 chars)
  - site/llms-full.txt     (27B-friendly manual overview, <= 50,000 chars)
  - site/sitemap.xml       (deterministic sorted sitemap, no volatile timestamps)
  - site/js/docs-data.js   (search corpus + legacy redirect map + version metadata)

It also stamps the version into two hand-written files, site/index.html (byline) and site/js/app.js (setupRef
fallback), and --check compares the shared header, footer and search box of site/index.html and site/enterprise.html.

Page sources may use {{VERSION}}, {{CLI_COUNT}}, {{ACTIVE_SKILLS_COUNT}}, {{CATALOG_SKILLS_COUNT}} and {{SETUP_PROMPT}}.

Usage:
  python3 tools/site/build.py          # regenerate all outputs in site/
  python3 tools/site/build.py --check  # fail non-zero if any output is stale
"""
from __future__ import annotations

import argparse
import html as html_mod
import json
import re
import sys
import tomllib
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "site"
SRC = SITE / "src"
DOCS_DIR = SITE / "docs"
SITE_BASE_URL = "https://raveneibu.github.io/wayslate"
LLMS_MAX_CHARS = 8_000
LLMS_FULL_MAX_CHARS = 50_000
# Hand-written file -> the one place where it names the release. Group 1 and 2 surround the version.
VERSION_STAMPS = {
    "index.html": r"(>)\d+\.\d+\.\d+(\s*(?:·|&middot;)\s*Apache 2\.0)",
    "js/app.js": r'(const setupRef = [^\n]*: "v)[^"\n]+(";)',
}
# Hand-written pages that repeat the generated frame around their own content.
AUTHORED_PAGES = ("index.html", "enterprise.html")


def sanitize_no_em_dash(text: str) -> str:
    return text.replace("&mdash;", " - ").replace("\u2014", " - ")


def read_version() -> str:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return str(data["project"]["version"])


def count_live_inventory() -> dict[str, int]:
    active_skills = [
        p
        for base in (ROOT / "modules/skills-learning/skills", ROOT / "modules/team/skills")
        if base.is_dir()
        for p in sorted(base.iterdir())
        if p.is_dir() and (p / "SKILL.md").is_file()
    ]
    catalog_root = ROOT / "modules/skills-learning/catalog"
    catalog_skills = sorted(catalog_root.rglob("SKILL.md")) if catalog_root.is_dir() else []

    sys.path.insert(0, str(ROOT / "tools"))
    from wayslate.__main__ import main as cli_main  # noqa: E402
    from unittest.mock import patch  # noqa: E402

    captured = []
    with patch.object(argparse.ArgumentParser, "parse_args", autospec=True, side_effect=SystemExit) as mock_parse:
        try:
            cli_main()
        except SystemExit:
            if mock_parse.call_args:
                captured.append(mock_parse.call_args.args[0])
    cli_count = 0
    if captured:
        help_text = captured[0].format_help()
        cli_count = len(re.findall(r"^    ([a-z-]+)\s", help_text, re.M))

    return {
        "active_skills": len(active_skills),
        "catalog_skills": len(catalog_skills),
        "cli_commands": cli_count,
    }


def extract_active_skill_summaries() -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    for base in (ROOT / "modules/skills-learning/skills", ROOT / "modules/team/skills"):
        if not base.is_dir():
            continue
        for child in sorted(base.iterdir()):
            md = child / "SKILL.md"
            if not (child.is_dir() and md.is_file()):
                continue
            text = md.read_text(encoding="utf-8", errors="replace")
            name = child.name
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
            desc = sanitize_no_em_dash(desc).replace("|", "/").strip()
            if len(desc) > 130:
                desc = desc[:127].rstrip() + "..."
            items.append((name, desc))
    items.sort(key=lambda pair: pair[0])
    return items


def slugify_heading(text: str) -> str:
    clean = html_mod.unescape(re.sub(r"<[^>]+>", "", text))
    return re.sub(r"[^a-z0-9]+", "-", clean.lower()).strip("-")


def markdown_anchor(heading: str) -> str:
    """Return the anchor GitHub and most Markdown viewers give a heading. It is not the site's own slug."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)  # a link counts by its label
    return re.sub(r"[^\w\- ]", "", text.lower()).strip().replace(" ", "-")


def process_page_html(page_id: str, raw_html: str, all_page_ids: set[str]) -> tuple[str, list[dict], list[str]]:
    """Assign deterministic sec-* IDs to h2/h3 and tr[data-entry], extract TOC & entries, and rewrite internal links."""
    toc: list[dict] = []
    used_slugs: set[str] = set()

    def replace_heading(match: re.Match[str]) -> str:
        tag = match.group(1)
        attrs = match.group(2) or ""
        inner = match.group(3)
        slug_match = re.search(r'data-slug="([^"]+)"', attrs)
        base_slug = slug_match.group(1) if slug_match else slugify_heading(inner)
        if not base_slug:
            base_slug = "section"
        slug = base_slug
        if slug in used_slugs:
            slug = f"{slug}-{len(used_slugs)}"
        used_slugs.add(slug)
        plain = html_mod.unescape(re.sub(r"<[^>]+>", "", inner)).strip()
        toc.append({"level": int(tag[1]), "slug": slug, "id": f"sec-{slug}", "text": plain})
        if re.search(r'\bid="', attrs):
            return f"<{tag}{attrs}>{inner}</{tag}>"
        return f'<{tag} id="sec-{slug}"{attrs}>{inner}</{tag}>'

    processed = re.sub(r"<(h[23])([^>]*)>(.*?)</\1>", replace_heading, raw_html, flags=re.S)

    entries: list[str] = []

    def replace_tr_entry(match: re.Match[str]) -> str:
        attrs = match.group(1)
        entry_id = match.group(2)
        entries.append(entry_id)
        if re.search(r'\bid="', attrs):
            return match.group(0)
        return f'<tr id="sec-{entry_id}"{attrs}>'

    processed = re.sub(r'<tr([^>]*\bdata-entry="([^"]+)"[^>]*)>', replace_tr_entry, processed)

    for entry_id in re.findall(r'<section[^>]*\bdata-entry="([^"]+)"', processed):
        if entry_id not in entries:
            entries.append(entry_id)

    def rewrite_href(match: re.Match[str]) -> str:
        target = match.group(1)
        if "/" in target:
            page_part, sec_part = target.split("/", 1)
            if page_part in all_page_ids:
                anchor = sec_part if sec_part.startswith("sec-") else f"sec-{sec_part}"
                return f'href="{page_part}.html#{anchor}"'
        elif target in all_page_ids:
            return f'href="{target}.html"'
        return match.group(0)

    processed = re.sub(r'href="#([^"]+)"', rewrite_href, processed)
    # Rewrite site-root relative asset/page paths for files served under site/docs/
    processed = re.sub(r'(src|href)="(assets/|index\.html|enterprise\.html)', r'\1="../\2', processed)
    return sanitize_no_em_dash(processed), toc, entries


class FragmentToMarkdown(HTMLParser):
    """Minimal deterministic HTML-fragment-to-Markdown converter for authored site/src/pages/*.html."""

    def __init__(self, all_page_ids: set[str], anchors: dict[str, dict[str, str]] | None = None) -> None:
        super().__init__(convert_charrefs=True)
        self.all_page_ids = all_page_ids
        self.anchors = anchors or {}  # page id -> {data-slug: anchor of that heading in the generated Markdown}
        self.headings: list[tuple[str | None, str]] = []  # (slug, text) of every heading written, in order
        self.heading_slug: str | None = None
        self.out: list[str] = []
        self.in_pre = False
        self.in_code = False
        self.skip_depth = 0
        self.list_stack: list[str] = []
        self.link_href: str | None = None
        self.link_buf: list[str] = []
        self.in_table = False
        self.table_rows: list[list[str]] = []
        self.current_row: list[str] | None = None
        self.current_cell: list[str] | None = None
        self.in_heading: int = 0
        self.heading_buf: list[str] = []
        self.in_blockquote = False
        self.div_stack: list[bool] = []  # one entry per open <div>: is it a callout title?
        self.callout_buf: list[str] | None = None

    def _emit(self, text: str) -> None:
        if self.skip_depth > 0:
            return
        if self.link_href is not None:
            self.link_buf.append(text)
        elif self.current_cell is not None:
            self.current_cell.append(text)
        elif self.in_heading:
            self.heading_buf.append(text)
        elif self.callout_buf is not None:
            self.callout_buf.append(text)
        else:
            self.out.append(text)

    def _rewrite_link(self, href: str) -> str:
        if href.startswith("#"):
            frag = href[1:]
            if "/" in frag:
                page_part, sec_part = frag.split("/", 1)
                if page_part in self.all_page_ids:
                    # A table row has an id in HTML and no heading in Markdown, so link to its page.
                    anchor = self.anchors.get(page_part, {}).get(sec_part)
                    return f"{page_part}.md#{anchor}" if anchor else f"{page_part}.md"
            elif frag in self.all_page_ids:
                return f"{frag}.md"
        return href

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        cls = (attr_map.get("class") or "").split()
        if tag == "button" or "code-head" in cls:
            self.skip_depth += 1
            return
        if self.skip_depth > 0:
            self.skip_depth += 1
            return

        if tag in ("h2", "h3", "h4"):
            self.in_heading = int(tag[1])
            self.heading_buf = []
            self.heading_slug = attr_map.get("data-slug")
        elif tag == "p":
            if self.in_blockquote:
                self._emit("\n> ")
            else:
                self._emit("\n\n")
        elif tag == "br":
            self._emit("\n")
        elif tag == "blockquote":
            self.in_blockquote = True
            self._emit("\n")
        elif tag == "ul":
            self.list_stack.append("ul")
            self._emit("\n")
        elif tag == "ol":
            self.list_stack.append("ol")
            self._emit("\n")
        elif tag == "li":
            indent = "  " * max(0, len(self.list_stack) - 1)
            bullet = "1. " if (self.list_stack and self.list_stack[-1] == "ol") else "- "
            self._emit(f"\n{indent}{bullet}")
        elif tag == "pre":
            self.in_pre = True
            self._emit("\n\n```text\n")
        elif tag == "code":
            self.in_code = True
            if not self.in_pre:
                self._emit("`")
        elif tag in ("strong", "b"):
            if self.callout_buf is None:  # a callout title is already bold
                self._emit("**")
        elif tag in ("em", "i"):
            if self.callout_buf is None:
                self._emit("*")
        elif tag == "a":
            self.link_href = self._rewrite_link(attr_map.get("href") or "")
            self.link_buf = []
        elif tag == "table":
            self.in_table = True
            self.table_rows = []
        elif tag == "tr" and self.in_table:
            self.current_row = []
        elif tag in ("th", "td") and self.current_row is not None:
            self.current_cell = []
        elif tag == "summary":
            self.in_heading = 3
            self.heading_buf = []
            self.heading_slug = None
        elif tag == "div":
            is_title = "callout-title" in cls and self.callout_buf is None
            self.div_stack.append(is_title)
            if is_title:
                self.callout_buf = []

    def handle_endtag(self, tag: str) -> None:
        if self.skip_depth > 0:
            self.skip_depth -= 1
            return
        if tag in ("h2", "h3", "h4", "summary") and self.in_heading:
            text = re.sub(r"\s+", " ", "".join(self.heading_buf)).strip()
            level = self.in_heading
            self.in_heading = 0
            self.heading_buf = []
            if text:
                self.headings.append((self.heading_slug or slugify_heading(html_mod.escape(text)), text))
                self.out.append(f"\n\n{'#' * level} {text}\n")
        elif tag == "blockquote":
            self.in_blockquote = False
            self._emit("\n")
        elif tag in ("ul", "ol"):
            if self.list_stack:
                self.list_stack.pop()
            self._emit("\n")
        elif tag == "pre":
            self.in_pre = False
            self._emit("\n```\n")
        elif tag == "code":
            if not self.in_pre:
                self._emit("`")
            self.in_code = False
        elif tag in ("strong", "b"):
            if self.callout_buf is None:
                self._emit("**")
        elif tag in ("em", "i"):
            if self.callout_buf is None:
                self._emit("*")
        elif tag == "a" and self.link_href is not None:
            label = re.sub(r"\s+", " ", "".join(self.link_buf)).strip()
            href = self.link_href
            self.link_href = None
            self.link_buf = []
            if label and href:
                self._emit(f"[{label}]({href})")
            elif label:
                self._emit(label)
        elif tag in ("th", "td") and self.current_cell is not None and self.current_row is not None:
            cell_text = re.sub(r"\s+", " ", "".join(self.current_cell)).strip().replace("|", "\\|")
            self.current_row.append(cell_text)
            self.current_cell = None
        elif tag == "tr" and self.current_row is not None:
            if any(c.strip() for c in self.current_row):
                self.table_rows.append(self.current_row)
            self.current_row = None
        elif tag == "table" and self.in_table:
            self.in_table = False
            if self.table_rows:
                cols = max(len(r) for r in self.table_rows)
                norm = [r + [""] * (cols - len(r)) for r in self.table_rows]
                lines = [
                    "| " + " | ".join(norm[0]) + " |",
                    "| " + " | ".join(["---"] * cols) + " |",
                ]
                for row in norm[1:]:
                    lines.append("| " + " | ".join(row) + " |")
                self.out.append("\n\n" + "\n".join(lines) + "\n")
            self.table_rows = []
        elif tag == "div" and self.div_stack:
            if self.div_stack.pop() and self.callout_buf is not None:
                title = re.sub(r"\s+", " ", "".join(self.callout_buf)).strip()
                self.callout_buf = None
                if title:
                    self._emit(f"\n\n**{title}**\n")

    def handle_data(self, data: str) -> None:
        if self.skip_depth > 0:
            return
        if self.in_pre:
            self._emit(data)
        else:
            collapsed = re.sub(r"[ \t\r\n]+", " ", data)
            if collapsed:
                self._emit(collapsed)

    def render(self) -> str:
        raw = "".join(self.out)
        lines = [line.rstrip() for line in raw.replace("\r\n", "\n").splitlines()]
        cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
        return sanitize_no_em_dash(cleaned) + "\n"


def markdown_anchors(page: dict, raw_html: str, all_page_ids: set[str]) -> dict[str, str]:
    """Map each heading slug of a page to its anchor in the generated Markdown, numbering repeats as viewers do."""
    parser = FragmentToMarkdown(all_page_ids)
    parser.feed(raw_html)
    seen: dict[str, int] = {}
    anchors: dict[str, str] = {}
    for slug, text in [(None, page["pageTitle"]), *parser.headings]:
        base = markdown_anchor(sanitize_no_em_dash(text))
        count = seen.get(base, 0)
        seen[base] = count + 1
        if slug:
            anchors.setdefault(slug, f"{base}-{count}" if count else base)
    return anchors


def html_fragment_to_markdown(
    page: dict, raw_html: str, all_page_ids: set[str], anchors: dict[str, dict[str, str]] | None = None
) -> str:
    parser = FragmentToMarkdown(all_page_ids, anchors)
    parser.feed(raw_html)
    body = parser.render()
    header = (
        f"# {sanitize_no_em_dash(page['pageTitle'])}\n\n"
        f"> {sanitize_no_em_dash(page['lead'])}\n\n"
        f"HTML page: `{page['id']}.html`\n\n"
    )
    return header + body


def render_masthead(prefix: str) -> str:
    return f"""  <header class="masthead">
    <div class="wrap">
      <a class="brand-link" aria-label="Wayslate home" href="{prefix}index.html">
        <img class="logo-dark" src="{prefix}assets/brand/wayslate-emblem-white-transparent.png" alt="">
        <img class="logo-light" src="{prefix}assets/brand/wayslate-emblem-black-transparent.png" alt="">
        <span>WAYSLATE</span>
      </a>
      <button type="button" id="siteMenu" aria-expanded="false" aria-controls="siteNav">Menu</button>
      <nav id="siteNav" aria-label="Primary">
        <a href="{prefix}index.html#how">How it works</a>
        <a href="{prefix}index.html#demos">Examples</a>
        <a href="{prefix}index.html#quickstart">Get started</a>
        <a href="{prefix}docs.html" aria-current="page">Docs</a>
        <a href="{prefix}index.html#privacy">Site privacy</a>
        <a href="{prefix}enterprise.html">For companies</a>
        <a href="https://github.com/RavenEibu/wayslate">GitHub ↗</a>
      </nav>
      <div class="tools">
        <button type="button" id="openSearch" aria-label="Search documentation" title="Search docs (Ctrl+K)"><svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/></svg></button>
        <button type="button" id="themeToggle" aria-label="Toggle theme"><svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"><path d="M21 13A9 9 0 1 1 11 3a7 7 0 0 0 10 10Z"/></svg><svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 1v3m0 16v3M1 12h3m16 0h3M4 4l2.2 2.2m11.6 11.6L20 20M4 20l2.2-2.2M17.8 6.2 20 4"/></svg></button>
      </div>
    </div>
  </header>"""


def render_footer(prefix: str) -> str:
    return f"""  <footer id="support-enterprise">
    <div class="wrap">
      <a href="{prefix}index.html" aria-label="Wayslate home">
        <img class="logo-light" src="{prefix}assets/brand/wayslate-wordmark-black-transparent.png" alt="Wayslate">
        <img class="logo-dark" src="{prefix}assets/brand/wayslate-wordmark-white-transparent.png" alt="Wayslate">
      </a>
      <div class="footer-groups">
        <div>
          <p>Site</p>
          <nav aria-label="Site">
            <a href="{prefix}docs.html">Docs</a>
            <a href="{prefix}index.html#privacy">Site privacy</a>
            <a href="{prefix}enterprise.html">For companies</a>
            <a href="https://github.com/RavenEibu/wayslate/blob/main/LICENSE">Apache 2.0</a>
            <a href="https://github.com/RavenEibu/wayslate/blob/main/docs/releasing.md" hreflang="es">Release policy (ES)</a>
            <a href="https://github.com/RavenEibu/wayslate" target="_blank" rel="noopener">GitHub</a>
          </nav>
        </div>
        <div>
          <p>Support development</p>
          <nav aria-label="Support">
            <a href="https://ko-fi.com/raveneibu" target="_blank" rel="noopener">Ko-fi</a>
            <a href="https://cafecito.app/raveneibu" target="_blank" rel="noopener">Cafecito</a>
          </nav>
        </div>
      </div>
    </div>
  </footer>"""


def render_search_dialog() -> str:
    return """  <dialog class="search-dialog" id="searchModal" aria-label="Search Wayslate documentation">
    <div class="search-modal">
      <div class="search-input-row">
        <span aria-hidden="true">&gt;_</span>
        <input type="text" id="searchInput" aria-label="Search documentation" role="combobox" aria-expanded="true" aria-controls="searchResults" aria-autocomplete="list" placeholder="Search docs" autocomplete="off">
        <button type="button" class="search-close" id="closeSearch" aria-label="Close search">ESC</button>
      </div>
      <div class="sr-only" id="searchStatus" aria-live="polite"></div>
      <ul class="search-results" id="searchResults" role="listbox" aria-label="Search results"></ul>
      <div class="search-foot">
        <span>Up/Down navigate &middot; Enter open</span>
        <span>Wayslate docs index</span>
      </div>
    </div>
  </dialog>"""


def render_theme_bootstrap_script() -> str:
    return """  <script>
    (() => {
      try {
        const saved = localStorage.getItem("wayslate_theme");
        if (saved === "light" || saved === "dark") {
          document.documentElement.dataset.theme = saved;
          return;
        }
      } catch {}
      const light = window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches;
      document.documentElement.dataset.theme = light ? "light" : "dark";
    })();
  </script>"""


def render_sidebar_html(groups: list[dict], active_id: str | None, href_prefix: str, version: str) -> str:
    blocks = [f'      <div class="side-version">Wayslate {html_mod.escape(version)}</div>']
    for sec in groups:
        items_html = []
        for it in sec["items"]:
            pid = it["id"]
            title = html_mod.escape(it["title"])
            if pid == active_id:
                items_html.append(
                    f'          <li class="side-item"><a href="{href_prefix}{pid}.html" data-doc="{pid}" class="active" aria-current="page">{title}</a></li>'
                )
            else:
                items_html.append(
                    f'          <li class="side-item"><a href="{href_prefix}{pid}.html" data-doc="{pid}">{title}</a></li>'
                )
        blocks.append(
            f'      <div class="side-group">\n'
            f'        <div class="side-group-title">{html_mod.escape(sec["group"])}</div>\n'
            f'        <ul class="side-list">\n' + "\n".join(items_html) + "\n        </ul>\n      </div>"
        )
    return "\n".join(blocks)


def render_doc_page(
    page: dict,
    body_html: str,
    toc: list[dict],
    groups: list[dict],
    prev_item: dict | None,
    next_item: dict | None,
    version: str,
) -> str:
    pid = page["id"]
    title_esc = html_mod.escape(page["pageTitle"])
    lead_esc = html_mod.escape(page["lead"])
    group_esc = html_mod.escape(page["group"])

    prev_html = (
        f'<a class="pager-card prev" href="{prev_item["id"]}.html"><span class="pager-dir">&larr; PREVIOUS</span>'
        f'<span class="pager-title">{html_mod.escape(prev_item["title"])}</span></a>'
        if prev_item
        else "<div></div>"
    )
    next_html = (
        f'<a class="pager-card next" href="{next_item["id"]}.html"><span class="pager-dir">NEXT &rarr;</span>'
        f'<span class="pager-title">{html_mod.escape(next_item["title"])}</span></a>'
        if next_item
        else "<div></div>"
    )
    toc_html = "\n".join(
        f'        <li><a href="#{item["id"]}" class="{"sub" if item["level"] == 3 else ""}" data-toc="{item["id"]}">{html_mod.escape(item["text"])}</a></li>'
        for item in toc
    )
    sidebar_html = render_sidebar_html(groups, pid, "", version)

    return sanitize_no_em_dash(f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title_esc}: Wayslate Docs</title>
  <meta name="description" content="{lead_esc}">
  <link rel="icon" href="../assets/favicon.svg" type="image/svg+xml">
  <link rel="canonical" href="{SITE_BASE_URL}/docs/{pid}.html">
  <link rel="alternate" type="text/markdown" href="{pid}.md">
{render_theme_bootstrap_script()}
  <link rel="stylesheet" href="../css/style.css">
</head>
<body data-page="doc-page" data-doc-id="{pid}" data-site-root="..">
  <a class="skip" href="#docContent">Skip to content</a>
{render_masthead("../")}
  <div class="scroll-progress" id="scrollProgress" aria-hidden="true"></div>

  <div class="guide-bar">
    <button type="button" id="menuToggle" aria-controls="docsSidebar" aria-expanded="false">Docs index</button>
    <span>Wayslate {html_mod.escape(version)}</span>
  </div>
  <div class="docs-shell">
    <nav class="sidebar" id="docsSidebar" aria-label="Documentation">
{sidebar_html}
    </nav>

    <main class="doc-main" id="docContent" tabindex="-1">
      <div class="doc-breadcrumb">{group_esc}</div>
      <h1 tabindex="-1">{title_esc}</h1>
      <p class="doc-lead">{lead_esc}</p>
      <p class="doc-alt-link"><a class="inline-link" href="{pid}.md">Read as Markdown (.md)</a></p>
{body_html}
      <nav class="pager" aria-label="Page navigation">
        {prev_html}
        {next_html}
      </nav>
    </main>

    <nav class="toc" aria-label="On this page">
      <div class="toc-title">ON THIS PAGE</div>
      <ul class="toc-list" id="docToc">
{toc_html}
      </ul>
    </nav>
  </div>

{render_footer("../")}

{render_search_dialog()}

  <script src="../js/docs-data.js"></script>
  <script src="../js/app.js"></script>
</body>
</html>
""")


def render_docs_index_html(groups: list[dict], version: str) -> str:
    sidebar_html = render_sidebar_html(groups, None, "docs/", version)
    sections_html = []
    for sec in groups:
        cards = []
        for it in sec["items"]:
            pid = it["id"]
            cards.append(
                f'          <li><a class="inline-link" href="docs/{pid}.html"><strong>{html_mod.escape(it["title"])}</strong></a>'
                f' (<a class="inline-link" href="docs/{pid}.md">.md</a>): {html_mod.escape(it["lead"])}</li>'
            )
        sections_html.append(
            f'      <section class="docs-index-group">\n'
            f'        <h2>{html_mod.escape(sec["group"])}</h2>\n'
            f'        <ul>\n' + "\n".join(cards) + "\n        </ul>\n      </section>"
        )

    return sanitize_no_em_dash(f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Documentation: Wayslate</title>
  <meta name="description" content="Official Wayslate manual: getting started, core rules, storage connectors, CLI reference, cited retrieval, and team governance.">
  <link rel="icon" href="assets/favicon.svg" type="image/svg+xml">
  <link rel="canonical" href="{SITE_BASE_URL}/docs.html">
  <link rel="alternate" type="text/markdown" href="llms.txt">
{render_theme_bootstrap_script()}
  <link rel="stylesheet" href="css/style.css">
</head>
<body data-page="docs-index" data-site-root=".">
  <a class="skip" href="#docContent">Skip to content</a>
{render_masthead("")}
  <div class="scroll-progress" id="scrollProgress" aria-hidden="true"></div>

  <div class="guide-bar">
    <button type="button" id="menuToggle" aria-controls="docsSidebar" aria-expanded="false">Docs index</button>
    <span>Wayslate {html_mod.escape(version)}</span>
  </div>
  <div class="docs-shell">
    <nav class="sidebar" id="docsSidebar" aria-label="Documentation">
{sidebar_html}
    </nav>

    <main class="doc-main" id="docContent" tabindex="-1">
      <div id="notFoundNotice" class="callout callout-warn" role="alert" hidden>
        <div class="callout-title">Section not found</div>
        <p id="notFoundMessage">The requested documentation section does not exist. Choose a guide from the index below or press Ctrl+K to search.</p>
      </div>
      <div class="doc-breadcrumb">DOCUMENTATION INDEX</div>
      <h1 tabindex="-1">Wayslate documentation</h1>
      <p class="doc-lead">Every guide is available as a standalone web page and as clean Markdown (.md) for AI assistants. For a compact machine-readable index, see <a class="inline-link" href="llms.txt">llms.txt</a> and <a class="inline-link" href="llms-full.txt">llms-full.txt</a>.</p>
{chr(10).join(sections_html)}
    </main>

    <nav class="toc" aria-label="On this page">
      <div class="toc-title">AI INDEX</div>
      <ul class="toc-list" id="docToc">
        <li><a href="llms.txt">llms.txt (index)</a></li>
        <li><a href="llms-full.txt">llms-full.txt (overview)</a></li>
        <li><a href="sitemap.xml">sitemap.xml</a></li>
      </ul>
    </nav>
  </div>

{render_footer("")}

{render_search_dialog()}

  <script src="js/docs-data.js"></script>
  <script src="js/app.js"></script>
</body>
</html>
""")


def render_llms_txt(groups: list[dict], version: str) -> str:
    lines = [
        "# Wayslate",
        "",
        f"> Wayslate {version} (Apache-2.0) keeps notes, rules and skills in files the user owns, so any AI can pick up where the last one left off. "
        "It is a local-first, federated context and learning environment. Learning means approved text, not model training.",
        "",
        "Two independent choices over one file format. Size: Lite (`wayslate start DIR --profile lite`, small projects and small local models, tested from 4B up) "
        "or Full (`wayslate start DIR`, several projects, teams, MCP). Way to run: installed, or portable with nothing to install "
        "(`python3 wayslate.pyz`, or a prompt pasted into a web chat).",
        "",
        "## Start Here",
        "",
        f"- [START_WITH_AI.md (canonical raw setup prompt)](https://raw.githubusercontent.com/RavenEibu/wayslate/v{version}/START_WITH_AI.md): Zero-terminal setup instructions for any web chat or AI assistant.",
        "- [Full compact manual overview (llms-full.txt)](llms-full.txt): Bounded overview sized for local 27B models.",
        "",
    ]
    for sec in groups:
        lines.append(f"## {sec['group'].title()}")
        lines.append("")
        for it in sec["items"]:
            lead = sanitize_no_em_dash(it["lead"]).strip()
            if len(lead) > 130:
                lead = lead[:127].rstrip() + "..."
            lines.append(f"- [{sanitize_no_em_dash(it['title'])}](docs/{it['id']}.md): {lead}")
        lines.append("")
    out = sanitize_no_em_dash("\n".join(lines).rstrip() + "\n")
    if len(out) > LLMS_MAX_CHARS:
        raise ValueError(f"llms.txt exceeded budget: {len(out)} > {LLMS_MAX_CHARS}")
    return out


def render_llms_full_txt(
    groups: list[dict],
    page_tocs: dict[str, list[dict]],
    active_skills: list[tuple[str, str]],
    inventory: dict[str, int],
    version: str,
) -> str:
    lines = [
        f"# Wayslate {version} Manual Overview",
        "",
        "License: Apache-2.0. Repository: https://github.com/RavenEibu/wayslate",
        f"Inventory: {inventory['cli_commands']} CLI commands, {inventory['active_skills']} active skills, {inventory['catalog_skills']} inactive catalog skills.",
        "Local-first, federated context and learning environment: files the user owns, shared by any AI client. Learning means approved text, not model training.",
        "This file is a bounded overview sized for local 27B models. Follow each docs/<slug>.md link for complete examples and tables.",
        "",
    ]
    for sec in groups:
        lines.append(f"## {sec['group']}")
        lines.append("")
        for it in sec["items"]:
            pid = it["id"]
            lines.append(f"### {sanitize_no_em_dash(it['pageTitle'])} (`docs/{pid}.md`)")
            lines.append(sanitize_no_em_dash(it["lead"]))
            headings = [h["text"] for h in page_tocs.get(pid, []) if h["level"] == 2][:10]
            if headings:
                lines.append("Sections: " + "; ".join(sanitize_no_em_dash(h) for h in headings))
            lines.append("")

    lines.append(f"## Active Skills Summary ({len(active_skills)})")
    lines.append("")
    for name, desc in active_skills:
        lines.append(f"- `{name}`: {desc}")
    lines.append("")
    out = sanitize_no_em_dash("\n".join(lines).rstrip() + "\n")
    if len(out) > LLMS_FULL_MAX_CHARS:
        raise ValueError(f"llms-full.txt exceeded 27B budget: {len(out)} > {LLMS_FULL_MAX_CHARS}")
    return out


def render_sitemap_xml(page_ids: list[str]) -> str:
    urls = [
        f"{SITE_BASE_URL}/",
        f"{SITE_BASE_URL}/docs.html",
        f"{SITE_BASE_URL}/enterprise.html",
    ] + [f"{SITE_BASE_URL}/docs/{pid}.html" for pid in sorted(page_ids)]
    entries = "\n".join(f"  <url><loc>{url}</loc></url>" for url in urls)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{entries}\n"
        "</urlset>\n"
    )


def render_docs_data_js(
    groups: list[dict],
    pages_payload: dict[str, dict],
    legacy_redirects: dict[str, str],
    inventory: dict[str, int],
    version: str,
) -> str:
    nav_payload = [
        {
            "group": sec["group"],
            "items": [{"id": it["id"], "title": it["title"]} for it in sec["items"]],
        }
        for sec in groups
    ]
    meta = {
        "version": version,
        "cliCommands": inventory["cli_commands"],
        "activeSkills": inventory["active_skills"],
        "catalogSkills": inventory["catalog_skills"],
    }
    header = (
        "/* ============================================================================\n"
        "   WAYSLATE DOCUMENTATION CORPUS (Generated by tools/site/build.py)\n"
        f"   Wayslate {version} | {inventory['cli_commands']} CLI commands | "
        f"{inventory['active_skills']} active skills | {inventory['catalog_skills']} catalog skills\n"
        "   ============================================================================ */\n\n"
    )
    js = (
        header
        + "window.WAYSLATE_SITE_META = "
        + json.dumps(meta, indent=2, ensure_ascii=False)
        + ";\n\nwindow.WAYSLATE_DOCS_NAV = "
        + json.dumps(nav_payload, indent=2, ensure_ascii=False)
        + ";\n\nwindow.WAYSLATE_LEGACY_REDIRECTS = "
        + json.dumps(legacy_redirects, indent=2, ensure_ascii=False, sort_keys=True)
        + ";\n\nwindow.WAYSLATE_DOCS_PAGES = "
        + json.dumps(pages_payload, indent=2, ensure_ascii=False)
        + ";\n"
    )
    return sanitize_no_em_dash(js)


def render_setup_prompt(version: str) -> str:
    """The Portable prompt of START_WITH_AI.md as a plain block. app.js replaces it with the language picker."""
    text = (ROOT / "START_WITH_AI.md").read_text(encoding="utf-8")
    match = re.search(r"^### Portable\b.*?^```text\n(.*?)^```", text, re.S | re.M)
    if not match:
        raise ValueError("START_WITH_AI.md has no Portable prompt to publish")
    prompt = re.sub(r"(/RavenEibu/wayslate/)v[^/\s]+/", rf"\g<1>v{version}/", match[1].strip())
    return (
        '<div class="code-block prompt-block">\n'
        '          <div class="code-head"><span>Setup prompt</span></div>\n'
        f"          <pre><code>{html_mod.escape(prompt, quote=False)}</code></pre>\n"
        "        </div>"
    )


def _apply_tokens(text: str, inventory: dict[str, int], version: str) -> str:
    return (
        text.replace("{{CLI_COUNT}}", str(inventory["cli_commands"]))
        .replace("{{ACTIVE_SKILLS_COUNT}}", str(inventory["active_skills"]))
        .replace("{{CATALOG_SKILLS_COUNT}}", str(inventory["catalog_skills"]))
        .replace("{{VERSION}}", version)
        .replace("{{SETUP_PROMPT}}", render_setup_prompt(version) if "{{SETUP_PROMPT}}" in text else "")
    )


def stamp_version(name: str, text: str, version: str) -> str:
    """Write the version into a hand-written file. A pattern that no longer matches once is an error, not a no-op."""
    stamped, count = re.subn(VERSION_STAMPS[name], rf"\g<1>{version}\g<2>", text)
    if count != 1:
        raise ValueError(f"site/{name}: expected exactly one version to stamp, found {count}")
    return stamped


def authored_frame_problems(name: str, text: str) -> list[str]:
    """Compare the header, footer and search box of a hand-written page with the ones every generated page gets."""
    problems = []
    for label, pattern, rendered in (
        ("header", r'<header class="masthead">.*?</header>', render_masthead("")),
        ("footer", r'<footer id="support-enterprise">.*?</footer>', render_footer("")),
        ("search box", r'<dialog class="search-dialog".*?</dialog>', render_search_dialog()),
    ):
        found = re.findall(pattern, text, re.S)
        # The current page marks its own link, so that attribute may differ.
        expected = rendered.strip().replace(' aria-current="page"', "")
        if [part.replace(' aria-current="page"', "") for part in found] != [expected]:
            problems.append(f"{label} differs from tools/site/build.py: site/{name}")
    return problems


def build_all() -> dict[Path, bytes]:
    version = read_version()
    inventory = count_live_inventory()
    active_skills = extract_active_skill_summaries()
    manifest = json.loads((SRC / "nav.json").read_text(encoding="utf-8"))

    groups: list[dict] = []
    flat_items: list[dict] = []
    for sec in manifest["groups"]:
        new_items = []
        for it in sec["items"]:
            resolved = {
                "id": it["id"],
                "title": _apply_tokens(it["title"], inventory, version),
                "pageTitle": _apply_tokens(it.get("pageTitle", it["title"]), inventory, version),
                "group": it.get("group", sec["group"]),
                "lead": _apply_tokens(it["lead"], inventory, version),
            }
            new_items.append(resolved)
            flat_items.append(resolved)
        groups.append({"group": sec["group"], "items": new_items})

    all_page_ids = {it["id"] for it in flat_items}
    outputs: dict[Path, bytes] = {}
    pages_payload: dict[str, dict] = {}
    page_tocs: dict[str, list[dict]] = {}
    legacy_redirects: dict[str, str] = {}

    # Markdown links need the headings of every page, so read all the sources first.
    sources = {
        it["id"]: _apply_tokens((SRC / "pages" / f"{it['id']}.html").read_text(encoding="utf-8"), inventory, version)
        for it in flat_items
    }
    anchors = {it["id"]: markdown_anchors(it, sources[it["id"]], all_page_ids) for it in flat_items}

    for idx, item in enumerate(flat_items):
        pid = item["id"]
        raw_html = sources[pid]
        processed_html, toc, entries = process_page_html(pid, raw_html, all_page_ids)
        page_tocs[pid] = toc

        # Populate all 3 legacy hash forms -> relative target under docs/
        legacy_redirects[pid] = f"{pid}.html"
        for h in toc:
            legacy_redirects[f"{pid}/{h['slug']}"] = f"{pid}.html#{h['id']}"
            legacy_redirects.setdefault(h["id"], f"{pid}.html#{h['id']}")
        for entry_id in entries:
            legacy_redirects[f"{pid}/{entry_id}"] = f"{pid}.html#sec-{entry_id}"
            legacy_redirects.setdefault(f"sec-{entry_id}", f"{pid}.html#sec-{entry_id}")

        prev_item = flat_items[idx - 1] if idx > 0 else None
        next_item = flat_items[idx + 1] if idx + 1 < len(flat_items) else None

        outputs[DOCS_DIR / f"{pid}.html"] = render_doc_page(
            item, processed_html, toc, groups, prev_item, next_item, version
        ).encode("utf-8")
        outputs[DOCS_DIR / f"{pid}.md"] = html_fragment_to_markdown(
            item, raw_html, all_page_ids, anchors
        ).encode("utf-8")

        # Keep authored fragment in WAYSLATE_DOCS_PAGES for Ctrl+K search and test_site_guides compatibility
        pages_payload[pid] = {
            "group": item["group"],
            "title": item["pageTitle"],
            "lead": item["lead"],
            "html": sanitize_no_em_dash(raw_html),
        }

    outputs[SITE / "docs.html"] = render_docs_index_html(groups, version).encode("utf-8")
    outputs[SITE / "llms.txt"] = render_llms_txt(groups, version).encode("utf-8")
    outputs[SITE / "llms-full.txt"] = render_llms_full_txt(
        groups, page_tocs, active_skills, inventory, version
    ).encode("utf-8")
    outputs[SITE / "sitemap.xml"] = render_sitemap_xml(sorted(all_page_ids)).encode("utf-8")
    outputs[SITE / "js" / "docs-data.js"] = render_docs_data_js(
        groups, pages_payload, legacy_redirects, inventory, version
    ).encode("utf-8")
    for name in VERSION_STAMPS:
        outputs[SITE / name] = stamp_version(name, (SITE / name).read_text(encoding="utf-8"), version).encode("utf-8")
    return outputs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build or verify Wayslate static site outputs.")
    parser.add_argument("--check", action="store_true", help="verify generated files match disk without writing")
    args = parser.parse_args(argv)

    outputs = build_all()

    if args.check:
        problems: list[str] = []
        for path, expected in sorted(outputs.items()):
            if not path.is_file():
                problems.append(f"missing: {path.relative_to(ROOT).as_posix()}")
            elif path.read_bytes() != expected:
                problems.append(f"stale: {path.relative_to(ROOT).as_posix()}")
        if DOCS_DIR.is_dir():
            expected_docs = {p for p in outputs if p.parent == DOCS_DIR}
            for actual in sorted(DOCS_DIR.iterdir()):
                if actual not in expected_docs:
                    problems.append(f"extra: {actual.relative_to(ROOT).as_posix()}")
        for name in AUTHORED_PAGES:
            problems += authored_frame_problems(name, (SITE / name).read_text(encoding="utf-8"))
        if problems:
            print("SITE_BUILD_CHECK=FAIL", file=sys.stderr)
            for item in problems:
                print(f"  - {item}", file=sys.stderr)
            return 1
        print(f"SITE_BUILD_CHECK=PASS ({len(outputs)} generated files in sync)")
        return 0

    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    expected_docs = {p for p in outputs if p.parent == DOCS_DIR}
    for actual in sorted(DOCS_DIR.iterdir()):
        if actual not in expected_docs and actual.is_file():
            actual.unlink()
    for path, data in sorted(outputs.items()):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    print(f"OK: generated {len(outputs)} site files in {SITE.relative_to(ROOT).as_posix()}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
