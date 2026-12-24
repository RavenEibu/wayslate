"""One square mark in every file, pure black and white, and brand docs that match the program."""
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
        self.assertEqual((ROOT / "site/assets/favicon.svg").read_bytes(), (MARKS / "wayslate-mark-dark.svg").read_bytes())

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


class Banner(unittest.TestCase):
    def test_the_identity_guide_shows_the_banner_that_start_prints(self):
        self.assertTrue(BANNER.strip("\n") in (ROOT / "docs/brand/IDENTITY.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
