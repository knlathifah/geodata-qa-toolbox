"""Write a QA result as CSV, JSON and a self-contained HTML report."""
from __future__ import annotations

import csv
import html
import json
import os
from typing import Dict, Optional, Tuple

from . import geometry as g
from .engine import QAResult
from .model import LINE, POINT, POLYGON

FIELDS = ["layer", "oid", "rule", "severity", "field", "message", "x", "y"]


def write_csv(result: QAResult, path: str) -> str:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        for issue in result.issues:
            writer.writerow(issue.as_dict())
    return path


def write_json(result: QAResult, path: str) -> str:
    payload = {
        "name": result.rules_name,
        "source": result.source,
        "run_at": result.run_at,
        "seconds": result.seconds,
        "errors": result.errors,
        "warnings": result.warnings,
        "feature_counts": result.feature_counts,
        "summary": result.summary(),
        "issues": [i.as_dict() for i in result.issues],
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, default=str)
    return path


def write_issues_geojson(result: QAResult, path: str, wkid: Optional[int] = None) -> str:
    feats = []
    for i in result.issues:
        geom = {"type": "Point", "coordinates": [i.x, i.y]} if i.x is not None else None
        feats.append({"type": "Feature", "geometry": geom, "properties": i.as_dict()})
    fc = {"type": "FeatureCollection", "features": feats}
    if wkid:
        fc["crs"] = {"type": "name", "properties": {"name": f"urn:ogc:def:crs:EPSG::{wkid}"}}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(fc, fh, indent=1, default=str)
    return path


# ---------------------------------------------------------------- HTML --

POINT_COLOURS = ["#3a4148", "#2fa6e8", "#6b7a8f", "#8e7cc3"]


def _outliers(result: QAResult):
    return {(i.layer, i.oid) for i in result.issues if i.rule == "outside_extent"}


def _bounds(result: QAResult) -> Optional[Tuple[float, float, float, float]]:
    """Frame the data, leaving out features flagged as outside the extent
    (one coordinate typo would otherwise shrink the network to a dot)."""
    skip = _outliers(result)
    xs, ys = [], []
    for layer in result.layers.values():
        for f in layer.features:
            if g.is_empty(layer.geometry_type, f.geometry) or (layer.name, f.oid) in skip:
                continue
            if layer.geometry_type == POINT:
                xs.append(f.geometry[0]); ys.append(f.geometry[1])
            else:
                for part in f.geometry:
                    for p in part:
                        xs.append(p[0]); ys.append(p[1])
    for i in result.issues:
        if i.x is not None and (i.layer, i.oid) not in skip:
            xs.append(i.x); ys.append(i.y)
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def _svg_map(result: QAResult, width: int = 760, height: int = 460) -> str:
    b = _bounds(result)
    if not b:
        return ""
    xmin, ymin, xmax, ymax = b
    pad = 24
    span = max(xmax - xmin, ymax - ymin, 1e-9)
    scale = min((width - 2 * pad) / max(xmax - xmin, span * 1e-3),
                (height - 2 * pad) / max(ymax - ymin, span * 1e-3))
    ox = (width - (xmax - xmin) * scale) / 2
    oy = (height - (ymax - ymin) * scale) / 2

    def tx(p):
        return f"{ox + (p[0] - xmin) * scale:.1f},{height - (oy + (p[1] - ymin) * scale):.1f}"

    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Map of QA issues">',
             f'<rect width="{width}" height="{height}" fill="#faf8f6"/>']
    legend = []
    skip = _outliers(result)
    colours, n_pts = {}, 0
    for name, layer in result.layers.items():
        if layer.geometry_type == LINE:
            colours[name] = "#8fa6b8"
        elif layer.geometry_type == POLYGON:
            colours[name] = "#8e7cc3"
        else:
            colours[name] = POINT_COLOURS[n_pts % len(POINT_COLOURS)]
            n_pts += 1
    order = {POLYGON: 0, LINE: 1, POINT: 2}
    for name, layer in sorted(result.layers.items(), key=lambda kv: order[kv[1].geometry_type]):
        colour = colours[name]
        legend.append((name, colour))
        for f in layer.features:
            if g.is_empty(layer.geometry_type, f.geometry) or (name, f.oid) in skip:
                continue
            if layer.geometry_type == POINT:
                x, y = tx(f.geometry).split(",")
                parts.append(f'<circle cx="{x}" cy="{y}" r="2.6" fill="{colour}" opacity=".75"/>')
            elif layer.geometry_type == LINE:
                for part in f.geometry:
                    pts = " ".join(tx(p) for p in part)
                    parts.append(f'<polyline points="{pts}" fill="none" stroke="{colour}" stroke-width="1.6" opacity=".8"/>')
            else:
                for ring in f.geometry:
                    pts = " ".join(tx(p) for p in ring)
                    parts.append(f'<polygon points="{pts}" fill="{colour}" fill-opacity=".15" stroke="{colour}"/>')
    off_map = 0
    for n, i in enumerate(result.issues):
        if i.x is None:
            continue
        if not (xmin <= i.x <= xmax and ymin <= i.y <= ymax):
            off_map += 1
            continue
        x, y = tx((i.x, i.y)).split(",")
        colour = "#d64545" if i.severity == "error" else "#e3a008"
        title = html.escape(f"{i.layer} #{i.oid}: {i.message}")
        parts.append(f'<g class="iss" data-row="r{n}"><circle cx="{x}" cy="{y}" r="7" fill="none" '
                     f'stroke="{colour}" stroke-width="2.2"/><title>{title}</title></g>')
    parts.append("</svg>")
    leg = "".join(f'<span><i style="background:{c}"></i>{html.escape(n)}</span>' for n, c in legend)
    leg += ('<span><i class="ring" style="border-color:#d64545"></i>error</span>'
            '<span><i class="ring" style="border-color:#e3a008"></i>warning</span>')
    note = (f'<p class="note">{off_map} issue(s) lie outside the map area '
            '(see <code>outside_extent</code> in the table).</p>') if off_map else ""
    return "".join(parts) + f'<div class="legend">{leg}</div>' + note


RULE_LABELS = {
    "missing_layer": "Layer missing",
    "geometry_type": "Wrong geometry type",
    "missing_field": "Field missing",
    "crs": "Wrong coordinate system",
    "required": "Empty required field",
    "unique": "Duplicate ID",
    "domain": "Value not allowed",
    "range": "Out of range",
    "pattern": "Wrong ID format",
    "empty_geometry": "No geometry",
    "self_intersection": "Crosses itself",
    "short_line": "Too short",
    "small_polygon": "Too small",
    "duplicate_geometry": "Digitised twice",
    "outside_extent": "Outside project area",
    "connectivity": "Not connected",
}

_ICONS = {
    "pin": '<path d="M12 21s-7-6.2-7-11.5A7 7 0 0 1 19 9.5C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
    "layers": '<path d="M12 3 2 8.5 12 14l10-5.5z"/><path d="m2 13.5 10 5.5 10-5.5"/>',
    "point": '<circle cx="12" cy="12" r="3.2"/><circle cx="12" cy="12" r="8.5"/>',
    "line": '<path d="M4 18 10 8l4 6 6-9"/><circle cx="4" cy="18" r="1.6"/><circle cx="20" cy="5" r="1.6"/>',
    "polygon": '<path d="M5 7 12 3l7 5-2 11H7z"/>',
    "download": '<path d="M12 4v11"/><path d="m7 10 5 5 5-5"/><path d="M5 20h14"/>',
    "flag": '<path d="M5 21V4"/><path d="M5 4h11l-2 4 2 4H5"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    "map": '<path d="m3 6 6-2 6 2 6-2v14l-6 2-6-2-6 2z"/><path d="M9 4v14M15 6v14"/>',
    "list": '<path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4.5" cy="6" r="1"/><circle cx="4.5" cy="12" r="1"/><circle cx="4.5" cy="18" r="1"/>',
}


def _icon(name: str, size: int = 18) -> str:
    return (f'<svg class="ic" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
            f'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" '
            f'aria-hidden="true">{_ICONS[name]}</svg>')


def write_html(result: QAResult, path: str) -> str:
    esc = html.escape
    summary = result.summary()
    total_feats = sum(result.feature_counts.values())

    worst: Dict[Tuple[str, object], str] = {}
    for i in result.issues:
        if i.oid is None:
            continue
        key = (i.layer, i.oid)
        if worst.get(key) != "error":
            worst[key] = i.severity
    feat_err = sum(1 for v in worst.values() if v == "error")
    feat_warn = sum(1 for v in worst.values() if v == "warning")
    clean = max(total_feats - feat_err - feat_warn, 0)
    layer_level = [i for i in result.issues if i.oid is None]

    if result.errors:
        headline = (f"{result.errors} error{'s' if result.errors != 1 else ''} to fix "
                    f"before this data goes live.")
        status_cls, status_txt = "fail", f"{result.errors} error{'s' if result.errors != 1 else ''} raised"
    elif result.warnings:
        headline = f"No errors. {result.warnings} warning{'s' if result.warnings != 1 else ''} worth a look."
        status_cls, status_txt = "warn", "No errors raised"
    else:
        headline = "Every check passed."
        status_cls, status_txt = "pass", "No issues raised"

    flag_lines = []
    for i in [x for x in result.issues if x.severity == "error"][:3]:
        flag_lines.append(f"<li><b>{esc(i.layer)} #{esc(str(i.oid)) if i.oid is not None else '–'}</b> "
                          f"{esc(RULE_LABELS.get(i.rule, i.rule))}</li>")
    more = result.errors - len(flag_lines)
    if more > 0:
        flag_lines.append(f'<li class="more">+ {more} more in the table below</li>')

    layer_cards = []
    for name, count in result.feature_counts.items():
        layer = result.layers.get(name)
        gtype = layer.geometry_type if layer else "point"
        flagged = result.features_with_issues(name)
        pct = 100.0 * (count - flagged) / count if count else 0.0
        rules = summary.get(name, {})
        chips = "".join(
            f'<span class="chip">{esc(RULE_LABELS.get(r, r))}<b>{c}</b></span>'
            for r, c in sorted(rules.items(), key=lambda kv: (-kv[1], kv[0])))
        layer_cards.append(
            f'<article class="lcard"><div class="licon">{_icon(gtype, 20)}</div>'
            f'<h3>{esc(name)}</h3><p class="lmeta">{count:,} {gtype} features · '
            f'<b>{pct:.0f}%</b> clean</p>'
            f'<div class="bar"><span style="width:{pct:.1f}%"></span></div>'
            f'<div class="chips">{chips or "<span class=okchip>No issues</span>"}</div></article>')
    for name, rules in summary.items():
        if name not in result.feature_counts:
            chips = "".join(f'<span class="chip">{esc(RULE_LABELS.get(r, r))}<b>{c}</b></span>'
                            for r, c in rules.items())
            layer_cards.append(f'<article class="lcard"><div class="licon">{_icon("layers", 20)}</div>'
                               f'<h3>{esc(name)}</h3><p class="lmeta">not checked</p>'
                               f'<div class="chips">{chips}</div></article>')

    rows_issue = []
    for n, i in enumerate(result.issues):
        loc = f"{i.x:,.1f}, {i.y:,.1f}" if i.x is not None else "–"
        rows_issue.append(
            f'<tr id="r{n}" data-sev="{i.severity}" data-layer="{esc(i.layer)}" data-rule="{esc(i.rule)}">'
            f'<td><span class="dot {i.severity}"></span>{i.severity.capitalize()}</td>'
            f'<td><b>{esc(i.layer)}</b> <span class="mute">#{esc(str(i.oid)) if i.oid is not None else "–"}</span></td>'
            f'<td>{esc(RULE_LABELS.get(i.rule, i.rule))}<span class="code">{esc(i.rule)}</span></td>'
            f'<td>{esc(i.message)}</td><td class="num mono">{loc}</td></tr>')

    layers_opts = "".join(f"<option>{esc(n)}</option>" for n in sorted({i.layer for i in result.issues}))
    rules_opts = "".join(f'<option value="{esc(r)}">{esc(RULE_LABELS.get(r, r))}</option>'
                         for r in sorted({i.rule for i in result.issues}))
    wkids = sorted({str(l.wkid) for l in result.layers.values() if l.wkid})
    crs_txt = f" · EPSG:{', '.join(wkids)}" if wkids else ""
    layer_note = (f'<li><span class="dot error"></span>{len(layer_level)} layer-level check'
                  f'{"s" if len(layer_level) != 1 else ""} failed</li>') if layer_level else ""

    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>QA report · {esc(result.rules_name)}</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Montserrat:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
:root{{--ink:#282e33;--mute:#5e6266;--soft:#8a8f94;--line:#e8e6e3;--brand:#ee6a24;--brand-d:#c9531a;--peach:#fdeee4;--peach-2:#fff6f0;
--band:#f5f5f4;--sky:#2fa6e8;--blue:#1c6d9b;--ok:#1f9d61;--warn:#e3a008;--err:#d64545;--radius:14px}}
*{{box-sizing:border-box}}html{{scroll-behavior:smooth}}
body{{margin:0;font:400 15px/1.55 Montserrat,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--ink);background:#fff}}
.wrap{{max-width:1120px;margin:0 auto;padding:0 28px}}
nav{{position:sticky;top:0;z-index:5;background:#fff;border-bottom:1px solid var(--line)}}
nav .wrap{{display:flex;align-items:center;gap:28px;height:64px}}
.logo{{font-weight:700;font-size:21px;letter-spacing:-.4px;color:var(--ink);text-decoration:none}}.logo span{{color:var(--brand)}}
nav a.lnk{{color:var(--ink);text-decoration:none;font-weight:500;font-size:14px}}nav a.lnk:hover{{color:var(--brand)}}
nav .sp{{flex:1}}
.btn{{display:inline-flex;align-items:center;gap:8px;background:var(--brand);color:#fff;border:0;border-radius:8px;padding:10px 18px;font:600 14px Montserrat,sans-serif;text-decoration:none;cursor:pointer}}
.btn:hover{{background:var(--brand-d)}}.btn.ghost{{background:#fff;color:var(--brand-d);border:1.5px solid var(--brand)}}.btn.ghost:hover{{background:var(--peach-2)}}
.hero{{background:var(--peach);padding:44px 0 56px}}
.hero .wrap{{display:grid;grid-template-columns:1.15fr .85fr;gap:48px;align-items:center}}
.eyebrow{{display:inline-flex;align-items:center;gap:6px;color:var(--blue);font-weight:600;font-size:14px;margin-bottom:14px}}
h1{{font-size:40px;line-height:1.05;letter-spacing:-.8px;margin:0 0 14px;font-weight:700}}
.lede{{font-size:18px;font-weight:500;color:var(--mute);margin:0 0 24px;max-width:560px}}
.meta{{font-size:13px;color:var(--mute)}}.meta code{{font-size:12px;background:#ffffffaa;padding:1px 6px;border-radius:4px}}
.actions{{display:flex;gap:10px;margin:22px 0 0;flex-wrap:wrap}}
.rcard{{background:#fff;border-radius:var(--radius);box-shadow:0 18px 40px -18px #a0522d40,0 2px 6px #0000000d;padding:22px 24px}}
.kicker{{font-size:11px;font-weight:600;letter-spacing:.09em;text-transform:uppercase;color:var(--mute)}}
.rcard h2{{font-size:22px;margin:4px 0 14px;letter-spacing:-.3px}}
.tally{{list-style:none;margin:0 0 16px;padding:0;display:grid;gap:7px;font-size:14px;font-weight:600}}
.dot{{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:8px;vertical-align:1px}}
.dot.ok{{background:var(--ok)}}.dot.warning{{background:var(--warn)}}.dot.error{{background:var(--err)}}
.flag{{border-radius:10px;padding:12px 14px;font-size:13px}}.flag.fail{{background:#fdecec;color:#9b2c2c}}.flag.warn{{background:#fff6e0;color:#8a5a00}}.flag.pass{{background:#e7f6ee;color:#17603f}}
.flag .kicker{{color:inherit;display:flex;gap:6px;align-items:center}}.flag ul{{margin:8px 0 0;padding:0;list-style:none;display:grid;gap:3px}}.flag li.more{{opacity:.75}}
section.band{{background:var(--band);padding:56px 0}}section.plain{{padding:56px 0}}
.shead{{display:flex;align-items:end;justify-content:space-between;gap:20px;margin-bottom:26px}}
.shead h2{{font-size:30px;letter-spacing:-.5px;margin:0 0 6px}}.shead p{{margin:0;color:var(--mute);font-weight:500}}
.grid2{{display:grid;grid-template-columns:1.3fr 1fr;gap:20px;align-items:start}}
.card{{background:#fff;border:1px solid var(--line);border-radius:var(--radius);padding:20px 22px}}
.card h3,.lcard h3{{margin:0;font-size:17px}}
.maphead{{display:flex;align-items:center;gap:10px;margin-bottom:12px}}.maphead .licon{{width:36px;height:36px}}
svg{{display:block}}.mapsvg svg{{width:100%;height:auto;border-radius:10px}}.iss{{cursor:pointer}}
.legend{{display:flex;flex-wrap:wrap;gap:14px;margin-top:10px;font-size:12px;color:var(--mute);font-weight:500}}
.legend i{{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px;vertical-align:-1px}}.legend i.ring{{background:none;border:2px solid}}
.note{{margin:8px 0 0;font-size:12px;color:#8a5a00;font-weight:500}}
.lcards{{display:grid;gap:14px}}
.lcard{{background:#fff;border:1px solid var(--line);border-radius:var(--radius);padding:18px 20px;display:grid;grid-template-columns:44px 1fr;column-gap:14px}}
.lcard>*:not(.licon){{grid-column:2}}
.licon{{grid-row:span 4;width:44px;height:44px;border-radius:10px;background:var(--peach);color:var(--brand-d);display:grid;place-items:center}}
.lmeta{{margin:2px 0 8px;font-size:13px;color:var(--mute)}}.lmeta b{{color:var(--ink)}}
.bar{{height:6px;background:#f0eeec;border-radius:6px;overflow:hidden;margin-bottom:10px}}.bar span{{display:block;height:100%;background:var(--ok);border-radius:6px}}
.chips{{display:flex;flex-wrap:wrap;gap:6px}}
.chip{{display:inline-flex;gap:6px;align-items:center;border:1px solid var(--line);border-radius:999px;padding:2px 10px;font-size:12px;font-weight:500;color:var(--mute)}}.chip b{{color:var(--ink)}}
.okchip{{font-size:12px;color:var(--ok);font-weight:600}}
.seg{{display:inline-flex;background:#ecebea;border-radius:10px;padding:4px;gap:2px}}
.seg button{{border:0;background:none;font:500 14px Montserrat,sans-serif;color:var(--mute);padding:7px 16px;border-radius:7px;cursor:pointer}}
.seg button.on{{background:#fff;color:var(--brand-d);font-weight:600;box-shadow:0 1px 3px #0000001a}}
.filters{{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:14px}}
select,input{{font:500 14px Montserrat,sans-serif;color:var(--ink);padding:9px 12px;border:1px solid #d9d6d2;border-radius:8px;background:#fff}}
input{{min-width:220px}}select:focus,input:focus{{outline:2px solid var(--brand);outline-offset:1px}}
.tablecard{{padding:6px 0 0;overflow:hidden}}.scroll{{max-height:560px;overflow:auto}}
table{{width:100%;border-collapse:collapse;font-size:13.5px}}
th,td{{text-align:left;padding:11px 16px;border-bottom:1px solid var(--line);vertical-align:top}}
th{{font-size:11px;font-weight:600;letter-spacing:.08em;text-transform:uppercase;color:var(--mute);position:sticky;top:0;background:#fff}}
td.num{{text-align:right;white-space:nowrap}}.mono{{font-variant-numeric:tabular-nums;font-size:12.5px;color:var(--mute)}}
.mute{{color:var(--soft);font-weight:500}}.code{{display:block;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;color:var(--soft)}}
tr.hl td{{background:var(--peach-2)}}tbody tr:hover td{{background:#fafaf9}}
footer{{padding:28px 0 40px;color:var(--mute);font-size:13px;border-top:1px solid var(--line)}}footer a{{color:var(--blue)}}
@media (max-width:900px){{.hero .wrap,.grid2{{grid-template-columns:1fr}}h1{{font-size:32px}}nav a.lnk{{display:none}}}}
</style></head><body>
<nav><div class="wrap"><a class="logo" href="../">geodata<span>qa</span></a>
<a class="lnk" href="#map">Map</a><a class="lnk" href="#layers">Layers</a><a class="lnk" href="#issues">All issues</a>
<span class="sp"></span><a class="btn" href="qa_report.csv" download>{_icon('download', 16)}Download CSV</a></div></nav>

<header class="hero"><div class="wrap"><div>
<div class="eyebrow">{_icon('pin', 16)}{esc(result.rules_name)}</div>
<h1>{esc(headline)}</h1>
<p class="lede">{total_feats:,} features checked against {len(result.feature_counts)} layer rule sets. Every issue below has a location, a reason and the feature ID to fix.</p>
<div class="meta">Source <code>{esc(result.source or '—')}</code> · Run {esc(result.run_at)}{esc(crs_txt)}</div>
<div class="actions"><a class="btn" href="#issues">{_icon('list', 16)}Review the issues</a><a class="btn ghost" href="#map">{_icon('map', 16)}See them on the map</a></div>
</div>
<aside class="rcard" aria-label="Summary">
<div class="kicker">QA report</div><h2>{total_feats:,} features checked</h2>
<ul class="tally"><li><span class="dot ok"></span>{clean:,} clean, no issues</li>
<li><span class="dot warning"></span>{feat_warn:,} with warnings only</li>
<li><span class="dot error"></span>{feat_err:,} with errors</li>{layer_note}</ul>
<div class="flag {status_cls}"><div class="kicker">{_icon('flag' if result.errors else 'check', 14)}{esc(status_txt)}</div>
{('<ul>' + ''.join(flag_lines) + '</ul>') if flag_lines else ''}</div>
<p class="meta" style="margin:12px 0 0">{result.errors} errors · {result.warnings} warnings</p>
</aside></div></header>

<section class="band" id="map"><div class="wrap">
<div class="shead"><div><h2>Where the issues are</h2><p>Click a ring to jump to that issue. Red rings are errors, amber rings are warnings.</p></div></div>
<div class="grid2">
<div class="card"><div class="maphead"><div class="licon">{_icon('map', 18)}</div><h3>Issue map</h3></div><div class="mapsvg">{_svg_map(result)}</div></div>
<div class="lcards" id="layers">{''.join(layer_cards)}</div>
</div></div></section>

<section class="plain" id="issues"><div class="wrap">
<div class="shead"><div><h2>All issues ({len(result.issues)})</h2><p>Filter by severity, layer or rule, or search the messages.</p></div></div>
<div class="filters"><div class="seg" role="group" aria-label="Severity">
<button class="on" data-v="">All</button><button data-v="error">Errors</button><button data-v="warning">Warnings</button></div>
<select id="fl" aria-label="Layer"><option value="">All layers</option>{layers_opts}</select>
<select id="fr" aria-label="Rule"><option value="">All rules</option>{rules_opts}</select>
<input id="fq" placeholder="Search messages…" aria-label="Search"></div>
<div class="card tablecard"><div class="scroll"><table><thead><tr><th>Severity</th><th>Feature</th><th>Rule</th><th>What is wrong</th><th class=num>X, Y</th></tr></thead>
<tbody id="tb">{''.join(rows_issue) or '<tr><td colspan=5>No issues found.</td></tr>'}</tbody></table></div></div>
</div></section>

<footer><div class="wrap">Generated by <a href="https://github.com/knlathifah/geodata-qa-toolbox">GeoData QA Toolbox</a> in {result.seconds}s. Also available as CSV, JSON and GeoJSON in the same folder. <span class="meta">Status: {status_cls.upper()}</span></div></footer>
<script>
const $=id=>document.getElementById(id);let sev='';
function f(){{const l=$('fl').value,r=$('fr').value,q=$('fq').value.toLowerCase();
for(const tr of $('tb').rows){{if(!tr.dataset.sev)continue;
tr.hidden=(sev&&tr.dataset.sev!==sev)||(l&&tr.dataset.layer!==l)||(r&&tr.dataset.rule!==r)||(q&&!tr.textContent.toLowerCase().includes(q));}}}}
document.querySelectorAll('.seg button').forEach(b=>b.onclick=()=>{{document.querySelectorAll('.seg button').forEach(x=>x.classList.remove('on'));b.classList.add('on');sev=b.dataset.v;f();}});
['fl','fr'].forEach(i=>$(i).onchange=f);$('fq').oninput=f;
document.querySelectorAll('.iss').forEach(g=>g.onclick=()=>{{const tr=$(g.dataset.row);if(!tr)return;
document.querySelectorAll('tr.hl').forEach(t=>t.classList.remove('hl'));tr.hidden=false;tr.classList.add('hl');tr.scrollIntoView({{block:'center',behavior:'smooth'}});}});
</script></body></html>"""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(doc)
    return path

def write_all(result: QAResult, folder: str, basename: str = "qa_report",
              wkid: Optional[int] = None) -> Dict[str, str]:
    os.makedirs(folder, exist_ok=True)
    return {
        "html": write_html(result, os.path.join(folder, f"{basename}.html")),
        "csv": write_csv(result, os.path.join(folder, f"{basename}.csv")),
        "json": write_json(result, os.path.join(folder, f"{basename}.json")),
        "geojson": write_issues_geojson(result, os.path.join(folder, f"{basename}_issues.geojson"), wkid),
    }
