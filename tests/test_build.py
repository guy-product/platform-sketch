import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
from platform_sketch.build import SketchError, build, make_rows  # noqa: E402
from platform_sketch.design import coverage  # noqa: E402
import datetime as dt  # noqa: E402

URL = "https://fernhollow.example/product"


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)
        r = self.d / "research"
        for x in ("pages", "images", "videos"):
            (r / x).mkdir(parents=True)
        (r / "pages" / "p.txt").write_text(URL + "\nProduct\n\nPlan every  repair\nin one calendar. It\u2019s quick.", encoding="utf-8")
        (r / "pages.json").write_text(json.dumps([{"url": URL, "file": "pages/p.txt"}]))
        (r / "images" / "a.png").write_bytes(b"x")
        (r / "todo.json").write_text(json.dumps([{"item": "images/a.png"}, {"item": "pages/p.txt"}, {"item": "videos/v/s1.jpg"}, {"item": "videos/v/s2.jpg"}]))
        self.s = json.loads((ROOT / "platform_sketch" / "starter.json").read_text(encoding="utf-8"))

    def go(self):
        (self.d / "sketch.json").write_text(json.dumps(self.s), encoding="utf-8")
        return build(self.d)

    def fails(self, words):
        with self.assertRaises(SketchError) as e:
            self.go()
        self.assertIn(words, str(e.exception))

    def data(self):
        html = (self.d / "example" / "index.html").read_text(encoding="utf-8")
        return json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S).group(1))

    def test_starter_builds_all_guessed(self):
        r = self.go()
        self.assertEqual((r["seen"], r["described"]), (0, 0))
        self.assertGreater(r["guessed"], 20)

    def test_tags_come_from_the_proof(self):
        self.s["evidence"] = [{"id": "p", "file": "images/a.png", "url": URL}, {"id": "q", "url": URL, "quote": "plan every repair in one calendar. It's quick"}]
        self.s["screens"][0]["evidence"] = ["q", "p"]
        self.s["screens"][1]["evidence"] = ["q"]
        self.s["screens"][2]["tag"] = "seen"
        self.go()
        self.assertEqual([x["tag"] for x in self.data()["screens"][:3]], ["seen", "described", "guessed"])
        self.assertIn("plan every repair", (self.d / "EVIDENCE.md").read_text(encoding="utf-8"))

    def test_bad_proof_is_refused(self):
        self.s["evidence"] = [{"id": "q", "url": URL, "quote": "words that are not there"}]
        self.fails("quote not found")
        self.s["evidence"] = [{"id": "p", "file": "images/none.png", "url": URL}]
        self.fails("no such file")
        self.s["evidence"] = [{"id": "p", "file": "pages/p.txt", "url": URL}]
        self.fails("is not a picture")
        self.s["evidence"] = [{"id": "p", "file": "../sketch.json", "url": URL}]
        self.fails("no such file")
        self.s["evidence"] = []
        self.s["screens"][0]["evidence"] = ["ghost"]
        self.fails("not in the list: ghost")

    def test_shape_errors_name_the_place(self):
        self.s["screens"][1]["blocks"][0]["columns"] = ["nope"]
        self.fails("items has no field nope")

    def test_unreadable_colors_are_refused(self):
        self.s["theme"]["text"] = "#dddddd"
        self.fails("hard to read")

    def test_css_and_markup_cannot_leak(self):
        self.s["company"]["name"] = "</script><img src=x onerror=alert(1)>"
        self.go()
        html = (self.d / "example" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("<img src=x", html)
        self.s["theme"]["font"] = "x;} body{background:url(http://a.example)"
        self.fails("not a plain color")

    def test_rows_are_stable_and_linked(self):
        day = dt.datetime(2026, 1, 15, 16)
        a, b = make_rows(self.s, day), make_rows(self.s, day)
        self.assertEqual(a, b)
        ids = {r["_id"] for r in a["items"]}
        self.assertTrue(all(r["item"] in ids for r in a["findings"]))

    def test_every_block_and_setting(self):
        s = self.s
        s["theme"].update(menu_style="icons", filter_style="pills", chip_style="soft", tab_style="pill", tile_label="above", chart_colors=["#1b9e77", "#d95f02"], accent="#1b9e77")
        f = s["collections"]["findings"]
        f["fields"][1]["colors"] = {"Critical": "#7a1fa2", "Low": "good"}
        f["fields"].append({"key": "score", "type": "number", "min": 1, "max": 99, "unit": "%"})
        f["rules"] = [{"when": {"severity": "Critical"}, "set": {"status": ["Open", "In progress"]}}]
        f["sections"] = [{"title": "Fix", "text": "Fix {name}", "code": "a = 1"}, {"title": "Steps", "items": [{"title": "One", "text": "x", "tone": "bad"}]}]
        s["nav"][0]["items"] = [{"item": "home", "items": ["items"]}, "findings", "policies", "all"]
        s["screens"].append({"id": "all", "title": "All", "menu": "Everything", "icon": "chart", "button": {"label": "Export", "style": "outline"}, "tabs": [
            {"title": "A", "blocks": [{"type": "gauge", "value": 78, "note": "12% up", "width": "third"}, {"type": "meters", "items": [{"label": "x", "value": 40, "max": 80, "text": "40 of 80", "color": "warn"}], "width": "two-thirds"},
                                      {"type": "flow", "items": [{"label": "In", "value": "1,204"}, {"label": "Open", "collection": "findings", "where": {"status": "Open"}, "tone": "bad"}]},
                                      {"type": "tiles", "title": "Group", "items": [{"label": "Time", "value": "2m 16s", "note": "faster", "tone": "good", "icon": "clock"}]}]},
            {"title": "B", "blocks": [{"type": "steps", "items": [{"title": "Checked", "text": "It is fine", "note": "2s", "chips": ["Search"], "open": True}]}, {"type": "trend", "title": "Score", "values": [3, 5, 9], "labels": ["a", "b", "c"]},
                                      {"type": "bars", "collection": "findings", "by": "severity", "rate": {"status": "Open"}, "sort": True}, {"type": "detail", "collection": "findings", "show": ["item"], "chip": "status"},
                                      {"type": "cards", "collection": "findings", "score": "score", "chip": "severity", "show": ["owner"]}, {"type": "graph", "collection": "findings", "link": "item"},
                                      {"type": "ask", "questions": [{"q": "What is open?", "a": "{n} are open", "collection": "findings", "where": {"status": "Open"}}]}, {"type": "text", "text": "Hi", "plain": True}, {"type": "table", "collection": "findings"}, {"type": "table", "collection": "items"}]}]})
        s["screens"].append({"id": "pick", "title": "Pick", "blocks": [{"type": "detail", "collection": "items"}]})
        s["screens"].append({"id": "more", "title": "More", "blocks": [{"type": "record", "collection": "findings"}, {"type": "stacked", "collection": "findings", "by": "severity"},
                             {"type": "stacked", "labels": ["a", "b"], "items": [{"label": "x", "values": [1, 2], "color": "#1b9e77"}, {"label": "y", "values": [3, 0]}]},
                             {"type": "lanes", "columns": ["Mon", "Tue"], "now": 0.6, "items": [{"label": "EU", "items": [{"label": "Mara", "from": 0, "to": 1.5, "color": "bad"}]}]}]})
        s["nav"][0]["items"].extend(["pick", "more"])
        f["panel"] = "wide"
        s["screens"][-1]["blocks"] += [{"type": "donut", "collection": "findings", "by": "status", "center": "31%", "center_note": "open"}, {"type": "donut", "items": [{"label": "a", "value": 5230, "color": "good"}, {"label": "b", "value": 70}]}, {"type": "trend", "values": list(range(58, 70)), "labels": [""] * 12, "color": "good"}, {"type": "tiles", "items": [{"label": "x", "value": "4 of 6", "value_tone": "warn", "trend": [3, 5, 4]}]}]
        self.go()
        d = self.data()
        self.assertTrue(all(r["status"] != "Resolved" for r in d["data"]["findings"] if r["severity"] == "Critical"))
        self.assertEqual(d["nav"][0]["items"], ["home", "items", "findings", "policies", "all", "pick", "more"])
        try:
            from platform_sketch.check import check
            r = check(self.d)
        except SystemExit as e:
            self.skipTest(str(e))
        self.assertEqual([p for p in r["problems"] if "not reviewed" not in p], [])

    def test_two_tables_keep_their_own_filters_and_a_wide_panel_opens(self):
        self.s["collections"]["findings"]["panel"] = "wide"
        self.s["screens"][1]["blocks"].append({"type": "table", "title": "Second", "collection": "findings"})
        self.go()
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("Playwright is not installed")
        from platform_sketch.shots import launch
        with sync_playwright() as p:
            b = launch(p)
            page = b.new_page()
            page.goto((self.d / "example" / "index.html").as_uri() + "#/items")
            page.locator("input[type=search]").first.fill("zzz")
            page.evaluate("draw()")
            self.assertEqual([t.split()[0] for t in page.locator(".bar .n").all_inner_texts()], ["0", "36"])
            page.locator("tbody tr[tabindex]").first.click()
            self.assertEqual(page.locator(".drawer").evaluate("e => e.offsetWidth"), 820)
            b.close()

    def test_column_heatmap_and_lines(self):
        two = [{"label": "In", "values": [3, 5, 4], "color": "good"}, {"label": "Out", "values": [1, 2, 6]}]
        grid = {"type": "heatmap", "columns": ["Van", "Shed"], "levels": [{"from": 0, "label": "< 5%", "color": "#c5d8ff"}, {"from": 5, "label": "5% and up", "color": "bad"}],
                "items": [{"label": "Late", "value": 1200, "group": "Repairs", "values": [2, 9]}, {"label": "Lost", "value": 3, "group": "Parts", "values": [None, 5]}]}
        self.s["evidence"] = [{"id": "p", "file": "images/a.png", "url": URL}]
        self.s["screens"].append({"id": "side", "title": "Side", "blocks": [
            {"type": "column", "width": "third", "blocks": [{"type": "tiles", "items": [{"label": "x", "value": 1}]}, {"type": "trend", "title": "Moves", "labels": ["a", "b", "c"], "items": two, "evidence": ["p"]}]},
            {"type": "table", "collection": "findings", "columns": ["name", "severity"], "width": "two-thirds"}, grid, {"type": "trend", "collection": "findings", "by": "severity"}]})
        self.s["nav"][0]["items"].append("side")
        self.go()
        side = next(x for x in self.data()["screens"] if x["id"] == "side")["blocks"]
        self.assertEqual([b["tag"] for b in side[0]["blocks"]], ["guessed", "seen"])
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("Playwright is not installed")
        from platform_sketch.shots import launch
        with sync_playwright() as p:
            b = launch(p)
            page = b.new_page(viewport={"width": 1440, "height": 900})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto((self.d / "example" / "index.html").as_uri() + "#/side")
            col, table = page.locator(".column").bounding_box(), page.locator("[data-block=table]").bounding_box()
            self.assertEqual(round(col["y"]), round(table["y"]))
            self.assertLess(col["x"] + col["width"], table["x"])
            self.assertEqual(page.locator(".column [data-block=trend] polyline").count(), 2)
            self.assertEqual(page.locator(".heat tbody i").evaluate_all("l => l.map(e => getComputedStyle(e).backgroundColor)")[:3], ["rgb(197, 216, 255)", "rgb(192, 54, 44)", "rgba(0, 0, 0, 0)"])
            self.assertEqual(errors, [])
            b.close()
        grid["items"][0]["values"] = [2]
        self.fails("one number or null per column")
        grid["items"][0]["values"] = [2, 9]
        side = self.s["screens"][-1]["blocks"][0]
        side["evidence"] = ["p"]
        self.fails("not on the column")

    def test_wrong_settings_are_refused(self):
        self.s["theme"]["chip_style"] = "round"
        self.fails("chip_style: use one of")
        self.s["screens"][0]["button"] = {"label": "x", "style": "round"}
        self.fails("use main or outline")
        del self.s["screens"][0]["button"]
        self.s["theme"]["chip_style"] = "soft"
        self.s["collections"]["findings"]["fields"][1]["colors"] = {"High": "url(x)"}
        self.fails("use #rrggbb")

    def test_coverage(self):
        self.assertEqual(coverage(self.d)[0], 0)
        (self.d / "reviewed.json").write_text(json.dumps({"images/a.png": "overview", "videos/v/*": "talking heads", "pages/p.txt": " "}))
        done, total, left = coverage(self.d)
        self.assertEqual((done, total, left), (3, 4, ["pages/p.txt"]))


if __name__ == "__main__":
    unittest.main()
