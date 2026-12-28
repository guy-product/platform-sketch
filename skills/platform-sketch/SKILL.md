---
name: platform-sketch
description: Build a clickable example of a company's platform from its public pictures, pages and videos. Works out the colors and design system from the pictures, goes over everything it collected, and tags each part seen, described or guessed. Use for "sketch X's platform", "what does X's product look like", "make an example of X's product".
---

# Platform sketch

One company in, one clickable example out: their look, their screens, made-up data.

`<repo>` is the folder two levels above this file. Run every command from there. On Windows, use `py -3` for `python3`. `DIR` is the company's folder, given as a full path: `sketches/<domain>` in the folder the user is working in, unless the user names one. Keep it out of `<repo>`: an update of the plugin replaces that folder.

## Before the first run

Check what is here, then ask once, with AskUserQuestion, to install everything that is missing, and name each:

| Needed | Check | Install |
| --- | --- | --- |
| Python 3.10 or later | `python3 --version` | Windows `winget install -e --id Python.Python.3.13 --accept-package-agreements --accept-source-agreements`; Mac `brew install python`; Linux the system's package manager |
| Pillow, Playwright, yt-dlp | `python3 -m pip show pillow playwright yt-dlp` | `python3 -m pip install pillow playwright yt-dlp` |
| Chrome, Edge or Chromium | an installed Chrome or Edge is enough | `python3 -m playwright install chromium` |
| ffmpeg, only for videos | `ffmpeg -version` | Windows `winget install -e --id Gyan.FFmpeg`; Mac `brew install ffmpeg`; Linux the system's package manager |

When pip refuses because the system manages its Python, make a venv outside `<repo>` and use its Python for every command. A new install is often not on this session's PATH: use its full path, and add ffmpeg's folder to PATH for the run. On a no to ffmpeg, go on without videos and say so. On a no to Python or Pillow, stop and say what cannot run.

## 1. Collect

```
python3 -m platform_sketch research <domain> --name "<Company>" --out DIR
python3 -m platform_sketch design DIR
```

Run the first in the background: videos can take several minutes. Then search the web for what the company's own site does not show: reviews with screenshots, launch posts, press, funding, job posts, talks. Add what you find and run both again:

`--page <url>` for a page (that page alone, not the rest of its site), `--video <YouTube id>` for a video you know is about this company. A rerun repeats the whole read, so pass every page and video in one go. When `pages_left_unread` in `research/report.json` is high, raise `--max-pages` (120 unless set).

Read `research/report.json`. A `warning` there says the address held almost nothing or could not be read. Almost nothing: find the right address and start again in a new DIR. Could not be read: tell the user the reason it gives. Tell the user what could not be read.

## 2. Go over everything

`research/todo.json` lists every picture, frame, page and caption file. Resized copies and tiny logos are already set aside in `design.json`. Look at each contact sheet in `research/sheets/` (a long page is cut into slices, `y=` says where), open every picture that shows the product at full size. An animated picture shows only its first moment; the others that differ are in `research/frames/`, with their time in the name. Open those too. Read each page's text. Then write `DIR/reviewed.json`: one line per item on what it showed.

```json
{"images/hero-1a2b3c.png": "product: overview screen, 4 tiles, severity donut, left menu with 7 items",
 "images/old-5d6e7f.png": "old product: 2023 look, blue menu",
 "videos/yt-abc/*": "talking heads, no product",
 "pages/example.com_pricing-1a2b3c.txt": "three plans; audit log only on the top one"}
```

Start with `product:` when it shows the product's own screen as it looks now. Products get redesigned: go by dates and by which look is on the main product page, and write `old product:` for the rest. A pattern is for a group you looked at that shows one thing. `check` fails while anything is missing.

Alone, go in this order: sheets first, then product, docs and changelog pages in full, then the rest by searching their text for the product's own words. With other agents and more than about 60 items, split the sheets and pages between them.

## 3. Work out the design system

Cut the product out of its best current pictures, 1 to 5 of them, without browser frame or backdrop. Page screenshots often hold the clearest one:

```
python3 -m platform_sketch crop DIR screens/03-example.png 200,3100,1040,640
python3 -m platform_sketch design DIR
```

With crops there, `suggested` in `research/design.json` comes from them alone. Check it by eye against the crop. Set in `theme`:

| Key | From |
| --- | --- |
| `primary` | the main button |
| `accent` | charts, switches, links. The same as `primary` when left out |
| `chart_colors` | a list, when charts use several colors |
| `menu`, `menu_on` (the selected item), `menu_text`, `page`, `card`, `text`, `soft`, `line` | the crops first, then the site's colors in `screens/style.json` |
| `font` | the name of the closest match, with system fonts after it |
| `radius`, `density` (`compact`, `normal`, `roomy`) | corners and spacing |
| `menu_position` (`side`, `top`), `menu_style` (`labels`, `icons`) | where the menu sits, and whether it is a rail of icons |
| `chip_style` (`outline`, `soft`, `dot`), `filter_style` (`select`, `pills`), `tab_style` (`line`, `pill`), `tile_label` (`below`, `above`) | how those parts look |

Each value can carry its proof: `"primary": {"value": "#5046d8", "evidence": ["e1"]}`. Product pictures beat the marketing site: they often differ.

## 4. Write sketch.json

`python3 -m platform_sketch start DIR` writes a generic platform. Rework it into theirs:

- **Evidence first.** One entry per fact. A picture: `{"id": "e1", "file": "crops/03-example-200-3100.png", "url": "<page or video address>", "time": "1:24", "date": "2026-05", "note": "left menu"}`. A frame of a video or an animation is a picture too: `file` is the frame, `url` the address of the video or of the page, `time` its moment. A text: `{"id": "e2", "url": "<page address>", "quote": "<exact words from the saved text>"}`
- **Copy the layout of each picture.** Same blocks, order and widths, same titles, column names and labels. This matters more than having many screens
- **Menu.** Use their names and order. `{"item": "threats", "items": ["campaigns", "actors"]}` nests items under one. A rail of icons shows them only while one of them is open. `menu` on a screen gives a menu name that differs from its title
- **More screens** only where the text describes them, or where the product surely has one, such as settings
- **Proof goes on the part it proves**: `evidence` on a screen, tab, block, item, field, action, section or theme value; `menu_evidence` on a screen for its menu name. A picture proves a layout only when it shows that layout. If it shows a detail, put it on the field or item
- **Never write a tag.** The build works it out. No proof means guessed, and that is fine: leave it guessed
- **Data is made up.** No real customer or employee, also when a picture shows one. Values such as severities and types come from the pictures
- **One main action** that matters in this product, with `log` pointing at an activity collection

Thin material: fewer screens, and say so. Do not pad.

### Screens

`id`, `title`, `about`, `icon`, and `blocks`, or `tabs`: `[{"title": "Results", "blocks": [...]}]`. `button`: `{"label": "Book a repair", "collection": "repairs"}` adds a row; without `collection` it only confirms, as for an export. `"style": "outline"` when the picture shows a bordered button.

Icons: home, list, chart, search, shield, alert, box, users, bolt, flow, chat, plug, clock, doc, gear, mail, bell, map, star.

### Blocks

| Type | Needs |
| --- | --- |
| `tiles` | `items`: `label` and either `value` (any text, such as "2m 16s") or `collection` with optional `where`, `sum`, `percent`. Optional `note`, `tone` (its color), `value_tone` (the number's color), `trend` (numbers, drawn as a small line), `icon`, `open` (a screen). With a `title` they sit in one card |
| `table` | `collection`; optional `columns`, `filters`, `where` |
| `detail` | `collection`: a list with the picked row open beside it. Optional `show`, `chip`, `where` |
| `bars` | `collection`, `by`. Optional `rate` (share of rows matching, in percent), `sort`, `max`, `many_colors` |
| `meters` | `items`: `label`, `value`, optional `max`, `text`, `color`. Bars with set values |
| `donut`, `board` | `collection`, `by`. A donut can take `items` with `label`, `value`, `color` for set numbers, and `center` (any text, such as "31%") and `center_note` |
| `gauge` | `value` 0 to 100; optional `label`, `note`, `unit`, `color` |
| `trend` | `collection` (rows per week), or `values` with `labels`. Optional `color`. Several lines: `collection` and `by`, or `labels` and `items`: `label`, `values`, `color` |
| `heatmap` | `columns` (names), `items`: `label`, `values` (a number or null per column), optional `value` (a total) and `group` (a heading). Optional `levels`: `[{"from": 0, "label": "< 5%", "color": "#c5d8ff"}]`, and `unit`. A grid of colored squares |
| `column` | `blocks`: stacks them in one column, as in a side of small cards beside a tall table: `{"type": "column", "width": "quarter", "blocks": [...]}`. Evidence goes on the blocks in it |
| `stacked` | `collection`, `by` (rows per week, split by a choice), or `labels` and `items`: `label`, `values`, `color`. Columns over time |
| `lanes` | `columns` (names), `items`: `label` and its own `items`: `label`, `from`, `to` counted in columns. Optional `now`. A rota or plan |
| `record` | `collection`, optional `where`, `side`. Its first row as a full page: the collection's `sections` as tabs, its fields in a side panel |
| `flow` | `items`: `label`, `value` or `collection`, optional `lines`, `icon`, `tone`. Stages with arrows, also for a funnel |
| `steps` | `items`: `title`, `text`, optional `code`, `chips` (a list of words), `note`, `tone`, `open`. Lines that open |
| `list`, `timeline`, `cards` | `collection`; optional `show`, `chip`, `where`, `max`. `cards` can take `score`, a number field drawn as a ring |
| `graph` | `collection`, `link` (a field of type `ref`) |
| `ask` | `questions`: `q`, `a` with `{n}` for the count, `collection`, `where` |
| `settings` | `items`: `label`, `help`, `on` |
| `text` | `text` or `code` |

Any block takes `title` and `width` (`half`, `third`, `two-thirds`, `quarter`, `three-quarters`; full when left out). `"plain": true` drops the card around it. `where` takes a value or a list: `{"status": ["Open", "New"]}`. A color or tone is `#rrggbb` or `good`, `high`, `warn`, `bad`, `info`, `plain`.

### Collections

`label`, `one`, `count`, `names`, `fields`, `actions`, and:

- `fields`: `key`, `label`, `type` (`name`, `id`, `choice`, `person`, `number`, `date`, `ref`, `text`). `choice` takes `values`, `weights` and `colors`: `{"Malicious": "#e03131", "Safe": "good"}`. `number` takes `min`, `max`, `unit`. `date` takes `days` back. `ref` takes `to`
- `names` should cover `count`. Set `names_repeat` to true where repeats are natural, such as findings
- `rules` keep a row sensible: `[{"when": {"verdict": "Safe"}, "set": {"action": "Delivered"}}]`
- `rows` fixes the first rows field by field: `[{"name": "Invoice request", "item": "items-3"}]`. A row's id is the collection's key and its number
- `sections` add tabs to an opened row: `[{"title": "Fix", "text": "Turn on {name}", "code": "..."}]`, or `items` as in `steps`. Optional `when`
- `panel`: `"wide"` opens a row in a wide panel, its fields on top and its `sections` below
- `newest_first`: false keeps the order as written

## 5. Build, check, compare

```
python3 -m platform_sketch build DIR
python3 -m platform_sketch check DIR
```

`build` refuses a quote that is not on the page and a file that is not there. Fix the evidence, never the wording around it. `look_at` lists tables that are cut off: give them fewer columns or a full width.

Then compare. For each screen with a product picture, open `DIR/check/<screen>.png` and that picture, and list what differs: missing blocks, order, widths, colors, chips, labels. Fix the list, build again, and look again. Two rounds.

## 6. Hand over

Give the path to `DIR/example/index.html` and `DIR/EVIDENCE.md`, the count of seen, described and guessed, the weakest part, and what could not be read. The banner stays on. The example is for the user's own use: do not publish or host it.
