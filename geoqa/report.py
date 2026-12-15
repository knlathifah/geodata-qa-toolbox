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

LAYER_COLOURS = ["#5b8def", "#2bb39a", "#a77ee8", "#e0a537", "#6b7a8f"]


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
             f'<rect width="{width}" height="{height}" fill="#f6f7f9"/>']
    legend = []
    skip = _outliers(result)
    colours = {name: LAYER_COLOURS[i % len(LAYER_COLOURS)] for i, name in enumerate(result.layers)}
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
        colour = "#d6334a" if i.severity == "error" else "#e88a1a"
        title = html.escape(f"{i.layer} #{i.oid}: {i.message}")
        parts.append(f'<g class="iss" data-row="r{n}"><circle cx="{x}" cy="{y}" r="7" fill="none" '
                     f'stroke="{colour}" stroke-width="2.2"/><title>{title}</title></g>')
    parts.append("</svg>")
    leg = "".join(f'<span><i style="background:{c}"></i>{html.escape(n)}</span>' for n, c in legend)
    leg += ('<span><i class="ring" style="border-color:#d6334a"></i>error</span>'
            '<span><i class="ring" style="border-color:#e88a1a"></i>warning</span>')
    note = (f'<p class="note">{off_map} issue(s) lie outside the map area '
            '(see <code>outside_extent</code> in the table).</p>') if off_map else ""
    return "".join(parts) + f'<div class="legend">{leg}</div>' + note


def write_html(result: QAResult, path: str) -> str:
    esc = html.escape
    summary = result.summary()
    total_feats = sum(result.feature_counts.values())
    rows_layer = []
    for name, count in result.feature_counts.items():
        flagged = result.features_with_issues(name)
        rules = summary.get(name, {})
        chips = " ".join(f'<span class="chip">{esc(r)} <b>{c}</b></span>' for r, c in sorted(rules.items()))
        pct = 100.0 * (count - flagged) / count if count else 0.0
        rows_layer.append(
            f"<tr><td><b>{esc(name)}</b></td><td class=num>{count}</td><td class=num>{flagged}</td>"
            f"<td class=num>{pct:.1f}%</td><td>{chips or '<span class=ok>clean</span>'}</td></tr>")
    for name, rules in summary.items():
        if name not in result.feature_counts:
            chips = " ".join(f'<span class="chip">{esc(r)} <b>{c}</b></span>' for r, c in rules.items())
            rows_layer.append(f"<tr><td><b>{esc(name)}</b></td><td class=num>–</td><td class=num>–</td><td class=num>–</td><td>{chips}</td></tr>")

    rows_issue = []
    for n, i in enumerate(result.issues):
        loc = f"{i.x:.1f}, {i.y:.1f}" if i.x is not None else ""
        rows_issue.append(
            f'<tr id="r{n}" data-sev="{i.severity}" data-layer="{esc(i.layer)}" data-rule="{esc(i.rule)}">'
            f'<td><span class="sev {i.severity}">{i.severity}</span></td><td>{esc(i.layer)}</td>'
            f'<td class=num>{esc(str(i.oid)) if i.oid is not None else "–"}</td><td><code>{esc(i.rule)}</code></td>'
            f'<td>{esc(i.field or "")}</td><td>{esc(i.message)}</td><td class="num mono">{loc}</td></tr>')

    layers_opts = "".join(f"<option>{esc(n)}</option>" for n in sorted({i.layer for i in result.issues}))
    rules_opts = "".join(f"<option>{esc(r)}</option>" for r in sorted({i.rule for i in result.issues}))
    status = "pass" if result.errors == 0 else "fail"

    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>QA report · {esc(result.rules_name)}</title>
<style>
:root{{--ink:#18202b;--mute:#5d6878;--line:#e3e7ee;--bg:#fff;--err:#d6334a;--warn:#c9700c;--ok:#1d8a5b}}
*{{box-sizing:border-box}}body{{margin:0;font:14px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:var(--ink);background:#fafbfc}}
header{{padding:28px 32px 18px;border-bottom:1px solid var(--line);background:var(--bg)}}
h1{{font-size:22px;margin:0 0 4px}}h2{{font-size:15px;margin:0 0 12px;text-transform:uppercase;letter-spacing:.06em;color:var(--mute)}}
.meta{{color:var(--mute);font-size:13px}}main{{padding:24px 32px;max-width:1240px}}
.cards{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-bottom:24px}}
.card{{background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:14px 16px}}
.card .v{{font-size:28px;font-weight:650;font-variant-numeric:tabular-nums}}.card .k{{color:var(--mute);font-size:12px;text-transform:uppercase;letter-spacing:.05em}}
.v.err{{color:var(--err)}}.v.warn{{color:var(--warn)}}.v.pass{{color:var(--ok)}}.v.fail{{color:var(--err)}}
.grid{{display:grid;grid-template-columns:1.25fr 1fr;gap:20px;align-items:start}}
section{{background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin-bottom:20px}}
svg{{width:100%;height:auto;border-radius:6px;display:block}}.iss{{cursor:pointer}}
.legend{{display:flex;flex-wrap:wrap;gap:14px;margin-top:8px;font-size:12px;color:var(--mute)}}
.legend i{{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px;vertical-align:-1px}}.note{{margin:8px 0 0;font-size:12px;color:var(--warn)}}.legend i.ring{{background:none;border:2px solid}}
table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}}
th{{color:var(--mute);font-weight:600;font-size:12px;position:sticky;top:0;background:var(--bg)}}td.num{{text-align:right;font-variant-numeric:tabular-nums}}.mono{{font-family:ui-monospace,monospace;font-size:12px}}
.chip{{display:inline-block;background:#eef1f6;border-radius:999px;padding:1px 8px;margin:1px 2px;font-size:12px}}.ok{{color:var(--ok)}}
.sev{{display:inline-block;border-radius:4px;padding:0 6px;font-size:11px;font-weight:650;text-transform:uppercase}}
.sev.error{{background:#fde8eb;color:var(--err)}}.sev.warning{{background:#fdf1e1;color:var(--warn)}}
.filters{{display:flex;gap:8px;margin-bottom:10px;flex-wrap:wrap}}select,input{{font:inherit;padding:5px 8px;border:1px solid var(--line);border-radius:6px;background:#fff}}
.scroll{{max-height:560px;overflow:auto}}tr.hl td{{background:#fff7d6}}
@media (max-width:900px){{.cards{{grid-template-columns:repeat(2,1fr)}}.grid{{grid-template-columns:1fr}}}}
</style></head><body>
<header><h1>{esc(result.rules_name)}</h1>
<div class="meta">Source: <code>{esc(result.source or '—')}</code> · Run {esc(result.run_at)} · {result.seconds}s · GeoData QA Toolbox</div></header>
<main>
<div class="cards">
<div class="card"><div class="k">Result</div><div class="v {status}">{status.upper()}</div></div>
<div class="card"><div class="k">Features checked</div><div class="v">{total_feats:,}</div></div>
<div class="card"><div class="k">Errors</div><div class="v err">{result.errors}</div></div>
<div class="card"><div class="k">Warnings</div><div class="v warn">{result.warnings}</div></div>
</div>
<div class="grid">
<section><h2>Where the issues are</h2>{_svg_map(result)}</section>
<section><h2>By layer</h2><table><thead><tr><th>Layer</th><th class=num>Features</th><th class=num>Flagged</th><th class=num>Clean</th><th>Issues by rule</th></tr></thead>
<tbody>{''.join(rows_layer)}</tbody></table></section>
</div>
<section><h2>All issues ({len(result.issues)})</h2>
<div class="filters"><select id="fs"><option value="">All severities</option><option>error</option><option>warning</option></select>
<select id="fl"><option value="">All layers</option>{layers_opts}</select>
<select id="fr"><option value="">All rules</option>{rules_opts}</select>
<input id="fq" placeholder="Search message…" size="24"></div>
<div class="scroll"><table><thead><tr><th>Severity</th><th>Layer</th><th class=num>OID</th><th>Rule</th><th>Field</th><th>Message</th><th class=num>X, Y</th></tr></thead>
<tbody id="tb">{''.join(rows_issue) or '<tr><td colspan=7 class=ok>No issues found.</td></tr>'}</tbody></table></div></section>
</main>
<script>
const $=id=>document.getElementById(id);
function f(){{const s=$('fs').value,l=$('fl').value,r=$('fr').value,q=$('fq').value.toLowerCase();
for(const tr of $('tb').rows){{if(!tr.dataset.sev)continue;
tr.hidden=(s&&tr.dataset.sev!==s)||(l&&tr.dataset.layer!==l)||(r&&tr.dataset.rule!==r)||(q&&!tr.textContent.toLowerCase().includes(q));}}}}
['fs','fl','fr'].forEach(i=>$(i).onchange=f);$('fq').oninput=f;
document.querySelectorAll('.iss').forEach(g=>g.onclick=()=>{{const tr=$(g.dataset.row);if(!tr)return;
document.querySelectorAll('tr.hl').forEach(t=>t.classList.remove('hl'));tr.classList.add('hl');tr.scrollIntoView({{block:'center',behavior:'smooth'}});}});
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
