"""Self-contained glass HTML report: routes on an inline SVG plane, per-route timelines, tables.

No external fonts, scripts, images or map tiles. Coordinates are projected
lat/lon (equirectangular), so the picture is a sketch, not a map.
"""

from __future__ import annotations

import html
import json

from .geo import project
from .loader import fmt_time
from .output import plan_to_dict
from .plan import REASONS, Plan

PALETTE = ["#e2583a", "#2f7fbf", "#1f9a72", "#b07a12", "#8a4fbf", "#c23b7a", "#3a8f9a", "#6b7a2a",
           "#d0742c", "#5163c4"]
MAP_W, MAP_H, PAD = 1000, 620, 40


def _report_data(plan: Plan) -> dict:
    inst = plan.instance
    nodes = list(range(len(inst.depots) + len(inst.stops)))
    xy = project([inst.latlon(n) for n in nodes])
    xs, ys = [p[0] for p in xy], [p[1] for p in xy]
    span_x, span_y = (max(xs) - min(xs)) or 1.0, (max(ys) - min(ys)) or 1.0
    scale = min((MAP_W - 2 * PAD) / span_x, (MAP_H - 2 * PAD) / span_y)
    ox = (MAP_W - span_x * scale) / 2 - min(xs) * scale
    oy = (MAP_H - span_y * scale) / 2 + max(ys) * scale
    d = plan_to_dict(plan)
    pts = {inst.node_ids[n]: [round(ox + xy[n][0] * scale, 1), round(oy - xy[n][1] * scale, 1)] for n in nodes}
    km_bar = 5 if span_x > 8 else 1
    d["map"] = {"w": MAP_W, "h": MAP_H, "points": pts, "kmbar": km_bar, "kmbar_px": round(km_bar * scale, 1)}
    d["depots"] = [{"id": x.id, "name": x.name} for x in inst.depots]
    d["stops"] = {s.id: {"name": s.name, "demand": s.demand, "service": s.service, "required": s.required,
                         "windows": [f"{fmt_time(a)}-{fmt_time(b)}" for a, b in s.windows] or ["any time"]}
                  for s in inst.stops}
    d["vehicles"] = {v.id: {"capacity": v.capacity, "shift": f"{fmt_time(v.shift_start)}-{fmt_time(v.shift_end)}",
                            "break": (f"{v.break_rule.duration:g} min starting {fmt_time(v.break_rule.earliest)}-"
                                      f"{fmt_time(v.break_rule.latest)}") if v.break_rule else "none"}
                     for v in inst.vehicles}
    d["colors"] = {r["vehicle"]: PALETTE[i % len(PALETTE)] for i, r in enumerate(d["routes"])}
    d["reasons"] = REASONS
    d["fleet"] = len(inst.vehicles)
    d["n_stops"] = len(inst.stops)
    return d


def render_html(plan: Plan, title: str | None = None) -> str:
    data = json.dumps(_report_data(plan), separators=(",", ":")).replace("</", "<\\/")
    t = html.escape(title or f"Route plan {plan.instance.name}")
    return TEMPLATE.replace("__TITLE__", t).replace("__DATA__", data)


TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
:root {
  --wall: #cdb9a3; --wall-2: #e9ddcf; --wood: #6b4a33; --wood-2: #8a6447; --floor: #b89a80; --glow: #fff6e6; --leaf: #6f7f52; --sofa-1: #4a3a30; --sofa-2: #2c221c; --cork: #c79b6a;
  --ink: #2a2019; --ink-2: rgba(42, 32, 25, .66); --ink-3: rgba(42, 32, 25, .4);
  --glass: rgba(255, 250, 244, .20); --glass-edge: rgba(255, 255, 255, .55); --card: rgba(255, 252, 248, .52); --card-hi: rgba(255, 255, 255, .78); --solidcard: rgba(255, 252, 248, .86);
  --shadow: rgba(70, 40, 20, .22); --plane: rgba(255, 252, 248, .62); --grid: rgba(42, 32, 25, .08);
  --me: #e2583a; --good: #1f9a72; --good-bg: rgba(31, 154, 114, .14); --bad: #c8452c; --bad-bg: rgba(226, 88, 58, .14); --warn: #a8670f; --warn-bg: rgba(200, 130, 20, .15);
  --solid: #2a2019; --solid-fg: #fbf5ee; --orb-hi: #fff; --orb-lo: #3f6532;
  --f-ui: "Segoe UI", system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif; --f-num: ui-monospace, "Cascadia Mono", "SF Mono", Consolas, monospace;
  --r-lg: 28px; --r-md: 18px; --r-pill: 999px;
}
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --wall: #2a1f19; --wall-2: #3b2c22; --wood: #1d140e; --wood-2: #33241a; --floor: #241a14; --glow: #ffb867; --leaf: #2f3a24; --cork: #4a3626;
  --ink: #f6ece2; --ink-2: rgba(246, 236, 226, .7); --ink-3: rgba(246, 236, 226, .4);
  --glass: rgba(34, 24, 18, .32); --glass-edge: rgba(255, 255, 255, .14); --card: rgba(48, 36, 28, .55); --card-hi: rgba(70, 54, 42, .75); --solidcard: rgba(40, 30, 23, .9);
  --shadow: rgba(0, 0, 0, .45); --plane: rgba(30, 22, 17, .7); --grid: rgba(246, 236, 226, .07);
  --me: #ff7a55; --good: #4fd1a1; --good-bg: rgba(79, 209, 161, .14); --bad: #ff8a6a; --bad-bg: rgba(255, 122, 85, .16); --warn: #f0b45a; --warn-bg: rgba(240, 180, 90, .15);
  --solid: #f6ece2; --solid-fg: #2a2019; color-scheme: dark } }
:root[data-theme="dark"] {
  --wall: #2a1f19; --wall-2: #3b2c22; --wood: #1d140e; --wood-2: #33241a; --floor: #241a14; --glow: #ffb867; --leaf: #2f3a24; --cork: #4a3626;
  --ink: #f6ece2; --ink-2: rgba(246, 236, 226, .7); --ink-3: rgba(246, 236, 226, .4);
  --glass: rgba(34, 24, 18, .32); --glass-edge: rgba(255, 255, 255, .14); --card: rgba(48, 36, 28, .55); --card-hi: rgba(70, 54, 42, .75); --solidcard: rgba(40, 30, 23, .9);
  --shadow: rgba(0, 0, 0, .45); --plane: rgba(30, 22, 17, .7); --grid: rgba(246, 236, 226, .07);
  --me: #ff7a55; --good: #4fd1a1; --good-bg: rgba(79, 209, 161, .14); --bad: #ff8a6a; --bad-bg: rgba(255, 122, 85, .16); --warn: #f0b45a; --warn-bg: rgba(240, 180, 90, .15);
  --solid: #f6ece2; --solid-fg: #2a2019; color-scheme: dark }
* { box-sizing: border-box }
html, body { min-height: 100%; margin: 0 }
body { background: var(--wall); color: var(--ink); font-family: var(--f-ui); font-size: 14px; line-height: 1.5; -webkit-font-smoothing: antialiased }
.num { font-family: var(--f-num); font-variant-numeric: tabular-nums; letter-spacing: -.02em }
.room { position: fixed; inset: 0; z-index: 0; overflow: hidden;
  background: radial-gradient(60% 50% at 78% 18%, var(--glow), transparent 70%), linear-gradient(180deg, var(--wall-2) 0%, var(--wall) 62%, var(--floor) 62.2%, var(--floor) 100%) }
.room i { position: absolute; display: block }
.room .panel { left: 0; top: 0; width: 13%; height: 70%; background: repeating-linear-gradient(90deg, var(--wood) 0 18px, var(--wood-2) 18px 22px) }
.room .board { right: 7%; top: 9%; width: 28%; height: 38%; border-radius: 6px; border: 10px solid var(--wood);
  background: radial-gradient(circle at 22% 30%, var(--me) 0 5px, transparent 6px), radial-gradient(circle at 70% 62%, var(--good) 0 5px, transparent 6px),
  radial-gradient(circle at 48% 78%, var(--warn) 0 5px, transparent 6px), linear-gradient(28deg, transparent 47%, var(--me) 47.5% 49%, transparent 49.5%),
  repeating-linear-gradient(0deg, transparent 0 22px, rgba(0,0,0,.06) 22px 23px), repeating-linear-gradient(90deg, transparent 0 22px, rgba(0,0,0,.06) 22px 23px), var(--cork) }
.room .sofa { left: -4%; bottom: 8%; width: 34%; height: 22%; border-radius: 40px 40px 12px 12px; background: linear-gradient(180deg, var(--sofa-1), var(--sofa-2)) }
.room .lamp { left: 26%; top: 18%; width: 160px; height: 160px; border-radius: 50%; background: radial-gradient(circle, var(--glow) 0%, transparent 65%) }
.room .plant { right: 2%; bottom: 14%; width: 120px; height: 240px; border-radius: 60px 60px 20px 20px; background: radial-gradient(ellipse at 50% 30%, var(--leaf), transparent 70%) }
.room .table { left: 40%; bottom: 4%; width: 26%; height: 9%; border-radius: 50%; background: radial-gradient(ellipse, var(--wood-2), var(--wood) 70%, transparent 72%) }
.glass { background: var(--glass); -webkit-backdrop-filter: blur(26px) saturate(150%); backdrop-filter: blur(26px) saturate(150%);
  border: 1px solid var(--glass-edge); box-shadow: inset 0 1px 0 var(--glass-edge), 0 24px 60px -20px var(--shadow) }
.card { background: var(--card); border: 1px solid var(--glass-edge); border-radius: var(--r-md); box-shadow: inset 0 1px 0 var(--glass-edge); transition: transform .25s cubic-bezier(.2,.8,.2,1), background .25s }
.card.lift:hover { transform: translateY(-4px); background: var(--card-hi) }
.card.solid-read { background: var(--solidcard) }
.app { position: relative; z-index: 1; max-width: 1180px; margin: 0 auto; display: flex; flex-direction: column; gap: 14px; padding: 18px 16px 110px }
.bar { display: flex; align-items: center; gap: 12px; padding: 7px 8px; border-radius: var(--r-pill) }
.who { display: flex; align-items: center; gap: 10px; font-weight: 600; font-size: 13px; white-space: nowrap }
.who b { width: 30px; height: 30px; border-radius: 50%; display: grid; place-items: center; background: var(--solid); color: var(--solid-fg); font-size: 11px; letter-spacing: .04em }
.mid { flex: 1; min-width: 0; display: flex; align-items: center; gap: 8px; max-width: 440px; margin: 0 auto; padding: 7px 14px; border-radius: var(--r-pill); background: var(--card); font-size: 13px; color: var(--ink-2); overflow: hidden; white-space: nowrap; text-overflow: ellipsis }
.mid .orb { flex: none; width: 14px; height: 14px; border-radius: 50%; background: radial-gradient(circle at 35% 35%, var(--orb-hi), var(--me) 55%, var(--orb-lo)) }
.chip { font-size: 12px; padding: 6px 12px; border-radius: var(--r-pill); background: var(--card); white-space: nowrap; color: var(--ink-2) }
.theme { font: inherit; font-size: 12px; border: 0; cursor: pointer; padding: 6px 12px; border-radius: var(--r-pill); background: var(--solid); color: var(--solid-fg); white-space: nowrap }
.stage { border-radius: var(--r-lg); padding: clamp(16px, 3vw, 30px); min-height: 60vh }
.head { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 12px; margin-bottom: 18px }
h1 { margin: 0; font-size: clamp(24px, 3.4vw, 32px); font-weight: 600; letter-spacing: -.025em }
.sub { margin: 4px 0 0; color: var(--ink-2); max-width: 70ch }
.tag { font-family: var(--f-num); font-size: 11px; padding: 7px 12px; border-radius: var(--r-pill); background: var(--solid); color: var(--solid-fg); white-space: nowrap }
.view { animation: unfrost .45s cubic-bezier(.2,.8,.2,1) both; display: flex; flex-direction: column; gap: 14px }
@keyframes unfrost { from { filter: blur(14px); opacity: .25; transform: scale(.985) } to { filter: none; opacity: 1; transform: none } }
.tiles { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px }
.tile { padding: 16px 18px; display: flex; flex-direction: column; gap: 6px; min-width: 0 }
.tile .lbl { font-size: 12px; color: var(--ink-2); display: flex; align-items: center; gap: 6px }
.tile .big { font-size: 30px; font-weight: 500 }
.tile .big small { font-size: 16px; opacity: .5 }
.tile.solid { background: var(--solid); color: var(--solid-fg); border-color: transparent }
.tile.solid .lbl, .tile.solid .note { color: inherit; opacity: .75 }
.note { font-size: 12px; color: var(--ink-2) }
.pill { display: inline-flex; align-items: center; gap: 4px; font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: var(--r-pill); width: fit-content; white-space: nowrap }
.pill.good { background: var(--good-bg); color: var(--good) } .pill.bad { background: var(--bad-bg); color: var(--bad) }
.pill.warn { background: var(--warn-bg); color: var(--warn) } .pill.flat { background: var(--card); color: var(--ink-2) }
.grid2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 320px), 1fr)); gap: 14px }
.grid2.wide { grid-template-columns: repeat(auto-fit, minmax(min(100%, 500px), 1fr)) }
.mapgrid { display: grid; grid-template-columns: minmax(0, 1fr) 260px; gap: 14px }
.panel-card { padding: 18px 20px; min-width: 0 }
.panel-card h2 { margin: 0 0 8px; font-size: 15px; font-weight: 600; display: flex; align-items: center; gap: 6px; flex-wrap: wrap }
.panel-card p { margin: 0 0 10px; max-width: 70ch } .panel-card p:last-child { margin-bottom: 0 }
.plane { width: 100%; height: auto; display: block; border-radius: 14px; background: var(--plane) }
.plane .gl { stroke: var(--grid); stroke-width: 1 }
.plane .rt { fill: none; stroke-width: 3.2; stroke-linejoin: round; stroke-linecap: round; opacity: .9 }
.plane .rt.dim { opacity: .14 }
.plane .st { stroke: var(--solidcard); stroke-width: 2 }
.plane .dp { fill: var(--solid); stroke: var(--solidcard); stroke-width: 2 }
.plane .un { stroke: var(--bad); stroke-width: 3; stroke-linecap: round }
.plane text { font: 11px var(--f-num); fill: var(--ink-2) }
.plane .lbl { font: 600 12px var(--f-ui); fill: var(--ink) }
.rlist { display: flex; flex-direction: column; gap: 6px; margin: 0; padding: 0; list-style: none }
.rlist button { width: 100%; text-align: left; font: inherit; color: inherit; border: 1px solid var(--glass-edge); background: var(--card); border-radius: 12px; padding: 8px 10px; cursor: pointer; display: grid; grid-template-columns: 12px 1fr auto; gap: 8px; align-items: center }
.rlist button[aria-pressed="true"] { background: var(--card-hi); box-shadow: 0 4px 14px -6px var(--shadow) }
.sw { width: 12px; height: 12px; border-radius: 4px; background: var(--c) }
.tl { display: grid; grid-template-columns: 70px minmax(0, 1fr); row-gap: 10px; column-gap: 12px; align-items: center }
.tl .who2 { font-size: 13px; font-weight: 600; display: flex; align-items: center; gap: 6px }
.track { position: relative; height: 34px; border-radius: 8px; background: var(--card) }
.seg { position: absolute; top: 9px; height: 16px; border-radius: 4px }
.seg.travel { top: 16px; height: 3px; background: var(--ink-3); border-radius: 2px }
.seg.wait { background: repeating-linear-gradient(135deg, var(--warn) 0 3px, transparent 3px 6px); opacity: .75 }
.seg.svc { background: var(--c); box-shadow: inset 0 0 0 1px rgba(0,0,0,.12) }
.seg.brk { background: var(--solid); top: 6px; height: 22px }
.tax { position: relative; height: 18px; font-size: 10.5px; color: var(--ink-3) }
.tax span { position: absolute; transform: translateX(-50%) }
.legend { display: flex; gap: 14px; font-size: 12px; color: var(--ink-2); flex-wrap: wrap }
.legend span { display: inline-flex; align-items: center; gap: 6px }
.lg { width: 16px; height: 10px; border-radius: 3px; display: inline-block }
table { width: 100%; border-collapse: collapse; font-size: 13px }
th { text-align: left; font-weight: 500; color: var(--ink-2); font-size: 12px; padding: 0 8px 8px; white-space: nowrap }
td { padding: 7px 8px; border-top: 1px solid var(--glass-edge); vertical-align: top }
tbody tr:hover td { background: var(--card) }
td.n, th.n { text-align: right; white-space: nowrap }
.scroll { overflow-x: auto } .scroll table { min-width: 560px }
.steps { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 8px; max-width: 72ch }
.hint { font-size: 11.5px; color: var(--ink-3); margin-top: 10px }
[data-tip] { cursor: help }
.tip { position: fixed; z-index: 30; left: 0; top: 0; max-width: min(300px, calc(100vw - 24px)); padding: 11px 13px; border-radius: 14px; background: var(--solid); color: var(--solid-fg); font-size: 12.5px; line-height: 1.5; box-shadow: 0 14px 34px -10px var(--shadow); pointer-events: none; opacity: 0; transform: translateY(4px); transition: opacity .15s, transform .15s }
.tip.on { opacity: 1; transform: none }
.tip .t { display: block; font-weight: 600; margin-bottom: 3px }
.dock { position: fixed; z-index: 5; left: 50%; transform: translateX(-50%); bottom: 16px; display: flex; gap: 4px; padding: 6px; border-radius: var(--r-pill); max-width: calc(100vw - 24px); overflow-x: auto }
.dock button { font: inherit; font-size: 13px; font-weight: 500; color: var(--ink-2); background: transparent; border: 0; padding: 9px 15px; border-radius: var(--r-pill); cursor: pointer; transition: background .2s, color .2s; white-space: nowrap }
.dock button:hover { color: var(--ink) }
.dock button[aria-current="page"] { background: var(--card-hi); color: var(--ink); box-shadow: 0 4px 14px -6px var(--shadow) }
button:focus-visible, [tabindex]:focus-visible { outline: 2px solid var(--me); outline-offset: 2px }
@media (prefers-reduced-motion: reduce) { .view { animation: none } .card, .tip, .dock button { transition: none } }
@media (max-width: 900px) { .tiles { grid-template-columns: repeat(2, minmax(0, 1fr)) } .bar .chip { display: none } .mapgrid { grid-template-columns: 1fr } }
@media (max-width: 520px) { .who span { display: none } .tile .big { font-size: 24px } .dock button { padding: 9px 11px; font-size: 12.5px } .tl { grid-template-columns: 1fr } }
</style>
</head>
<body>
<div class="room" aria-hidden="true"><i class="panel"></i><i class="board"></i><i class="lamp"></i><i class="sofa"></i><i class="plant"></i><i class="table"></i></div>
<div class="app">
  <header class="bar glass">
    <div class="who" data-tip="who" tabindex="0"><b>RO</b><span>route-opt</span></div>
    <div class="mid"><span class="orb" aria-hidden="true"></span><span id="midline"></span></div>
    <span class="chip" data-tip="dist" tabindex="0" id="distchip"></span>
    <button type="button" class="theme" id="theme" aria-label="Switch colour theme">Theme: auto</button>
  </header>
  <main class="stage glass" id="stage"></main>
</div>
<nav class="dock glass" aria-label="Views">
  <button type="button" data-view="overview">Overview</button>
  <button type="button" data-view="timeline">Timeline</button>
  <button type="button" data-view="routes">Route sheets</button>
  <button type="button" data-view="notes">Unassigned &amp; notes</button>
</nav>
<div class="tip" id="tip" role="tooltip"></div>
<script id="plan-data" type="application/json">__DATA__</script>
<script>
const P = JSON.parse(document.getElementById("plan-data").textContent);
const stage = document.getElementById("stage"), tip = document.getElementById("tip");
const esc = s => String(s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const hm = m => { const t = Math.round(m), h = Math.floor(t / 60), mm = t % 60; return String(h).padStart(2, "0") + ":" + String(mm).padStart(2, "0") };
const f2 = x => Number(x).toFixed(2), f1 = x => Number(x).toFixed(1);
const routeOf = {}; P.routes.forEach(r => r.stops.forEach((s, i) => routeOf[s] = [r.vehicle, i + 1]));
const TIPS = {
  who: `<span class="t">route-opt</span>A from-scratch vehicle routing solver. This page was generated from one solved plan and works offline.`,
  dist: P.distance_source === "matrix" ? `<span class="t">Distances</span>Taken from a supplied distance and time matrix.`
    : `<span class="t">Distances are an approximation</span>Straight-line (haversine) distance times a circuity factor, at a constant speed. No road network, no traffic.`,
  obj: `<span class="t">Routing cost</span>Fixed cost + cost per km + cost per hour for each vehicle used. The search also adds each skipped optional stop's penalty, and a very large penalty for any required stop it cannot place.`,
  plane: `<span class="t">Projected plane</span>Lat/lon projected flat around the centre. Lines are straight segments between stops, not roads.`
};
document.getElementById("midline").textContent = `${P.instance}: ${P.vehicles_used} of ${P.fleet} vehicles, ${P.stops_served} of ${P.n_stops} stops`;
document.getElementById("distchip").textContent = P.distance_source === "matrix" ? "matrix distances" : "haversine estimate";

function tiles() {
  const un = P.unassigned.length, req = P.unassigned.filter(u => u.required).length;
  return `<div class="tiles">
    <div class="card lift tile solid" data-tip="obj" tabindex="0"><span class="lbl">Routing cost</span><span class="big num">${f2(P.routing_cost)}</span><span class="note">+ optional skip penalties ${f2(P.optional_penalty)}</span></div>
    <div class="card lift tile"><span class="lbl">Vehicles used</span><span class="big num">${P.vehicles_used}<small>/${P.fleet}</small></span><span class="pill flat">${f1(P.distance_km)} km total</span></div>
    <div class="card lift tile"><span class="lbl">Stops served</span><span class="big num">${P.stops_served}<small>/${P.n_stops}</small></span><span class="pill ${un ? "warn" : "good"}">${un ? un + " unassigned" : "all served"}</span></div>
    <div class="card lift tile"><span class="lbl">Rule violations</span><span class="big num">${P.violations.length}</span><span class="pill ${P.violations.length ? "bad" : "good"}">${P.violations.length ? "check failed" : "capacity, windows, shifts ok"}</span></div>
  </div>${req ? `<p class="note">${req} required stop(s) could not be served; see Unassigned &amp; notes.</p>` : ""}`;
}

let focusV = null;
function planeSVG() {
  const M = P.map, pt = id => M.points[id];
  let g = "";
  for (let x = 0; x <= M.w; x += 50) g += `<line class="gl" x1="${x}" y1="0" x2="${x}" y2="${M.h}"/>`;
  for (let y = 0; y <= M.h; y += 50) g += `<line class="gl" x1="0" y1="${y}" x2="${M.w}" y2="${y}"/>`;
  const lines = P.routes.map(r => {
    const ids = [r.depot, ...r.stops, r.depot], d = ids.map((id, i) => (i ? "L" : "M") + pt(id).join(" ")).join(" ");
    return `<path class="rt${focusV && focusV !== r.vehicle ? " dim" : ""}" d="${d}" stroke="${P.colors[r.vehicle]}" data-tip="r:${esc(r.vehicle)}"/>`;
  }).join("");
  const stops = Object.keys(P.stops).map(id => {
    const [x, y] = pt(id), ro = routeOf[id];
    if (!ro) return `<g data-tip="s:${esc(id)}" tabindex="0"><line class="un" x1="${x - 6}" y1="${y - 6}" x2="${x + 6}" y2="${y + 6}"/><line class="un" x1="${x - 6}" y1="${y + 6}" x2="${x + 6}" y2="${y - 6}"/></g>`;
    const op = focusV && focusV !== ro[0] ? .2 : 1;
    return `<circle class="st" cx="${x}" cy="${y}" r="7" fill="${P.colors[ro[0]]}" opacity="${op}" data-tip="s:${esc(id)}" tabindex="0"/>`;
  }).join("");
  const depots = P.depots.map(d => { const [x, y] = pt(d.id); return `<rect class="dp" x="${x - 9}" y="${y - 9}" width="18" height="18" rx="4" data-tip="d:${esc(d.id)}"/><text class="lbl" x="${x + 13}" y="${y - 11}">${esc(d.name)}</text>` }).join("");
  const bar = `<line x1="20" y1="${M.h - 20}" x2="${20 + M.kmbar_px}" y2="${M.h - 20}" stroke="currentColor" stroke-width="2" style="color:var(--ink-2)"/><text x="20" y="${M.h - 28}">${M.kmbar} km</text>`;
  return `<svg class="plane" viewBox="0 0 ${M.w} ${M.h}" role="img" aria-label="Routes drawn on a projected plane">${g}${lines}${stops}${depots}${bar}</svg>`;
}
function routeList() {
  return `<ul class="rlist">${P.routes.map(r => `<li><button type="button" data-focus="${esc(r.vehicle)}" aria-pressed="${focusV === r.vehicle}"><i class="sw" style="--c:${P.colors[r.vehicle]}"></i><span><b>${esc(r.vehicle)}</b><span class="note" style="display:block">${r.stops.length} stops, ${f1(r.distance_km)} km</span></span><span class="num note">${hm(r.depart)}-${hm(r.end)}</span></button></li>`).join("")}</ul>
  <p class="hint">Click a route to highlight it. Hover a stop for its window and arrival.</p>`;
}
function overview() {
  return `<div class="head"><div><h1>Route plan: ${esc(P.instance)}</h1>
    <p class="sub">Capacitated routing with time windows, solved from scratch. Every route below passed an independent check of capacity, windows, shift length and breaks.</p></div><span class="tag">${P.vehicles_used} routes</span></div>
  ${tiles()}
  <div class="mapgrid"><section class="card panel-card"><h2>Routes on a projected plane <span class="pill flat" data-tip="plane" tabindex="0">not a road map</span></h2>${planeSVG()}</section>
  <section class="card panel-card"><h2>Routes</h2>${routeList()}</section></div>`;
}
function timeline() {
  const t0 = Math.min(...P.routes.map(r => r.depart)), t1 = Math.max(...P.routes.map(r => r.end));
  const lo = Math.floor(t0 / 60) * 60, hi = Math.ceil(t1 / 60) * 60, span = Math.max(60, hi - lo), pc = t => ((t - lo) / span * 100).toFixed(3) + "%";
  const w = (a, b) => ((b - a) / span * 100).toFixed(3) + "%";
  const rows = P.routes.map(r => {
    const c = P.colors[r.vehicle]; let segs = "", t = r.depart;
    const addBreak = k => { if (r.break && r.break.after_stops === k) { segs += `<i class="seg brk" style="left:${pc(r.break.start)};width:${w(r.break.start, r.break.end)}" data-tip="b:${esc(r.vehicle)}"></i>`; t = r.break.end } };
    addBreak(0);
    r.timeline.forEach((x, i) => {
      segs += `<i class="seg travel" style="left:${pc(t)};width:${w(t, x.arrive)}"></i>`;
      if (x.wait > 0.5) segs += `<i class="seg wait" style="left:${pc(x.arrive)};width:${w(x.arrive, x.start)}" data-tip="s:${esc(x.stop)}"></i>`;
      segs += `<i class="seg svc" style="left:${pc(x.start)};width:${w(x.start, Math.max(x.depart, x.start + 1))};--c:${c}" data-tip="s:${esc(x.stop)}" tabindex="0"></i>`;
      t = x.depart; addBreak(i + 1);
    });
    segs += `<i class="seg travel" style="left:${pc(t)};width:${w(t, r.return)}"></i>`;
    addBreak(r.stops.length + 1);
    return `<div class="who2"><i class="sw" style="--c:${c}"></i>${esc(r.vehicle)}</div><div class="track">${segs}</div>`;
  }).join("");
  const ticks = []; for (let m = lo; m <= hi; m += 60) ticks.push(`<span class="num" style="left:${pc(m)}">${hm(m)}</span>`);
  return `<div class="head"><div><h1>Timelines</h1><p class="sub">Each bar is one vehicle's day: travel, waiting for a window to open, service at the stop, and the break.</p></div><span class="tag">${hm(lo)}-${hm(hi)}</span></div>
  <section class="card panel-card"><div class="legend" style="margin-bottom:12px"><span><i class="lg" style="background:var(--ink-3);height:3px"></i>travel</span><span><i class="lg" style="background:repeating-linear-gradient(135deg,var(--warn) 0 3px,transparent 3px 6px)"></i>waiting</span><span><i class="lg" style="background:var(--me)"></i>service (route colour)</span><span><i class="lg" style="background:var(--solid)"></i>break</span></div>
  <div class="tl">${rows}<div></div><div class="tax">${ticks.join("")}</div></div><p class="hint">Hover a block for the stop, its window and the load left on board.</p></section>
  <section class="card panel-card solid-read"><h2>Load profile</h2><div class="scroll"><table><thead><tr><th>Vehicle</th><th class="n">Leaves with</th><th class="n">Capacity</th><th>Load after each stop</th></tr></thead><tbody>
  ${P.routes.map(r => `<tr><td>${esc(r.vehicle)}</td><td class="n num">${r.load}</td><td class="n num">${r.capacity}</td><td class="num">${r.timeline.map(x => x.load_after).join(" &rarr; ")}</td></tr>`).join("")}</tbody></table></div></section>`;
}
function routes() {
  return `<div class="head"><div><h1>Route sheets</h1><p class="sub">Arrive, wait, start and depart for every stop. Times are local clock times.</p></div></div>
  <div class="grid2 wide">${P.routes.map(r => `<section class="card panel-card solid-read"><h2><i class="sw" style="--c:${P.colors[r.vehicle]}"></i>${esc(r.vehicle)} <span class="note">from ${esc(r.depot)}, ${f1(r.distance_km)} km, ${Math.round(r.duration_min)} min, cost ${f2(r.cost)}</span></h2>
    <div class="scroll"><table><thead><tr><th>#</th><th>Stop</th><th class="n">Arrive</th><th class="n">Wait</th><th class="n">Start</th><th class="n">Depart</th><th class="n">Load</th><th>Window</th></tr></thead><tbody>
    ${r.timeline.map((x, i) => `<tr><td class="num">${i + 1}</td><td>${esc(x.stop)} <span class="note">${esc(x.name)}</span></td><td class="n num">${hm(x.arrive)}</td><td class="n num">${Math.round(x.wait)}</td><td class="n num">${hm(x.start)}</td><td class="n num">${hm(x.depart)}</td><td class="n num">${x.load_after}</td><td class="num">${esc(x.window)}</td></tr>`).join("")}
    </tbody></table></div>${r.break ? `<p class="hint">Break ${hm(r.break.start)}-${hm(r.break.end)} ${r.break.after_stops === 0 ? "at the depot before leaving" : r.break.after_stops > r.stops.length ? "at the depot after returning" : "after stop " + r.break.after_stops}.</p>` : ""}</section>`).join("")}</div>`;
}
function notes() {
  const un = P.unassigned;
  return `<div class="head"><div><h1>Unassigned stops and notes</h1><p class="sub">Stops that could not be placed, with the reason, and what this plan does and does not model.</p></div></div>
  <section class="card panel-card solid-read"><h2>Unassigned (${un.length})</h2>${un.length ? `<div class="scroll"><table><thead><tr><th>Stop</th><th>Required</th><th>Reason</th><th>Detail</th></tr></thead><tbody>
    ${un.map(u => `<tr><td>${esc(u.stop)} <span class="note">${esc(u.name)}</span></td><td>${u.required ? `<span class="pill bad">required</span>` : `<span class="pill flat">optional</span>`}</td><td data-tip="why:${esc(u.reason)}" tabindex="0">${esc(u.reason)}</td><td class="note">${esc(u.detail)}</td></tr>`).join("")}</tbody></table></div>` : `<p>Every stop is on a route.</p>`}</section>
  <div class="grid2"><section class="card panel-card"><h2>How it was solved</h2><ol class="steps"><li>Construction: ${esc((P.meta.construct || "savings"))} heuristic.</li><li>Local search: 2-opt and or-opt inside routes, relocate and swap between routes, insert and drop for optional stops.</li><li>Acceptance: ${esc(P.meta.accept || "lahc")}, ${esc(P.meta.iterations ?? "")} iterations, seed ${esc(P.meta.seed ?? "")}.</li><li>Every final route re-checked by an independent verifier.</li></ol></section>
  <section class="card panel-card"><h2>Limits</h2><ol class="steps"><li>${P.distance_source === "matrix" ? "Distances come from the supplied matrix." : "Distances are straight-line estimates with a circuity factor, not road distances."}</li><li>A heuristic: good plans, no optimality proof except on tiny instances.</li><li>No traffic, no road restrictions, no live data.</li></ol></section></div>`;
}

function tipHTML(key) {
  if (TIPS[key]) return TIPS[key];
  const [k, id] = [key.slice(0, key.indexOf(":")), key.slice(key.indexOf(":") + 1)];
  if (k === "s") {
    const s = P.stops[id], ro = routeOf[id]; let extra = "";
    if (ro) { const r = P.routes.find(x => x.vehicle === ro[0]), x = r.timeline[ro[1] - 1]; extra = `<br>${esc(ro[0])} stop ${ro[1]}: arrive ${hm(x.arrive)}, start ${hm(x.start)}, wait ${Math.round(x.wait)} min<br>load left ${x.load_after}` }
    else extra = "<br><b>Unassigned</b>";
    return `<span class="t">${esc(id)} ${esc(s.name)}</span>demand ${s.demand}, service ${s.service} min<br>window ${esc(s.windows.join(", "))}${s.required ? "" : "<br>optional"}${extra}`;
  }
  if (k === "r") { const r = P.routes.find(x => x.vehicle === id), v = P.vehicles[id]; return `<span class="t">${esc(id)}</span>${r.stops.length} stops, ${f1(r.distance_km)} km, ${Math.round(r.duration_min)} min<br>load ${r.load} of ${v.capacity}<br>shift ${v.shift}, cost ${f2(r.cost)}` }
  if (k === "b") { const v = P.vehicles[id], r = P.routes.find(x => x.vehicle === id); return `<span class="t">Break</span>${hm(r.break.start)}-${hm(r.break.end)}<br>rule: ${esc(v.break)}` }
  if (k === "d") { const d = P.depots.find(x => x.id === id); return `<span class="t">Depot ${esc(id)}</span>${esc(d.name)}` }
  if (k === "why") return `<span class="t">${esc(id)}</span>${esc(P.reasons[id] || "")}`;
  return "";
}
let tipFor = null;
function showTip(el) {
  const h = tipHTML(el.getAttribute("data-tip")); if (!h) return hideTip();
  tipFor = el; tip.innerHTML = h; tip.classList.add("on");
  const r = el.getBoundingClientRect(), t = tip.getBoundingClientRect(), pad = 12;
  let left = Math.max(pad, Math.min(r.left + r.width / 2 - t.width / 2, innerWidth - t.width - pad)), top = r.top - t.height - 10;
  if (top < pad) top = Math.min(r.bottom + 10, innerHeight - t.height - pad);
  tip.style.left = left + "px"; tip.style.top = Math.max(pad, top) + "px";
}
function hideTip() { tipFor = null; tip.classList.remove("on") }
document.addEventListener("pointerover", e => { if (e.pointerType !== "mouse") return; const el = e.target.closest("[data-tip]"); if (el && el !== tipFor) showTip(el); else if (!el && tipFor) hideTip() });
document.addEventListener("click", e => {
  const f = e.target.closest("[data-focus]");
  if (f) { focusV = focusV === f.dataset.focus ? null : f.dataset.focus; show(current, true); return }
  const el = e.target.closest("[data-tip]"); if (el) { el === tipFor && e.pointerType !== "mouse" ? hideTip() : showTip(el) } else hideTip();
});
document.addEventListener("focusin", e => { const el = e.target.closest("[data-tip]"); if (el && e.target === el) showTip(el) });
document.addEventListener("focusout", hideTip);
document.addEventListener("keydown", e => { if (e.key === "Escape") hideTip() });
addEventListener("scroll", hideTip, {passive: true});

const root = document.documentElement, themeBtn = document.getElementById("theme"), MODES = ["auto", "light", "dark"];
function setTheme(m, save) {
  if (m === "auto") root.removeAttribute("data-theme"); else root.setAttribute("data-theme", m);
  themeBtn.textContent = "Theme: " + m;
  if (save) { try { localStorage.setItem("route-opt-theme", m) } catch (_) {} }
}
themeBtn.addEventListener("click", () => { const cur = root.getAttribute("data-theme") || "auto"; setTheme(MODES[(MODES.indexOf(cur) + 1) % 3], true) });

const VIEWS = {overview, timeline, routes, notes};
let current = "overview";
function show(name, keep) {
  hideTip(); current = VIEWS[name] ? name : "overview";
  stage.innerHTML = `<div class="view">${VIEWS[current]()}</div>`;
  document.querySelectorAll(".dock button").forEach(b => b.dataset.view === current ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
  if (!keep) { try { history.replaceState(null, "", "#" + current) } catch (_) {} scrollTo({top: 0}) }
}
document.querySelectorAll(".dock button").forEach(b => b.addEventListener("click", () => show(b.dataset.view)));
function fromHash() {
  const [v, th] = location.hash.slice(1).split("+");
  if (th === "dark" || th === "light") setTheme(th, false);
  show(v, true);
}
addEventListener("hashchange", fromHash);
try { const saved = localStorage.getItem("route-opt-theme"); if (MODES.includes(saved)) setTheme(saved, false) } catch (_) {}
fromHash();
</script>
</body>
</html>
"""
