"""Golden HTML-to-Markdown fixtures for the documentation site generator."""
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("wayslate_site_build", ROOT / "tools" / "site" / "build.py")
site_build = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(site_build)

GOLDEN = {
    "title then paragraph": (
        """<div class="callout invariant">
          <div class="callout-title">MOTTO // ONE &middot; TWO</div>
          <p><strong>Your knowledge.</strong> It stays.</p>
        </div>
        <h2>Next</h2>""",
        "**MOTTO // ONE \u00b7 TWO**\n\n**Your knowledge.** It stays.\n\n## Next\n",
    ),
    "title then list": (
        '<div class="callout tip"><div class="callout-title">Pick one</div>'
        "<ul><li><strong>First?</strong> Read.</li><li>Second</li></ul></div>",
        "**Pick one**\n\n- **First?** Read.\n- Second\n",
    ),
    "inline markup and padding inside the title": (
        '<div class="callout"><div class="callout-title">\n  Run <code>check</code> <strong>now</strong>,'
        ' see <a href="#gates">gates</a>\n</div><p>Body.</p></div>',
        "**Run `check` now, see [gates](gates.md)**\n\nBody.\n",
    ),
    "nested em with whitespace inside the title": (
        '<div class="callout"><div class="callout-title">Run <em> now </em></div><p>Body.</p></div>',
        "**Run now**\n\nBody.\n",
    ),
    "nested div inside the title": (
        '<div class="callout"><div class="callout-title"><div>Inner</div> title</div><p>Body.</p></div><p>After.</p>',
        "**Inner title**\n\nBody.\n\nAfter.\n",
    ),
    "plain divs emit no emphasis": (
        '<div class="doc-table-wrap"><p>Plain.</p></div>',
        "Plain.\n",
    ),
    "skipped code head keeps div nesting": (
        '<div class="callout"><div class="code-block"><div class="code-head"><span>X</span></div>'
        '<pre><code>run</code></pre></div><div class="callout-title">Title</div><p>Body.</p></div>',
        "```text\nrun\n```\n\n**Title**\n\nBody.\n",
    ),
}


class TestFragmentToMarkdown(unittest.TestCase):
    def test_golden_fragments(self):
        for label, (fragment, expected) in GOLDEN.items():
            with self.subTest(label):
                parser = site_build.FragmentToMarkdown({"gates"})
                parser.feed(fragment)
                self.assertEqual(parser.render(), expected)

    def test_every_authored_callout_title_is_a_closed_bold_line(self):
        seen = 0
        for source in sorted((ROOT / "site" / "src" / "pages").glob("*.html")):
            titles = re.findall(r'<div class="callout-title">(.*?)</div>', source.read_text(encoding="utf-8"), re.S)
            if not titles:
                continue
            lines = (ROOT / "site" / "docs" / f"{source.stem}.md").read_text(encoding="utf-8").splitlines()
            for title in titles:
                seen += 1
                expected = f"**{site_build.sanitize_no_em_dash(site_build.html_mod.unescape(title)).strip()}**"
                with self.subTest(page=source.stem, title=title):
                    self.assertIn(expected, lines)
        self.assertGreater(seen, 0)


if __name__ == "__main__":
    unittest.main()
