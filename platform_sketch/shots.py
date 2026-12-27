"""Screenshots of public pages, and the colors and fonts those pages use. Needs Playwright; skipped without it."""
import json
import re

from .net import host_of, within

STYLE = """() => {
  const pick = (sel, props) => { const e = [...document.querySelectorAll(sel)].find(x => x.offsetWidth > 20 && x.offsetHeight > 10);
    if (!e) return null; const s = getComputedStyle(e); return Object.fromEntries(props.map(p => [p, s[p]])) };
  const count = {}; let n = 0;
  for (const e of document.querySelectorAll('a,button,section,header,footer,div,h1,h2,h3,span')) {
    if (n++ > 3000) break; const s = getComputedStyle(e), r = e.getBoundingClientRect(); if (r.width < 8 || r.height < 8) continue;
    for (const c of [s.backgroundColor, s.color]) if (c && !/, 0\\)$|transparent/.test(c)) count[c] = (count[c] || 0) + 1 }
  return { button: pick('a[class*=button i],a[class*=btn i],button', ['backgroundColor','color','borderRadius','fontFamily']),
    heading: pick('h1,h2', ['color','fontFamily','fontWeight']), body: pick('body', ['backgroundColor','color','fontFamily']),
    colors: Object.entries(count).sort((a,b) => b[1]-a[1]).slice(0,24) } }"""


NO_BANNERS = """() => {   // cookie boxes, and the see-through sheet behind them, hide the product
  const gone = e => e.style.setProperty('display', 'none', 'important');
  const all = root => [...root.querySelectorAll('*')].flatMap(e => e.shadowRoot ? [e, ...all(e.shadowRoot)] : [e]);  // some boxes live in a shadow root
  for (const e of all(document.body)) {
    const c = getComputedStyle(e); if (c.position !== 'fixed' || c.display === 'none') continue;
    const words = (e.innerText || '').slice(0, 1500), r = e.getBoundingClientRect();
    if (/cookie|consent|gdpr/i.test(words + ' ' + e.id + ' ' + e.className)) gone(e);
    else if (!words.trim() && r.width > innerWidth * .9 && r.height > innerHeight * .9 && +c.zIndex > 0 && !e.querySelector('img,video,canvas,svg')) gone(e);
  }
  for (const e of [document.documentElement, document.body]) e.style.setProperty('overflow', 'visible', 'important');
}"""


def launch(p):
    """An installed Chrome or Edge, else Playwright's own browser."""
    for ch in ("chrome", "msedge", None):
        try:
            return p.chromium.launch(channel=ch, headless=True) if ch else p.chromium.launch(headless=True)
        except Exception:
            continue
    return None


def may_load(reader, url, navigation):
    """What the browser may fetch: pages on the reading list, and what they load. Anything on the company's own hosts also asks robots.txt."""
    if url.startswith(("data:", "blob:")):
        return True
    if navigation:
        return reader.list.page(url) and reader.allowed_by_robots(url)
    own = reader.list.own(url) or within(host_of(url), reader.list.base)
    return reader.list.media(url) and (not own or reader.allowed_by_robots(url))


def site(reader, urls, folder):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return "skipped: Playwright is not installed"
    rows, styles = [], {}
    with sync_playwright() as p:
        b = launch(p)
        if not b:
            return "skipped: no browser found"
        ctx = b.new_context(viewport={"width": 1440, "height": 900}, service_workers="block")
        ctx.route("**/*", lambda route: route.continue_() if may_load(reader, route.request.url, route.request.is_navigation_request()) else route.abort())
        for i, u in enumerate(urls):
            page = ctx.new_page()
            try:
                page.goto(u, wait_until="domcontentloaded", timeout=20000)
                page.wait_for_timeout(1200)
                page.evaluate(NO_BANNERS)
                height = max(900, page.evaluate("Math.max(document.body.scrollHeight, document.documentElement.scrollHeight)"))
                for y in range(0, min(height, 9000), 800):  # wake pictures that load on scroll
                    page.evaluate(f"scrollTo(0,{y})")
                    page.wait_for_timeout(90)
                page.evaluate("scrollTo(0,0)")
                page.evaluate(NO_BANNERS)  # some come up late
                name = f"{i:02d}-" + (re.sub(r"\W+", "-", u.split("//", 1)[1]).strip("-")[:60]) + ".png"
                page.screenshot(path=str(folder / name), full_page=True, clip={"x": 0, "y": 0, "width": 1440, "height": min(height, 9000)})
                rows.append({"url": u, "file": f"screens/{name}"})
                styles[u] = page.evaluate(STYLE)
            except Exception as e:
                rows.append({"url": u, "failed": str(e).splitlines()[0][:120]})
            finally:
                page.close()
        b.close()
    (folder / "screens.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    (folder / "style.json").write_text(json.dumps(styles, indent=1), encoding="utf-8")
    return f"{sum('file' in r for r in rows)} of {len(urls)}"
