"use strict";
const S = JSON.parse(document.getElementById("data").textContent), D = S.data, C = S.collections;
const HUES = (S.theme.chart_colors || []).concat(["var(--accent)", "#1a9c8c", "#e59b1c", "#8b5cf6", "#d9577a", "#5b7083", "#69a83a", "#c4683a"]).slice(0, 8);
const TONES = ["good", "high", "warn", "bad", "info", "plain"];
const MARK = { seen: "Seen", described: "Described", guessed: "Guessed" };
const WHY = { seen: "A public picture or video shows this.", described: "A public page or video describes this. The layout is ours.", guessed: "No public source. This comes from a general starting layout." };
const state = {};                       // filters and switches per screen, kept while the page is open
const root = document.documentElement.style;
for (const [k, v] of Object.entries(S.theme || {})) if (typeof v === "string") root.setProperty("--" + k.replace(/_/g, "-"), v);
Object.assign(document.documentElement.dataset, { menu: S.theme.menu_position || "side", density: S.theme.density || "normal", icons: S.theme.menu_style === "icons" ? "only" : "", chips: S.theme.chip_style || "outline", tabs: S.theme.tab_style || "line", mode: S.theme.mode || "light" });

/* h("div.card", {onclick}, child, ...): text always goes in as text, never as markup */
function h(spec, props, ...kids) {
  const [tag, ...cls] = spec.split("."), e = document.createElement(tag || "div");
  if (cls.length) e.className = cls.join(" ");
  for (const [k, v] of Object.entries(props || {})) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "style") e.style.cssText = v;
    else if (v !== null && v !== undefined && v !== false) e.setAttribute(k, v);
  }
  e.append(...kids.flat(Infinity).filter(x => x !== null && x !== undefined && x !== false));
  return e;
}
function s(tag, props, ...kids) {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(props || {})) k === "style" ? e.style.cssText = v : e.setAttribute(k, v);
  e.append(...kids); return e;
}
const tag = t => { const e = h("span.tag." + t, { title: WHY[t] }, h("i"), MARK[t]); return e; };
const spot = t => h("span.dot." + t, { role: "img", title: MARK[t] + ": " + WHY[t], "aria-label": MARK[t] });
const field = (c, k) => C[c].fields.find(f => f.key === k) || { key: k };
const label = f => f.label || f.key.replace(/_/g, " ").replace(/^./, x => x.toUpperCase());
const nameKey = c => (C[c].fields.find(f => f.type === "name") || C[c].fields.find(f => f.type === "id") || C[c].fields[0]).key;
const byId = (c, id) => D[c].find(r => r._id === id);
const match = (r, w) => Object.entries(w || {}).every(([k, v]) => Array.isArray(v) ? v.includes(r[k]) : r[k] === v);
const pick = (c, w) => D[c].filter(r => match(r, w));
const tally = (rows, k, c) => { const m = new Map((field(c, k).values || []).map(v => [v, 0])); rows.forEach(r => m.set(r[k], (m.get(r[k]) || 0) + 1)); return [...m]; };
function plain(c, k, r) { const f = field(c, k); if (f.type === "ref") { const t = byId(f.to, r[k]); return t ? String(t[nameKey(f.to)]) : "-"; } return String(r[k] ?? "-") + (f.unit && typeof r[k] === "number" ? (/^[%a-z]$/i.test(f.unit) ? "" : " ") + f.unit : ""); }
function tone(v) {                       // a usual color for a usual word; a field's own colors come first
  const t = String(v).toLowerCase(), has = w => new RegExp("\\b(" + w + ")\\b").test(t);
  if (has("critical|fail(ed|ing|s)?|blocked|overdue|denied|rejected|errors?|expired|lost|down|disconnected|malicious|not (allowed|protected|covered|connected)|exposed|breached")) return "bad";
  if (has("high")) return "high";
  if (has("medium|warnings?|pending|waiting|in progress|needs?|review|partial(ly)?|paused|degraded|at risk|suspicious|investigating|spam")) return "warn";
  if (has("inactive|disabled|off|none|closed|archived|ignored")) return "plain";
  if (has("resolved|active|connected|healthy|approved|pass(ed|ing)?|done|fixed|won|on|allowed|verified|completed?|safe|protected|covered|defended|enforced|enabled|clean")) return "good";
  return has("open|new|low|running|live|triage") ? "info" : "plain";
}
function show(c, k, r) { const f = field(c, k); return f.type === "choice" ? (own(c, k, r[k]) ? h("span.chip", { style: "--tone:" + own(c, k, r[k]) }, String(r[k])) : h("span.chip." + tone(r[k]), 0, String(r[k]))) : plain(c, k, r); }

function addRow(btn) {                  // the page's main button: a short form that adds a made-up row
  const c = btn.collection, F = C[c].fields, r = { _id: c + "-new" + D[c].length };
  F.forEach(f => { r[f.key] = f.type === "choice" ? f.values[0] : f.type === "ref" ? D[f.to][0]._id : f.type === "person" ? "You" : f.type === "number" ? (f.min || 0) : f.type === "date" ? S.company.date + " 16:00" : f.type === "id" ? "NEW-" + D[c].length : ""; });
  const back = document.activeElement; closeDrawer(); last = back;
  const input = f => f.type === "choice" || f.type === "ref" ? h("select", { "aria-label": label(f), onchange: e => { r[f.key] = e.target.value; } }, f.type === "ref" ? D[f.to].slice(0, 40).map(q => h("option", { value: q._id }, plain(f.to, nameKey(f.to), q))) : f.values.map(v => h("option", { value: v }, v)))
    : h("input", { "aria-label": label(f), required: "", oninput: e => { r[f.key] = e.target.value; } });
  document.body.append(h("div.shade", { onclick: closeDrawer }), h("aside.drawer", { role: "dialog", "aria-modal": "true", "aria-label": btn.label }, h("header", 0, h("h1", 0, btn.label), h("button.second", { onclick: closeDrawer }, "Close")),
    h("form.new", { onsubmit: e => { e.preventDefault(); D[c].unshift(r); closeDrawer(); draw(); toast(`${C[c].one || "Row"} added`); } }, F.filter(f => ["name", "text", "choice", "ref"].includes(f.type)).map(f => h("label", 0, label(f), input(f))), h("button.main", 0, "Save"))));
  document.querySelector(".drawer input,.drawer select,.drawer button").focus();
}

function about(c, r) {                   // a row's fields, then its extra sections as tabs
  const parts = (C[c].sections || []).filter(x => match(r, x.when));
  if (C[c].panel === "wide" && parts.length) return h("div", 0, facts(c, r), tabs(parts.map(x => [x.title, () => section(c, r, x)]), {}));
  return parts.length ? tabs([["Details", () => facts(c, r)], ...parts.map(x => [x.title, () => section(c, r, x)])], {}) : facts(c, r);
}
const section = (c, r, x) => h("div", 0, x.text ? h("p", 0, x.text.replace(/\{(\w+)\}/g, (_, k) => plain(c, k, r))) : null, x.code ? h("pre", 0, x.code) : null, x.items ? B.steps(x) : null);
function facts(c, r) {
  const coll = C[c]; return h("div", 0, coll.about ? h("p", 0, coll.about) : null, h("dl", 0, coll.fields.map(f => h("div", 0, h("dt", 0, label(f)), h("dd", 0, f.type === "ref" && byId(f.to, r[f.key]) ? h("button.link", { onclick: () => openRow(f.to, byId(f.to, r[f.key])) }, plain(c, f.key, r)) : show(c, f.key, r))))));
}
function tabs(list, st) {
  const box = h("div.tabbox"), bar = h("div.tabs", { role: "tablist" }, list.map(([t], n) => h("button", { role: "tab", onclick: () => go(n) }, t)));
  const go = n => { st.tab = n; [...bar.children].forEach((e, i) => e.setAttribute("aria-selected", String(i === n))); box.replaceChildren(list[n][1]()); };
  go(Math.min(st.tab || 0, list.length - 1)); return h("div", 0, bar, box);
}

let last = null;
function closeDrawer() { document.querySelectorAll(".shade,.drawer").forEach(e => e.remove()); if (last && last.isConnected) last.focus(); }
function openRow(c, r) {
  const back = document.activeElement; closeDrawer(); last = back;
  const coll = C[c], linked = Object.entries(C).flatMap(([k, x]) => x.fields.filter(f => f.type === "ref" && f.to === c).map(f => [k, D[k].filter(q => q[f.key] === r._id)])).filter(x => x[1].length);
  const x = h("button.second", { onclick: closeDrawer, "aria-label": "Close" }, "Close");
  const acts = (coll.actions || []).filter(a => match(r, a.when));
  document.body.append(h("div.shade", { onclick: closeDrawer }), h("aside.drawer" + (coll.panel === "wide" ? ".wide" : ""), { role: "dialog", "aria-modal": "true", "aria-label": plain(c, nameKey(c), r) },
    h("header", 0, h("div", 0, h("small", { style: "color:var(--soft)" }, coll.one || coll.label || c), h("h1", 0, plain(c, nameKey(c), r))), x),
    acts.length ? h("div.acts", 0, acts.map((a, i) => h(i ? "button.second" : "button.main", { onclick: () => act(c, r, a), "data-action": a.label, title: WHY[a.tag] }, a.label))) : null,
    about(c, r),
    linked.map(([k, rows]) => h("section", 0, h("h2", 0, `${C[k].label || k} (${rows.length})`), rows.slice(0, 6).map(q => rowButton(k, q))))));
  x.focus();
}
function act(c, r, a) {
  Object.assign(r, a.set || {});
  if (a.log) {
    const L = C[a.log], now = S.company.date + " 16:0" + Math.min(9, D[a.log].filter(q => q._new).length), n = { _id: a.log + "-new" + D[a.log].length, _new: true };
    L.fields.forEach(f => { n[f.key] = f.type === "name" ? `${a.label}: ${plain(c, nameKey(c), r)}` : f.type === "date" ? now : f.type === "ref" ? (f.to === c ? r._id : "") : f.type === "person" ? "You" : f.type === "id" ? "NEW-" + D[a.log].length : f.type === "choice" ? f.values[0] : f.type === "number" ? 0 : "-"; });
    D[a.log].unshift(n);
  }
  closeDrawer(); draw(); toast(a.done || `${a.label}: done`);
}
function toast(t) { document.querySelectorAll(".toast").forEach(e => e.remove()); const e = h("div.toast", { role: "status" }, t); document.body.append(e); setTimeout(() => e.remove(), 2600); }
function rowButton(c, r, keys, chipKey) {
  const chip = chipKey ? field(c, chipKey) : C[c].fields.find(f => f.type === "choice"), date = C[c].fields.find(f => f.type === "date");
  const sub = (keys || (date ? [date.key] : [])).map(k => plain(c, k, r)).join(" · ");
  return h("button.item", { onclick: () => openRow(c, r) }, h("span", 0, plain(c, nameKey(c), r), h("small", 0, sub)), chip ? show(c, chip.key, r) : null);
}

const ICONS = {                         // plain line icons, drawn here
  home: "M3 11 12 4l9 7M6 9v11h12V9", list: "M8 6h13M8 12h13M8 18h13M3 6h1M3 12h1M3 18h1", chart: "M5 20V11M12 20V4M19 20v-6", search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14M16 16l5 5",
  shield: "M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6z", alert: "M12 4 2 20h20zM12 10v5M12 17.5v.5", box: "M4 8l8-4 8 4v8l-8 4-8-4zM4 8l8 4 8-4M12 12v8", users: "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7M3 20c0-4 3-6 6-6s6 2 6 6M16 4.500a3.500 3.500 0 0 1 0 6.500M17 14c3 0 4 3 4 6",
  bolt: "M13 3 5 14h6l-1 7 8-11h-6z", flow: "M6 4a2 2 0 1 0 0 4 2 2 0 0 0 0-4M18 16a2 2 0 1 0 0 4 2 2 0 0 0 0-4M6 8v6a4 4 0 0 0 4 4h6", chat: "M4 5h16v11H9l-5 4z", plug: "M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4", clock: "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16M12 8v4l3 2", doc: "M6 3h8l4 4v14H6zM9 12h6M9 16h6", gear: "M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6M12 3v3M12 18v3M3 12h3M18 12h3M5.600 5.600l2 2M16.400 16.400l2 2M18.400 5.600l-2 2M7.600 16.400l-2 2",
  mail: "M3 6h18v12H3zM3 7l9 6 9-6", bell: "M6 17V11a6 6 0 0 1 12 0v6l2 1H4zM10 21h4", map: "M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2zM9 4v14M15 6v14", star: "M12 4l2.500 5 5.500.800-4 3.900 1 5.500-5-2.600-5 2.600 1-5.500-4-3.900 5.500-.800z" };
const GUESS = [["home", /home|overview|dashboard|today/], ["gear", /setting|admin|config/], ["plug", /integration|connect|extension/], ["users", /user|people|team|identit|account|customer|profile/], ["shield", /polic|protect|guard|defen|posture|compliance|rule/], ["alert", /alert|finding|issue|threat|risk|incident|exposure|vulnerab/], ["clock", /activity|audit|log|history|schedule|on-call|timeline/], ["doc", /report|doc|knowledge|catalog|post-mortem/], ["chart", /insight|analytic|metric|trend/], ["flow", /workflow|automation|flow|route|path|playbook/], ["chat", /ask|chat|assistant|agent|\bai\b/], ["mail", /mail|message|inbox|phish/], ["search", /search|explore|investigat|discover|hunt/], ["map", /map|graph/], ["list", /inventory|asset|list|task|request|item/]];
const guessIcon = t => (GUESS.find(g => g[1].test(t.toLowerCase())) || ["box"])[0];
const icon = n => s("svg", { viewBox: "0 0 24 24", width: 18, height: 18, "aria-hidden": "true", style: "fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round;flex:none" }, s("path", { d: ICONS[n] || ICONS.box }));
const LEVEL = { critical: "#c0362c", high: "#e0702b", medium: "#e0a82e", low: "#5b8def" };
const toneVar = t => TONES.includes(t) ? `var(--${t === "plain" ? "soft" : t})` : t;
const own = (c, k, v) => { const x = (field(c, k).colors || {})[v]; return x ? toneVar(x) : null; };
const hue = (k, i, c, by) => (c && own(c, by, k)) || LEVEL[String(k).toLowerCase()] || HUES[i % 8];

const ring = (v, c) => { const L = 2 * Math.PI * 18, n = Math.max(0, Math.min(100, v)), col = c ? toneVar(c) : `var(--${n >= 75 ? "good" : n >= 50 ? "warn" : "bad"})`; return s("svg", { viewBox: "0 0 44 44", width: 44, height: 44, class: "ring", role: "img", "aria-label": "Score " + v }, s("circle", { cx: 22, cy: 22, r: 18, style: "fill:none;stroke:var(--line);stroke-width:4" }), s("circle", { cx: 22, cy: 22, r: 18, transform: "rotate(-90 22 22)", "stroke-dasharray": `${L * n / 100} ${L}`, style: `fill:none;stroke:${col};stroke-width:4;stroke-linecap:round` }), s("text", { x: 22, y: 26, "text-anchor": "middle", style: "fill:var(--text);font-weight:600" }, String(v))); };

const spark = (v, t) => { const hi = Math.max(...v), lo = Math.min(...v); return s("svg", { viewBox: "0 0 120 30", class: "spark", preserveAspectRatio: "none", role: "img", "aria-label": "Trend: " + v.join(", ") }, s("polyline", { points: v.map((n, i) => `${120 * i / (v.length - 1)},${27 - 24 * (n - lo) / (hi - lo || 1)}`).join(" "), style: `fill:none;stroke:${t ? toneVar(t) : "var(--accent)"};stroke-width:2;vector-effect:non-scaling-stroke` })); };
function lines(b) {                      // several lines on one scale
  const [names, items] = series(b), N = items[0].values.length, m = Math.max(1, ...items.flatMap(q => q.values)), X = i => 34 + i * 496 / (N - 1), Y = n => 130 - 112 * n / m, col = (q, i) => q.color ? toneVar(q.color) : HUES[i % 8];
  const g = s("svg", { viewBox: "0 0 550 155", width: "100%", class: "trend", role: "img", "aria-label": (b.title || "Trend") + ": " + items.map(q => `${q.label} ${q.values.join(", ")}`).join("; ") });
  for (const v of [0, .5, 1]) g.append(s("line", { x1: 34, x2: 530, y1: Y(m * v), y2: Y(m * v), style: "stroke:var(--line)" }), s("text", { x: 28, y: Y(m * v) + 4, "text-anchor": "end" }, String(m < 4 ? +(m * v).toFixed(1) : Math.round(m * v))));
  items.forEach((q, i) => g.append(s("polyline", { points: q.values.map((n, j) => `${X(j)},${Y(n)}`).join(" "), style: `fill:none;stroke:${col(q, i)};stroke-width:2.5;stroke-linejoin:round;stroke-linecap:round` })));
  (names || []).forEach((n, i) => g.append(s("text", { x: X(i), y: 149, "text-anchor": i ? i === N - 1 ? "end" : "middle" : "start" }, String(n))));
  return h("div", 0, g, h("div.legend.under", 0, items.map((q, i) => h("span.key", 0, h("i", { style: `background:${col(q, i)}` }), q.label))));
}
function series(b) {                     // set values, or rows per week split by a choice
  let names = b.labels, items = b.items;
  if (!items) {
    const f = field(b.collection, b.by), k = b.date || C[b.collection].fields.find(q => q.type === "date").key, end = Date.parse(S.company.date), rows = pick(b.collection, b.where), week = r => 7 - Math.floor((end - Date.parse(r[k].slice(0, 10))) / 6048e5);
    items = tally(rows, b.by, b.collection).map(([v], i) => ({ label: v, color: hue(v, i, b.collection, b.by), values: Array.from({ length: 8 }, (_, w) => rows.filter(r => r[f.key] === v && week(r) === w).length) }));
    names = Array.from({ length: 8 }, (_, i) => new Date(end - (7 - i) * 6048e5).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" }));
  }
  return [names, items];
}
const B = {
  flow: b => h("div.flow", 0, b.items.map((i, n) => [n ? h("span.arrow", { "aria-hidden": "true" }, "\u203a") : null, h("div.stage", { style: i.tone ? `border-top-color:${toneVar(i.tone)}` : null }, i.icon ? icon(i.icon) : null, h("b", 0, i.value === undefined && i.collection ? pick(i.collection, i.where).length.toLocaleString("en-US") : String(i.value ?? "")), h("span", 0, i.label), (i.lines || []).map(t => h("small", 0, t)))])),
  tiles: b => {
    const grid = h("div.tiles" + (b.title ? ".in" : ""), 0, b.title ? null : spot(b.tag), b.items.map(i => {
      let n = i.value;
      if (n === undefined) { const rows = pick(i.collection, i.where); n = i.sum ? rows.reduce((a, r) => a + r[i.sum], 0) : i.percent ? Math.round(100 * rows.length / Math.max(1, D[i.collection].length)) + "%" : rows.length; }
      const big = h("b", { style: i.value_tone ? `color:${toneVar(i.value_tone)}` : null }, typeof n === "number" ? n.toLocaleString("en-US") : n), name = h("span", 0, i.label);
      const kids = [i.icon ? icon(i.icon) : null, S.theme.tile_label === "above" ? [name, big] : [big, name], i.note ? h("small", { style: i.tone ? `color:${toneVar(i.tone)}` : null }, i.note) : null, i.trend ? spark(i.trend, i.value_tone || i.tone) : null];
      return i.open ? h("button.tile", { onclick: () => { state[i.open] = { filters: { ...i.where } }; location.hash = "/" + i.open; } }, kids) : h("div.tile", 0, kids);
    }));
    return grid;
  },
  gauge: b => {
    const v = Math.max(0, Math.min(100, b.value)), L = Math.PI * 80, arc = (len, c) => s("path", { d: "M20,100 A80,80 0 0 1 180,100", "stroke-dasharray": `${len} ${L}`, style: `fill:none;stroke:${c};stroke-width:14;stroke-linecap:round` });
    return h("div.gauge", 0, s("svg", { viewBox: "0 0 200 118", role: "img", "aria-label": `${b.label || b.title || "Score"}: ${v}` }, arc(L, "var(--line)"), v ? arc(L * v / 100, b.color ? toneVar(b.color) : "var(--accent)") : "", s("text", { x: 100, y: 98, "text-anchor": "middle", style: "font-size:34px;font-weight:600;fill:var(--text)" }, v + (b.unit ?? "%"))), b.label ? h("div", 0, b.label) : null, b.note ? h("small", 0, b.note) : null);
  },
  meters: b => { const m = Math.max(1, ...b.items.map(i => i.max || i.value)); return h("div", 0, b.items.map(i => h("div.row", 0, h("span", 0, i.label), h("span.track", 0, h("i", { style: `width:${100 * i.value / (i.max || m)}%` + (i.color ? `;background:${toneVar(i.color)}` : "") })), h("span.v", 0, i.text || String(i.value))))); },
  steps: b => h("div.steps", 0, b.items.map((i, n) => h("details", { open: (i.open ?? (n === 0 && !!i.text)) ? "" : null }, h("summary", 0, h("i", { style: `background:${toneVar(i.tone || "good")}` }), h("span", 0, i.title), i.note ? h("small", 0, i.note) : null), i.text ? h("p", 0, i.text) : null, i.chips ? h("div.tags", 0, i.chips.map(t => h("span", 0, t))) : null, i.code ? h("pre", 0, i.code) : null))),
  detail: (b, st) => {
    const c = b.collection, rows = pick(c, b.where).slice(0, b.max || 12), right = h("div.pane"), left = h("div.picklist");
    const go = r => { st.row = r._id; [...left.children].forEach((e, n) => e.classList.toggle("on", rows[n] === r)); right.replaceChildren(h("h2", 0, plain(c, nameKey(c), r)), about(c, r)); };
    left.append(...rows.map(r => { const e = rowButton(c, r, b.show, b.chip); const k = h("button.item", { onclick: () => go(r) }, ...e.childNodes); return k; }));
    if (rows.length) go(rows.find(r => r._id === st.row) || rows[0]);
    return h("div.split", 0, left, right);
  },
  table: (b, st) => {
    const c = b.collection, cols = b.columns || C[c].fields.slice(0, 8).map(f => f.key), F = st.filters ||= {}, body = h("tbody"), count = h("span.n", { role: "status" });
    const fill = () => {
      let rows = pick(c, b.where).filter(r => match(r, Object.fromEntries(Object.entries(F).filter(x => x[1] !== ""))));
      const q = (st.q || "").toLowerCase().trim();
      if (q) rows = rows.filter(r => C[c].fields.some(f => plain(c, f.key, r).toLowerCase().includes(q)));
      if (st.sort) { const [k, d] = st.sort, v = field(c, k).type === "choice" ? r => field(c, k).values.indexOf(r[k]) : field(c, k).type === "number" ? r => r[k] : r => plain(c, k, r); rows = [...rows].sort((x, y) => (v(x) > v(y) ? 1 : v(x) < v(y) ? -1 : 0) * d); }
      count.textContent = `${rows.length} ${rows.length === 1 ? (C[c].one || "row").toLowerCase() : (C[c].label || "rows").toLowerCase()}`;
      const max = st.max || 25;
      body.replaceChildren(...rows.slice(0, max).map(r => h("tr", { tabindex: 0, onclick: () => openRow(c, r), onkeydown: e => { if (e.key === "Enter") openRow(c, r); } }, cols.map(k => h("td", 0, show(c, k, r))))));
      if (!rows.length) body.append(h("tr", 0, h("td.empty", { colspan: cols.length }, "Nothing matches. Clear the search or a filter.")));
      if (rows.length > max) body.append(h("tr", 0, h("td", { colspan: cols.length }, h("button.link", { onclick: e => { e.stopPropagation(); st.max = max + 50; fill(); } }, `Show more (${rows.length - max} left)`))));
    };
    const filters = b.filters || cols.filter(k => field(c, k).type === "choice").slice(0, 3);
    Object.keys(F).forEach(k => { if (!filters.includes(k) && C[c].fields.some(f => f.key === k)) filters.push(k); });
    const head = cols.map(k => { const th = h("th", { "aria-sort": "none" }, h("button", { onclick: () => { st.sort = [k, st.sort && st.sort[0] === k ? -st.sort[1] : 1]; head.forEach(x => x.setAttribute("aria-sort", "none")); th.setAttribute("aria-sort", st.sort[1] > 0 ? "ascending" : "descending"); fill(); } }, label(field(c, k)))); return th; });
    const many = k => Array.isArray(F[k]) ? F[k].join(" or ") : null;
    const el = h("div", 0, h("div.bar", 0, h("input", { type: "search", placeholder: "Search " + (C[c].label || c).toLowerCase(), "aria-label": "Search " + (C[c].label || c), value: st.q || "", oninput: e => { st.q = e.target.value; fill(); } }),
      filters.map(k => S.theme.filter_style === "pills" && field(c, k).values && !many(k) ? h("div.pills", { role: "group", "aria-label": label(field(c, k)) }, ["", ...field(c, k).values].map(v => h("button", { type: "button", "aria-pressed": String((F[k] || "") === v), onclick: e => { F[k] = v; [...e.target.parentNode.children].forEach(q => q.setAttribute("aria-pressed", String(q === e.target))); fill(); } }, v || (filters.length > 1 ? label(field(c, k)) + ": all" : "All")))) : h("select", { "aria-label": label(field(c, k)), "data-filter": k, onchange: e => { F[k] = e.target.value; fill(); } }, h("option", { value: "" }, label(field(c, k)) + ": all"), many(k) ? h("option", { value: many(k), selected: "" }, many(k)) : null,
        (field(c, k).values || [...new Set(D[c].map(r => r[k]))]).map(v => h("option", { value: v, selected: F[k] === v ? "" : null }, v)))), count),
      h("div.wrap", 0, h("table", 0, h("thead", 0, h("tr", 0, head)), body)));
    fill(); return el;
  },
  bars: b => {
    const c = b.collection, f = field(c, b.by), all = pick(c, b.where);
    let t = b.rate ? tally(all, b.by, c).filter(x => x[1]).map(([k, n]) => [k, Math.round(100 * all.filter(r => r[b.by] === k && match(r, b.rate)).length / n)]) : tally(all, b.by, c);
    if (b.sort) t.sort((x, y) => y[1] - x[1]);
    t = t.slice(0, b.max || 12); const m = b.rate ? 100 : Math.max(1, ...t.map(x => x[1]));
    return h("div", 0, t.map(([k, n], i) => h("div.row", 0, h("span", 0, f.type === "ref" ? plain(c, b.by, { [b.by]: k }) : k), h("span.track", 0, h("i", { style: `width:${100 * n / m}%;background:${own(c, b.by, k) || (b.many_colors ? HUES[i % 8] : "var(--accent)")}` })), h("span.v", 0, n + (b.rate ? "%" : "")))));
  },
  donut: b => {
    const t = b.items ? b.items.map(i => [i.label, i.value]) : tally(pick(b.collection, b.where), b.by, b.collection).filter(x => x[1]), paint = (k, i) => b.items && b.items[i].color ? toneVar(b.items[i].color) : b.items ? HUES[i % 8] : hue(k, i, b.collection, b.by), sum = t.reduce((a, x) => a + x[1], 0), R = 52, L = 2 * Math.PI * R; let at = 0;
    const g = s("svg", { width: 140, height: 140, viewBox: "0 0 140 140", role: "img", "aria-label": t.map(x => x.join(": ")).join(", ") });
    t.forEach(([k, n], i) => { g.append(s("circle", { cx: 70, cy: 70, r: R, fill: "none", "stroke-width": 18, "stroke-dasharray": `${L * n / sum} ${L}`, "stroke-dashoffset": -L * at / sum, transform: "rotate(-90 70 70)", style: `stroke:${paint(k, i)}` })); at += n; });
    g.append(s("text", { x: 70, y: 77, "text-anchor": "middle", style: "font-size:22px;font-weight:700;fill:var(--text)" }, b.center ?? String(sum)), b.center_note ? s("text", { x: 70, y: 92, "text-anchor": "middle", style: "font-size:10px;fill:var(--soft)" }, b.center_note) : "");
    return h("div.donut", 0, g, h("div", 0, t.map(([k, n], i) => h("div.key", 0, h("i", { style: `background:${paint(k, i)}` }), `${k}: ${n}`))));
  },
  trend: b => {
    if (b.items || b.by) return lines(b);
    let v = b.values, names = b.labels;
    if (!v) {
      const k = b.date || C[b.collection].fields.find(f => f.type === "date").key, end = Date.parse(S.company.date); v = Array(8).fill(0);
      pick(b.collection, b.where).forEach(r => { const w = Math.floor((end - Date.parse(r[k].slice(0, 10))) / 6048e5); if (w >= 0 && w < 8) v[7 - w]++; });
      names = v.map((_, i) => new Date(end - (7 - i) * 6048e5).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" }));
    }
    const N = v.length, hi = Math.max(...v), lo = Math.min(...v), base = b.values && lo > 0 && (hi - lo) < hi / 2 ? Math.max(0, lo - (hi - lo || 1)) : 0, dots = N <= 8, col = b.color ? toneVar(b.color) : "var(--accent)";  // a score that moves a little still shows its movement
    const m = Math.max(1, hi) - base, X = i => 30 + i * 490 / Math.max(1, N - 1), Y = n => 130 - 105 * (n - base) / m, p = v.map((n, i) => `${X(i)},${Y(n)}`).join(" ");
    const g = s("svg", { viewBox: "0 0 550 155", width: "100%", class: "trend", role: "img", "aria-label": (b.title || "Trend") + ": " + v.join(", ") }, s("polygon", { points: `30,130 ${p} ${X(N - 1)},130`, style: `fill:${col};opacity:.1` }), s("polyline", { points: p, style: `fill:none;stroke:${col};stroke-width:2.5` }));
    v.forEach((n, i) => g.append(dots || i === N - 1 ? s("circle", { cx: X(i), cy: Y(n), r: 3.5, style: `fill:${col}` }) : "", dots || i === N - 1 ? s("text", { x: X(i), y: Y(n) - 9, "text-anchor": "middle" }, String(n)) : "", s("text", { x: X(i), y: 149, "text-anchor": "middle" }, String((names || [])[i] ?? ""))));
    return g;
  },
  stacked: b => {                        // columns over time, split by kind
    const [names, items] = series(b);
    const N = items[0].values.length, sums = Array.from({ length: N }, (_, i) => items.reduce((a, q) => a + (q.values[i] || 0), 0)), m = Math.max(1, ...sums), W = 700 / N, col = (q, i) => q.color ? toneVar(q.color) : HUES[i % 8];
    const g = s("svg", { viewBox: "0 0 740 215", width: "100%", class: "trend tall", role: "img", "aria-label": `${b.title || "Over time"}: ${sums.join(", ")}` });
    for (const t of [0, .5, 1]) g.append(s("line", { x1: 34, x2: 736, y1: 185 - 165 * t, y2: 185 - 165 * t, style: "stroke:var(--line)" }), s("text", { x: 28, y: 189 - 165 * t, "text-anchor": "end" }, String(Math.round(m * t))));
    sums.forEach((_, i) => { let y = 185; items.forEach((q, n) => { const H = 165 * (q.values[i] || 0) / m; y -= H; if (H) g.append(s("rect", { x: 36 + W * (i + .16), y, width: W * .68, height: H, style: `fill:${col(q, n)}` })); }); g.append(s("text", { x: 36 + W * (i + .5), y: 206, "text-anchor": "middle" }, String((names || [])[i] ?? ""))); });
    return h("div", 0, h("div.legend", 0, items.map((q, i) => h("span.key", 0, h("i", { style: `background:${col(q, i)}` }), q.label))), g);
  },
  heatmap: b => {                        // a row per kind, a column per place, the color says how much
    const top = Math.max(1, ...b.items.flatMap(i => i.values)), levels = [...(b.levels || [])].sort((x, y) => x.from - y.from), nums = b.items.some(i => i.value !== undefined);
    const paint = v => { if (v === null) return ""; if (!levels.length) return `background:color-mix(in srgb,var(--accent) ${Math.round(8 + 92 * Math.max(0, v) / top)}%,var(--card))`; const l = levels.filter(x => v >= x.from).pop(); return l ? `background:${toneVar(l.color)}` : ""; };
    let group; const row = i => { const head = i.group && i.group !== group ? h("tr.kind", 0, h("th", { colspan: b.columns.length + 1 + nums }, i.group)) : null; group = i.group; return [head, h("tr", 0, h("th", { scope: "row" }, i.label), nums ? h("td.num", 0, typeof i.value === "number" ? i.value.toLocaleString("en-US") : i.value ?? "") : null, i.values.map((v, n) => h("td", 0, h("i", { style: paint(v), role: "img", title: `${b.columns[n]}: ${v === null ? "none" : v + (b.unit || "")}`, "aria-label": `${b.columns[n]}: ${v === null ? "none" : v + (b.unit || "")}` }))))]; };
    return h("div", 0, levels.length ? h("div.legend", 0, levels.map(l => h("span.key", 0, h("i", { style: `background:${toneVar(l.color)}` }), l.label ?? l.from + (b.unit || "") + " and up"))) : null,
      h("div.wrap", 0, h("table.heat", 0, h("colgroup", 0, h("col", { style: "width:36%" }), nums ? h("col", { style: "width:72px" }) : null, b.columns.map(() => h("col"))), h("tbody", 0, b.items.map(row)), h("tfoot", 0, h("tr", 0, h("td"), nums ? h("td") : null, b.columns.map(t => h("td", { title: t }, t)))))));
  },
  lanes: b => {                          // a rota or a plan: one lane per line, bars across the columns
    const N = b.columns.length;
    return h("div.lanes", 0, h("div.lane.heads", 0, h("b"), h("div", { style: `--n:${N}` }, b.columns.map(t => h("span", 0, t)))), b.items.map((r, i) => h("div.lane", 0, h("b", 0, r.label), h("div", { style: `--n:${N}` }, (r.items || []).map(q => { const c = toneVar(q.color || r.color || HUES[i % 8]); return h("i", { title: q.label, style: `left:${100 * q.from / N}%;width:${100 * (q.to - q.from) / N}%;background:color-mix(in srgb,${c} 22%,var(--card));border-color:${c}` }, q.label); }), b.now !== undefined ? h("em", { style: `left:${100 * b.now / N}%` }) : null))));
  },
  record: b => {                         // one row as a full page, its fields in a side panel
    const c = b.collection, coll = C[c], r = pick(c, b.where)[0]; if (!r) return h("div.empty", 0, "Nothing here right now.");
    const parts = (coll.sections || []).filter(x => match(r, x.when)), acts = (coll.actions || []).filter(a => match(r, a.when));
    return h("div.record", 0, h("div", 0, h("h1", 0, plain(c, nameKey(c), r)), acts.length ? h("div.acts", 0, acts.map(a => h("button.second", { onclick: () => act(c, r, a) }, a.label))) : null, parts.length ? tabs(parts.map(x => [x.title, () => section(c, r, x)]), {}) : null), h("div.pane", 0, h("h2", 0, b.side || "Properties"), facts(c, r)));
  },
  list: b => { const r = pick(b.collection, b.where).slice(0, b.max || 6); return h("div", 0, r.length ? r.map(x => rowButton(b.collection, x, b.show, b.chip)) : h("div.empty", 0, "Nothing here right now.")); },
  timeline: b => B.list({ ...b, max: b.max || 14 }),
  cards: b => h("div.cards", 0, pick(b.collection, b.where).map(r => { const c = b.chip ? field(b.collection, b.chip) : C[b.collection].fields.find(f => f.type === "choice" && !(b.show || []).includes(f.key)); return h("button", { onclick: () => openRow(b.collection, r) }, b.score ? ring(r[b.score], b.score_color) : null, h("b", 0, plain(b.collection, nameKey(b.collection), r)), h("small", 0, (b.show || []).map(k => plain(b.collection, k, r)).join(" · ")), c ? show(b.collection, c.key, r) : null); })),
  board: b => h("div.board", 0, tally(pick(b.collection, b.where), b.by, b.collection).filter(([k, n]) => n || !(b.where || {})[b.by] || match({ [b.by]: k }, { [b.by]: b.where[b.by] })).map(([k, n]) => h("section", 0, h("h2", 0, `${k} (${n})`), pick(b.collection, { ...b.where, [b.by]: k }).slice(0, 5).map(r => h("button", { onclick: () => openRow(b.collection, r) }, plain(b.collection, nameKey(b.collection), r), h("small", 0, (b.show || []).map(q => plain(b.collection, q, r)).join(" · ")))), n > 5 ? h("small", 0, `${n - 5} more`) : null))),
  graph: b => {
    const c = b.collection, f = field(c, b.link), left = pick(c, b.where).slice(0, 12), right = [...new Set(left.map(r => r[b.link]))].map(i => byId(f.to, i)).filter(Boolean), H = Math.max(left.length, right.length) * 34 + 20;
    const g = s("svg", { viewBox: `0 0 760 ${H}`, width: "100%", role: "group", "aria-label": "Map" }), y = (i, n) => H * (i + .5) / n;
    left.forEach((r, i) => { const j = right.findIndex(q => q._id === r[b.link]); if (j >= 0) g.append(s("path", { d: `M250,${y(i, left.length)} C380,${y(i, left.length)} 380,${y(j, right.length)} 510,${y(j, right.length)}`, style: "fill:none;stroke:var(--accent);opacity:.35;stroke-width:1.5" })); });
    const node = (cc, r, x, yy, a) => { const n = s("g", { tabindex: 0, role: "button", style: "cursor:pointer" }, s("circle", { cx: x, cy: yy, r: 6, style: "fill:var(--accent)" }), s("text", { x: x + (a === "end" ? -12 : 12), y: yy + 4, "text-anchor": a, style: "fill:var(--text);font-size:12px" }, plain(cc, nameKey(cc), r).slice(0, 34))); n.addEventListener("click", () => openRow(cc, r)); n.addEventListener("keydown", e => { if (e.key === "Enter") openRow(cc, r); }); return n; };
    left.forEach((r, i) => g.append(node(c, r, 250, y(i, left.length), "end"))); right.forEach((r, i) => g.append(node(f.to, r, 510, y(i, right.length), "start")));
    return g;
  },
  ask: b => {
    const out = h("div", { "aria-live": "polite" }), box = h("input", { placeholder: b.placeholder || "Ask a question", "aria-label": "Ask a question" });
    const words = t => new Set(t.toLowerCase().match(/[a-z]{4,}/g) || []);
    const go = t => {
      if (!t.trim()) return; const w = words(t); let best = null, score = 0;
      b.questions.forEach(q => { const n = [...words(q.q)].filter(x => w.has(x)).length; if (n > score) { best = q; score = n; } });
      if (!best) return out.replaceChildren(h("div.answer", 0, "This example only answers the questions listed above."));
      const rows = pick(best.collection, best.where);
      out.replaceChildren(h("div.answer", 0, h("p", 0, h("b", 0, best.q)), h("p", 0, best.a.replace("{n}", rows.length)), rows.slice(0, 5).map(r => rowButton(best.collection, r))));
    };
    return h("div.ask", 0, h("form", { onsubmit: e => { e.preventDefault(); go(box.value); } }, box, h("button.main", 0, "Ask")), h("div.qs", 0, b.questions.map(q => h("button", { onclick: () => { box.value = q.q; go(q.q); } }, q.q))), out);
  },
  settings: (b, st) => h("div", 0, b.items.map((i, n) => { const on = (st.on ||= {})[n] ?? !!i.on, w = h("button.switch", { role: "switch", "aria-checked": String(on), "aria-label": i.label, onclick: () => { st.on[n] = w.getAttribute("aria-checked") !== "true"; w.setAttribute("aria-checked", String(st.on[n])); } }); return h("div.set", 0, h("div", 0, i.label, h("small", 0, i.help || "")), w); })),
  text: b => b.code ? h("pre", 0, b.code) : h("p", { style: "margin:0;max-width:75ch" }, b.text || "")
};

function proofPage() {
  const n = t => S.table.filter(r => r.tag === t).length;
  return [h("div.top", 0, h("h1", 0, "Where each part comes from")), h("p.sub", 0, `${n("seen")} seen in public pictures or videos, ${n("described")} described in public text, ${n("guessed")} guessed from a general layout.`),
    h("section.card", 0, h("div.wrap", 0, h("table.proof", 0, h("thead", 0, h("tr", 0, ["Part", "Name", "Tag", "Source"].map(t => h("th", 0, t)))), h("tbody", 0, S.table.map(r => h("tr", 0, h("td", 0, r.kind), h("td", 0, r.name), h("td", 0, tag(r.tag)), h("td", 0, r.proof.length ? r.proof.map(p => h("div", 0, p.url + (p.time ? ` at ${p.time}` : "") + (p.quote ? `: "${p.quote}"` : ""))) : "Starting layout")))))))];
}
function grid(blocks, st) {              // the first table takes the filters a tile sends; every other block keeps its own
  const first = blocks.findIndex(b => b.type === "table" || (b.blocks || []).some(q => q.type === "table"));
  return h("div.grid", 0, blocks.map((b, i) => { const w = b.width ? "." + b.width : "", own = i === first ? st : (st["b" + i] ||= {});
    if (b.type === "column") { const g = grid(b.blocks, own); g.className = "card bare column grid" + (b.width ? " " + b.width : ""); return g; }
    return b.type === "tiles" && !b.title ? h("div.card.bare" + w, 0, B.tiles(b)) : h("section.card" + (b.plain ? ".flat" : "") + w, { "data-block": b.type }, h("header", 0, h("h2", 0, b.title || ""), spot(b.tag)), B[b.type](b, own)); }));
}
const home = S.home || S.nav[0].items[0];
const family = i => { let top = i; for (const g of S.nav) for (const j of g.items) { if (!S.screens.find(z => z.id === j).sub) top = j; if (j === i) return top; } return i; };
function draw() {
  const id = decodeURIComponent(location.hash.slice(2)) || home, proof = id === "sources", x = S.screens.find(q => q.id === id) || S.screens.find(q => q.id === home);
  const menu = h("nav.menu", { "aria-label": "Main" }, h("div.brand", 0, S.company.name, h("small", 0, S.company.tenant || "Example workspace")), S.nav.map(g => [g.group ? h("div.group", 0, g.group) : null, g.items.map(i => { const q = S.screens.find(z => z.id === i); return h("a", { href: "#/" + i, title: S.theme.menu_style === "icons" ? q.menu || q.title : null, class: [!proof && i === x.id && "on", q.sub && "sub", q.sub && family(i) === family(x.id) && "near"].filter(Boolean).join(" ") || null, "aria-current": !proof && i === x.id ? "page" : null }, q.icon || S.theme.menu_style === "icons" ? icon(q.icon || guessIcon(q.menu || q.title)) : null, h("span", 0, q.menu || q.title), h("span.dot." + q.menu_tag, { title: "Menu item: " + MARK[q.menu_tag].toLowerCase() })); })]));
  const st = state[x.id] ||= {};
  const main = h("main", { id: "main" }, proof ? proofPage() : [h("div.top", 0, h("h1", 0, x.title), tag(x.tag), x.button ? h("button.main.push" + (x.button.style === "outline" ? ".outline" : ""), { onclick: () => x.button.collection ? addRow(x.button) : toast(x.button.done || x.button.label + ": done"), title: WHY[x.button.tag] }, x.button.label) : null), x.about ? h("p.sub", 0, x.about) : h("p.sub"), x.tabs ? tabs(x.tabs.map((t, n) => [t.title, () => grid(t.blocks, st["t" + n] ||= {})]), st) : grid(x.blocks, st)]);
  document.getElementById("app").replaceChildren(menu, main);
  document.title = (proof ? "Sources" : x.title) + " · " + S.company.name + " (unofficial example)";
}
document.body.prepend(h("div.banner", { role: "note" }, h("span", 0, `Unofficial example of ${S.company.name}, built from public pages. Made-up data. Not affiliated.`), h("button", { onclick: () => { location.hash = "/sources"; } }, "Sources")));
addEventListener("hashchange", () => { closeDrawer(); draw(); scrollTo(0, 0); });
addEventListener("keydown", e => { if (e.key === "Escape") closeDrawer(); });
draw();
