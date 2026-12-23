"""Read a design system out of the pictures: colors, light or dark, where the menu sits. Needs Pillow.

Usage: python3 -m platform_sketch design DIR

DIR/research/design.json     colors per picture, and a suggested theme with the pictures behind each value
DIR/research/frames/*.png     the moments of an animated picture that differ most
DIR/research/sheets/*.jpg    every picture and video frame on numbered contact sheets, so each one gets looked at
DIR/research/todo.json       everything collected; each entry needs a line in DIR/reviewed.json (see coverage)
"""
import colorsys
import fnmatch
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PER_SHEET, CELL = 12, (480, 300)
MOMENTS = 8  # frames kept of one animation


def hexed(c):
    return "#%02x%02x%02x" % tuple(c[:3])


def rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def light(c):
    """Perceived lightness, 0 to 1."""
    return (0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]) / 255


def contrast(a, b):
    def lum(c):
        v = [x / 255 / 12.92 if x / 255 <= 0.03928 else ((x / 255 + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def main_colors(im, n=8):
    """[(color, share)] by area; near-equal colors are merged."""
    q = im.quantize(24, dither=0)
    pal, total, out = q.getpalette(), im.width * im.height, []
    for count, i in sorted(q.getcolors(), reverse=True):
        c = tuple(pal[i * 3:i * 3 + 3])
        for k, (d, share) in enumerate(out):
            if max(abs(a - b) for a, b in zip(c, d)) < 14:
                out[k] = (d, share + count / total)
                break
        else:
            out.append((c, count / total))
    return sorted(out, key=lambda x: -x[1])[:n]


def exact_accents(im):
    """Strong colors as the screen has them, by pixels. None for a photo, which has too many colors to say."""
    from PIL import Image
    if im.width > 1000:
        im = im.resize((1000, max(1, im.height * 1000 // im.width)), Image.Resampling.NEAREST)  # nearest keeps thin lines and bars pure
    colors = im.getcolors(60_000)
    if colors is None:
        return None
    groups = {}
    for n, c in colors:
        _, sat, val = colorsys.rgb_to_hsv(*(x / 255 for x in c))
        if sat > 0.45 and val > 0.35:
            g = groups.setdefault(tuple(x >> 5 for x in c), [0, 0, c])
            g[0] += n
            if n > g[1]:
                g[1:] = [n, c]
    least = im.width * im.height * 0.0004
    return [hexed(c) for n, _, c in sorted(groups.values(), reverse=True) if n > least][:4]


def read(path):
    """What one picture says about the design, or None when it cannot be opened."""
    from PIL import Image
    try:
        with Image.open(path) as f:
            size, im = f.size, f.convert("RGBA")
    except Exception:
        return None
    flat = Image.new("RGBA", im.size, "white")
    flat.alpha_composite(im)
    im = flat.convert("RGB")
    strong = exact_accents(im.crop((im.width // 5, 0, im.width, im.height)))  # past a side menu, whose selected item is no accent
    im.thumbnail((480, 480))
    w, h = im.size
    colors = main_colors(im)
    accents = Counter()
    for c, share in main_colors(im, 24):
        hue, sat, val = colorsys.rgb_to_hsv(*(x / 255 for x in c))
        if sat > 0.45 and val > 0.35:
            accents[hexed(c)] += share * (0.5 + sat)
    flatness = sum(s for _, s in colors[:3])  # a product screen is mostly a few flat colors; a photo is not
    left, body = main_colors(im.crop((0, int(h * .15), max(1, int(w * .1)), h)))[0], main_colors(im.crop((int(w * .3), int(h * .2), w, h)))[0]
    top = main_colors(im.crop((0, 0, w, max(1, int(h * .07)))))[0]
    far = lambda a, b: max(abs(x - y) for x, y in zip(a, b)) > 9
    return {"size": size, "flat": round(flatness, 2), "screen_like": size[0] >= 500 and size[1] >= 280 and flatness > 0.55,
            "colors": [[hexed(c), round(s, 3)] for c, s in colors], "accents": strong if strong is not None else [c for c, _ in accents.most_common(4)],
            "dark": light(body[0]) < 0.4, "page": hexed(body[0]),
            "side_menu": hexed(left[0]) if left[1] > .55 and far(left[0], body[0]) else None,
            "top_bar": hexed(top[0]) if top[1] > .6 and far(top[0], body[0]) else None}


def suggest(read_rows, product=()):
    """A theme from the product pictures, each value with the pictures that show it. Before the review nobody has said which those are,
    so it falls back on pictures that look like a screen. A starting point: look and correct."""
    rows = [(f, r) for f, r in read_rows if r and (f in product if product else r["screen_like"])]
    if not rows:
        return {}
    dark = sum(r["dark"] for _, r in rows) > len(rows) / 2
    same = [(f, r) for f, r in rows if r["dark"] == dark]

    def top(values):
        """The value most pictures agree on, near-equal colors counted together."""
        groups = []
        for f, v in values:
            for g in groups:
                if max(abs(a - b) for a, b in zip(rgb(g[0]), rgb(v))) < 22:
                    g[1].append(f)
                    break
            else:
                groups.append((v, [f]))
        return max(groups, key=lambda g: len(set(g[1])), default=None)
    out = {"mode": {"value": "dark" if dark else "light", "from": [f for f, _ in same][:5]}}
    for key, vals in (("accent", [(f, a) for f, r in same for a in r["accents"][:2]]), ("page", [(f, r["page"]) for f, r in same]),
                      ("menu", [(f, r["side_menu"]) for f, r in same if r["side_menu"]]), ("top_bar", [(f, r["top_bar"]) for f, r in same if r["top_bar"]])):
        g = top(vals)
        if g:
            out[key] = {"value": g[0], "from": sorted(set(g[1]))[:5], "pictures_agreeing": len(set(g[1])), "of": len(same)}
    return out


def pictures(r):
    return sorted(f for d in ("crops", "frames", "images", "screens", "videos") for f in (r / d).rglob("*") if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif"))


def moments(r):
    """Save the frames of each animated picture that differ most from each other; a sheet shows only its first one. Returns how many."""
    from PIL import Image, ImageChops, ImageStat
    apart = lambda a, b: ImageStat.Stat(ImageChops.difference(a, b)).mean[0]

    def one(f):
        try:
            with Image.open(f) as im:
                if getattr(im, "n_frames", 1) < 2:
                    return 0
                small, at, due = [], 0, 0
                for n in range(im.n_frames):
                    im.seek(n)
                    if at >= due or n == im.n_frames - 1:  # about three looks a second are enough
                        small.append((n, at, im.convert("L").resize((64, 40), Image.Resampling.BOX)))
                        due = at + 330
                    at += im.info.get("duration") or 100
                keep, left = small[:1], small[1:]
                near = [apart(x[2], keep[0][2]) for x in left]
                while left and len(keep) < MOMENTS and max(near) > 2.5:
                    i = near.index(max(near))
                    keep.append(left.pop(i))
                    near.pop(i)
                    near = [min(d, apart(x[2], keep[-1][2])) for d, x in zip(near, left)]
                for n, ms, _ in sorted(keep, key=lambda x: x[0])[1:]:
                    im.seek(n)
                    im.convert("RGB").save(r / "frames" / f"{f.stem[-60:]}-{ms / 1000:05.1f}s.png")
                return len(keep) - 1
        except Exception:
            return 0  # a broken file: the sheet will say so
    (r / "frames").mkdir(exist_ok=True)
    for old in (r / "frames").glob("*.png"):
        old.unlink()
    with ThreadPoolExecutor(4) as pool:
        return sum(pool.map(one, [f for f in (r / "images").glob("*") if f.suffix.lower() in (".gif", ".webp", ".png", ".avif")]))


def look(f):
    """(width, height, fingerprint, colors) of a picture; resized copies of one picture give nearly the same."""
    from PIL import Image
    try:
        with Image.open(f) as im:
            size, rgba = im.size, im.convert("RGBA")
    except Exception:
        return None
    flat = Image.new("RGBA", rgba.size, "white")
    flat.alpha_composite(rgba)
    small = flat.convert("RGB").resize((17, 16), Image.Resampling.BOX)
    g = small.convert("L").tobytes()
    bits = [g[y * 17 + x] > g[y * 17 + x + 1] + 1 for y in range(16) for x in range(16)]
    return size[0], size[1], bits, small.resize((4, 4), Image.Resampling.BOX).tobytes()


def sort_out(files):
    """Split pictures into those to look at, resized copies of them, and tiny ones such as logos."""
    with ThreadPoolExecutor(6) as pool:
        seen = dict(zip(files, pool.map(look, files)))
    keep, copies, tiny = [], {}, []
    for f in sorted(files, key=lambda f: -(seen[f][0] * seen[f][1] if seen[f] else 0)):
        x = seen[f]
        if x and (x[0] < 240 or x[1] < 100):
            tiny.append(f)
            continue
        twin = x and next((k for k in keep if seen[k] and abs(x[0] / x[1] - seen[k][0] / seen[k][1]) < 0.03 * x[0] / x[1]
                           and sum(a != b for a, b in zip(x[2], seen[k][2])) <= 4 and max(abs(a - b) for a, b in zip(x[3], seen[k][3])) < 6), None)
        if twin:
            copies[f] = twin
        else:
            keep.append(f)
    return sorted(keep), copies, tiny


def sheets(r, files):
    """Contact sheets. A long page screenshot is cut into slices, so nothing on it is hidden. Returns {file: its first sheet}, all sheets."""
    from PIL import Image, ImageDraw
    (r / "sheets").mkdir(exist_ok=True)
    cells = []
    for f in files:
        name = f.relative_to(r).as_posix()
        name = name if len(name) < 66 else name[:34] + "..." + name[-28:]
        try:
            with Image.open(f) as im:
                w, h = im.size
        except Exception:
            w, h = 1, 1
        step = int(w * 0.62)
        if h > w * 1.6 and h > 1200:
            cells += [(f, (0, y, w, min(h, y + step)), f"{name} y={y}") for y in range(0, h, step)]
        else:
            cells.append((f, None, name))

    def one(n):
        part = cells[n * PER_SHEET:(n + 1) * PER_SHEET]
        W, H = CELL
        im = Image.new("RGB", (W * 3, (H + 22) * ((len(part) + 2) // 3)), "#d0d5dd")
        d = ImageDraw.Draw(im)
        for i, (f, box, label) in enumerate(part):
            x, y = i % 3 * W, i // 3 * (H + 22)
            d.text((x + 6, y + 5), label, fill="#111")
            try:
                with Image.open(f) as p:
                    p = (p.crop(box) if box else p).convert("RGBA")
                    p.thumbnail((W - 8, H - 4))
                    im.paste(p, (x + 4, y + 22), p)
            except Exception:
                d.text((x + 20, y + 100), "cannot be opened", fill="#b00")
        name = f"sheet-{n + 1:02d}.jpg"
        im.save(r / "sheets" / name, quality=82)
        return name
    with ThreadPoolExecutor(4) as pool:
        made = list(pool.map(one, range((len(cells) + PER_SHEET - 1) // PER_SHEET)))
    where = {}
    for i, (f, _, _) in enumerate(cells):
        where.setdefault(f, made[i // PER_SHEET])
    return where, made


def crop(root, item, box):
    """Cut the product out of a larger picture, such as a page screenshot, and keep it as a product picture."""
    from PIL import Image
    r = Path(root) / "research"
    x, y, w, h = box
    (r / "crops").mkdir(exist_ok=True)
    out = r / "crops" / f"{Path(item).stem[:60]}-{x}-{y}.png"
    with Image.open(r / item) as im:
        im.crop((x, y, min(im.width, x + w), min(im.height, y + h))).convert("RGB").save(out)
    return out


def design(root):
    r = Path(root) / "research"
    try:
        import PIL  # noqa: F401
    except ImportError:
        raise SystemExit("Pillow is not installed: python3 -m pip install pillow")
    moved = moments(r)
    files, copies, tiny = sort_out(pictures(r))
    name = lambda f: f.relative_to(r).as_posix()
    with ThreadPoolExecutor(6) as pool:
        rows = list(zip(map(name, files), pool.map(read, files)))
    for old in (r / "sheets").glob("*.jpg"):  # sheets of an earlier run would mislead
        old.unlink()
    on, made = sheets(r, files)
    where = {name(f): v for f, v in on.items()}
    pages = json.loads((r / "pages.json").read_text(encoding="utf-8")) if (r / "pages.json").exists() else []
    vids = json.loads((r / "videos.json").read_text(encoding="utf-8")).get("kept", []) if (r / "videos.json").exists() else []
    todo = [{"item": f, "sheet": where[f], "screen_like": bool(x and x["screen_like"])} for f, x in rows if not f.startswith("crops/")]
    todo += [{"item": p["file"], "url": p["url"]} for p in pages] + [{"item": "videos/" + v["captions"], "url": v["url"]} for v in vids if v.get("captions")]
    (r / "todo.json").write_text(json.dumps(todo, indent=1), encoding="utf-8")
    notes = noted(root, [f for f, _ in rows])
    crops = {f for f, _ in rows if f.startswith("crops/")}
    product = crops or {i for i, v in notes.items() if v.lower().startswith("product:")}  # crops are the product and nothing else
    out = {"product_pictures": len(product), "suggested": suggest(rows, product) if product else {}, "pictures": {f: x for f, x in rows if x},
           "resized_copies": {name(k): name(v) for k, v in copies.items()}, "tiny": [name(f) for f in tiny]}
    (r / "design.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return {"pictures": len(rows), "frames_from_animations": moved, "resized_copies_set_aside": len(copies), "tiny_set_aside": len(tiny), "product_pictures": len(product), "screen_like": sum(bool(x and x["screen_like"]) for _, x in rows), "sheets": len(made),
            "to_review": len(todo), "suggested": {k: v["value"] for k, v in out["suggested"].items()} or "crop the product first, then run design again"}


def noted(root, items):
    """{item: note} from reviewed.json, patterns spread over the items they match; an exact name beats a pattern."""
    f = Path(root) / "reviewed.json"
    notes = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    known, out = set(items), {}
    for k, v in sorted(notes.items(), key=lambda x: x[0] in known):
        if str(v).strip():
            out.update({i: str(v) for i in ([k] if k in known else fnmatch.filter(items, k))})
    return out


def coverage(root):
    """(reviewed, total, what is left). reviewed.json maps an item, or a pattern such as videos/x/*, to what it showed."""
    root = Path(root)
    if not (root / "research" / "todo.json").exists():
        return 0, 0, []
    items = [t["item"] for t in json.loads((root / "research" / "todo.json").read_text(encoding="utf-8"))]
    seen = noted(root, items)
    return len(seen), len(items), [i for i in items if i not in seen]
