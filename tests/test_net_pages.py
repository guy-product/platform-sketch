import sys
import unittest
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from platform_sketch.net import Reader, ReadingList  # noqa: E402
from platform_sketch.pages import Page, picture_width, same_picture, widest  # noqa: E402


class FakeReader(Reader):
    """A reader over a dict of address -> (type, body) or a redirect target; records what was asked for."""

    def __init__(self, rl, web):
        super().__init__(rl, pause=0)
        self.web, self.asked = web, []

    def _open(self, url, allowed, timeout):
        self.asked.append(url)
        got = self.web.get(url)
        if isinstance(got, str):
            if not allowed(got):
                raise urllib.error.HTTPError(got, 451, "off the reading list", {}, None)
            return self._open(got, allowed, timeout)
        if isinstance(got, Exception):
            raise got
        if got is None or isinstance(got, int):
            raise urllib.error.HTTPError(url, got or 404, "no", {}, None)
        return 200, url, {"Content-Type": got[0]}, got[1] if isinstance(got[1], bytes) else got[1].encode()


class ReadingListTest(unittest.TestCase):
    def setUp(self):
        self.rl = ReadingList("fernhollow.example", ["https://reviews.example.net/fernhollow"])

    def test_pages(self):
        for u in ("https://fernhollow.example/", "https://www.fernhollow.example/x", "https://docs.fernhollow.example/a",
                  "https://fernhollow.gitbook.io/start", "https://reviews.example.net/fernhollow"):
            self.assertTrue(self.rl.page(u), u)
        for u in ("https://other.fernhollow.example/", "https://a.docs.fernhollow.example/", "https://someone.gitbook.io/", "https://unrelated.example.org/",
                  "file:///etc/passwd", "ftp://fernhollow.example/", "https://notfernhollow.example.org/"):
            self.assertFalse(self.rl.page(u), u)

    def test_media(self):
        self.assertTrue(self.rl.media("https://cdn.fernhollow.example/a.png"))
        self.assertTrue(self.rl.media("https://pictures.example.org/a.png"))
        self.assertFalse(self.rl.media("https://other.fernhollow.example/a.png"))


class ReaderTest(unittest.TestCase):
    def test_only_the_list_is_asked(self):
        r = FakeReader(ReadingList("fernhollow.example"), {"https://fernhollow.example/go": "https://other.fernhollow.example/",
                                                           "https://other.fernhollow.example/": ("text/html", "x")})
        self.assertIsNone(r.get("https://other.fernhollow.example/"))
        self.assertIsNone(r.get("https://fernhollow.example/go"))
        self.assertFalse([u for u in r.asked if "other." in u])

    def test_robots(self):
        r = FakeReader(ReadingList("fernhollow.example"), {"https://fernhollow.example/robots.txt": ("text/plain", "User-agent: *\nDisallow: /private"),
                                                           "https://fernhollow.example/private/a": ("text/html", "x"), "https://fernhollow.example/b": ("text/html", "x")})
        self.assertIsNone(r.get("https://fernhollow.example/private/a"))
        self.assertTrue(r.get("https://fernhollow.example/b"))

    def test_redirect_into_a_robots_rule_is_refused(self):
        r = FakeReader(ReadingList("fernhollow.example"), {"https://fernhollow.example/robots.txt": ("text/plain", "User-agent: *\nDisallow: /private"),
                                                           "https://fernhollow.example/a": "https://fernhollow.example/private/x", "https://fernhollow.example/private/x": ("text/html", "x")})
        self.assertIsNone(r.get("https://fernhollow.example/a"))
        self.assertNotIn("https://fernhollow.example/private/x", r.asked)

    def test_robots_missing_or_broken(self):
        for code, allowed in ((403, True), (404, True), (500, False)):
            r = FakeReader(ReadingList("fernhollow.example"), {"https://fernhollow.example/robots.txt": code, "https://fernhollow.example/b": ("text/html", "x")})
            self.assertEqual(bool(r.get("https://fernhollow.example/b")), allowed, code)

    def test_robots_not_reachable_reads_nothing_and_the_reason_is_kept(self):
        for err in (TimeoutError("timed out"), urllib.error.URLError("no route")):
            r = FakeReader(ReadingList("fernhollow.example"), {"https://fernhollow.example/robots.txt": err, "https://fernhollow.example/b": ("text/html", "x")})
            self.assertIsNone(r.get("https://fernhollow.example/b"))
            r = FakeReader(ReadingList("fernhollow.example"), {"https://fernhollow.example/b": err})
            self.assertIsNone(r.get("https://fernhollow.example/b"))
            self.assertIn(str(getattr(err, "reason", err)), r.log[-1]["status"])

    def test_blocked_host_is_left_alone(self):
        r = FakeReader(ReadingList("fernhollow.example"), {"https://fernhollow.example/a": 429, "https://fernhollow.example/b": ("text/html", "x")})
        r.get("https://fernhollow.example/a")
        self.assertIsNone(r.get("https://fernhollow.example/b"))
        self.assertNotIn("https://fernhollow.example/b", r.asked)


class PictureHostTest(unittest.TestCase):
    def test_one_forbidden_picture_does_not_stop_the_host(self):
        w = {f"https://cdn.example.org/{i}.png": 403 for i in range(9)}
        w["https://cdn.example.org/ok.png"] = ("image/png", "x")
        r = FakeReader(ReadingList("fernhollow.example"), w)
        self.assertIsNone(r.get("https://cdn.example.org/0.png", media=True))
        self.assertTrue(r.get("https://cdn.example.org/ok.png", media=True))
        for i in range(1, 9):
            r.get(f"https://cdn.example.org/{i}.png", media=True)
        self.assertNotIn("https://cdn.example.org/7.png", r.asked)


class PageTest(unittest.TestCase):
    def test_every_picture_form(self):
        html = """<title>T</title><img src="/a.png"><img data-src="b.webp" src="data:x"><picture><source srcset="/c.avif 400w, /c2.avif 900w"></picture>
        <div style="background:url('/d.jpg')"></div><video poster="/e.png" src="/f.mp4"></video><meta property="og:image" content="/g.png">
        <img src="/_next/image?url=%2Fh.png&amp;w=64"><img src="https://img.example.org/no-extension?id=4"><script>var x="https:\\/\\/cdn.example.org\\/i.png"</script>
        <img src="/logo.svg"><p>Hello</p><script>hidden</script><iframe src="https://www.youtube.com/embed/abcdefghijk"></iframe>"""
        p = Page(html, "https://fernhollow.example/x/")
        got = {u.split("/")[-1] for u in p.images}
        self.assertEqual(got, {"a.png", "b.webp", "c2.avif", "d.jpg", "e.png", "g.png", "h.png", "no-extension?id=4", "i.png"})
        self.assertEqual(p.videos, ["https://fernhollow.example/f.mp4"])
        self.assertEqual(p.youtube, ["abcdefghijk"])
        self.assertIn("Hello", p.text)
        self.assertNotIn("hidden", p.text)

    def test_addresses_inside_page_code(self):
        p = Page('<script>a={src:`https://i.example.org/a.png?q=1`,alt:`The x`}</script><div data-v="https://i.example.org/a.mp4,https://i.example.org/a.webm"></div>', "https://fernhollow.example/")
        self.assertEqual(list(p.images), ["https://i.example.org/a.png?q=1"])
        self.assertEqual(p.videos, ["https://i.example.org/a.mp4", "https://i.example.org/a.webm"])

    def test_sizes_of_one_picture(self):
        a = "https://i.example.org/x-p-500.png", "https://i.example.org/x.png", "https://i.example.org/x.png?w=300&q=80"
        self.assertEqual(len({same_picture(u) for u in a}), 1)
        self.assertEqual(max(a, key=picture_width), a[1])
        self.assertNotEqual(same_picture("https://i.example.org/x?id=1"), same_picture("https://i.example.org/x?id=2"))

    def test_srcset_with_commas_in_address(self):
        self.assertEqual(widest("https://x.org/w=1,h=2/a.png 400w, https://x.org/w=9,h=2/a.png 900w"), "https://x.org/w=9,h=2/a.png")


if __name__ == "__main__":
    unittest.main()
