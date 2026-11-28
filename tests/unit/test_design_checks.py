"""Unit tests for the image checks in tests/vm/design-tour.py (needs python3-pil)."""

import importlib.machinery
import importlib.util
import os
import tempfile
import unittest

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover
    Image = None

HERE = os.path.dirname(os.path.abspath(__file__))


@unittest.skipIf(Image is None, "python3-pil not installed")
class DesignCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        loader = importlib.machinery.SourceFileLoader(
            "design_tour", os.path.join(HERE, "..", "vm", "design-tour.py"))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        cls.dt = importlib.util.module_from_spec(spec)
        loader.exec_module(cls.dt)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def img(self, name, draw=None, colour=(16, 16, 16)):
        im = Image.new("RGB", (400, 300), colour)
        if draw:
            draw(ImageDraw.Draw(im))
        path = os.path.join(self.tmp.name, name)
        im.save(path)
        return path

    def test_blank_and_identical(self):
        black = self.img("black.png")
        black2 = self.img("black2.png")
        self.assertTrue(self.dt.is_blank(black))
        self.assertEqual(self.dt.pixels_hash(black), self.dt.pixels_hash(black2))

    def test_wallpaper_like_image(self):
        def wallpaper(d):
            d.ellipse((150, 100, 250, 200), outline=(168, 173, 179), width=8)
            for y in range(40, 300, 30):
                d.line((0, y, 400, y + 20), fill=(90, 92, 95), width=2)
        wp = self.img("wp.png", wallpaper)
        self.assertFalse(self.dt.is_blank(wp))
        self.assertGreater(self.dt.bright_pixels(wp, (100, 50, 300, 250)), 400)
        self.assertFalse(self.dt.region_differs(wp, wp, (0, 0, 400, 30)))
        self.assertTrue(self.dt.region_differs(wp, self.img("b.png"), (0, 0, 400, 300)))


if __name__ == "__main__":
    unittest.main()
