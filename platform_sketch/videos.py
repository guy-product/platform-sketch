"""Videos that show the product: frames with timestamps, plus captions. Needs yt-dlp and ffmpeg; skipped without them.

A brand name is often a common word, so a search result is kept only with proof that it is about this company:
its own site links to the video or the channel, or the title, description or captions name its web address,
or name the company together with words its own pages use a lot.
"""
import json
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

QUERIES = ("demo", "platform walkthrough", "product tour", "webinar")
SHOWS = re.compile(r"(demo|walkthrough|product|platform|overview|how it works|how to|tour|in action|introduc|launch|webinar|feature)", re.I)
DEMO = re.compile(r"(demo|walkthrough|product tour|platform|how it works|in action|product|overview|getting started|tutorial)", re.I)
MAX_SECONDS = 40 * 60
MAX_CLIPS = 25  # short clips on the site itself: usually the product, moving
COMMON = set("about after again also because been before being between both business can company could does each every first "
             "from get have help here into just know learn like make many more most much need only other over people please "
             "read should some such than that their them then there these they this those through time today using very want "
             "were what when where which while will with without work would year your contact privacy terms cookie cookies "
             "blog home page free start team teams data product platform demo book request watch video new use used customers "
             "support resources careers pricing login sign company solutions features".split())


def ytdlp():
    """The yt-dlp command, with Node as its script engine when Node is here."""
    extra = ["--js-runtimes", "node"] if shutil.which("node") else []
    if shutil.which("yt-dlp"):
        return ["yt-dlp"] + extra
    try:
        import yt_dlp  # noqa: F401
        return [sys.executable, "-m", "yt_dlp"] + extra
    except ImportError:
        return None


def run(cmd, timeout):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except (subprocess.TimeoutExpired, OSError) as e:
        return subprocess.CompletedProcess(cmd, 1, "", str(e))


def topic_words(pages, n=40):
    """Words this company's own pages use on several pages, common words left out."""
    seen = Counter()
    for p in pages:
        seen.update({w for w in re.findall(r"[a-z][a-z-]{4,}", p.text.lower()) if w not in COMMON})
    return [w for w, c in seen.most_common(n) if c >= min(3, max(1, len(pages)))]


def about(company, domain, words, text, linked):
    """(kept, reason) for one video."""
    if linked:
        return True, "linked from the company's own pages"
    low = text.lower()
    if re.search(r"(?<![\w.-])" + re.escape(domain) + r"(?![\w-])", low):
        return True, f"names {domain}"
    if not re.search(r"(?<!\w)" + re.escape(company.lower()) + r"(?!\w)", low):
        return False, "never names the company"
    hits = [w for w in words if w != company.lower() and re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", low)]
    if len(hits) >= 5:
        return True, "names the company with its topics: " + ", ".join(hits[:6])
    return False, f"names the company but only {len(hits)} of its topics"


def captions(path):
    """[(seconds, text)] from a .vtt file, rolling repeats removed."""
    rows, last, at = [], "", None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"(?:(\d+):)?(\d+):(\d+)\.\d+ -->", line)
        if m:
            at = int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            continue
        t = re.sub(r"<[^>]+>", "", line).strip()
        if at is not None and t and t != last:
            rows.append((at, t))
            last = t
    return rows


def clock(s):
    s = int(s)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def frames(video, folder, limit=40):
    """Frames at scene changes with the second each was taken. A calm screen recording gets one every few seconds."""
    for old in folder.glob("[se][0-9][0-9][0-9]*.jpg"):  # frames of an earlier run would take the new times
        old.unlink()

    def cut(select, prefix):
        r = run(["ffmpeg", "-hide_banner", "-threads", "2", "-i", str(video), "-vf", f"select='{select}',scale=1280:-2,showinfo",
                 "-fps_mode", "vfr", "-pix_fmt", "yuvj420p", "-q:v", "4", "-frames:v", str(limit), str(folder / f"{prefix}%03d.jpg")], 600)
        times = [float(t) for t in re.findall(r"pts_time:\s*([\d.]+)", r.stderr)]
        return [(f, t) for f, t in zip(sorted(folder.glob(prefix + "*.jpg")), times)]
    got = cut("gt(scene,0.25)", "s")
    if len(got) < 8:
        length = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)], 60).stdout.strip()
        step = max(3.0, float(length) / limit) if re.fullmatch(r"[\d.]+", length) else 5
        got += cut(f"isnan(prev_selected_t)+gte(t-prev_selected_t,{step:.2f})", "e")
    out = []
    for f, t in sorted(got, key=lambda x: x[1]):
        name = f"{f.stem}-{int(t):05d}s.jpg"
        f.replace(folder / name)
        out.append({"file": name, "t": round(t, 1), "clock": clock(t)})
    return out


def collect(reader, company, domain, pages, folder, limit, own=()):
    kept, dropped = [], []
    ff, yt = shutil.which("ffmpeg"), ytdlp()
    if not ff:
        return {"kept": [], "dropped": [], "note": "ffmpeg is not installed: videos skipped"}
    seen, own_pages = {}, [p for p in pages if reader.list.own(p.url)]  # a press page also carries videos about others
    for p in own_pages:
        for v in p.videos:
            seen.setdefault(v, p.url)
    files = 0
    for u, page in sorted(seen.items(), key=lambda x: not SHOWS.search(x[0])):
        if files >= MAX_CLIPS:
            dropped.append({"url": u, "why": "over the limit"})
            continue
        r = reader.get(u, media=True, timeout=120)
        if not r:
            dropped.append({"url": u, "why": "not readable"})
            continue
        d = folder / f"page-{files:02d}"
        d.mkdir(parents=True, exist_ok=True)
        (d / "video.mp4").write_bytes(r[3])
        kept.append({"id": d.name, "url": u, "title": "on " + page, "why": "on the company's own pages", "frames": frames(d / "video.mp4", d), "captions": None})
        files += 1
    if not yt:
        return {"kept": kept, "dropped": dropped, "note": "yt-dlp is not installed: YouTube skipped"}
    show = "%(id)s\t%(title)s\t%(channel)s\t%(duration)s\t%(channel_url)s"
    base = yt + ["--flat-playlist", "--print", show]
    linked = list(dict.fromkeys(list(own) + [i for p in own_pages for i in p.youtube]))
    channels = Counter(c for p in own_pages for c in p.channels)
    jobs = [("channel", base + ["--playlist-end", "60", c + "/videos"]) for c, _ in channels.most_common(1)]
    jobs += [("search", base + [f"ytsearch8:{company} {q}"]) for q in QUERIES]
    with ThreadPoolExecutor(5) as pool:
        lists = list(pool.map(lambda j: run(j[1], 90).stdout, jobs))
    cands = {i: {"id": i, "title": "", "linked": True} for i in linked}
    for (kind, _), text in zip(jobs, lists):
        for row in (x.split("\t") for x in text.splitlines() if x.count("\t") >= 4):
            if kind == "channel" and not SHOWS.search(row[1]):
                continue
            c = cands.setdefault(row[0], {"id": row[0], "linked": kind == "channel"})
            c["title"] = row[1]
            if re.fullmatch(r"[\d.]+", row[3]) and float(row[3]) > MAX_SECONDS:
                c["long"] = True
    words = topic_words(pages)
    order = sorted(cands.values(), key=lambda c: (not c["linked"], not SHOWS.search(c["title"])))[:20]
    limited = []

    def info(c):
        d = folder / f"yt-{c['id']}"
        if limited:
            return c, d, None, []
        d.mkdir(parents=True, exist_ok=True)
        r = run(yt + ["-q", "--no-warnings", "--sleep-requests", "0.7", "--skip-download", "--write-info-json", "--write-subs", "--write-auto-subs", "--sub-langs", "en,en-orig",
                  "--sub-format", "vtt", "-o", str(d / "v"), "https://www.youtube.com/watch?v=" + c["id"]], 90)
        try:
            meta = json.loads((d / "v.info.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            if re.search(r"\b429\b|not a bot", r.stderr or ""):
                limited.append(c["id"])
            return c, d, None, []
        subs = sorted(d.glob("*.vtt"))
        return c, d, meta, captions(subs[0]) if subs else []

    picks = []
    with ThreadPoolExecutor(2) as pool:
        for c, d, meta, caps in pool.map(info, order):
            url = "https://www.youtube.com/watch?v=" + c["id"]
            if meta is None:
                dropped.append({"url": url, "title": c["title"], "why": "YouTube is limiting this computer, try later" if limited else "not available"})
                continue
            words_in = " ".join([meta.get("title") or "", meta.get("channel") or "", meta.get("description") or ""] + [t for _, t in caps])
            ok, why = about(company, domain, words, words_in, c["linked"])
            if ok and (meta.get("duration") or 0) > MAX_SECONDS:
                ok, why = False, "longer than 40 minutes"
            row = {"id": d.name, "url": url, "title": meta.get("title"), "channel": meta.get("channel"), "date": meta.get("upload_date"), "why": why}
            if not ok:
                dropped.append(row)
                continue
            if caps:
                (d / "captions.txt").write_text("\n".join(f"[{clock(s)}] {t}" for s, t in caps), encoding="utf-8")
            picks.append((d, dict(row, captions=f"{d.name}/captions.txt" if caps else None)))

    # product demos first, then what the company links to, then the rest
    picks.sort(key=lambda x: (not DEMO.search(x[1]["title"] or ""), not x[1]["why"].startswith("linked")))
    dropped += [dict(row, why="over the limit") for _, row in picks[limit:]]

    def pull(x):
        d, row = x
        got, r = None, None
        for form in ("bv*[height<=720][ext=mp4]/bv*[height<=720]/b[height<=720]/b", "b[height<=720]/b", "bv*/b"):  # YouTube refuses some formats at times
            r = run(yt + ["-q", "--no-warnings", "-f", form, "-o", str(d / "video.%(ext)s"), row["url"]], 300)
            got = next((f for f in sorted(d.glob("video.*")) if f.suffix != ".part"), None)
            if got:
                break
            time.sleep(3)
        if not got:
            row["problem"] = "no frames, the video did not download: " + ((r.stderr or "").strip().splitlines() or ["no reason given"])[-1][:160]
        return dict(row, frames=frames(got, d) if got else [])
    with ThreadPoolExecutor(3) as pool:
        kept += list(pool.map(pull, picks[:limit]))
    return {"kept": kept, "dropped": dropped, "topic_words": words, "note": "YouTube is limiting this computer: run again later for its videos" if limited else ""}
