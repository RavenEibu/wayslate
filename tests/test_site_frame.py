"""One frame for the whole site: a reader who goes from any page to any other sees the same header, footer, width and type."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
PAGES = [*sorted(SITE.glob("*.html")), *sorted((SITE / "docs").glob("*.html"))]


def shared_part(page, pattern):
    """A part of a page without what may differ: the path back to the site's root and the mark on the current link."""
    found = re.findall(pattern, page, re.S)
    return [re.sub(r'(href|src)="(?:\.\./|/wayslate/)', r'\1="', part).replace(' aria-current="page"', "") for part in found]


class Frame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = {path.relative_to(SITE).as_posix(): path.read_text(encoding="utf-8") for path in PAGES}
        cls.css = re.sub(r"/\*.*?\*/", "", (SITE / "css/style.css").read_text(encoding="utf-8"), flags=re.S)
        cls.screen = cls.css.split("@media print")[0]

    def test_header_footer_search_and_theme_are_the_same_on_every_page(self):
        parts = {
            "header": r"<header.*?</header>",
            "footer": r"<footer.*?</footer>",
            "search box": r"<dialog.*?</dialog>",
            "theme script": r'<script id="themeSetup">.*?</script>',
            "card for shared links": r'<meta property="og:image[^>]*>',
            "styles": r"<link rel=\"(?:stylesheet|preload)\"[^>]*>",
        }
        for label, pattern in parts.items():
            first = shared_part(self.pages["index.html"], pattern)
            self.assertTrue(first, label)
            for name, page in self.pages.items():
                with self.subTest(part=label, page=name):
                    self.assertTrue(shared_part(page, pattern) == first)

    def test_every_page_stands_in_the_same_frame(self):
        self.assertEqual(self.screen.count("width: var(--frame)"), 1)
        self.assertRegex(self.screen, r"\n\.wrap \{ width: var\(--frame\);")
        self.assertNotRegex(self.screen, r"\.wrap[^{,]*\{[^}]*\bmax-width:|\.docs-shell \{[^}]*\b(max-)?width:")
        for name, page in self.pages.items():
            with self.subTest(page=name):
                self.assertNotIn(" style=", re.sub(r"<pre.*?</pre>", "", page, flags=re.S))
                before_title = page[page.index("</header>"):page.index("<h1")]
                self.assertRegex(before_title, r'class="(?:[a-z-]+ )?wrap[ "]')

    def test_no_kind_of_page_has_its_own_type(self):
        self.assertNotIn("data-page", self.css)
        rules = re.findall(r"([^{}]+)\{([^{}]*)\}", self.screen)
        for tag in ("h1", "h2"):
            sizes = [(selector.strip(), body) for selector, body in rules
                     if re.search(rf"\b{tag}(?![\w-])", selector) and re.search(r"font(-size)?:", body)]
            expected = [tag] if tag == "h1" else [tag, ".closing h2"]  # the closing line of the start page is a poster
            self.assertEqual([selector for selector, _ in sizes], expected)
            self.assertIn(f"var(--text-{tag})", sizes[0][1])
        leads = [selector.strip() for selector, body in rules if "lead" in selector and re.search(r"font(-size)?:", body)]
        self.assertEqual(leads, [".lead, .doc-lead", ".band p.lead.wide"])

    def test_menus_that_open_on_a_phone_keep_the_edge_of_the_page(self):
        small = [block for width, block in re.findall(r"@media \(max-width: ([\d.]+)em\) \{\n(.*?)\n\}", self.screen, re.S)
                 if float(width) * 16 >= 390]
        panels = {selector.strip(): body for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", "\n".join(small))
                  if re.search(r"position: (fixed|absolute)", body) and "background: var(--bg)" in body}
        self.assertEqual(set(panels), {".js #siteNav", "#tocSmall nav", ".js .sidebar"})
        for selector, body in panels.items():
            with self.subTest(panel=selector):
                self.assertRegex(body, r"padding: [^;]*var\(--edge\)")

    def test_every_title_is_followed_by_the_same_lead(self):
        for name, page in self.pages.items():
            with self.subTest(page=name):
                self.assertRegex(page, r'</h1>\s*<p class="(?:doc-)?lead">')


if __name__ == "__main__":
    unittest.main()
