"""The reading list and how this tool reads the web: paced GETs, within robots.txt.

A page is read only when its host is on the reading list: the company's site, its content hosts
(docs, help, blog, careers and the like), a docs service page that carries the company's name,
and any page the user adds with --page, without the rest of its site. Every redirect hop is checked against the same list.
"""
import gzip
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

UA = "platform-sketch/0.1 (public page reader)"
PAUSE = 0.4
PICTURE_PAUSE = 0.12
MAX_BYTES = 25 * 1024 * 1024
CONTENT_WORDS = {"www", "docs", "doc", "documentation", "help", "support", "developer", "developers", "learn", "kb",
                 "knowledge", "guide", "guides", "blog", "news", "press", "changelog", "updates", "releases", "academy",
                 "community", "trust", "status", "resources", "careers", "jobs", "info", "about"}
MEDIA_WORDS = re.compile(r"^(cdn|static|assets?|images?|img|media|files|content)[\w-]*\.", re.I)
DOCS_SERVICES = ("gitbook.io", "readme.io", "zendesk.com", "mintlify.app", "readthedocs.io", "helpscoutdocs.com",
                 "intercom.help", "freshdesk.com", "notion.site", "document360.io", "statuspage.io", "canny.io")
TWO_PART = {"co.uk", "com.au", "co.il", "co.jp", "com.br", "co.nz", "co.in", "com.sg", "co.za", "com.mx", "org.uk"}


def host_of(url):
    try:
        return (urllib.parse.urlparse(url).hostname or "").lower()
    except ValueError:
        return ""


def registrable(host):
    parts = host.split(".")
    return ".".join(parts[-3:] if ".".join(parts[-2:]) in TWO_PART else parts[-2:])


def within(host, domain):
    return host == domain or host.endswith("." + domain)


class ReadingList:
    """Which hosts may be read, for pages and for the pictures on them."""

    def __init__(self, domain, pages=()):
        self.domain = domain.lower().removeprefix("www.")
        self.base = registrable(self.domain)
        self.brand = self.base.split(".")[0]
        self.extra = {host_of(p) for p in pages}

    def page(self, url):
        return self.own(url) or urllib.parse.urlparse(url).scheme in ("http", "https") and host_of(url) in self.extra

    def own(self, url):
        """The company's own pages. Only their links are followed: a page added from another site is read alone."""
        host = host_of(url)
        if not host or urllib.parse.urlparse(url).scheme not in ("http", "https"):
            return False
        if within(host, self.base):
            if host in (self.domain, self.base):
                return True
            first = host[: -len(self.base) - 1]
            return first in CONTENT_WORDS
        return any(host.endswith("." + s) for s in DOCS_SERVICES) and self.brand in re.split(r"[.\-]", host)

    def media(self, url):
        host = host_of(url)
        if not host or urllib.parse.urlparse(url).scheme not in ("http", "https"):
            return False
        return self.page(url) or bool(MEDIA_WORDS.match(host)) or not within(host, self.base)


class Reader:
    """Paced GETs. A host that answers 403 or 429 is left alone for the rest of the run."""

    def __init__(self, reading_list, pause=PAUSE):
        self.list, self.pause = reading_list, pause
        self.log, self.stopped, self.robots = [], {}, {}
        self._refused = {}
        self._next, self._lock, self._robots_lock = {}, threading.Lock(), threading.Lock()

    def _wait(self, host, pause=None):
        with self._lock:
            now = time.monotonic()
            at = max(now, self._next.get(host, 0))
            self._next[host] = at + (self.pause if pause is None else min(pause, self.pause))
        time.sleep(max(0, at - now))

    def _open(self, url, allowed, timeout):
        class Hops(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                if not allowed(newurl):
                    raise urllib.error.HTTPError(newurl, 451, "off the reading list", headers, None)
                return super().redirect_request(req, fp, code, msg, headers, newurl)
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
        with urllib.request.build_opener(Hops).open(req, timeout=timeout) as r:
            body = r.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                raise ValueError("file too large")
            if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
                body = gzip.decompress(body)
            return r.status, r.geturl(), dict(r.headers), body

    def allowed_by_robots(self, url):
        p = urllib.parse.urlparse(url)
        origin = f"{p.scheme}://{p.netloc}"
        with self._robots_lock:
            if origin not in self.robots:
                rp = urllib.robotparser.RobotFileParser()
                try:
                    self._wait(p.netloc)
                    rp.parse(self._open(origin + "/robots.txt", self.list.media, 20)[3].decode("utf-8", "replace").splitlines())
                except urllib.error.HTTPError as e:
                    # RFC 9309: no readable file (4xx) means no rules; a server error means stay out
                    rp.parse(["User-agent: *", "Disallow: /"] if e.code >= 500 else [])
                except Exception as e:
                    rp.parse(["User-agent: *", "Disallow: /"])  # not reachable: stay out, as for a server error
                    rp.unreached = f"{type(e).__name__}: {str(getattr(e, 'reason', e))[:120]}"
                self.robots[origin] = rp
        return self.robots[origin].can_fetch(UA, url)

    def sitemaps(self, origin):
        self.allowed_by_robots(origin + "/")
        return self.robots[origin].site_maps() or []

    def get(self, url, media=False, timeout=30):
        """(status, final URL, headers, bytes), or None with the reason in the log."""
        allowed = self.list.media if media else self.list.page
        host = host_of(url)
        why = None
        if not allowed(url):
            why = "off the reading list"
        elif host in self.stopped:
            why = f"host answered {self.stopped[host]}"
        elif not self.allowed_by_robots(url):
            p = urllib.parse.urlparse(url)
            why = getattr(self.robots[f"{p.scheme}://{p.netloc}"], "unreached", "") or "robots.txt"
        if why:
            self.log.append({"url": url, "status": why})
            return None
        self._wait(host, PICTURE_PAUSE if media else None)
        try:
            r = self._open(url, lambda u: allowed(u) and self.allowed_by_robots(u), timeout)  # a redirect has to pass both too
        except urllib.error.HTTPError as e:
            self._refused[host] = self._refused.get(host, 0) + 1 if e.code == 403 else 0
            if e.code == 429 or e.code == 403 and (not media or self._refused[host] >= 5):
                self.stopped[host] = e.code  # one forbidden picture says little; five in a row mean stay away
            self.log.append({"url": url, "status": "redirect off the reading list or against robots.txt" if e.code == 451 else e.code})
            return None
        except Exception as e:
            self.log.append({"url": url, "status": f"{type(e).__name__}: {str(getattr(e, 'reason', e))[:120]}"})
            return None
        self._refused[host] = 0
        self.log.append({"url": url, "status": r[0]})
        return r
