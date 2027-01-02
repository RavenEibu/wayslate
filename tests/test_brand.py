"""One square mark and one wordmark in every file, pure black and white, and brand docs that match the program."""
from pathlib import Path
import re
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
MARKS = ROOT / "site/assets/brand"
VARIANTS = ("dark", "light", "white-transparent", "black-transparent")
sys.path.insert(0, str(ROOT / "tools"))
from wayslate.start import BANNER  # noqa: E402


class SquareMark(unittest.TestCase):
    def test_every_vector_is_the_same_drawing_in_black_or_white(self):
        drawings = set()
        for variant in VARIANTS:
            source = (MARKS / f"wayslate-mark-{variant}.svg").read_text(encoding="utf-8")
            ink = "#FFFFFF" if variant in ("dark", "white-transparent") else "#000000"
            with self.subTest(variant):
                drawings.update(re.findall(rf'<path fill="{ink}" d="([^"]+)"/>', source))
                self.assertEqual(source.count("<path"), 1)
                self.assertEqual(source.count("<rect"), 0 if "transparent" in variant else 1)
                self.assertLessEqual(set(re.findall(r"#[0-9A-Fa-f]{3,8}", source)), {"#000000", "#FFFFFF"})
                self.assertNotRegex(source, r"<(linear|radial)Gradient|<filter|<text|<image|<style|opacity")
        self.assertEqual(len(drawings), 1)
        favicon = (ROOT / "site/assets/favicon.svg").read_text(encoding="utf-8")  # the same mark, larger: nothing crops it to a circle
        larger = ' transform="translate(512 512) scale(1.24) translate(-512 -512)"'
        self.assertEqual(favicon.replace(larger, ""), (MARKS / "wayslate-mark-dark.svg").read_text(encoding="utf-8"))

    def test_every_png_is_square_and_gray(self):
        files = {MARKS / f"wayslate-mark-{variant}-{size}.png": (size, 4 if "transparent" in variant else 0)
                 for variant in VARIANTS for size in (512, 1024)}
        files[ROOT / "site/assets/apple-touch-icon.png"] = (180, 0)
        for path, (size, gray) in files.items():  # color type 0 is gray and 4 is gray with alpha: neither can hold a tint
            with self.subTest(path.name):
                head = path.read_bytes()[:26]
                self.assertEqual(head[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack(">II", head[16:24]) + (head[25],), (size, size, gray))

    def test_the_brand_page_and_the_identity_guide_offer_every_file(self):
        page = (ROOT / "site/src/pages/brand.html").read_text(encoding="utf-8")
        guide = (ROOT / "docs/brand/IDENTITY.md").read_text(encoding="utf-8")
        for path in sorted(MARKS.glob("wayslate-mark-*")):
            with self.subTest(path.name):
                self.assertTrue(f'href="assets/brand/{path.name}"' in page, "brand page")
                self.assertTrue(f"(../../site/assets/brand/{path.name})" in guide, "identity guide")


class Wordmark(unittest.TestCase):
    def test_every_file_and_the_site_header_have_the_same_drawing(self):
        files = [*sorted((ROOT / "docs/brand").glob("wayslate-wordmark-*.svg")), *sorted(MARKS.glob("wayslate-wordmark-*.svg"))]
        self.assertEqual(len(files), 6)
        drawings = set()
        for path in files:
            source = path.read_text(encoding="utf-8")
            with self.subTest(path.name):
                drawings.update(re.findall(r'<path fill="#(?:000000|FFFFFF)" d="([^"]+)"/>', source))
                self.assertTrue(path.with_suffix(".png").is_file())
        header = (ROOT / "site/index.html").read_text(encoding="utf-8")
        drawings.update(re.findall(r'<path id="wordmark" d="([^"]+)"/>', header))
        self.assertEqual(len(drawings), 1)

    def test_the_brand_page_and_the_identity_guide_offer_every_file(self):
        page = (ROOT / "site/src/pages/brand.html").read_text(encoding="utf-8")
        guide = (ROOT / "docs/brand/IDENTITY.md").read_text(encoding="utf-8")
        for path in sorted(MARKS.glob("wayslate-wordmark-*")):
            with self.subTest(path.name):
                self.assertTrue(f'href="assets/brand/{path.name}"' in page, "brand page")
        for path in sorted((ROOT / "docs/brand").glob("wayslate-wordmark-*")):
            with self.subTest(path.name):
                self.assertTrue(f"({path.name})" in guide, "identity guide")

    def test_the_site_brings_its_own_fonts_and_no_retired_emblem(self):
        css = (ROOT / "site/css/style.css").read_text(encoding="utf-8")
        fonts = set(re.findall(r'url\("\.\./assets/fonts/([^"]+)"\)', css))
        self.assertEqual(css.count("url("), css.count('url("../assets/fonts/'))  # a visit contacts no font service
        folder = ROOT / "site/assets/fonts"
        self.assertEqual(fonts | {"OFL.txt"}, {path.name for path in folder.iterdir()})
        license_text = (folder / "OFL.txt").read_text(encoding="utf-8")  # each copy of the fonts has to carry it
        for part in ("Archivo Project Authors", 'Reserved Font Name "Plex"', "SIL OPEN FONT LICENSE Version 1.1", *sorted(fonts)):
            self.assertIn(part, license_text)
        for page in (ROOT / "site").rglob("*.html"):
            self.assertNotIn("wayslate-emblem", page.read_text(encoding="utf-8"), page.name)


class Banner(unittest.TestCase):
    def test_the_identity_guide_shows_the_banner_that_start_prints(self):
        self.assertTrue(BANNER.strip("\n") in (ROOT / "docs/brand/IDENTITY.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
