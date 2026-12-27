import sys
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parents[1]))
from platform_sketch.net import ReadingList  # noqa: E402
from platform_sketch.research import crawl, rank, research  # noqa: E402
from test_net_pages import FakeReader  # noqa: E402

HOME = "https://fernhollow.example/"


def web(posts=30):
    w = {HOME: ("text/html", "".join(f'<a href="/blog/{i}">x</a>' for i in range(posts)) + '<a href="/product">p</a><img src="/big.png"><img src="/tiny.png"><img src="/gone.png">'),
         HOME + "product": ("text/html", "<p>Repairs</p><img src='/big.png'>"), HOME + "big.png": ("image/png", b"x" * 9000), HOME + "tiny.png": ("image/png", b"x")}
    w.update({f"{HOME}blog/{i}": ("text/html", f"<p>post {i}</p>") for i in range(posts)})
    return w


class ResearchTest(unittest.TestCase):
    def test_product_first_then_spare_room_is_used(self):
        pages, left = crawl(FakeReader(ReadingList("fernhollow.example"), web()), "fernhollow.example", 25, ())
        self.assertEqual(len(pages), 25)
        self.assertEqual(left, 7)
        self.assertTrue(pages[1].url.endswith("/product"))

    def test_product_docs_come_before_api_and_blog(self):
        base = "https://docs.fernhollow.example/"
        best = sorted([base + "api-reference/overview", base + "alerts/overview", HOME + "blog/our-dashboard", base + "getting-started/migrate-from-x"], key=rank)
        self.assertEqual(best[0], base + "alerts/overview")

    def test_an_outside_page_is_read_alone(self):
        review = "https://reviews.example/products/fernhollow"
        w = web(2)
        w[review] = ("text/html", f'<p>Good repairs</p><a href="/products/other">x</a><a href="{HOME}blog/from-review">y</a>')
        w["https://reviews.example/products/other"] = w["https://reviews.example/"] = ("text/html", "<p>Something else</p>")
        w["https://reviews.example/sitemap.xml"] = ("application/xml", "<loc>https://reviews.example/products/other</loc>")
        w[HOME + "blog/from-review"] = ("text/html", "<p>ours</p>")
        pages, _ = crawl(FakeReader(ReadingList("fernhollow.example", [review]), w), "fernhollow.example", 25, [review])
        got = [p.url for p in pages]
        self.assertEqual([u for u in got if "reviews.example" in u], [review])
        self.assertIn(HOME + "blog/from-review", got)

    def test_every_picture_has_a_result(self):
        with tempfile.TemporaryDirectory() as t:
            r = research("fernhollow.example", t, browser=False, max_videos=0, reader=FakeReader(ReadingList("fernhollow.example"), web(2)))
            self.assertEqual(r["pictures"], {"kept": 1, "skipped: small": 1, "failed: 404": 1})
            self.assertEqual(r["pages_read"], 4)
            self.assertNotIn("warning", r)

    def test_an_empty_site_gives_a_warning(self):
        with tempfile.TemporaryDirectory() as t:
            r = research("fernhollow.example", t, browser=False, max_videos=0, reader=FakeReader(ReadingList("fernhollow.example"), {HOME: ("text/html", "<p>Parked</p>")}))
            self.assertIn("almost nothing", r["warning"])

    def test_a_site_that_cannot_be_read_says_why(self):
        with tempfile.TemporaryDirectory() as t:
            r = research("fernhollow.example", t, browser=False, max_videos=0, reader=FakeReader(ReadingList("fernhollow.example"), {HOME: TimeoutError("timed out")}))
            self.assertIn("could not be read: TimeoutError: timed out", r["warning"])
            down = {HOME: TimeoutError("timed out"), "https://fernhollow.example/robots.txt": TimeoutError("timed out")}
            said = io.StringIO()
            with contextlib.redirect_stdout(said):
                r = research("fernhollow.example", t + "/down", browser=False, max_videos=0, reader=FakeReader(ReadingList("fernhollow.example"), down))
            self.assertIn("could not be read: TimeoutError: timed out", r["warning"])
            self.assertIn("WARNING: fernhollow.example could not be read", said.getvalue())


class ScreenshotTest(unittest.TestCase):
    def test_what_a_page_loads_from_its_own_hosts_asks_robots(self):
        from platform_sketch.shots import may_load
        r = FakeReader(ReadingList("fernhollow.example"), {HOME + "robots.txt": ("text/plain", "User-agent: *\nDisallow: /private/")})
        for url, navigation, want in ((HOME + "private/data.json", False, False), (HOME + "site.css", False, True), (HOME + "private/", True, False),
                                      (HOME, True, True), ("https://fonts.example.org/private/a.woff", False, True), ("data:image/png;base64,x", False, True)):
            self.assertEqual(may_load(r, url, navigation), want, url)
        self.assertEqual(r.asked, [HOME + "robots.txt"])  # once, and no outside host

    def test_cookie_box_and_its_sheet_go_the_page_stays(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("Playwright is not installed")
        from platform_sketch.shots import NO_BANNERS, launch
        with sync_playwright() as p:
            b = launch(p)
            if not b:
                self.skipTest("no browser found")
            page = b.new_page()
            page.set_content("""<body style="overflow:hidden"><div id="top" style="position:fixed;top:0">Product menu</div><p id="text">We bake cookies</p>
                <div id="sheet" style="position:fixed;inset:0;z-index:9;background:#0008"></div><div id="box" style="position:fixed;top:90px;z-index:10;display:block!important">We use cookies</div></body>""")
            page.evaluate("""() => { const h = document.body.appendChild(document.createElement('div')); h.attachShadow({mode: 'open'}).innerHTML = '<div id="deep" style="position:fixed;bottom:0">Cookie choices</div>' }""")
            self.assertTrue(page.locator("#deep").is_visible())
            page.evaluate(NO_BANNERS)
            self.assertFalse(page.locator("#deep").is_visible())
            self.assertEqual([page.locator("#" + i).is_visible() for i in ("top", "text", "sheet", "box")], [True, True, False, False])
            b.close()


if __name__ == "__main__":
    unittest.main()
