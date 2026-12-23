"""Open the example in a real browser and use it. Needs Playwright.

Usage: python3 -m platform_sketch check DIR

Every screen opens with content; search narrows; a row opens; an action changes the data; nothing throws; nothing is
requested from outside, proven by a planted request the check must catch. Also: everything collected was reviewed.
Screenshots of every screen go to DIR/check/.
"""
import json
import re
from pathlib import Path

from .design import coverage
from .shots import launch


def check(root):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise SystemExit("Playwright is not installed: python3 -m pip install playwright")
    root = Path(root).resolve()
    page_url = (root / "example" / "index.html").as_uri()
    (root / "check").mkdir(exist_ok=True)
    bad, notes, outside, errors = [], [], [], []
    done, total, left = coverage(root)
    unlisted = (root / "research").is_dir() and not (root / "research" / "todo.json").exists()
    if unlisted:
        bad.append("not reviewed: run design first, it lists what was collected")
    if left:
        bad.append(f"not reviewed: {len(left)} of {total}, first: {', '.join(left[:5])}")
    with sync_playwright() as p:
        b = launch(p)
        if not b:
            raise SystemExit("no browser found: python3 -m playwright install chromium")
        page = b.new_page(viewport={"width": 1440, "height": 900})
        page.on("pageerror", lambda e: errors.append(str(e)[:160]))
        page.on("request", lambda r: outside.append(r.url) if not r.url.startswith(("file:", "data:", "blob:")) else None)
        page.goto(page_url)
        s = page.evaluate("({ids: S.screens.map(x => x.id), acts: Object.values(C).some(c => (c.actions||[]).length), home, first: document.querySelector('h1').innerText, title: S.screens.find(x => x.id === home).title})")
        if s["first"] != s["title"]:
            bad.append("the example does not open on its home screen")
        acted = not s["acts"]
        links = page.locator(".menu a")
        want = page.evaluate("S.nav.flatMap(g => g.items).map(i => S.screens.find(x => x.id === i)).map(x => [x.id, x.title, x.menu || x.title])")
        if links.count() != len(want):
            bad.append(f"the menu shows {links.count()} items, not {len(want)}")
        else:
            for n, (i, title, name) in enumerate(want):
                if links.nth(n).evaluate("e => e.querySelector('span:not(.dot)').textContent").strip() != name:
                    bad.append(f"menu item {n + 1} does not read {name}")
                links.nth(n).evaluate("e => e.click()")  # a rail of icons hides nested items until their parent is open
                page.wait_for_timeout(40)
                if page.locator("h1").first.inner_text() != title:
                    bad.append(f"menu item {title} does not open its screen")
        for i in s["ids"]:
            page.evaluate("i => { location.hash = '/' + i }", i)
            page.wait_for_timeout(60)
            if len(page.inner_text("main")) < 40:
                bad.append(f"{i}: almost empty")
            if page.evaluate("document.documentElement.scrollWidth > innerWidth + 1"):
                bad.append(f"{i}: wider than the window")
            tabs = page.locator("main > div > .tabs [role=tab]")
            for n in range(1, tabs.count()):
                tabs.nth(n).click()
                page.screenshot(path=str(root / "check" / (re.sub(r"\W+", "-", i) + f"-tab{n + 1}.png")), full_page=True)
            if tabs.count():
                tabs.first.click()
            if page.evaluate("[...document.querySelectorAll('.wrap,.flow,.board')].some(e => e.scrollWidth > e.clientWidth + 4)"):
                notes.append(f"{i}: a table or board is wider than its card, so its end is cut off")
            page.mouse.move(700, 14)
            page.screenshot(path=str(root / "check" / (re.sub(r"\W+", "-", i) + ".png")), full_page=True)
            box = page.locator("section[data-block=table] input[type=search]").first
            if box.count():
                count = lambda: int(re.match(r"\d+", page.locator(".bar .n").first.inner_text()).group())
                if not count():
                    bad.append(f"{i}: table has no rows")
                    continue
                n = count()
                box.fill("zzzz-nothing")
                if count():
                    bad.append(f"{i}: search does not narrow")
                box.fill("")
                if count() != n:
                    bad.append(f"{i}: clearing the search does not bring rows back")
            picks = page.locator(".picklist .item")
            if picks.count() > 1:
                shown = page.locator(".split .pane h2").first.inner_text()
                picks.nth(1).click()
                if page.locator(".split .pane h2").first.inner_text() == shown:
                    bad.append(f"{i}: picking a row does not open it beside the list")
            row = page.locator("tbody tr[tabindex], .item:not(.picklist .item), .cards button, .board section button").first
            if row.count():
                row.click()
                page.screenshot(path=str(root / "check" / (re.sub(r"\W+", "-", i) + "-row.png")))
                if not page.locator(".drawer").count():
                    bad.append(f"{i}: a row does not open")
                page.keyboard.press("Escape")
                if page.locator(".drawer").count():
                    bad.append(f"{i}: the drawer does not close")
        add = page.evaluate("(S.screens.find(x => x.button && x.button.collection) || {}).id || null")
        if add:
            page.evaluate("i => { location.hash = '/' + i }", add)
            page.wait_for_timeout(60)
            total_rows = "Object.values(D).reduce((n, r) => n + r.length, 0)"
            before = page.evaluate(total_rows)
            page.locator(".top .main").click()
            for f in page.locator(".new input").all():
                f.fill("Check entry")
            page.locator(".new .main").click()
            if page.evaluate(total_rows) != before + 1:
                bad.append(f"{add}: its main button does not add a row")
        if not acted:  # run one action from the data and see it land
            t = page.evaluate("""() => { for (const [c, x] of Object.entries(C)) for (const a of x.actions || []) { const r = D[c].find(q => match(q, a.when) && !match(q, a.set));
                if (r) { openRow(c, r); return {c, id: r._id, label: a.label, set: a.set || {}} } } return null }""")
            if not t:
                bad.append("no action can be used on the made-up rows")
            else:
                page.locator(f".drawer [data-action={json.dumps(t['label'])}]").click()
                if not page.evaluate("t => match(byId(t.c, t.id), t.set)", t):
                    bad.append(f"action {t['label']} does not change the row")
        page.evaluate("location.hash = '/sources'")
        page.wait_for_timeout(60)
        if not page.locator("table.proof").count():
            bad.append("the sources page does not open")
        page.set_viewport_size({"width": 390, "height": 800})
        page.evaluate("location.hash = '/' + home")
        page.wait_for_timeout(80)
        if page.evaluate("document.documentElement.scrollWidth > innerWidth + 1"):
            bad.append("home: wider than a phone")
        real = list(outside)
        ctx = b.new_context(bypass_csp=True)
        probe, caught = ctx.new_page(), []
        probe.on("request", lambda r: caught.append(r.url) if r.url.startswith("http") else None)
        probe.goto(page_url)
        probe.evaluate("fetch('http://127.0.0.1:9/planted').catch(() => 0)")
        probe.wait_for_timeout(150)
        if not caught:
            bad.append("the outside-request check itself is broken: it missed a planted request")
        b.close()
    bad += [f"outside request: {u}" for u in real] + [f"page error: {e}" for e in dict.fromkeys(errors)]
    return {"ok": not bad, "screens": len(s["ids"]), "reviewed": f"{done} of {total}", "outside_requests": len(real), "page_errors": len(errors), "problems": bad, "look_at": notes}
