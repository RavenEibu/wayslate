#!/usr/bin/env python3
"""Deterministic stdlib-only static site generator for Wayslate documentation.

Reads authored page fragments under site/src/ (nav.json + pages/<id>.html),
computes live CLI/skill/catalog counts and version from the repository, and
generates:
  - site/docs/<id>.html    (pre-rendered standalone HTML per section)
  - site/docs/<id>.md      (clean Markdown alternate per section)
  - site/docs.html         (setups, common tasks and all guides + 3-form legacy redirects)
  - site/404.html          (what GitHub Pages shows for an address that does not exist)
  - site/llms.txt          (concise AI index, <= 8,000 chars)
  - site/llms-full.txt     (27B-friendly manual overview, <= 50,000 chars)
  - site/sitemap.xml       (deterministic sorted sitemap, no volatile timestamps)
  - site/js/docs-data.js   (search corpus + legacy redirect map + version metadata)

Two pages are written by hand, site/index.html and site/enterprise.html. The builder writes the shared parts into them:
the header, footer, search box and theme script, and each block between <!-- build:NAME --> and <!-- /build:NAME -->.
It also stamps the version into site/index.html (byline) and site/js/app.js (setupRef fallback).

nav.json holds the groups and, for each page, its title, lead and who it is for. Its "setups" and "tasks" fill the start
page and docs.html. Page sources may use {{VERSION}}, {{CLI_COUNT}}, {{ACTIVE_SKILLS_COUNT}}, {{CATALOG_SKILLS_COUNT}} and
{{SETUP_PROMPT}}. Every table needs a <caption>: a screen reader says it, and the page does not show it.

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
REPO_URL = "https://github.com/RavenEibu/wayslate"
LLMS_MAX_CHARS = 8_000
LLMS_LEAD_CHARS = 105  # longer leads end at a word, so the index keeps its budget
LLMS_FULL_MAX_CHARS = 50_000
# Hand-written file -> the one place where it names the release. Group 1 and 2 surround the version.
VERSION_STAMPS = {
    "index.html": r"(>)\d+\.\d+\.\d+(\s*(?:·|&middot;)\s*Apache 2\.0)",
    "js/app.js": r'(const setupRef = [^\n]*: "v)[^"\n]+(";)',
}
# Hand-written pages that repeat the generated frame around their own content, and the header link each one marks.
# The logo is drawn inside the page, so that it takes the color of the theme. The file is the one everybody can download.
WORDMARK_FILE = SITE / "assets/brand/wayslate-wordmark-black-transparent.svg"
SOCIAL_ALT = "The Wayslate logo and the line One rulebook for every AI you work with, next to an ink valley with an orange trail."
AUTHORED_PAGES = {"index.html": "", "enterprise.html": "enterprise.html"}
# What every guide says about itself before its first section, from nav.json. Only "need" may be missing.
PAGE_FACTS = (("For", "for"), ("You get", "get"), ("You need", "need"))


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


def plain_text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", "", fragment))).strip()


def inline_html(text: str) -> str:
    """Escape plain text from nav.json and show `code` as code."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", html_mod.escape(text, quote=False))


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
        toc.append({"level": int(tag[1]), "slug": slug, "id": f"sec-{slug}", "text": plain_text(inner)})
        # The contents list already offers this link to keyboards and screen readers, so this copy is for a mouse only.
        link = f' <a class="anchor" href="#sec-{slug}" aria-hidden="true" tabindex="-1">#</a>'
        if re.search(r'\bid="', attrs):
            return f"<{tag}{attrs}>{inner}{link}</{tag}>"
        return f'<{tag} id="sec-{slug}"{attrs}>{inner}{link}</{tag}>'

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
    processed = keep_options_whole(accessible_code(page_id, accessible_tables(page_id, processed)))
    return sanitize_no_em_dash(processed), toc, entries


def accessible_tables(name: str, page: str) -> str:
    """Give every table a name, header cells, a wrapper that a keyboard can scroll and labels for narrow screens.

    Phones show each row as a block. Some browsers drop the table semantics when CSS does that, so the roles are explicit.
    In a wrapper marked data-plain, the first column does not name its row.
    """
    number = 0

    def table(match: re.Match[str]) -> str:
        nonlocal number
        number += 1
        flags, inner = match.group(1), match.group(2)
        caption = re.match(r"\s*<caption>(.+?)</caption>", inner, re.S)
        if not caption:
            raise ValueError(f"{name}: table {number} needs a <caption>")
        plain = "data-plain" in flags
        heads = [plain_text(head) for head in re.findall(r"<th>(.*?)</th>", inner, re.S)]
        if not all(heads):
            raise ValueError(f"{name}: table {number} has an empty header cell")

        def row(row_match: re.Match[str]) -> str:
            column = -1

            def cell(cell_match: re.Match[str]) -> str:
                nonlocal column
                column += 1
                tag, content = cell_match.groups()
                if tag == "th":
                    return f'<th scope="col" role="columnheader">{content}</th>'
                if column == 0 and not plain:
                    return f'<th scope="row" role="rowheader">{content}</th>'
                label = heads[column] if plain or len(heads) > 2 else ""
                shown = f' data-label="{html_mod.escape(label)}"' if label else ""
                return f'<td role="cell"{shown}>{content}</td>'

            cells = re.sub(r"<(t[hd])>(.*?)</\1>", cell, row_match.group(2), flags=re.S)
            return f'<tr role="row"{row_match.group(1)}>{cells}</tr>'

        body = re.sub(r"<tr([^>]*)>(.*?)</tr>", row, inner[caption.end():], flags=re.S)
        body = re.sub(r"<(thead|tbody)>", r'<\1 role="rowgroup">', body)
        return (
            f'<div class="doc-table-wrap"{flags} role="region" aria-labelledby="table-{number}" tabindex="0" data-scroller>'
            f'<table role="table"><caption class="sr-only" id="table-{number}">{caption.group(1)}</caption>{body}</table></div>'
        )

    done = re.sub(r'<div class="doc-table-wrap"([^>]*)>\s*<table>(.*?)</table>\s*</div>', table, page, flags=re.S)
    if "<table>" in done:
        raise ValueError(f"{name}: a table is not inside a doc-table-wrap")
    return done


def keep_options_whole(page: str) -> str:
    """Stop a line from ending inside an option, as in `--no-` and `sync`, where nobody could tell what to type."""

    def code(match: re.Match[str]) -> str:
        text = re.sub(r"(^|[\s(\[\"'])(--?[a-z][a-z-]*)", r'\1<span class="nw">\2</span>', match.group(2))
        return f"{match.group(1)}{text}</code>"

    return re.sub(r"(<code[^>]*>)(.*?)</code>", code, page, flags=re.S)


def accessible_code(name: str, page: str) -> str:
    """Name each code block and its copy button, let a keyboard scroll it, and set comments apart from commands."""

    def block(match: re.Match[str]) -> str:
        opening, label, button, code = match.groups()
        title = html_mod.escape(plain_text(label))
        copy = f'<button type="button" class="copy-mini" data-copy aria-label="Copy: {title}">Copy</button>' if button else ""
        if "prompt-block" not in opening:
            code = re.sub(r"(?m)(^ *|  +)(# [^\n]*)", r'\1<span class="note">\2</span>', code)
        return (
            f'{opening}<div class="code-head"><span>{label}</span>{copy}</div>'
            f'<pre tabindex="0" role="group" aria-label="{title}" data-scroller><code>{code}</code></pre>'
        )

    done = re.sub(
        r'(<div class="code-block[^>]*>)\s*<div class="code-head"><span>(.*?)</span>(<button[^>]*>.*?</button>)?</div>'
        r"\s*<pre><code>(.*?)</code></pre>", block, page, flags=re.S)
    if "<pre>" in done:
        raise ValueError(f"{name}: a code block has no title, so it has no name")
    return done


class FragmentToMarkdown(HTMLParser):
    """Minimal deterministic HTML-fragment-to-Markdown converter for authored site/src/pages/*.html."""

    def __init__(self, all_page_ids: set[str], anchors: dict[str, dict[str, str]] | None = None) -> None:
        super().__init__(convert_charrefs=True)
        self.all_page_ids = all_page_ids
        self.anchors = anchors or {}  # page id -> {data-slug: anchor of that heading in the generated Markdown}
        self.headings: list[tuple[str | None, str]] = []  # (slug, text) of every heading written, in order
        self.heading_slug: str | None = None
        self.old_anchor: str | None = None  # data-old-anchor: the Markdown anchor a renamed heading had before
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
        return re.sub(r"^(?=index\.html|enterprise\.html|assets/)", "../", href)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        cls = (attr_map.get("class") or "").split()
        if tag in ("button", "caption") or "code-head" in cls:
            self.skip_depth += 1
            return
        if self.skip_depth > 0:
            self.skip_depth += 1
            return

        if tag in ("h2", "h3", "h4"):
            self.in_heading = int(tag[1])
            self.heading_buf = []
            self.heading_slug = attr_map.get("data-slug")
            self.old_anchor = attr_map.get("data-old-anchor")
        elif tag == "p":
            if self.in_blockquote:
                self._emit("\n> ")
            else:
                self._emit("\n\n")
        elif tag == "br":
            self._emit("<br>" if self.current_cell is not None else "\n")  # a line of its own would end the table row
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
            self.heading_slug = self.old_anchor = None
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
                old = f'<a id="{self.old_anchor}"></a>\n\n' if self.old_anchor else ""
                self.out.append(f"\n\n{old}{'#' * level} {text}\n")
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
        + "".join(f"- **{label}:** {sanitize_no_em_dash(page[key])}\n" for label, key in PAGE_FACTS if page[key])
        + f"\nHTML page: `{page['id']}.html`\n\n"
    )
    return header + body


def render_wordmark(first: bool) -> str:
    """The logo. The header holds the drawing and the footer points to it, so a page carries it once."""
    if first:
        drawing = re.search(r' d="([^"]+)"', WORDMARK_FILE.read_text(encoding="utf-8"))
        if not drawing:
            raise ValueError(f"{WORDMARK_FILE.name} has no drawing")
        inner = f'<path id="wordmark" d="{drawing[1]}"/>'
    else:
        inner = '<use href="#wordmark"/>'
    return f'<svg class="wordmark" viewBox="0 0 446 100" width="446" height="100" aria-hidden="true">{inner}</svg>'


def render_masthead(prefix: str, current: str = "") -> str:
    """The site header. `current` is the header link of this page, as it is written below."""
    links = []
    for href, label in (
        ("index.html#how", "How it works"),
        ("index.html#demos", "Examples"),
        ("index.html#quickstart", "Get started"),
        ("docs.html", "Docs"),
        ("enterprise.html", "For companies"),
        (REPO_URL, 'GitHub <span aria-hidden="true">↗</span>'),
    ):
        target = href if ":" in href else prefix + href
        mark = ' aria-current="page"' if href == current else ""
        links.append(f'        <a href="{target}"{mark}>{label}</a>')
    nav = "\n".join(links)
    return f"""  <header class="masthead">
    <div class="wrap">
      <a class="brand-link" aria-label="Wayslate home" href="{prefix}index.html">{render_wordmark(first=True)}</a>
      <button type="button" id="siteMenu" aria-expanded="false" aria-controls="siteNav">Menu</button>
      <nav id="siteNav" aria-label="Primary">
{nav}
      </nav>
      <div class="tools">
        <button type="button" id="openSearch" aria-haspopup="dialog" aria-keyshortcuts="Control+K Meta+K /"><svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/></svg><span>Search docs</span><kbd aria-hidden="true">Ctrl K</kbd></button>
        <button type="button" id="themeToggle" aria-label="Switch between light and dark theme"><svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"><path d="M21 13A9 9 0 1 1 11 3a7 7 0 0 0 10 10Z"/></svg><svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 1v3m0 16v3M1 12h3m16 0h3M4 4l2.2 2.2m11.6 11.6L20 20M4 20l2.2-2.2M17.8 6.2 20 4"/></svg></button>
      </div>
    </div>
    <div class="scroll-progress" id="scrollProgress" aria-hidden="true"></div>
  </header>"""


def render_footer(prefix: str) -> str:
    return f"""  <footer id="support-enterprise">
    <div class="wrap">
      <a class="footer-brand" href="{prefix}index.html" aria-label="Wayslate home: your knowledge, your laws, with any mind">
        {render_wordmark(first=False)}
        <small>Your knowledge, your laws, with any mind.</small>
      </a>
      <nav aria-labelledby="footLearn">
        <p id="footLearn">Learn</p>
        <ul>
          <li><a href="{prefix}docs/new-to-wayslate.html">New to AI? Start here</a></li>
          <li><a href="{prefix}docs/choose-your-setup.html">Choose your setup</a></li>
          <li><a href="{prefix}docs.html">Docs</a></li>
          <li><a href="{prefix}docs/troubleshooting.html">Troubleshooting</a></li>
        </ul>
      </nav>
      <nav aria-labelledby="footSite">
        <p id="footSite">Site</p>
        <ul>
          <li><a href="{prefix}enterprise.html">For companies</a></li>
          <li><a href="{prefix}index.html#privacy">Site privacy</a></li>
          <li><a href="{REPO_URL}/blob/main/LICENSE">Apache 2.0</a></li>
        </ul>
      </nav>
      <nav aria-labelledby="footProject">
        <p id="footProject">Project</p>
        <ul>
          <li><a href="{REPO_URL}" rel="noopener">GitHub</a></li>
          <li><a href="{REPO_URL}/blob/main/CHANGELOG.md">Changelog</a></li>
          <li><a href="{REPO_URL}/blob/main/docs/releasing.md">Release policy</a></li>
        </ul>
      </nav>
      <nav aria-labelledby="footSupport">
        <p id="footSupport">Support development</p>
        <ul>
          <li><a href="https://ko-fi.com/raveneibu" rel="noopener">Ko-fi</a></li>
          <li><a href="https://cafecito.app/raveneibu" rel="noopener">Cafecito</a></li>
        </ul>
      </nav>
    </div>
  </footer>"""


def render_search_dialog() -> str:
    return """  <dialog class="search-dialog" id="searchModal" aria-label="Search Wayslate documentation">
    <div class="search-input-row">
      <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/></svg>
      <input type="text" id="searchInput" aria-label="Search documentation" role="combobox" aria-expanded="false" aria-controls="searchResults" aria-autocomplete="list" placeholder="Search docs" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="go">
      <button type="button" class="search-close" id="closeSearch">Close</button>
    </div>
    <p class="search-status" id="searchStatus" role="status"></p>
    <ul class="search-results" id="searchResults" role="listbox" aria-label="Search results"></ul>
    <p class="search-foot" aria-hidden="true"><span><kbd>↑</kbd> <kbd>↓</kbd> move</span><span><kbd>Enter</kbd> open</span><span><kbd>Esc</kbd> close</span></p>
  </dialog>"""


def render_theme_script() -> str:
    """Runs before the first paint. Without it, the styles follow the system theme and show the pages with no script."""
    return """  <script id="themeSetup">
    (() => {
      const page = document.documentElement;
      page.classList.add("js");
      let theme = null;
      try { theme = localStorage.getItem("wayslate_theme"); } catch {}
      if (theme !== "light" && theme !== "dark") {
        theme = window.matchMedia && matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
      }
      page.dataset.theme = theme;
    })();
  </script>"""


def render_head(title: str, description: str, path: str, prefix: str, markdown: str) -> str:
    title_esc = html_mod.escape(title)
    description_esc = html_mod.escape(description.replace("`", ""))
    return f"""<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title_esc}</title>
  <meta name="description" content="{description_esc}">
  <link rel="icon" href="{prefix}assets/favicon.svg" type="image/svg+xml">
  <link rel="apple-touch-icon" href="{prefix}assets/apple-touch-icon.png">
  <link rel="canonical" href="{SITE_BASE_URL}/{path}">
  <link rel="alternate" type="text/markdown" href="{markdown}">
  <meta property="og:type" content="article">
  <meta property="og:site_name" content="Wayslate">
  <meta property="og:title" content="{title_esc}">
  <meta property="og:description" content="{description_esc}">
  <meta property="og:url" content="{SITE_BASE_URL}/{path}">
  <meta property="og:image" content="{SITE_BASE_URL}/assets/social.png">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:image:alt" content="{SOCIAL_ALT}">
  <meta name="twitter:card" content="summary_large_image">
{render_theme_script()}
  <link rel="preload" href="{prefix}assets/fonts/archivo.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="stylesheet" href="{prefix}css/style.css">
</head>"""


def render_sidebar_html(groups: list[dict], active_id: str | None, home: str, prefix: str, version: str) -> str:
    """Every guide by group. `home` leads to docs.html, `prefix` to the folder of the guides."""
    mark = "" if active_id else ' aria-current="page"'
    blocks = [
        f'      <p class="side-version">Wayslate {html_mod.escape(version)}</p>\n'
        f'      <ul class="side-list"><li><a href="{home}"{mark}>Overview</a></li></ul>'
    ]
    for sec in groups:
        links = []
        for it in sec["items"]:
            mark = ' aria-current="page"' if it["id"] == active_id else ""
            links.append(
                f'          <li><a href="{prefix}{it["id"]}.html" data-doc="{it["id"]}"{mark}>{html_mod.escape(it["title"])}</a></li>'
            )
        blocks.append(
            f'      <details class="side-group" open>\n'
            f'        <summary>{html_mod.escape(sec["group"])}</summary>\n'
            f'        <ul class="side-list">\n' + "\n".join(links) + "\n        </ul>\n      </details>"
        )
    return "\n".join(blocks)


def render_toc(entries: list[tuple[str, str, int]]) -> str:
    """The rows of the contents list. The page has it twice: a column on wide screens and a menu under the header."""
    rows = []
    for anchor, label, level in entries:
        kind = ' class="sub"' if level == 3 else ""
        rows.append(f'          <li{kind}><a href="#{anchor}" data-toc="{anchor}">{html_mod.escape(label)}</a></li>')
    return "\n".join(rows)


def render_guide_shell(head: str, body_attrs: str, sidebar: str, toc: str, main: str, prefix: str, after_toc: str = "") -> str:
    """The frame of every documentation page around its sidebar, contents list and text."""
    return f"""<!DOCTYPE html>
<html lang="en">
{head}
<body {body_attrs}>
  <a class="skip" href="#docContent">Skip to content</a>
{render_masthead(prefix, "docs.html")}

  <div class="guide-bar">
    <button type="button" id="menuToggle" aria-controls="docsSidebar" aria-expanded="false">All guides</button>
    <details id="tocSmall">
      <summary>On this page</summary>
      <nav aria-label="On this page">
        <ul class="toc-list">
{toc}
        </ul>
      </nav>
    </details>
  </div>
  <div class="wrap docs-shell">
    <nav class="sidebar" id="docsSidebar" aria-label="Documentation">
{sidebar}
    </nav>

    <main class="doc-main" id="docContent" tabindex="-1">
{main}
    </main>

    <div class="toc">
      <nav aria-labelledby="tocTitle">
        <p class="toc-title" id="tocTitle">On this page</p>
        <ul class="toc-list" id="docToc">
{toc}
        </ul>
      </nav>{after_toc}
    </div>
  </div>

{render_footer(prefix)}

{render_search_dialog()}

  <script src="{prefix}js/app.js"></script>
</body>
</html>
"""


def render_page_facts(page: dict) -> str:
    rows = "".join(
        f"<div><dt>{label}</dt><dd>{inline_html(page[key])}</dd></div>" for label, key in PAGE_FACTS if page[key]
    )
    return f'<dl class="page-facts">{rows}</dl>'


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
    pager = "".join(
        f'<a class="pager-{rel}" rel="{rel}" href="{item["id"]}.html"><span>{label}</span> {html_mod.escape(item["title"])}</a>'
        for rel, label, item in (("prev", "Previous", prev_item), ("next", "Next", next_item))
        if item
    )
    main = f"""      <nav class="crumbs" aria-label="Breadcrumb">
        <ol>
          <li><a href="../docs.html">Docs</a></li>
          <li><a href="../docs.html#g-{page["group_id"]}">{html_mod.escape(page["group"])}</a></li>
          <li aria-current="page">{html_mod.escape(page["title"])}</li>
        </ol>
      </nav>
      <h1>{title_esc}</h1>
      <p class="doc-lead">{inline_html(page["lead"])}</p>
      {render_page_facts(page)}
      <p class="page-tools"><a href="{pid}.md">Read as Markdown (.md)</a><button type="button" data-copy-page="{pid}.md" hidden>Copy page for an AI</button></p>
      <div class="prose">
{body_html}
      </div>
      <p class="page-tools page-end"><a href="{REPO_URL}/edit/main/site/src/pages/{pid}.html">Suggest a change to this page</a><a href="{REPO_URL}/issues/new">Report a problem</a></p>
      <nav class="pager" aria-label="Previous and next guide">{pager}</nav>"""
    return sanitize_no_em_dash(render_guide_shell(
        render_head(f"{page['pageTitle']}: Wayslate Docs", page["lead"], f"docs/{pid}.html", "../", f"{pid}.md"),
        f'data-page="doc-page" data-doc-id="{pid}" data-site-root=".."',
        render_sidebar_html(groups, pid, "../docs.html", "", version),
        render_toc([(item["id"], item["text"], item["level"]) for item in toc]),
        main,
        "../",
    ))


def guide_href(link: str, tocs: dict[str, list[dict]], prefix: str = "", extension: str = "html") -> str:
    """Turn `page` or `page/section-slug` from nav.json into a link, and refuse one that leads nowhere."""
    page, _, slug = link.partition("/")
    if page not in tocs or (slug and slug not in {item["slug"] for item in tocs[page]}):
        raise ValueError(f"nav.json links to {link}, which does not exist")
    return f"{prefix}{page}.{extension}" + (f"#sec-{slug}" if slug and extension == "html" else "")


def render_setups(nav: dict, tocs: dict[str, list[dict]], indent: str) -> str:
    """The seven ways to use AI, and the team, each with its guide. The start page and docs.html share this list."""
    rows = [
        f'{indent}  <li><a href="{guide_href(it["page"], tocs, "docs/")}">{html_mod.escape(it["title"])}</a>'
        f' <span>{html_mod.escape(it["text"])}</span> <small>{html_mod.escape(it["parts"])}</small></li>'
        for it in (*nav["setups"], nav["team"])
    ]
    return f'{indent}<ul class="setups">\n' + "\n".join(rows) + f"\n{indent}</ul>"


def render_docs_index_html(nav: dict, groups: list[dict], tocs: dict[str, list[dict]], version: str) -> str:
    tasks = "\n".join(
        f'        <li><a href="{guide_href(it["link"], tocs, "docs/")}">{html_mod.escape(it["text"])}</a></li>' for it in nav["tasks"]
    )
    sections = []
    for sec in groups:
        rows = "\n".join(
            f'          <li><a href="docs/{it["id"]}.html">{html_mod.escape(it["title"])}</a> <span>{inline_html(it["lead"])}</span>'
            f' <a class="md-link" href="docs/{it["id"]}.md" aria-label="{html_mod.escape(it["title"])} as Markdown">.md</a></li>'
            for it in sec["items"]
        )
        sections.append(
            f'      <section class="guide-group" aria-labelledby="g-{sec["id"]}">\n'
            f'        <h3 id="g-{sec["id"]}">{html_mod.escape(sec["group"])}</h3>\n'
            f'        <p>{html_mod.escape(sec["summary"])}</p>\n'
            f'        <ul class="guide-list">\n{rows}\n        </ul>\n      </section>'
        )
    main = f"""      <div id="notFoundNotice" class="callout callout-warn" role="alert" hidden>
        <div class="callout-title">Section not found</div>
        <p id="notFoundMessage">The requested documentation section does not exist. Choose a guide from the index below or press Ctrl+K to search.</p>
      </div>
      <h1>Wayslate documentation</h1>
      <p class="doc-lead">Start from how you use AI, or from what you want to do. New to all of this? Read <a href="docs/new-to-wayslate.html">New to AI? Start here</a> first.</p>
      <h2 id="g-setups">How do you use AI?</h2>
      <p>Pick the line that sounds like you. If two fit, use both: every setup shares the same files. <a href="docs/choose-your-setup.html">Compare the setups side by side</a>.</p>
{render_setups(nav, tocs, "      ")}
      <h2 id="g-tasks">I want to...</h2>
      <ul class="tasks">
{tasks}
      </ul>
      <h2 id="g-guides">All guides</h2>
{chr(10).join(sections)}
      <h2 id="g-ai">For AI assistants</h2>
      <p>Every guide is available as a standalone web page and as clean Markdown (.md) for AI assistants. For a compact machine-readable index, see <a href="llms.txt">llms.txt</a> and <a href="llms-full.txt">llms-full.txt</a>.</p>"""
    toc = [("g-setups", "How do you use AI?", 2), ("g-tasks", "I want to...", 2), ("g-guides", "All guides", 2)]
    toc += [(f'g-{sec["id"]}', sec["group"], 3) for sec in groups] + [("g-ai", "For AI assistants", 2)]
    ai_index = """
      <nav aria-labelledby="aiTitle">
        <p class="toc-title" id="aiTitle">AI index</p>
        <ul class="toc-list">
          <li><a href="llms.txt">llms.txt (index)</a></li>
          <li><a href="llms-full.txt">llms-full.txt (overview)</a></li>
          <li><a href="sitemap.xml">sitemap.xml</a></li>
        </ul>
      </nav>"""
    description = (
        "Official Wayslate manual: getting started, core rules, storage connectors, CLI reference, cited retrieval, "
        "and team governance."
    )
    return sanitize_no_em_dash(render_guide_shell(
        render_head("Documentation: Wayslate", description, "docs.html", "", "llms.txt"),
        'data-page="docs-index" data-site-root="."',
        render_sidebar_html(groups, None, "docs.html", "docs/", version),
        render_toc(toc),
        main,
        "",
        ai_index,
    ))


def render_not_found_html() -> str:
    """GitHub Pages serves this page at any missing address, at any depth, so its links start at the site's root."""
    root = "/" + SITE_BASE_URL.rsplit("/", 1)[1] + "/"
    head = render_head("Page not found: Wayslate", "This address does not exist. Find the guide you need.", "404.html", root, f"{root}llms.txt")
    head = head.replace("<title>", '<meta name="robots" content="noindex">\n  <title>')
    return sanitize_no_em_dash(f"""<!DOCTYPE html>
<html lang="en">
{head}
<body data-page="not-found" data-site-root="{root.rstrip("/")}">
  <a class="skip" href="#main">Skip to content</a>
{render_masthead(root)}
  <main id="main" tabindex="-1" class="wrap company">
    <h1>This page is not here</h1>
    <p class="lead">The address may be old or misspelled. The guides are still where they were, so one of these should help. You can also search the docs with Ctrl+K.</p>
    <nav aria-label="Where to go next">
      <a class="more" href="{root}docs/new-to-wayslate.html">New to AI? Start here</a>
      <a class="more" href="{root}docs/choose-your-setup.html">Choose your setup</a>
      <a class="more" href="{root}docs.html">See all guides</a>
      <a class="more" href="{root}docs/troubleshooting.html">Fix a problem</a>
      <a class="more" href="{REPO_URL}/issues/new">Report a broken link</a>
    </nav>
  </main>

{render_footer(root)}

{render_search_dialog()}

  <script src="{root}js/app.js"></script>
</body>
</html>
""")


def render_llms_txt(nav: dict, groups: list[dict], tocs: dict[str, list[dict]], version: str) -> str:
    lines = [
        "# Wayslate",
        "",
        f"> Wayslate {version} (Apache-2.0) keeps notes, rules and skills in files the user owns, so any AI can pick up where the last one left off. "
        "It is a local-first, federated context and learning environment. Learning means approved text, not model training.",
        "",
        "Two independent choices over one file format. Size: Lite (`wayslate start DIR --profile lite`, small projects and small local models, tested from 4B up) "
        "or Full (`wayslate start DIR`, several projects, teams, MCP). Way to run: without commands (a prompt pasted into a chat), or with commands on your computer "
        "or a cloud machine: portable (`python3 wayslate.pyz`) or installed (`wayslate`).",
        "",
        "## Setup prompt and overview",
        "",
        f"- [START_WITH_AI.md (canonical raw setup prompt)](https://raw.githubusercontent.com/RavenEibu/wayslate/v{version}/START_WITH_AI.md): Zero-terminal setup instructions for any web chat or AI assistant.",
        "- [Full compact manual overview (llms-full.txt)](llms-full.txt): Bounded overview sized for local 27B models.",
        "",
        "## Guide by setup",
        "",
        *(f"- {it['title']}: [{it['parts']}]({guide_href(it['page'], tocs, 'docs/', 'md')})" for it in (*nav["setups"], nav["team"])),
        "",
    ]
    for sec in groups:
        lines.append(f"## {sec['group']}")
        lines.append("")
        for it in sec["items"]:
            lead = sanitize_no_em_dash(it["lead"]).strip()
            if len(lead) > LLMS_LEAD_CHARS:
                lead = lead[: LLMS_LEAD_CHARS - 3].rsplit(" ", 1)[0].rstrip(",;:.") + "..."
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
            lines.append(sanitize_no_em_dash(f"For: {it['for']} You get: {it['get']}"))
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
    """The Full Web prompt of START_WITH_AI.md as a plain block. app.js replaces it with the language picker."""
    text = (ROOT / "START_WITH_AI.md").read_text(encoding="utf-8")
    match = re.search(r"^### Full Web prompt\b.*?^```text\n(.*?)^```", text, re.S | re.M)
    if not match:
        raise ValueError("START_WITH_AI.md has no Full Web prompt to publish")
    prompt = re.sub(r"(/RavenEibu/wayslate/)v[^/\s]+/", rf"\g<1>v{version}/", match[1].strip())
    return (
        '<div class="code-block prompt-block">\n'
        '          <div class="code-head"><span>Full Web prompt</span></div>\n'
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


def frame_parts(name: str) -> tuple[tuple[str, str, str], ...]:
    """The parts every page shares: their name, how to find them in a hand-written page and what they must say."""
    return (
        ("header", r' *<header class="masthead">.*?</header>', render_masthead("", AUTHORED_PAGES[name])),
        ("footer", r' *<footer id="support-enterprise">.*?</footer>', render_footer("")),
        ("search box", r' *<dialog class="search-dialog".*?</dialog>', render_search_dialog()),
        ("theme script", r' *<script id="themeSetup">.*?</script>', render_theme_script()),
    )


def stamp_authored_page(name: str, text: str, blocks: dict[str, str]) -> str:
    """Write the shared parts and the generated blocks into a hand-written page. A missing place is an error."""
    places = [(label, pattern, rendered) for label, pattern, rendered in frame_parts(name)]
    for key in re.findall(r"<!-- build:([a-z-]+) -->", text):
        if key not in blocks:
            raise ValueError(f"site/{name}: unknown block build:{key}")
        rendered = f"<!-- build:{key} -->\n{blocks[key]}\n<!-- /build:{key} -->"
        places.append((key, rf"<!-- build:{key} -->.*?<!-- /build:{key} -->", rendered))
    for label, pattern, rendered in places:
        text, count = re.subn(pattern, lambda _match, new=rendered: new, text, flags=re.S)
        if count != 1:
            raise ValueError(f"site/{name}: expected exactly one {label}, found {count}")
    return text


def authored_frame_problems(name: str, text: str) -> list[str]:
    """Name the shared part of a hand-written page that no longer matches the one every generated page gets."""
    return [
        f"{label} differs from tools/site/build.py: site/{name}"
        for label, pattern, rendered in frame_parts(name)
        if re.findall(pattern, text, re.S) != [rendered]
    ]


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
                "group": sec["group"],
                "group_id": sec["id"],
                "lead": _apply_tokens(it["lead"], inventory, version),
                "for": it["for"],
                "get": it["get"],
                "need": it.get("need", ""),
            }
            new_items.append(resolved)
            flat_items.append(resolved)
        groups.append({"id": sec["id"], "group": sec["group"], "summary": sec["summary"], "items": new_items})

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

        # The authored fragment, for the search in app.js and for test_site_guides. `sections` holds the ids of its headings.
        pages_payload[pid] = {
            "group": item["group"],
            "title": item["pageTitle"],
            "lead": item["lead"],
            "for": item["for"],
            "get": item["get"],
            "sections": [h["id"] for h in toc],
            "html": sanitize_no_em_dash(raw_html),
        }

    outputs[SITE / "docs.html"] = render_docs_index_html(manifest, groups, page_tocs, version).encode("utf-8")
    outputs[SITE / "404.html"] = render_not_found_html().encode("utf-8")
    outputs[SITE / "llms.txt"] = render_llms_txt(manifest, groups, page_tocs, version).encode("utf-8")
    outputs[SITE / "llms-full.txt"] = render_llms_full_txt(
        groups, page_tocs, active_skills, inventory, version
    ).encode("utf-8")
    outputs[SITE / "sitemap.xml"] = render_sitemap_xml(sorted(all_page_ids)).encode("utf-8")
    outputs[SITE / "js" / "docs-data.js"] = render_docs_data_js(
        groups, pages_payload, legacy_redirects, inventory, version
    ).encode("utf-8")
    blocks = {
        "setups": render_setups(manifest, page_tocs, "      "),
        "setup-prompt": "            " + accessible_code("index", render_setup_prompt(version)),
    }
    for name in sorted({*AUTHORED_PAGES, *VERSION_STAMPS}):
        text = (SITE / name).read_text(encoding="utf-8")
        if name in AUTHORED_PAGES:
            text = stamp_authored_page(name, text, blocks)
        if name in VERSION_STAMPS:
            text = stamp_version(name, text, version)
        outputs[SITE / name] = text.encode("utf-8")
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
