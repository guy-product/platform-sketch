"""Turn sketch.json into a clickable example: check the proof, make the data, write one HTML file.

Usage: python3 -m platform_sketch build DIR      reads DIR/sketch.json, writes DIR/example/index.html and DIR/EVIDENCE.md

A tag is never typed in. Each screen, menu item, block, field and color lists evidence ids, and its tag comes from them:
  seen       a saved picture, page screenshot or video frame
  described  a quote that is really in the saved text of a page, or in a video's captions
  guessed    no evidence: it comes from the starting layout
"""
import datetime as dt
import json
import random
import re
from pathlib import Path

from .design import contrast, light, rgb

HERE = Path(__file__).parent
BLOCKS = {"tiles", "table", "bars", "donut", "trend", "list", "timeline", "cards", "board", "graph", "ask", "settings", "text", "gauge", "meters", "steps", "detail", "flow", "stacked", "lanes", "record", "heatmap", "column"}
WIDTHS = {None, "half", "third", "two-thirds", "quarter", "three-quarters"}
FIRST = ["Mara", "Ilan", "Priya", "Tomas", "Yuki", "Oren", "Lena", "Kofi", "Sana", "Diego", "Freya", "Amit", "Noor", "Hugo", "Wren", "Pavel"]
LAST = ["Ashdown", "Belkin", "Corvane", "Dunmore", "Eskel", "Farrow", "Gildan", "Hollis", "Imber", "Jarrow", "Kestrel", "Lomax"]


class SketchError(Exception):
    pass


def squash(s):
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", s).strip().lower()


def load_research(root):
    """Saved page text by address, saved files, and captions by video."""
    r = root / "research"
    texts, caps, files = {}, {}, set()
    for p in json.loads((r / "pages.json").read_text(encoding="utf-8")) if (r / "pages.json").exists() else []:
        texts[p["url"].rstrip("/")] = squash((r / p["file"]).read_text(encoding="utf-8"))
    if r.exists():
        files = {f.relative_to(r).as_posix() for f in r.rglob("*") if f.is_file()}
    for v in (json.loads((r / "videos.json").read_text(encoding="utf-8")) if (r / "videos.json").exists() else {}).get("kept", []):
        f = r / "videos" / (v.get("captions") or "none")
        caps[v["url"]] = squash(re.sub(r"\[[\d:]+\]", " ", f.read_text(encoding="utf-8"))) if f.is_file() else ""
    return texts, caps, files


def check_evidence(sketch, root):
    """{id: tag} for evidence that holds up, and a list of what does not."""
    texts, caps, files = load_research(root)
    good, bad = {}, []
    for e in sketch.get("evidence", []):
        i = e.get("id", "?")
        if i in good:
            bad.append(f"evidence {i}: id used twice")
        elif e.get("file"):
            if e["file"] not in files:
                bad.append(f"evidence {i}: no such file in research/: {e['file']}")
            elif not e["file"].lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".svg")):
                bad.append(f"evidence {i}: {e['file']} is not a picture; for text, give the page's url and a quote")
            elif not e.get("url"):
                bad.append(f"evidence {i}: a picture needs the address it came from")
            else:
                good[i] = "seen"
        elif e.get("quote"):
            text = texts.get(e.get("url", "").rstrip("/"), caps.get(e.get("url", "")))
            if text is None:
                bad.append(f"evidence {i}: page not saved, read it with --page: {e.get('url')}")
            elif len(e["quote"].split()) < 2 or squash(e["quote"]) not in text:
                bad.append(f"evidence {i}: quote not found on {e['url']}: {e['quote'][:70]}")
            else:
                good[i] = "described"
        else:
            bad.append(f"evidence {i}: needs a file or a quote")
    return good, bad


def tag_of(ids, good):
    tags = {good[i] for i in ids or [] if i in good}
    return "seen" if "seen" in tags else "described" if tags else "guessed"


def make_rows(sketch, date):
    """Made-up rows for every collection. The same seed gives the same rows, so screens always agree."""
    data = {}
    people = [f"{f} {l}" for f, l in zip(FIRST * 3, LAST * 4)]
    colls = sketch["collections"]
    waiting, order = dict(colls), []
    while waiting:  # a collection that points at another is made after it
        ready = [k for k, c in waiting.items() if not any(f.get("type") == "ref" and f.get("to") in waiting and f["to"] != k for f in c["fields"])]
        for k in ready or list(waiting)[:1]:
            order.append(k)
            waiting.pop(k)
    for key in order:
        c = colls[key]
        rnd = random.Random(f"{sketch.get('seed', 7)}:{key}")
        rows = []
        names = c.get("names") or [c.get("one", key)]
        for n in range(c.get("count", 24)):
            row = {"_id": f"{key}-{n + 1}"}
            for f in c["fields"]:
                k, t = f["key"], f.get("type", "text")
                if t == "name":
                    row[k] = names[n] if n < len(names) else names[n % len(names)] + ("" if c.get("names_repeat") else f" {n // len(names) + 1}")
                elif t == "id":
                    row[k] = f"{f.get('prefix', key[:3].upper())}-{1000 + n * 7 + rnd.randrange(6)}"
                elif t == "choice":
                    row[k] = rnd.choices(f["values"], weights=f.get("weights"))[0]
                elif t == "person":
                    row[k] = rnd.choice(people)
                elif t == "number":
                    row[k] = rnd.randint(f.get("min", 1), f.get("max", 100))
                elif t == "date":
                    row[k] = (date - dt.timedelta(days=rnd.randint(0, f.get("days", 60)), minutes=rnd.randint(0, 1439))).strftime("%Y-%m-%d %H:%M")
                elif t == "ref":
                    row[k] = rnd.choice(data[f["to"]])["_id"] if data.get(f.get("to")) else ""
                else:
                    row[k] = rnd.choice(f.get("values") or ["-"])
            for k, v in (c.get("rows") or [{}] * (n + 1))[n].items() if n < len(c.get("rows") or []) else []:
                row[k] = v
            for rule in c.get("rules", []):  # keep fields that belong together together
                if all(row.get(k) in (v if isinstance(v, list) else [v]) for k, v in rule.get("when", {}).items()):
                    row.update({k: rnd.choice(v) if isinstance(v, list) else v for k, v in rule.get("set", {}).items()})
            rows.append(row)
        dates = [f["key"] for f in c["fields"] if f.get("type") == "date"]
        if dates and c.get("newest_first", True):
            rows.sort(key=lambda r: r[dates[0]], reverse=True)
        data[key] = rows
    return data


def top_blocks(x):
    return x.get("blocks") or [b for t in x.get("tabs", []) for b in t.get("blocks", [])]


def all_blocks(x):
    """Every block that shows something: a column stands for the blocks in it."""
    return [q for b in top_blocks(x) for q in (b.get("blocks") or [] if b.get("type") == "column" else [b])]


def flatten_menu(s):
    """A menu item may be {"item": id, "items": [ids]}: the ids under it are shown indented."""
    subs = set()
    for g in s.get("nav") or []:
        flat = []
        for i in g.get("items", []):
            flat += [i["item"], *i.get("items", [])] if isinstance(i, dict) else [i]
            subs |= set(i.get("items", [])) if isinstance(i, dict) else set()
        g["items"] = flat
    for x in s.get("screens") or []:
        if x.get("id") in subs:
            x["sub"] = True


def check_shape(s):
    """Everything a screen points at must exist. Returns the problems in plain words."""
    bad = []
    for k in ("company", "nav", "screens", "collections"):
        if not s.get(k):
            bad.append(f"sketch.json has no {k}")
    if bad:
        return bad
    fields = {}
    for k, c in s["collections"].items():
        fields[k] = {f["key"]: f for f in c.get("fields", [])}
        for f in c.get("fields", []):
            if f.get("type") == "choice" and not f.get("values"):
                bad.append(f"{k}.{f['key']}: a choice needs values")
            if f.get("type") == "choice" and f.get("weights") and len(f["weights"]) != len(f["values"]):
                bad.append(f"{k}.{f['key']}: weights and values differ in length")
            if f.get("type") == "ref" and f.get("to") not in s["collections"]:
                bad.append(f"{k}.{f['key']}: points at an unknown collection {f.get('to')}")
        if c.get("panel", "narrow") not in ("narrow", "wide"):
            bad.append(f"{k}: panel is narrow or wide")
        for a in c.get("rules", []):
            bad += [f"{k} rule: no field {g}" for g in list(a.get("set", {})) + list(a.get("when", {})) if g not in fields[k]]
        for a in c.get("actions", []):
            for g in list(a.get("set", {})) + list(a.get("when", {})):
                if g not in fields[k]:
                    bad.append(f"{k} action {a.get('label')}: no field {g}")
            log = a.get("log")
            if log and log not in s["collections"]:
                bad.append(f"{k} action {a.get('label')}: logs to an unknown collection {log}")
    ids = [x.get("id") for x in s["screens"]]
    bad += [f"screen id used twice: {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    for g in s["nav"]:
        bad += [f"menu points at an unknown screen: {i}" for i in g.get("items", []) if i not in ids]

    def need(where, coll, *keys):
        if coll not in fields:
            bad.append(f"{where}: unknown collection {coll}")
        else:
            bad.extend(f"{where}: {coll} has no field {k}" for k in keys if k and k not in fields[coll])
    for x in s["screens"]:
        if x.get("button", {}).get("style", "main") not in ("main", "outline"):
            bad.append(f"screen {x.get('id')} button style: use main or outline")
        if x.get("button", {}).get("collection"):
            need(f"screen {x.get('id')} button", x["button"].get("collection"))
        if x.get("tabs") and x.get("blocks"):
            bad.append(f"screen {x.get('id')}: use tabs or blocks, not both")
        if not all_blocks(x):
            bad.append(f"screen {x.get('id')}: no blocks")
        for n, b in enumerate(top_blocks(x)):
            if b.get("type") == "column":
                w = f"screen {x.get('id')} block {n + 1}"
                if not b.get("blocks") or any(q.get("type") == "column" for q in b["blocks"]):
                    bad.append(f"{w}: a column needs blocks, and none of them a column")
                if b.get("width") not in WIDTHS:
                    bad.append(f"{w}: unknown width {b['width']}")
                if b.get("evidence"):
                    bad.append(f"{w}: put evidence on the blocks in the column, not on the column")
        for n, b in enumerate(all_blocks(x)):
            w = f"screen {x.get('id')} block {n + 1}"
            if b.get("type") not in BLOCKS:
                bad.append(f"{w}: unknown type {b.get('type')}")
                continue
            if b.get("width") not in WIDTHS:
                bad.append(f"{w}: unknown width {b['width']}")
            if b["type"] in ("tiles", "meters", "steps", "settings", "flow") and not b.get("items"):
                bad.append(f"{w}: {b['type']} needs items")
            if b["type"] == "lanes" and not (b.get("items") and b.get("columns") and all(isinstance(q.get(k), (int, float)) for i in b["items"] for q in i.get("items", []) for k in ("from", "to"))):
                bad.append(f"{w}: lanes needs columns, and items whose bars have from and to in columns")
            if b["type"] in ("stacked", "trend") and b.get("items") and len({len(i.get("values", [])) for i in b["items"]} | {len(b.get("labels", []))}) != 1:
                bad.append(f"{w}: {b['type']} needs as many values in every item as there are labels")
            if b["type"] == "trend" and b.get("items") and (len(b.get("labels", [])) < 2 or any(not isinstance(v, (int, float)) for i in b["items"] for v in i.get("values", []))):
                bad.append(f"{w}: a trend needs at least two numbers in every item")
            if b["type"] == "heatmap" and not (b.get("columns") and b.get("items") and all(len(i.get("values", [])) == len(b["columns"]) and all(v is None or isinstance(v, (int, float)) for v in i["values"]) for i in b["items"])):
                bad.append(f"{w}: heatmap needs columns, and items with one number or null per column")
            if any(not isinstance(v.get("from"), (int, float)) or not v.get("color") for v in b.get("levels", [])):
                bad.append(f"{w}: a level needs from, a number, and color")
            if b["type"] == "donut" and any(not isinstance(i.get("value"), (int, float)) for i in b.get("items", [])):
                bad.append(f"{w}: a donut item needs a number in value")
            if b["type"] == "tiles" and any(len(i["trend"]) < 2 for i in b.get("items", []) if "trend" in i):
                bad.append(f"{w}: a tile's trend needs at least two numbers")
            if b["type"] == "gauge" and not isinstance(b.get("value"), (int, float)):
                bad.append(f"{w}: gauge needs a number in value")
            if b["type"] == "tiles":
                for i in b.get("items", []):
                    if "value" in i:
                        continue
                    need(w, i.get("collection"), *i.get("where", {}), i.get("sum"))
                    if i.get("open") and i["open"] not in ids:
                        bad.append(f"{w}: tile opens an unknown screen {i['open']}")
            elif b["type"] == "trend" and b.get("values"):
                if not all(isinstance(v, (int, float)) for v in b["values"]) or len(b["values"]) < 2:
                    bad.append(f"{w}: values needs at least two numbers")
            elif b["type"] == "ask":
                for q in b.get("questions", []):
                    need(w, q.get("collection"), *q.get("where", {}))
            elif b["type"] not in ("settings", "text", "gauge", "meters", "steps", "flow", "lanes", "heatmap") and not (b["type"] in ("stacked", "donut", "trend") and b.get("items")):
                need(w, b.get("collection"), b.get("by"), b.get("title_field"), b.get("date"), b.get("link"), b.get("chip"), b.get("score"),
                     *b.get("columns", []), *b.get("filters", []), *b.get("where", {}), *b.get("show", []), *b.get("rate", {}))
                if b["type"] in ("bars", "donut", "board", "stacked") and not b.get("items") and not b.get("by"):
                    bad.append(f"{w}: {b['type']} needs by")
                if b["type"] == "graph" and fields.get(b.get("collection"), {}).get(b.get("link"), {}).get("type") != "ref":
                    bad.append(f"{w}: graph needs link, a field that points at another collection")
    return bad


def apply_tags(s, good):
    """Put a tag on every screen, block, field and color, and return the evidence table's rows."""
    ev = {e["id"]: e for e in s.get("evidence", []) if e.get("id") in good}
    rows = []

    def one(kind, name, thing):
        ids = [i for i in thing.pop("evidence", []) if i in good]
        thing["tag"] = tag_of(ids, good)
        proof = []
        for i in ids:
            e = ev[i]
            proof.append({"url": e["url"], "tag": good[i], "note": e.get("note", ""), "date": e.get("date", ""), "quote": e.get("quote", ""), "time": e.get("time", ""), "file": e.get("file", "")})
        thing["proof"] = proof
        rows.append({"kind": kind, "name": name, "tag": thing["tag"], "proof": proof})
    title = {x["id"]: x["title"] for x in s["screens"]}
    for x in s["screens"]:
        one("screen", x["title"], x)
        menu = {"evidence": x.pop("menu_evidence", [])}
        if any(x["id"] in g["items"] for g in s["nav"]):
            one("menu item", x.get("menu") or x["title"], menu)
            x["menu_tag"] = menu["tag"]
        if x.get("button"):
            one("button", f"{x['title']}: {x['button']['label']}", x["button"])
        for t in x.get("tabs", []):
            one("tab", f"{x['title']}: {t['title']}", t)
        for b in all_blocks(x):
            for i in b.get("items", []):  # one item of a block can carry its own proof
                if i.get("evidence"):
                    one("item", f"{title[x['id']]}: {i.get('label') or i.get('title')}", i)
            one("block", f"{title[x['id']]}: {b.get('title') or b['type']}", b)
    for k, c in s["collections"].items():
        for f in c["fields"]:
            one("field", f"{c.get('label', k)}: {f.get('label', f['key'])}", f)
        for a in c.get("sections", []):
            one("section", f"{c.get('label', k)}: {a['title']}", a)
        for a in c.get("actions", []):
            one("action", f"{c.get('label', k)}: {a['label']}", a)
    theme = s.setdefault("theme", {})
    for k in [k for k in theme if k != "evidence"]:
        if not isinstance(theme[k], dict):
            theme[k] = {"value": theme[k]}
        one("look", f"{k.replace('_', ' ')} {theme[k]['value']}", theme[k])
        theme[k] = theme[k]["value"]
    return rows


HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
CHOICES = {"menu_position": ("side", "top"), "density": ("compact", "normal", "roomy"), "mode": ("light", "dark"),
           "menu_style": ("labels", "icons"), "filter_style": ("select", "pills"), "chip_style": ("outline", "soft", "dot"), "tile_label": ("below", "above"), "tab_style": ("line", "pill")}


def css_safe(theme):
    """Refuse a value that is not plain, and a pair of colors too close to read."""
    for k, options in CHOICES.items():
        if theme.get(k, options[0]) not in options:
            raise SketchError(f"theme {k}: use one of {', '.join(options)}")
    if HEX.match(str(theme.get("primary", ""))) and "on_primary" not in theme:
        theme["on_primary"] = "#ffffff" if contrast((255, 255, 255), rgb(theme["primary"])) >= 3 else "#111111"
    if HEX.match(str(theme.get("card", ""))) and "mode" not in theme:
        theme["mode"] = "dark" if light(rgb(theme["card"])) < 0.4 else "light"
    for a, b in (("text", "page"), ("text", "card"), ("menu_text", "menu"), ("soft", "card"), ("menu_text", "menu_on"), ("on_primary", "primary")):
        if HEX.match(str(theme.get(a, ""))) and HEX.match(str(theme.get(b, ""))) and contrast(rgb(theme[a]), rgb(theme[b])) < (3 if a in ("soft", "on_primary") else 4.5):
            raise SketchError(f"theme: {a} {theme[a]} is hard to read on {b} {theme[b]}")
    ok = re.compile(r"^[#\w\s.,()%'\"-]{1,120}$")
    if not isinstance(theme.get("chart_colors", []), list):
        raise SketchError("theme chart_colors: use a list of colors")
    for k, v in [(k, x) for k, v in theme.items() for x in (v if isinstance(v, list) else [v])]:
        if not ok.match(str(v)):
            raise SketchError(f"theme {k}: not a plain color, size or font: {v}")


def evidence_page(s, rows):
    n = {t: sum(r["tag"] == t for r in rows) for t in ("seen", "described", "guessed")}
    out = [f"# {s['company']['name']}: where each part comes from", "",
           f"Seen: {n['seen']}. Described: {n['described']}. Guessed: {n['guessed']}.", "",
           "| Part | Name | Tag | Source |", "| --- | --- | --- | --- |"]
    cell = lambda t: str(t).replace("|", "\\|").replace("\n", " ")
    for r in rows:
        src = "; ".join(p["url"] + (f" at {p['time']}" if p["time"] else "") + (f" \"{p['quote']}\"" if p["quote"] else "") for p in r["proof"]) or "starting layout"
        out.append(f"| {r['kind']} | {cell(r['name'])} | {r['tag']} | {cell(src)} |")
    return "\n".join(out) + "\n"


def build(root):
    root = Path(root)
    try:
        s = json.loads((root / "sketch.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SketchError(f"no sketch.json in {root}")
    except ValueError as e:
        raise SketchError(f"sketch.json is not valid JSON: {e}")
    flatten_menu(s)
    bad = check_shape(s)
    good, bad_ev = check_evidence(s, root)
    known = {e.get("id") for e in s.get("evidence", [])}

    def used(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ("evidence", "menu_evidence") and x is not s:
                    yield from v
                else:
                    yield from used(v)
        elif isinstance(x, list):
            for v in x:
                yield from used(v)
    bad_ev += [f"evidence id not in the list: {i}" for i in sorted(set(used({k: v for k, v in s.items() if k != 'evidence'})) - known)]
    if bad or bad_ev:
        raise SketchError("\n".join(bad + bad_ev))
    rows = apply_tags(s, good)
    css_safe(s["theme"])
    tones = {f"{k}.{f['key']} {v}": c for k, x in s["collections"].items() for f in x["fields"] for v, c in (f.get("colors") or {}).items()}
    tones.update({f"{b['type']} {i.get('label', '')}": i[t] for x in s["screens"] for b in all_blocks(x) for i in [b, *b.get("items", []), *b.get("levels", []), *(j for q in b.get("items", []) for j in q.get("items", []))] for t in ("color", "tone", "value_tone") if i.get(t)})
    for where, c in tones.items():
        if not (HEX.match(str(c)) or c in ("good", "high", "warn", "bad", "info", "plain")):
            raise SketchError(f"{where}: use #rrggbb or good, high, warn, bad, info, plain, not {c}")
    day = dt.datetime.fromisoformat(s["company"].get("date") or dt.date.today().isoformat())
    s["company"]["date"] = day.date().isoformat()
    s["data"] = make_rows(s, day.replace(hour=16))
    s["table"] = rows
    s.pop("evidence", None)
    blob = json.dumps(s, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    app = HERE / "app"
    html = (app / "index.html").read_text(encoding="utf-8")
    title = s["company"]["name"].replace("&", "&amp;").replace("<", "&lt;")
    for mark, part in (("__TITLE__", title), ("/*CSS*/", (app / "app.css").read_text(encoding="utf-8")),
                       ("/*JS*/", (app / "app.js").read_text(encoding="utf-8")), ("__DATA__", blob)):
        html = html.replace(mark, part, 1)
    (root / "example").mkdir(exist_ok=True)
    (root / "example" / "index.html").write_text(html, encoding="utf-8")
    (root / "EVIDENCE.md").write_text(evidence_page(s, rows), encoding="utf-8")
    return {"screens": len(s["screens"]), "rows": sum(map(len, s["data"].values())),
            **{t: sum(r["tag"] == t for r in rows) for t in ("seen", "described", "guessed")}}
