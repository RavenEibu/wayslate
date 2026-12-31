"""The generated site for people who use a keyboard, a screen reader, a small screen, large text or an old bookmark."""
import functools
import json
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

from tests.test_site_markdown import heading_anchors

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
PAGES = [*sorted(SITE.glob("*.html")), *sorted((SITE / "docs").glob("*.html"))]
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
DRAWING = {"path", "circle", "polygon", "rect", "line"}  # written as <path ... /> inside an SVG


class Node:
    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent, self.children = tag, attrs, parent, []

    def walk(self):
        yield self
        for child in self.children:
            if isinstance(child, Node):
                yield from child.walk()

    def find(self, *tags):
        return [node for node in self.walk() if node.tag in tags]

    def hidden(self):
        return self.attrs.get("aria-hidden") == "true" or "hidden" in self.attrs or bool(self.parent and self.parent.hidden())

    def text(self):
        """The words a screen reader says: text and the alt of images, without the hidden parts."""
        words = []
        for child in self.children:
            if isinstance(child, str):
                words.append(child)
            elif child.attrs.get("aria-hidden") != "true":
                words.append(child.attrs.get("alt") or "" if child.tag == "img" else child.text())
        return " ".join("".join(words).split())


class Tree(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.root = self.open = Node("#document", {}, None)
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {name: value or "" for name, value in attrs}, self.open)
        self.open.children.append(node)
        if tag not in VOID:
            self.open = node

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.open = self.open.parent

    def handle_endtag(self, tag):
        if self.open.tag != tag:
            raise ValueError(f"</{tag}> closes <{self.open.tag}>")
        self.open = self.open.parent

    def handle_data(self, data):
        self.open.children.append(data)


def on_every_page(check):
    @functools.wraps(check)
    def test(self):
        for name, tree in self.trees.items():
            with self.subTest(page=name):
                check(self, name, tree)
    return test


class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trees = {page.relative_to(SITE).as_posix(): Tree(page.read_text(encoding="utf-8")).root for page in PAGES}
        cls.ids = {name: [node.attrs["id"] for node in tree.walk() if "id" in node.attrs] for name, tree in cls.trees.items()}

    def test_every_page_has_its_own_title(self):
        titles = [tree.find("title")[0].text() for tree in self.trees.values()]
        self.assertEqual(len(titles), len(set(titles)))

    @on_every_page
    def test_language_and_landmarks(self, name, tree):
        self.assertEqual(tree.find("html")[0].attrs.get("lang"), "en")
        for landmark in ("header", "main", "footer"):
            self.assertEqual(len(tree.find(landmark)), 1, landmark)
        for nav in tree.find("nav"):
            self.assertTrue(nav.attrs.get("aria-label") or nav.attrs.get("aria-labelledby"))
        self.assertNotIn("user-scalable", tree.find("meta")[1].attrs["content"])

    @on_every_page
    def test_the_first_link_skips_to_the_content(self, name, tree):
        first = tree.find("body")[0].find("a")[0]
        self.assertEqual(first.attrs["class"], "skip")
        main = tree.find("main")[0]
        self.assertEqual(first.attrs["href"], "#" + main.attrs["id"])
        self.assertEqual(main.attrs["tabindex"], "-1")

    @on_every_page
    def test_one_main_heading_and_no_skipped_level(self, name, tree):
        levels = [int(node.tag[1]) for node in tree.find("h1", "h2", "h3", "h4", "h5", "h6")]
        self.assertEqual(levels.count(1), 1)
        self.assertEqual(levels[0], 1)
        for before, after in zip(levels, levels[1:]):
            self.assertLessEqual(after, before + 1)

    @on_every_page
    def test_every_control_and_image_has_a_name(self, name, tree):
        for image in tree.find("img"):
            self.assertIn("alt", image.attrs)
        for node in tree.find("a", "button", "input", "select", "summary", "dialog"):
            if node.hidden():
                self.assertTrue(node.attrs.get("tabindex") == "-1" or "hidden" in node.attrs, node.attrs)
                continue
            spoken = node.attrs.get("aria-label") or node.text()
            self.assertTrue(spoken, node.attrs)
            shown = node.text().lower()
            if node.tag in ("a", "button") and node.attrs.get("aria-label") and shown and not node.find("img"):
                first = shown.split()[0]  # speech control: saying the visible word must work
                self.assertTrue(first in spoken.lower() or shown == ".md", (shown, spoken))
        for node in tree.walk():
            for attribute in ("aria-labelledby", "aria-controls"):
                for target in node.attrs.get(attribute, "").split():
                    self.assertIn(target, self.ids[name], attribute)

    @on_every_page
    def test_ids_are_unique_and_links_inside_a_page_lead_somewhere(self, name, tree):
        ids = self.ids[name]
        self.assertEqual(len(ids), len(set(ids)), [i for i in ids if ids.count(i) > 1])
        for link in tree.find("a"):
            if link.attrs["href"].startswith("#"):
                self.assertIn(link.attrs["href"][1:], ids)

    @on_every_page
    def test_links_between_pages_reach_their_section(self, name, tree):
        for link in tree.find("a"):
            target, _, anchor = link.attrs["href"].partition("#")
            if ":" in target or not anchor or not target:
                continue
            folder = SITE if target.startswith("/wayslate/") else (SITE / name).parent  # the page for missing addresses
            page = (folder / target.removeprefix("/wayslate/")).resolve().relative_to(SITE.resolve()).as_posix()
            self.assertIn(anchor, self.ids[page], link.attrs["href"])

    def test_a_missing_address_gets_a_page_that_works_at_any_depth(self):
        page = self.trees["404.html"]
        for node in page.find("a", "link", "script", "img"):
            target = node.attrs.get("href") or node.attrs.get("src") or "#"
            self.assertRegex(target, r"^(#|https://|/wayslate/)")
            if target.startswith("/wayslate/"):
                self.assertTrue((SITE / target.removeprefix("/wayslate/").partition("#")[0]).exists(), target)
        self.assertNotIn("404", (SITE / "sitemap.xml").read_text(encoding="utf-8"))

    @on_every_page
    def test_tables_and_code_are_named_and_reachable(self, name, tree):
        for table in tree.find("table"):
            box = table.parent
            captions = table.find("caption")
            self.assertEqual(len(captions), 1)
            self.assertTrue(captions[0].text())
            self.assertEqual((box.attrs["role"], box.attrs["tabindex"]), ("region", "0"))
            self.assertEqual(box.attrs["aria-labelledby"], captions[0].attrs["id"])
            for cell in table.find("th"):
                self.assertIn(cell.attrs.get("scope"), ("col", "row"))
                self.assertTrue(cell.text())
            widths = {len(row.find("th", "td")) for row in table.find("tr")}
            self.assertEqual(len(widths), 1)
        for block in tree.find("pre"):
            self.assertEqual((block.attrs["role"], block.attrs["tabindex"]), ("group", "0"))
            self.assertTrue(block.attrs["aria-label"])

    @on_every_page
    def test_every_guide_says_who_it_is_for(self, name, tree):
        if name.startswith("docs/"):
            facts = [node.text() for node in tree.find("dt")]
            self.assertEqual(facts[:2], ["For", "You get"])
            crumbs = next(nav for nav in tree.find("nav") if nav.attrs.get("aria-label") == "Breadcrumb")
            self.assertEqual(crumbs.find("li")[-1].attrs.get("aria-current"), "page")


def tokens(block):
    return dict(re.findall(r"--([a-z-]+): (#[0-9a-f]{6});", block))


def contrast(first, second):
    def light(color):
        parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        red, green, blue = (p / 12.92 if p <= 0.03928 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue
    high, low = sorted((light(first), light(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


class Styles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.css = (SITE / "css/style.css").read_text(encoding="utf-8")
        cls.shared = tokens(re.search(r"^html \{(.*?)^\}", cls.css, re.S | re.M)[1])
        cls.light = tokens(re.search(r"^:root \{(.*?)^\}", cls.css, re.S | re.M)[1])
        cls.dark = tokens(re.search(r'^:root\[data-theme="dark"\] \{(.*?)^\}', cls.css, re.S | re.M)[1])
        cls.system = tokens(re.search(r"^  :root:not\(\[data-theme\]\) \{(.*?)^  \}", cls.css, re.S | re.M)[1])

    def test_both_dark_blocks_are_the_same(self):
        self.assertEqual(self.dark, self.system)
        self.assertEqual(self.light.keys(), self.dark.keys())

    def test_text_and_controls_have_enough_contrast_in_both_themes(self):
        grounds = ("bg", "paper", "raised", "mark")
        for theme, colors in (("light", self.light), ("dark", self.dark)):
            pairs = [(text, ground, 4.5) for text in ("ink", "ink-strong", "ink-muted", "ink-dim", "accent") for ground in grounds[:3]]
            pairs += [("ink", "mark", 4.5), ("ink-strong", "mark", 4.5), ("ink-muted", "mark", 4.5), ("bg", "ink-strong", 4.5), ("bg", "accent", 4.5)]
            pairs += [(text, ground, 4.5) for text in ("slab-ink", "slab-strong", "slab-dim", "wait") for ground in ("slab", "slab-raised")]
            pairs += [("on-trail", ground, 4.5) for ground in ("trail", "ok", "wait", "no")]
            pairs += [(line, ground, 3) for line in ("control", "trail", "accent") for ground in grounds[:3]]
            pairs += [("slab-control", ground, 3) for ground in ("slab", "slab-raised")]
            colors = {**self.shared, **colors}
            for text, ground, least in pairs:
                with self.subTest(theme=theme, text=text, ground=ground):
                    self.assertGreaterEqual(contrast(colors[text], colors[ground]), least)

    def test_colors_live_in_tokens_and_text_follows_the_reader(self):
        rules = self.css.split("/* 2. BASE")[1]
        strays = set(re.findall(r"#[0-9a-fA-F]{3,8}\b", rules)) - {"#000000", "#ffffff"}  # the brand boxes, print and high contrast
        self.assertEqual(strays, set())
        self.assertEqual(re.findall(r"font-size: [\d.]+px", self.css), [])
        for size in re.findall(r"font-size: ([\d.]+)rem", self.css):
            self.assertGreaterEqual(float(size), 0.8)
        self.assertIn("prefers-reduced-motion", self.css)
        self.assertEqual(re.findall(r"@media[^{]*\dpx", self.css), [])
        script = (SITE / "js/app.js").read_text(encoding="utf-8")
        for width in re.findall(r'matchMedia\("(\(max-width: [^)]+\))"\)', script):
            self.assertIn(f"@media {width}", self.css)
        self.assertEqual(self.css.count("outline: none"), 2)  # the text after the skip link, and rows whose ring goes around them


class Bookmarks(unittest.TestCase):
    """Links that people saved. A release may add to this list and never takes from it."""

    def test_no_page_section_or_old_link_disappears(self):
        saved = json.loads((ROOT / "tests/fixtures/site_bookmarks.json").read_text(encoding="utf-8"))
        data = (SITE / "js/docs-data.js").read_text(encoding="utf-8")
        redirects = json.loads(re.search(r"WAYSLATE_LEGACY_REDIRECTS = (\{.*?\n\});", data, re.S)[1])
        for page, sections in saved["pages"].items():
            with self.subTest(page=page):
                source = (SITE / page).read_text(encoding="utf-8")
                ids = set(re.findall(r'\bid="([^"]+)"', source))
                self.assertEqual(set(sections["ids"]) - ids, set())
                if not page.startswith("docs/"):
                    continue
                name = page[len("docs/"):-len(".html")]
                self.assertEqual(redirects[name], f"{name}.html")
                for section in (i for i in sections["ids"] if i.startswith("sec-")):
                    self.assertEqual(redirects[f"{name}/{section[4:]}"], f"{name}.html#{section}")
                    self.assertIn(section, redirects)
                anchors = heading_anchors((SITE / "docs" / f"{name}.md").read_text(encoding="utf-8"))
                self.assertEqual(set(sections["markdown"]) - anchors, set())


if __name__ == "__main__":
    unittest.main()
