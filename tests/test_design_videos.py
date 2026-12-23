import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1]))
from platform_sketch import videos  # noqa: E402

try:
    from PIL import Image, ImageDraw
except ImportError:
    Image = None


@unittest.skipUnless(Image, "Pillow is not installed")
class DesignTest(unittest.TestCase):
    def test_reads_a_product_picture(self):
        from platform_sketch.design import read, suggest
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "a.png"
            im = Image.new("RGB", (1200, 800), "#f7f8fa")
            d = ImageDraw.Draw(im)
            d.rectangle((0, 0, 200, 800), fill="#141f51")
            d.rectangle((900, 60, 1100, 110), fill="#e8562a")
            im.save(f)
            r = read(f)
            self.assertTrue(r["screen_like"])
            self.assertFalse(r["dark"])
            s = suggest([("a.png", r)])
            near = lambda a, b: max(abs(int(a[i:i + 2], 16) - int(b[i:i + 2], 16)) for i in (1, 3, 5)) < 12
            self.assertTrue(near(s["menu"]["value"], "#141f51"), s)
            self.assertTrue(near(s["page"]["value"], "#f7f8fa"), s)
            self.assertIn(True, [near(a, "#e8562a") for a in r["accents"]])
            self.assertEqual(s["accent"]["value"], "#e8562a")
            other = dict(r, page="#000000", dark=True)
            self.assertEqual(suggest([("a.png", r), ("x.png", other), ("y.png", other)], {"a.png"})["mode"]["value"], "light")
            (Path(t) / "b.png").write_bytes(b"not a picture")
            self.assertIsNone(read(Path(t) / "b.png"))


@unittest.skipUnless(Image, "Pillow is not installed")
class SortTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.r = Path(self.tmp.name) / "research"
        for d in ("images", "screens", "videos"):
            (self.r / d).mkdir(parents=True)

    def picture(self, name, size=(1200, 700), menu="#141f51", bars=5):
        im = Image.new("RGB", (1200, 700), "white")
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 180, 700), fill=menu)
        for i in range(bars):
            d.rectangle((260, 80 + i * 110, 500 + i * 120, 130 + i * 110), fill="#1b9e77")
        im.resize(size).save(self.r / name)

    def test_copies_and_tiny_are_set_aside(self):
        from platform_sketch.design import pictures, sort_out
        self.picture("images/a.png")
        self.picture("images/a-small.png", (600, 350))
        self.picture("images/other.png", bars=2)
        self.picture("images/recolored.png", menu="#c0392b")
        self.picture("images/logo.png", (120, 70))
        keep, copies, tiny = sort_out(pictures(self.r))
        self.assertEqual([f.name for f in keep], ["a.png", "other.png", "recolored.png"])
        self.assertEqual({k.name: v.name for k, v in copies.items()}, {"a-small.png": "a.png"})
        self.assertEqual([f.name for f in tiny], ["logo.png"])

    def test_an_animation_gives_the_moments_that_differ(self):
        from platform_sketch.design import moments
        with tempfile.TemporaryDirectory() as t:
            r = Path(t)
            (r / "images").mkdir()
            shots = [Image.new("RGB", (640, 360), c) for c in ("#ffffff", "#ffffff", "#203080", "#203080", "#f0a020")]
            shots[0].save(r / "images" / "tour.gif", save_all=True, append_images=shots[1:], duration=500)
            shots[0].save(r / "images" / "still.png")
            self.assertEqual(moments(r), 2)
            self.assertEqual(moments(r), 2)  # a second run leaves no doubles
            self.assertEqual([f.name for f in sorted((r / "frames").iterdir())], ["tour-001.0s.png", "tour-002.0s.png"])

    def test_long_page_is_sliced_and_a_crop_leads(self):
        from platform_sketch.design import crop, design
        page = Image.new("RGB", (1440, 5000), "#ffe9d6")
        self.picture("images/a.png")
        page.paste(Image.open(self.r / "images" / "a.png"), (120, 3900))
        page.save(self.r / "screens" / "00-page.png")
        (self.r / "images" / "a.png").replace(Path(self.tmp.name) / "a.png")
        first = design(self.tmp.name)
        self.assertEqual(first["to_review"], 1)
        out = crop(self.tmp.name, "screens/00-page.png", (120, 3900, 1200, 700))
        with Image.open(out) as im:
            self.assertEqual(im.size, (1200, 700))
        self.assertEqual(design(self.tmp.name)["suggested"], {"mode": "light", "accent": "#1b9e77", "page": "#ffffff", "menu": "#141f51"})


class VideoTest(unittest.TestCase):
    words = ["maintenance", "vehicle", "workshop", "inspection", "mileage", "technician", "fleet"]

    def test_a_rerun_gives_frames_their_own_times(self):
        def ffmpeg(cmd, _):
            if cmd[0] == "ffprobe":
                return SimpleNamespace(stdout="9", stderr="")
            if "scene" in cmd[7]:
                return SimpleNamespace(stdout="", stderr="")
            for n in (1, 2):
                Path(cmd[-1] % n).write_bytes(b"x")
            return SimpleNamespace(stdout="", stderr="pts_time:0.0 pts_time:3.0")
        with tempfile.TemporaryDirectory() as t, patch.object(videos, "run", ffmpeg):
            for _ in range(2):
                self.assertEqual([x["file"] for x in videos.frames("v.mp4", Path(t))], ["e001-00000s.jpg", "e002-00003s.jpg"])
            self.assertEqual(len(list(Path(t).iterdir())), 2)

    def test_common_word_brand(self):
        ok = lambda text, linked=False: videos.about("Fernhollow", "fernhollow.example", self.words, text, linked)[0]
        self.assertFalse(ok("Fernhollow forest walk, birds and a fleet of ducks"))
        self.assertFalse(ok("fleet maintenance vehicle workshop inspection mileage"))
        self.assertTrue(ok("Fernhollow demo: vehicle inspection, workshop, mileage and technician views"))
        self.assertTrue(ok("Try it at fernhollow.example"))
        self.assertFalse(ok("Try it at notfernhollow.example"))
        self.assertTrue(ok("anything", linked=True))

    def test_topic_words(self):
        pages = [SimpleNamespace(text="Vehicle workshop and vehicle inspection for your business")] * 3
        self.assertIn("workshop", videos.topic_words(pages))
        self.assertNotIn("business", videos.topic_words(pages))

    def test_captions(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "a.vtt"
            f.write_text("WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nhello <c>there</c>\n\n00:00:03.000 --> 00:00:05.000\nhello there\n\n01:02:05.000 --> 01:02:06.000\nbye\n")
            self.assertEqual(videos.captions(f), [(1, "hello there"), (3725, "bye")])
            self.assertEqual(videos.clock(3725), "1:02:05")


if __name__ == "__main__":
    unittest.main()
