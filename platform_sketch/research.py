"""Gather what a company shows in public: pages, pictures, page screenshots, brand colors and videos.

Usage: python3 -m platform_sketch research example.com [--out DIR] [--name "Example"] [--page URL ...]

DIR/research/pages/*.txt     the text of every page read, with its address on the first line
DIR/research/images/         product pictures; images.json says what happened to every picture found
DIR/research/screens/        screenshots of the main pages, and style.json with the site's colors and fonts
DIR/research/videos/<id>/    frames with their timestamps, and the captions
DIR/research/report.json     what was read, what was not, and why
"""
import hashlib
import json
import re
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import shots, videos
from .net import Reader, ReadingList, host_of, within
from .pages import Page, picture_width, same_picture

RANK = [("product", 0), ("platform", 0), ("feature", 0), ("solution", 1), ("use-case", 1), ("how-it-works", 0),
        ("getting-started", 0), ("quickstart", 0), ("dashboard", 0), ("overview", 1), ("integration", 1), ("connector", 1),
        ("api", 2), ("changelog", 1), ("release", 1), ("updates", 1), ("pricing", 1), ("settings", 1), ("docs", 2),
        ("help", 2), ("demo", 0), ("tour", 0), ("customer", 3), ("case-stud", 3), ("security", 3), ("about", 4),
        ("career", 4), ("jobs", 4), ("press", 4), ("news", 4), ("thank", 6), ("ebook", 5), ("blog", 5), ("webinar", 3)]
SKIP_PAGE = re.compile(r"\.(pdf|zip|png|jpe?g|gif|webp|svg|css|js|json|xml|txt|mp4|ico|woff2?)$|/(tags?|authors?|category|categories|page|positions)/|"
                       r"/(privacy|terms|cookie|legal|login|signin|sign-in|signup|sign-up|register|logout|cart)\b", re.I)
LOCALE = re.compile(r"^/(?!en)[a-z]{2}(-[a-z]{2})?(/|$)", re.I)
SMALL_BYTES = 6_000
NOT_PRODUCT = re.compile(r"(favicon|avatar|headshot|/flags?/|emoji|sprite)", re.I)


LATE = re.compile(r"api-?reference|/api/|\bsdks?\b|webhook|migrat|import(ing)?-|install|permission|/(blog|hubs?|news|customers?)/", re.I)  # seldom show a screen


def rank(url):
    p = urllib.parse.urlparse(url)
    full = (p.netloc + p.path).lower()
    best = min((s for w, s in RANK if w in full), default=3)
    if LATE.search(p.path):
        best = max(best, 4)
    return (0 if p.path in ("", "/") and best > 1 else 1, bool(LOCALE.match(p.path)), best, p.path.count("/"), len(p.path), url)


def clean(url):
    p = urllib.parse.urlparse(url.split("#")[0])
    q = "&".join(x for x in p.query.split("&") if x and not x.lower().startswith(("utm_", "ref=", "hs")))
    return urllib.parse.urlunparse((p.scheme, p.netloc.lower(), p.path.rstrip("/") or "/", "", q, ""))


def slug(url):
    p = urllib.parse.urlparse(url)
    return re.sub(r"[^\w.-]+", "_", (p.netloc + p.path).strip("/"))[:90] + "-" + hashlib.sha1(url.encode()).hexdigest()[:6]


def text(body, headers):
    m = re.search(r"charset=([\w-]+)", headers.get("Content-Type", headers.get("content-type", "")))
    try:
        return body.decode(m.group(1) if m else "utf-8", "replace")
    except LookupError:
        return body.decode("utf-8", "replace")


def sitemap_urls(reader, starts, limit=15):
    queue, seen, found = list(starts), set(), []
    while queue and len(seen) < limit:
        u = queue.pop(0)
        if u in seen:
            continue
        seen.add(u)
        r = reader.get(u)
        if r:
            for loc in re.findall(r"<loc>\s*(?:<!\[CDATA\[)?\s*([^<\s\]]+)", text(r[3], r[2])):
                loc = loc.replace("&amp;", "&")
                (queue if re.search(r"\.xml(\.gz)?(\?|$)", loc) else found).append(loc)
    return found


def crawl(reader, domain, max_pages, extra):
    """Read the best pages first; new links join the queue as pages are read. No kind of page may take over the run."""
    home = f"https://{domain}/"
    first = reader.get(home) or reader.get(f"https://www.{domain}/")
    pages, todo, done, per_group = [], {clean(u) for u in extra}, set(), {}
    pinned = set(todo)

    def keep(url, r):
        page = Page(text(r[3], r[2]), r[1])
        page.asked = url
        pages.append(page)
        for u in page.links:
            if reader.list.own(u) and not SKIP_PAGE.search(urllib.parse.urlparse(u).path):
                todo.add(clean(u))
    if first:
        keep(home, first)
        done |= {clean(home), clean(first[1])}
    origins = {f"https://{domain}"} | ({"https://" + host_of(first[1])} if first else set())
    mapped = set()
    while len(pages) < max_pages:
        origins |= {"{0.scheme}://{0.netloc}".format(urllib.parse.urlparse(u)) for u in todo if u not in pinned}
        for o in sorted(origins - mapped)[:12]:
            mapped.add(o)
            for u in sitemap_urls(reader, (reader.sitemaps(o) or [o + "/sitemap.xml"])[:4]):
                if reader.list.own(u) and not SKIP_PAGE.search(urllib.parse.urlparse(u).path):
                    todo.add(clean(u))
        batch, later = [], []
        for u in sorted(todo - done, key=lambda u: (u not in pinned, rank(u))):
            p = urllib.parse.urlparse(u)
            parts = p.path.strip("/").split("/")
            group = p.netloc + "/" + "/".join(parts[:2 if parts[0] in ("docs", "help", "support") and len(parts) > 2 else 1])
            cap = 5 if "integration" in group else 12 if re.match(r"(docs?|help|support|developers?|learn|kb)\b", p.netloc + p.path.strip("/")) or "docs" in group else 10
            if u in pinned or per_group.get(group, 0) < cap:
                per_group[group] = per_group.get(group, 0) + 1
                batch.append(u)
            else:
                later.append(u)
            if len(batch) >= min(12, max_pages - len(pages)):
                break
        batch = batch or later[: min(12, max_pages - len(pages))]  # every section had its share: spend what is left on the rest
        if not batch:
            break
        done |= set(batch)
        with ThreadPoolExecutor(6) as pool:
            for u, r in zip(batch, pool.map(reader.get, batch)):
                if r and "html" in r[2].get("Content-Type", r[2].get("content-type", "html")) and clean(r[1]) not in {clean(p.url) for p in pages}:
                    keep(u, r)
    return pages, len(todo - done)


def save_images(reader, pages, folder, limit):
    """One GET for every picture found. Each gets a line saying it was kept, or why not."""
    found = {}
    for p in pages:
        for u, alt in p.images.items():
            key, e = same_picture(u), {"url": u, "page": p.url, "alt": alt if alt != "picture" else ""}
            if key not in found:
                found[key] = e
            elif picture_width(u) > picture_width(found[key]["url"]):
                found[key]["url"] = u  # a larger copy of the same picture
    order = sorted(found.values(), key=lambda e: (rank(e["page"])[2], bool(NOT_PRODUCT.search(e["url"])), "logo" in e["url"].lower(), "icon" in e["url"].lower()))
    rows, digests = [], {}
    todo = []
    for e in order:
        if NOT_PRODUCT.search(e["url"]):
            rows.append(dict(e, result="skipped: icon or portrait by its address"))
        elif len(todo) >= limit:
            rows.append(dict(e, result=f"skipped: over the limit of {limit}"))
        else:
            todo.append(e)
    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(lambda e: reader.get(e["url"], media=True), todo))
    for e, r in zip(todo, got):
        if not r:
            why = next((x["status"] for x in reversed(reader.log) if x["url"] == e["url"]), "no answer")
            rows.append(dict(e, result=f"failed: {why}"))
            continue
        kind = r[2].get("Content-Type", r[2].get("content-type", "")).split(";")[0].lower()
        if not kind.startswith("image/") or "svg" in kind:
            rows.append(dict(e, result=f"skipped: {kind or 'no type'}"))
            continue
        if len(r[3]) < SMALL_BYTES:
            rows.append(dict(e, result=f"skipped: small, {len(r[3])} bytes"))
            continue
        digest = hashlib.sha1(r[3]).hexdigest()
        if digest in digests:
            rows.append(dict(e, result="kept", file=digests[digest]))
            continue
        ext = {"jpeg": "jpg"}.get(kind.split("/")[1], kind.split("/")[1])
        stem = re.sub(r"\.\w+$", "", re.sub(r"[^\w.-]", "_", urllib.parse.unquote(urllib.parse.urlparse(e["url"]).path.split("/")[-1])))[-60:]
        name = f"{stem or 'image'}-{digest[:6]}.{ext}"
        (folder / name).write_bytes(r[3])
        digests[digest] = f"images/{name}"
        rows.append(dict(e, result="kept", file=f"images/{name}"))
    return rows


def research(domain, out, name=None, extra=(), max_pages=120, max_images=1000, max_videos=6, browser=True, reader=None, own_videos=()):
    t0 = time.time()
    domain = re.sub(r"^https?://", "", domain).split("/")[0].lower().removeprefix("www.")
    reader = reader or Reader(ReadingList(domain, extra))
    name = name or reader.list.brand
    r = Path(out) / "research"
    for d in ("pages", "images", "screens", "videos"):
        (r / d).mkdir(parents=True, exist_ok=True)
    pages, left = crawl(reader, domain, max_pages, extra)
    index = []
    for p in pages:
        f = f"pages/{slug(p.asked)}.txt"
        (r / f).write_text(f"{p.url}\n{p.title.strip()}\n\n{p.text}\n", encoding="utf-8")
        index.append({"url": p.url, "title": p.title.strip()[:120], "file": f, "words": len(p.text.split()),
                      "images": len(p.images), "videos": len(p.videos) + len(p.youtube)})
    (r / "pages.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    print(f"pages read: {len(pages)}, left unread: {left}", flush=True)
    own = [p for p in pages if within(host_of(p.url), reader.list.base)] or pages
    images = save_images(reader, pages, r / "images", max_images)
    (r / "images.json").write_text(json.dumps(images, indent=1), encoding="utf-8")
    tally = {}
    for e in images:
        k = e["result"].split(",")[0]
        tally[k] = tally.get(k, 0) + 1
    print(f"pictures found: {len(images)}, {tally}", flush=True)
    shot = shots.site(reader, [p.url for p in sorted(own, key=lambda p: rank(p.url))][:12], r / "screens") if browser else "skipped"
    print(f"page screenshots: {shot}", flush=True)
    vids = videos.collect(reader, name, domain, pages, r / "videos", max_videos, own_videos) if max_videos else {"kept": [], "dropped": []}
    (r / "videos.json").write_text(json.dumps(vids, indent=1), encoding="utf-8")
    print(f"videos kept: {len(vids['kept'])}, dropped: {len(vids['dropped'])}", flush=True)
    report = {"domain": domain, "name": name, "date": time.strftime("%Y-%m-%d"), "seconds": round(time.time() - t0),
              "pages_read": len(pages), "pages_left_unread": left, "pictures": tally, "page_screenshots": shot,
              "videos": len(vids["kept"]), "videos_note": vids.get("note", ""), "video_problems": [v["url"] + ": " + v["problem"] for v in vids["kept"] if v.get("problem")],
              "not_read": [x for x in reader.log if x["status"] != 200]}
    if not pages:
        why = next((str(x["status"]) for x in reader.log if x["status"] != 200), "no answer")
        report["warning"] = f"{domain} could not be read: {why}. Check the address and the connection."
    elif sum(len(p.text.split()) for p in pages) < 150 and not tally.get("kept"):
        report["warning"] = f"{domain} has almost nothing on it. Check that this is the company's own address: the same name often exists with another ending."
    if report.get("warning"):
        print("WARNING: " + report["warning"], flush=True)
    (r / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return report
