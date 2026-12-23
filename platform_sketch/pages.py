"""Read one page's HTML: its text, links, pictures and videos."""
import re
import urllib.parse
from html import unescape
from html.parser import HTMLParser

PIC = re.compile(r"\.(png|jpe?g|webp|gif|avif)(?=$|[?&#])", re.I)
VID = re.compile(r"\.(mp4|webm|mov)(?=$|[?#])", re.I)
YT_ID = re.compile(r"(?:youtube(?:-nocookie)?\.com/(?:embed/|watch\?v=|shorts/)|youtu\.be/|i\.ytimg\.com/vi/)([\w-]{11})")
YT_CHANNEL = re.compile(r"youtube\.com/(@[\w.-]+|(?:channel|c|user)/[\w.-]+)")
BLOCK = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article", "br", "td", "th", "header",
         "footer", "nav", "ul", "ol", "table", "button", "figcaption", "dt", "dd"}


def widest(srcset):
    """The largest picture in a srcset. URLs may hold commas, so split on the size marks."""
    best = (-1, None)
    for url, size in re.findall(r"[\s,]*(\S+)(?:\s+([\d.]+)[wx])?\s*(?:,|$)", srcset):
        best = max(best, (float(size or 0), url.rstrip(",")), key=lambda x: x[0])
    return best[1]


def same_picture(url):
    """One key for every size of a picture: size words in the query and a size at the end of the name are dropped."""
    p = urllib.parse.urlparse(url)
    q = sorted(x for x in p.query.split("&") if not re.match(r"(w|h|q|width|height|quality|dpr|auto|fit|fm|format|s|max-w|max-h|rect|crop)=", x))
    return (p.netloc + re.sub(r"(-p-\d+|-\d{2,4}x\d{2,4}|@[23]x)(?=\.\w+$)", "", p.path) + "?" + "&".join(q)).lower()


def picture_width(url):
    """How wide this copy is, as far as its address says; an address with no size is the full one."""
    m = re.search(r"[?&](?:w|width|max-w)=(\d+)", url) or re.search(r"-p-(\d+)\.\w+(?:$|\?)", url)
    return int(m.group(1)) if m else 10_000


def original(url):
    """The picture behind a resizing address such as /_next/image?url=..."""
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    inner = q.get("url", [None])[0]
    return urllib.parse.urljoin(url, inner) if inner and PIC.search(inner) else url


class Page(HTMLParser):
    def __init__(self, html, url):
        super().__init__(convert_charrefs=True)
        self.url, self.base, self.title = url, url, ""
        self.out, self.links, self.images, self.videos = [], [], {}, []
        self._skip, self._in_title = 0, False
        self.feed(html)
        self.close()
        for m in re.findall(r"""url\(\s*['"]?([^'")]+)""", unescape(html)):
            self._pic(m, "")
        flat = unescape(html).replace("\\/", "/").replace("\\u0026", "&")
        for m in re.findall(r"""https?://(?:(?!,https?:)[^\s"'`<>\\)])+""", flat):  # pictures and clips named in inline page data
            if PIC.search(m):
                self._pic(m.rstrip(",;"), "")
            elif VID.search(m):
                self.videos.append(m.rstrip(",;"))
        self.videos = list(dict.fromkeys(self.videos))
        self.youtube = list(dict.fromkeys(YT_ID.findall(flat)))
        self.channels = list(dict.fromkeys("https://www.youtube.com/" + c for c in YT_CHANNEL.findall(flat)))
        self.text = re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t\xa0]+", " ", "".join(self.out))).strip()

    def _join(self, v):
        try:
            return urllib.parse.urljoin(self.base, v.strip().replace(" ", "%20"))
        except ValueError:
            return ""

    def _pic(self, v, alt):
        if not v or v.startswith("data:"):
            return
        full = original(self._join(v))
        if full.startswith("http") and (PIC.search(full) or alt is not None and alt != "" and not full.lower().split("?")[0].endswith(".svg")):
            self.images.setdefault(full, alt or "")

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag in ("script", "style", "noscript", "template", "svg"):
            self._skip += tag != "noscript"
            return
        if tag == "base" and a.get("href"):
            self.base = self._join(a["href"])
        elif tag == "title":
            self._in_title = True
        elif tag == "a" and a.get("href"):
            u = self._join(a["href"]).split("#")[0]
            if u.startswith("http"):
                self.links.append(u)
        elif tag in ("img", "source"):
            v = widest(a.get("srcset") or a.get("data-srcset") or "") or a.get("data-src") or a.get("data-lazy-src") or a.get("src")
            if v and VID.search(v):
                self.videos.append(self._join(v))
            else:
                self._pic(v, a.get("alt", "") or ("picture" if tag == "img" else ""))
        elif tag == "video":
            if a.get("src"):
                self.videos.append(self._join(a["src"]))
            self._pic(a.get("poster"), "")
        elif tag == "meta" and a.get("property", a.get("name", "")) in ("og:image", "twitter:image"):
            self._pic(a.get("content"), "")
        if tag in BLOCK:
            self.out.append("\n")

    def handle_startendtag(self, tag, attrs):
        if tag not in ("script", "style", "template", "svg"):
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag in ("script", "style", "template", "svg"):
            self._skip = max(0, self._skip - 1)
        elif tag == "title":
            self._in_title = False
        elif tag in BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.out.append(data)
