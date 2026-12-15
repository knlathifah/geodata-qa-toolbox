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


POINT_COLOURS = ["#3a4148", "#1c6d9b", "#6b7a8f", "#7a5fb0"]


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


def _svg_map(result: QAResult, width: int = 760, height: int = 460, link_rows: bool = True) -> str:
    """Issue rings link to their table row (#rN) only when that table is on the same page."""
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
            colours[name] = "#6f889b"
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
        colour = "#d64545" if i.severity == "error" else "#b7791f"
        dash = "" if i.severity == "error" else ' stroke-dasharray="3 2.4"'
        label = html.escape(f"{i.severity}: {i.layer} #{i.oid}, {i.message}")
        ring = (f'<circle class="ring" cx="{x}" cy="{y}" r="7" fill="none" stroke="{colour}" '
                f'stroke-width="2.4"{dash}/>')
        if link_rows:
            parts.append(f'<a href="#r{n}" class="iss" aria-label="{label}"><title>{label}</title>'
                         f'<circle cx="{x}" cy="{y}" r="14" fill="transparent"/>{ring}</a>')
        else:
            parts.append(ring)
    parts.append("</svg>")
    leg = "".join(f'<span><i style="background:{c}"></i>{html.escape(n)}</span>' for n, c in legend)
    leg += ('<span><i class="ring" style="border-color:#d64545"></i>error (solid ring)</span>'
            '<span><i class="ring dashed" style="border-color:#b7791f"></i>warning (dashed ring)</span>')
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
    "layers": '<path d="M12 3 2 8.5 12 14l10-5.5z"/><path d="m2 13.5 10 5.5 10-5.5"/>',
    "point": '<circle cx="12" cy="12" r="3.2"/><circle cx="12" cy="12" r="8.5"/>',
    "line": '<path d="M4 18 10 8l4 6 6-9"/><circle cx="4" cy="18" r="1.6"/><circle cx="20" cy="5" r="1.6"/>',
    "polygon": '<path d="M5 7 12 3l7 5-2 11H7z"/>',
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

    font_url = "https://fonts.googleapis.com/css2?family=Montserrat:wght@400;500;600;700&display=swap"
    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>QA report · {esc(result.rules_name)}</title>
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{font_url}" media="print" onload="this.media='all'"><noscript><link rel="stylesheet" href="{font_url}"></noscript>
<style>
:root{{--ink:#282e33;--mute:#5e6266;--soft:#6b7075;--line:#e8e6e3;--field:#8a8f94;--brand:#1a7f52;--brand-d:#126140;--tint:#e6f3eb;--tint-2:#f2f9f5;
--band:#f5f5f4;--blue:#1c6d9b;--ok:#1f9d61;--warn:#b7791f;--err:#d64545;--radius:14px}}
*{{box-sizing:border-box}}
body{{margin:0;font:400 15px/1.55 Montserrat,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--ink);background:#fff}}
a[href],button,select,summary,label[for]{{cursor:pointer}}button:disabled{{cursor:not-allowed}}
:focus-visible{{outline:3px solid var(--brand-d);outline-offset:2px}}
.skip{{position:absolute;left:12px;top:-60px;background:#fff;color:var(--brand-d);padding:10px 14px;border-radius:8px;font-weight:600;z-index:10}}.skip:focus{{top:10px}}
.wrap{{max-width:1120px;margin:0 auto;padding:0 28px}}
.top{{position:sticky;top:0;z-index:5;background:#fff;border-bottom:1px solid var(--line)}}
.top .wrap{{display:flex;align-items:center;gap:28px;height:64px}}
.logo{{font-weight:700;font-size:21px;letter-spacing:-.4px}}.logo span{{color:var(--brand)}}
.top a.lnk{{color:var(--ink);text-decoration:none;font-weight:500;font-size:14px;padding:12px 0}}.top a.lnk:hover{{color:var(--brand-d);text-decoration:underline}}
.sp{{flex:1}}
.btn{{display:inline-flex;align-items:center;justify-content:center;min-height:44px;background:var(--brand);color:#fff;border:0;border-radius:8px;padding:10px 18px;font:600 14px Montserrat,sans-serif;text-decoration:none}}
.btn:hover{{background:var(--brand-d)}}.btn:active{{background:#0c4a30}}
.btn.ghost{{background:#fff;color:var(--brand-d);border:1.5px solid var(--brand)}}.btn.ghost:hover{{background:var(--tint-2)}}.btn.ghost:active{{background:var(--tint)}}
.hero{{background:var(--tint);padding:44px 0 56px}}
.hero .wrap{{display:grid;grid-template-columns:1.15fr .85fr;gap:48px;align-items:center}}
.hero .wrap>*,.grid2>*{{min-width:0}}
.eyebrow{{color:var(--blue);font-weight:600;font-size:14px;margin:0 0 12px}}
h1{{font-size:40px;line-height:1.05;letter-spacing:-.8px;margin:0 0 14px;font-weight:700}}
.lede{{font-size:18px;font-weight:500;color:var(--mute);margin:0 0 20px;max-width:560px}}
.meta{{font-size:13px;color:var(--mute);margin:0}}.meta code{{font-size:12px;background:#fff;padding:1px 6px;border-radius:4px;word-break:break-all}}
.actions{{display:flex;gap:10px;margin:22px 0 0;flex-wrap:wrap}}
.rcard{{background:#fff;border-radius:var(--radius);box-shadow:0 18px 40px -18px #14533740,0 2px 6px #0000000d;padding:22px 24px}}
.label{{font-size:13px;font-weight:600;color:var(--mute);margin:0}}
.rcard h2{{font-size:22px;margin:2px 0 14px;letter-spacing:-.3px}}
.tally{{list-style:none;margin:0 0 16px;padding:0;display:grid;gap:7px;font-size:14px;font-weight:600}}
.dot{{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:8px;vertical-align:0}}
.dot.ok{{background:var(--ok)}}.dot.warning{{background:var(--warn)}}.dot.error{{background:var(--err)}}
.flag{{border-radius:10px;padding:12px 14px;font-size:13px}}.flag.fail{{background:#fdecec;color:#9b2c2c}}.flag.warn{{background:#fff6e0;color:#8a5a00}}.flag.pass{{background:#e7f6ee;color:#17603f}}
.flag .label{{color:inherit}}.flag ul{{margin:8px 0 0;padding:0;list-style:none;display:grid;gap:3px}}
section{{padding:56px 0}}section.band{{background:var(--band)}}
.shead{{margin-bottom:26px}}.shead h2{{font-size:30px;letter-spacing:-.5px;margin:0 0 6px}}.shead p{{margin:0;color:var(--mute);font-weight:500}}
.grid2{{display:grid;grid-template-columns:1.3fr 1fr;gap:20px;align-items:start}}
.card{{background:#fff;border:1px solid var(--line);border-radius:var(--radius);padding:20px 22px}}
.card h3,.lcard h3{{margin:0;font-size:17px}}.card h3{{margin-bottom:12px}}
svg{{display:block}}.mapsvg svg{{width:100%;height:auto;border-radius:10px}}
.iss:hover .ring,.iss:focus-visible .ring{{stroke-width:4}}
.legend{{display:flex;flex-wrap:wrap;gap:14px;margin-top:10px;font-size:12px;color:var(--mute);font-weight:500}}
.legend i{{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px;vertical-align:-1px}}.legend i.ring{{background:none;border:2px solid}}.legend i.dashed{{border-style:dashed}}
.note{{margin:8px 0 0;font-size:12px;color:#8a5a00;font-weight:500}}
.lcards{{display:grid;gap:14px}}
.lcard{{background:#fff;border:1px solid var(--line);border-radius:var(--radius);padding:18px 20px;display:grid;grid-template-columns:44px 1fr;column-gap:14px}}
.lcard>*:not(.licon){{grid-column:2}}
.licon{{grid-row:span 4;width:44px;height:44px;border-radius:10px;background:var(--tint);color:var(--brand-d);display:grid;place-items:center}}
.lmeta{{margin:2px 0 8px;font-size:13px;color:var(--mute)}}.lmeta b{{color:var(--ink)}}
.bar{{height:6px;background:#e3e1de;border-radius:6px;overflow:hidden;margin-bottom:10px}}.bar span{{display:block;height:100%;background:var(--ok)}}
.chips{{display:flex;flex-wrap:wrap;gap:6px}}
.chip{{display:inline-flex;gap:6px;align-items:center;border:1px solid var(--line);border-radius:999px;padding:2px 10px;font-size:12px;font-weight:500;color:var(--mute)}}.chip b{{color:var(--ink)}}
.okchip{{font-size:12px;color:var(--brand-d);font-weight:600}}
.filters{{display:flex;gap:12px;flex-wrap:wrap;align-items:end;margin-bottom:14px}}
.field{{display:grid;gap:4px;font-size:12px;font-weight:600;color:var(--mute)}}
.seg{{display:inline-flex;background:#ecebea;border-radius:10px;padding:3px;gap:2px}}
.seg button{{min-height:40px;border:0;background:none;font:500 14px Montserrat,sans-serif;color:var(--mute);padding:6px 16px;border-radius:7px}}
.seg button:hover{{color:var(--ink);background:#f6f5f4}}
.seg button[aria-pressed=true]{{background:#fff;color:var(--brand-d);font-weight:700;box-shadow:inset 0 -2px 0 var(--brand)}}
select,input{{min-height:44px;font:500 14px Montserrat,sans-serif;color:var(--ink);padding:9px 12px;border:1px solid var(--field);border-radius:8px;background:#fff}}
select:hover,input:hover{{border-color:var(--ink)}}input{{min-width:220px}}
.tablecard{{padding:6px 0 0;overflow:hidden}}.scroll{{max-height:560px;overflow:auto}}
table{{width:100%;border-collapse:collapse;font-size:13.5px}}
th,td{{text-align:left;padding:11px 16px;border-bottom:1px solid var(--line);vertical-align:top}}
th{{font-size:12px;font-weight:600;color:var(--mute);position:sticky;top:0;background:#fff}}
td.num,th.num{{text-align:right;white-space:nowrap}}.mono{{font-variant-numeric:tabular-nums;font-size:12.5px;color:var(--mute)}}
.mute{{color:var(--soft);font-weight:500}}.code{{display:block;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;color:var(--soft)}}
tr.hl td{{background:#fff6e0}}tbody tr:hover td{{background:#fafaf9}}
.linkbtn{{background:none;border:0;padding:10px 4px;font:600 13.5px Montserrat,sans-serif;color:var(--brand-d);text-decoration:underline}}
footer{{padding:28px 0 40px;color:var(--mute);font-size:13px;border-top:1px solid var(--line)}}footer a{{color:var(--blue)}}
@media (max-width:900px){{.hero .wrap,.grid2{{grid-template-columns:1fr}}h1{{font-size:31px}}.top a.lnk{{display:none}}.wrap{{padding:0 18px}}input{{min-width:0;width:100%}}.field.q{{flex:1 1 100%}}}}
@media (max-width:420px){{.logo{{font-size:18px}}.top .wrap{{gap:12px}}.top .btn{{padding:9px 12px;font-size:13px}}}}
</style></head><body>
<a class="skip" href="#issues">Skip to the issue list</a>
<header class="top"><div class="wrap"><span class="logo">geodata<span>qa</span></span>
<nav aria-label="Report sections" style="display:flex;gap:28px"><a class="lnk" href="#map">Map</a><a class="lnk" href="#layers">Layers</a><a class="lnk" href="#issues">All issues</a></nav>
<span class="sp"></span><a class="btn" href="qa_report.csv" download>Download CSV</a></div></header>

<main>
<div class="hero"><div class="wrap"><div>
<p class="eyebrow">{esc(result.rules_name)}</p>
<h1>{esc(headline)}</h1>
<p class="lede">{total_feats:,} features checked against {len(result.feature_counts)} layer rule sets. Every issue below has a location, a reason and the feature ID to fix.</p>
<p class="meta">Source <code>{esc(result.source or 'not given')}</code> · Run {esc(result.run_at)}{esc(crs_txt)}</p>
<div class="actions"><a class="btn" href="#issues">Review the issues</a><a class="btn ghost" href="#map">See them on the map</a></div>
</div>
<aside class="rcard" aria-label="Summary">
<p class="label">QA report</p><h2>{total_feats:,} features checked</h2>
<ul class="tally"><li><span class="dot ok"></span>{clean:,} clean, no issues</li>
<li><span class="dot warning"></span>{feat_warn:,} with warnings only</li>
<li><span class="dot error"></span>{feat_err:,} with errors</li>{layer_note}</ul>
<div class="flag {status_cls}"><p class="label">{esc(status_txt)}</p>
{('<ul>' + ''.join(flag_lines) + '</ul>') if flag_lines else ''}</div>
<p class="meta" style="margin-top:12px">{result.errors} errors · {result.warnings} warnings</p>
</aside></div></div>

<section class="band" id="map"><div class="wrap">
<div class="shead"><h2>Where the issues are</h2><p>Select a ring to jump to its row. Solid red rings are errors, dashed amber rings are warnings.</p></div>
<div class="grid2">
<div class="card"><h3>Issue map</h3><div class="mapsvg">{_svg_map(result)}</div></div>
<div class="lcards" id="layers">{''.join(layer_cards)}</div>
</div></div></section>

<section id="issues" tabindex="-1"><div class="wrap">
<div class="shead"><h2>All issues ({len(result.issues)})</h2><p>Filter by severity, layer or rule, or search the messages.</p></div>
<div class="filters">
<div class="field">Severity<div class="seg" role="group" aria-label="Severity">
<button type="button" aria-pressed="true" data-v="">All</button><button type="button" aria-pressed="false" data-v="error">Errors</button><button type="button" aria-pressed="false" data-v="warning">Warnings</button></div></div>
<label class="field" for="fl">Layer<select id="fl"><option value="">All layers</option>{layers_opts}</select></label>
<label class="field" for="fr">Rule<select id="fr"><option value="">All rules</option>{rules_opts}</select></label>
<label class="field q" for="fq">Search<input id="fq" type="search" placeholder="e.g. TG-00032"></label>
</div>
<div class="card tablecard"><div class="scroll"><table><thead><tr><th scope="col">Severity</th><th scope="col">Feature</th><th scope="col">Rule</th><th scope="col">What is wrong</th><th scope="col" class="num">X, Y</th></tr></thead>
<tbody id="tb">{''.join(rows_issue) or '<tr><td colspan=5>No issues found. Every feature passed the rules in this run.</td></tr>'}
<tr id="nomatch" hidden><td colspan="5">No issues match these filters. <button type="button" class="linkbtn" id="clear">Clear filters</button></td></tr></tbody></table></div></div>
</div></section>
</main>

<footer><div class="wrap">Generated by <a href="https://github.com/knlathifah/geodata-qa-toolbox">GeoData QA Toolbox</a> in {result.seconds}s. The same issues are in the CSV, JSON and GeoJSON files next to this report. <span class="meta">Status: {status_cls.upper()}</span></div></footer>
<script>
const $=id=>document.getElementById(id);let sev='';
const segs=document.querySelectorAll('.seg button');
function f(){{const l=$('fl').value,r=$('fr').value,q=$('fq').value.toLowerCase();let shown=0;
for(const tr of $('tb').rows){{if(!tr.dataset.sev)continue;
tr.hidden=(sev&&tr.dataset.sev!==sev)||(l&&tr.dataset.layer!==l)||(r&&tr.dataset.rule!==r)||(q&&!tr.textContent.toLowerCase().includes(q));if(!tr.hidden)shown++;}}
const nm=$('nomatch');if(nm)nm.hidden=shown>0||!document.querySelector('#tb tr[data-sev]');}}
function setSev(v){{sev=v;segs.forEach(x=>x.setAttribute('aria-pressed',String(x.dataset.v===v)));f();}}
segs.forEach(b=>b.onclick=()=>setSev(b.dataset.v));
['fl','fr'].forEach(i=>$(i).onchange=f);$('fq').oninput=f;
$('clear').onclick=()=>{{$('fl').value='';$('fr').value='';$('fq').value='';setSev('');}};
function show(){{const tr=document.getElementById(location.hash.slice(1));if(!tr||!tr.dataset.sev)return;
if(tr.hidden){{$('fl').value='';$('fr').value='';$('fq').value='';setSev('');}}
document.querySelectorAll('tr.hl').forEach(t=>t.classList.remove('hl'));tr.classList.add('hl');tr.scrollIntoView({{block:'center'}});}}
window.addEventListener('hashchange',show);show();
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
