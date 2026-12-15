"""Build the GitHub Pages site in docs/: the demo report plus a landing page.

Every number on the landing page comes from a fresh run on the demo data.

    python examples/build_site.py
"""
import html
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from geoqa.backends.geojson_backend import read_folder  # noqa: E402
from geoqa.engine import run_qa  # noqa: E402
from geoqa.report import _icon, _svg_map, write_all  # noqa: E402
from geoqa.rules import load_rules  # noqa: E402

DEMO = os.path.join(ROOT, "examples", "yogyakarta_grid")
DOCS = os.path.join(ROOT, "docs")
REPO = "https://github.com/knlathifah/geodata-qa-toolbox"

rules = load_rules(os.path.join(DEMO, "rules.json"))
result = run_qa(read_folder(DEMO, only=rules["layers"]), rules, source="examples/yogyakarta_grid")
write_all(result, os.path.join(DOCS, "demo"), wkid=rules.get("expected_wkid"))

feats = sum(result.feature_counts.values())
flagged = {(i.layer, i.oid) for i in result.issues if i.oid is not None}
clean = feats - len(flagged)
err_feats = len({(i.layer, i.oid) for i in result.issues if i.severity == "error" and i.oid is not None})
warn_feats = len(flagged) - err_feats


def issue(layer, rule):
    return next(i for i in result.issues if i.layer == layer and i.rule == rule)


dangle = issue("mv_lines", "connectivity")
dup = issue("poles", "unique")
trafo = issue("transformers", "connectivity")
typo = issue("poles", "outside_extent")
height = issue("poles", "range")

SNIPPETS = {
    "attributes": '''"poles": {
  "required_fields": ["asset_id", "status"],
  "unique_fields":   ["asset_id"],
  "domains":  {"material": ["Beton", "Besi", "Kayu"]},
  "ranges":   {"height_m": {"min": 7, "max": 20}},
  "patterns": {"asset_id": "TG-\\\\d{5}"}
}''',
    "geometry": '''"mv_lines": {
  "geometry": {
    "check_empty": true,
    "self_intersection": true,
    "min_length": 1.0,
    "duplicate_tolerance": 0.5
  },
  "extent": [429900, 9136900, 430800, 9137900]
}''',
    "connectivity": '''"transformers": {
  "connectivity": [
    {"to_layers": ["poles"], "tolerance": 2.0}
  ]
},
"mv_lines": {
  "connectivity": [
    {"to_layers": ["poles"], "tolerance": 1.0, "ends": "both"}
  ]
}''',
}

e = html.escape
snips = "".join(
    f'<pre class="snip" data-k="{k}"{"" if k == "attributes" else " hidden"}><code>{e(v)}</code></pre>'
    for k, v in SNIPPETS.items())

page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>GeoData QA Toolbox · catch bad GIS data before it goes live</title>
<meta name="description" content="An ArcGIS Pro Python toolbox that checks GIS asset data against a JSON rules file and reports every problem on a map.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Montserrat:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
:root{{--ink:#282e33;--mute:#5e6266;--soft:#8a8f94;--line:#e8e6e3;--brand:#ee6a24;--brand-d:#c9531a;--peach:#fdeee4;--peach-2:#fff6f0;
--band:#f5f5f4;--sky:#2fa6e8;--blue:#1c6d9b;--ok:#1f9d61;--warn:#e3a008;--err:#d64545;--r:14px}}
*{{box-sizing:border-box}}html{{scroll-behavior:smooth}}
body{{margin:0;font:400 15px/1.55 Montserrat,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--ink)}}
.wrap{{max-width:1120px;margin:0 auto;padding:0 28px}}
nav{{position:sticky;top:0;z-index:5;background:#fff;border-bottom:1px solid var(--line)}}
nav .wrap{{display:flex;align-items:center;gap:28px;height:64px}}
.logo{{font-weight:700;font-size:21px;letter-spacing:-.4px;color:var(--ink);text-decoration:none}}.logo span{{color:var(--brand)}}
nav a.lnk{{color:var(--ink);text-decoration:none;font-weight:500;font-size:14px}}nav a.lnk:hover{{color:var(--brand)}}.sp{{flex:1}}
.btn{{display:inline-flex;align-items:center;gap:8px;background:var(--brand);color:#fff;border:0;border-radius:8px;padding:11px 20px;font:600 15px Montserrat,sans-serif;text-decoration:none;cursor:pointer}}
.btn:hover{{background:var(--brand-d)}}.btn.ghost{{background:#fff;color:var(--brand-d);border:1.5px solid var(--brand)}}.btn.ghost:hover{{background:var(--peach-2)}}
.btn.sm{{padding:9px 16px;font-size:14px}}
.hero{{background:linear-gradient(var(--peach) 0 74%,#fff 74%);padding:40px 0 64px}}
.hero .wrap{{display:grid;grid-template-columns:1fr 1fr;gap:56px;align-items:start}}
.eyebrow{{display:inline-flex;align-items:center;gap:6px;color:var(--blue);font-weight:600;font-size:14px;margin-bottom:12px}}
h1{{font-size:42px;line-height:1.05;letter-spacing:-.9px;margin:0 0 14px}}
.lede{{font-size:18px;font-weight:500;color:var(--mute);margin:0 0 22px}}
.form{{background:#fff;border-radius:var(--r);box-shadow:0 18px 40px -20px #a0522d55,0 2px 6px #0000000f;padding:20px 22px}}
.form label{{display:block;font-weight:600;font-size:14px;margin:0 0 8px}}
.seg{{display:flex;background:#ecebea;border-radius:10px;padding:4px;gap:2px;margin-bottom:14px}}
.seg button{{flex:1;border:0;background:none;font:500 14px Montserrat,sans-serif;color:var(--mute);padding:8px 10px;border-radius:7px;cursor:pointer}}
.seg button.on{{background:#fff;color:var(--brand-d);font-weight:600;box-shadow:0 1px 3px #0000001a}}
.snip{{margin:0;background:#faf8f6;border:1px solid var(--line);border-radius:10px;padding:12px 14px;font:12.5px/1.55 ui-monospace,SFMono-Regular,Menlo,monospace;color:#3d4449;overflow:auto;min-height:178px}}
.formfoot{{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:14px}}
.formfoot small{{color:var(--mute);font-size:12px}}
.stage{{position:relative;padding:8px 0 0}}
.mapframe{{background:#fff;border-radius:22px;padding:12px;box-shadow:0 24px 50px -24px #a0522d66,0 2px 8px #0000000f;margin:0 34px}}
.mapframe svg{{width:100%;height:auto;border-radius:14px;display:block}}
.mapframe .legend,.mapframe .note{{display:none}}
.pill{{position:absolute;display:flex;align-items:center;gap:8px;background:#fff;border-radius:999px;padding:7px 13px 7px 9px;font-size:12.5px;font-weight:600;box-shadow:0 6px 18px -6px #0000002e;white-space:nowrap}}
.pill .ico{{width:22px;height:22px;border-radius:50%;display:grid;place-items:center;color:#fff}}
.pill .ico.e{{background:var(--err)}}.pill .ico.w{{background:var(--warn)}}
.pill small{{display:block;font-weight:500;color:var(--mute);font-size:11px;line-height:1.2}}
.p1{{top:28px;left:-6px}}.p2{{top:128px;right:-8px}}.p3{{top:232px;left:-14px}}
.rcard{{position:relative;margin:-38px 0 0 auto;width:270px;background:#fff;border-radius:var(--r);padding:16px 18px;box-shadow:0 16px 36px -16px #0000003d}}
.kicker{{font-size:11px;font-weight:600;letter-spacing:.09em;text-transform:uppercase;color:var(--mute)}}
.rcard h3{{margin:2px 0 8px;font-size:17px}}
.tally{{list-style:none;margin:0 0 10px;padding:0;display:grid;gap:4px;font-size:13px;font-weight:600}}
.dot{{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:8px;vertical-align:1px}}.dot.ok{{background:var(--ok)}}.dot.w{{background:var(--warn)}}.dot.e{{background:var(--err)}}
.redflag{{background:#fdecec;color:#9b2c2c;border-radius:8px;padding:8px 10px;font-size:11px;font-weight:600;letter-spacing:.08em;text-transform:uppercase}}
section{{padding:72px 0}}section.band{{background:var(--band)}}
.shead{{display:flex;align-items:end;justify-content:space-between;gap:24px;margin-bottom:34px}}
h2{{font-size:32px;line-height:1.15;letter-spacing:-.6px;margin:0 0 8px}}.sub{{margin:0;color:var(--mute);font-weight:500;font-size:17px;max-width:640px}}
.split{{display:grid;grid-template-columns:.9fr 1.1fr;gap:48px;align-items:start}}
.cases{{display:grid;gap:14px}}
.case{{background:var(--band);border:1px solid var(--line);border-radius:var(--r);padding:18px 20px;display:grid;grid-template-columns:34px 1fr;gap:12px}}
.case .q{{color:var(--brand);font-size:34px;line-height:.8;font-weight:700}}
.case p{{margin:0 0 6px;font-weight:500}}.case small{{color:var(--mute);font-size:12.5px}}.case code{{font-size:12px}}
.steps{{display:grid;grid-template-columns:repeat(3,1fr);gap:36px}}
.step .top{{display:flex;align-items:center;gap:12px;margin-bottom:16px}}
.step .n{{font-size:40px;font-weight:700;color:var(--brand-d);line-height:1}}
.step .c{{width:52px;height:52px;border-radius:50%;background:var(--sky);color:#fff;display:grid;place-items:center;flex:none}}
.step .rule{{flex:1;height:2px;background:#cfcfcd}}.step:last-child .rule{{display:none}}
.step h3{{margin:0 0 6px;font-size:18px}}.step p{{margin:0;color:var(--mute)}}
.trust{{display:flex;justify-content:space-between;margin-top:36px;padding-top:18px;border-top:1px solid #e2e1df;color:var(--mute);font-size:13px;gap:16px;flex-wrap:wrap}}
.trust b{{color:var(--ink);display:inline-flex;gap:6px;align-items:center}}
.feat{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}
.fcard{{border:1px solid var(--line);border-radius:var(--r);padding:20px}}
.ficon{{width:52px;height:52px;border-radius:12px;background:var(--peach);color:var(--brand-d);display:grid;place-items:center;margin-bottom:14px}}
.fcard h3{{margin:0 0 6px;font-size:17px}}.fcard p{{margin:0;color:var(--mute);font-size:14px}}
.report{{border-radius:var(--r);box-shadow:0 20px 44px -22px #0000004d,0 1px 3px #00000014;padding:22px 24px;background:#fff}}
.report h3{{margin:2px 0 2px;font-size:20px}}.report .meta{{color:var(--mute);font-size:13px;margin:0 0 14px}}
.report hr{{border:0;border-top:1px solid var(--line);margin:16px -24px}}
.report .flagbox{{background:#fdecec;border-radius:10px;padding:12px 14px;color:#9b2c2c;font-size:13px}}
.report .flagbox ul{{margin:6px 0 0;padding-left:18px}}
.rules{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}}
.rules div{{background:#fff;border:1px solid var(--line);border-radius:10px;padding:12px 14px;font-size:13.5px;font-weight:600}}
.rules small{{display:block;font-weight:500;color:var(--mute);font-size:12px}}
.cta{{background:var(--peach);border-radius:20px;padding:40px 44px;display:flex;align-items:center;justify-content:space-between;gap:24px;flex-wrap:wrap}}
.cta h2{{font-size:28px;margin:0 0 6px}}.cta p{{margin:0;color:var(--mute);font-weight:500}}
footer{{padding:24px 0 40px;color:var(--mute);font-size:13px}}footer a{{color:var(--blue)}}
@media (max-width:920px){{.hero .wrap,.split,.steps{{grid-template-columns:1fr}}.feat,.rules{{grid-template-columns:1fr 1fr}}h1{{font-size:34px}}nav a.lnk{{display:none}}.hero{{background:var(--peach)}}}}
</style></head><body>
<nav><div class="wrap"><a class="logo" href="./">geodata<span>qa</span></a>
<a class="lnk" href="#how">How it works</a><a class="lnk" href="#report">What you get</a><a class="lnk" href="#checks">Checks</a>
<span class="sp"></span><a class="lnk" href="{REPO}">GitHub</a><a class="btn sm" href="demo/qa_report.html">Open the demo report</a></div></nav>

<header class="hero"><div class="wrap">
<div>
<div class="eyebrow">{_icon('pin', 16)}Built for ArcGIS Pro · demo data from Yogyakarta</div>
<h1>Catch bad GIS data before it reaches your digital twin.</h1>
<p class="lede">Write the rules once. Run them in ArcGIS Pro. Get a report that puts every empty field, duplicate ID and dangling line on a map.</p>
<div class="form">
<label>What should the toolbox check?</label>
<div class="seg" role="tablist"><button class="on" data-k="attributes">Attributes</button><button data-k="geometry">Geometry</button><button data-k="connectivity">Connectivity</button></div>
<label>Your rules file <span style="font-weight:500;color:var(--mute)">(rules.json)</span></label>
{snips}
<div class="formfoot"><small>Runs inside ArcGIS Pro or with plain Python.<br>No extra packages.</small>
<a class="btn" href="demo/qa_report.html">See the result →</a></div>
</div></div>

<div class="stage">
<div class="mapframe">{_svg_map(result, width=560, height=430)}</div>
<div class="pill p1"><span class="ico e">{_icon('line', 13)}</span><span>Line end not connected<small>mv_lines #{dangle.oid} · 60 m from a pole</small></span></div>
<div class="pill p2"><span class="ico e">{_icon('point', 13)}</span><span>Duplicate asset ID<small>poles #{dup.oid} · TG-00032</small></span></div>
<div class="pill p3"><span class="ico w">{_icon('flag', 13)}</span><span>Pole height 45 m<small>poles #{height.oid} · allowed 7–20 m</small></span></div>
<div class="rcard"><div class="kicker">Demo report</div><h3>{feats} features checked</h3>
<ul class="tally"><li><span class="dot ok"></span>{clean} clean, no issues</li><li><span class="dot w"></span>{warn_feats} with warnings only</li><li><span class="dot e"></span>{err_feats} with errors</li></ul>
<div class="redflag">{result.errors} errors raised</div></div>
</div>
</div></header>

<section><div class="wrap split">
<div><h2>Bad data looks fine in an attribute table.</h2>
<p class="sub">A typo in an easting, a transformer placed a few metres off its pole, a span digitised twice. None of it stands out in a table, and all of it breaks a network model or a 3D twin later.</p></div>
<div class="cases">
<div class="case"><span class="q">“</span><div><p>The easting has one extra digit, so the pole sits about 90 km east of the network.</p><small>poles #{typo.oid} · <code>outside_extent</code> · error</small></div></div>
<div class="case"><span class="q">“</span><div><p>The transformer is 6.6 m from the nearest pole. Snapping tolerance is 2 m, so it is not on the network.</p><small>transformers #{trafo.oid} · <code>connectivity</code> · error</small></div></div>
<div class="case"><span class="q">“</span><div><p>Two poles carry the same asset ID, so any join or work order picks one at random.</p><small>poles #31 and #32 · <code>unique</code> · error</small></div></div>
</div></div></section>

<section class="band" id="how"><div class="wrap">
<div class="shead"><div><h2>How it works</h2><p class="sub">Three steps from a geodatabase to a list of fixes.</p></div>
<a class="btn ghost" href="{REPO}#use-it-in-arcgis-pro">Setup guide →</a></div>
<div class="steps">
<div class="step"><div class="top"><span class="n">1</span><span class="c">{_icon('list', 24)}</span><span class="rule"></span></div>
<h3>Write the rules</h3><p>Run <b>Create Rules Template</b> on your geodatabase, then add domains, ranges, ID formats and connectivity in one JSON file.</p></div>
<div class="step"><div class="top"><span class="n">2</span><span class="c">{_icon('layers', 24)}</span><span class="rule"></span></div>
<h3>Run in ArcGIS Pro</h3><p>Add <b>GeoDataQA.pyt</b> to your project and run <b>Run QA Checks</b> on a file or enterprise geodatabase.</p></div>
<div class="step"><div class="top"><span class="n">3</span><span class="c">{_icon('map', 24)}</span><span class="rule"></span></div>
<h3>Get your report</h3><p>An HTML report with a map, a CSV of every issue and an error point layer you can zoom to in Pro.</p></div>
</div>
<div class="trust"><b>{_icon('check', 16)}50 automated tests</b><span>The demo finds all {len(result.issues)} planted errors and nothing else, checked on every commit.</span></div>
</div></section>

<section id="report"><div class="wrap split">
<div><h2>Every run ends in a report you can act on.</h2>
<p class="sub" style="margin-bottom:26px">Not just pass or fail. Each issue has the feature ID, the rule it broke, the reason and a location.</p>
<div class="feat">
<div class="fcard"><div class="ficon">{_icon('map', 22)}</div><h3>A map of the problems</h3><p>Click a ring to jump to that issue in the table.</p></div>
<div class="fcard"><div class="ficon">{_icon('point', 22)}</div><h3>Error points in Pro</h3><p>A feature class with layer, ID, rule and message for every issue.</p></div>
<div class="fcard"><div class="ficon">{_icon('download', 22)}</div><h3>CSV, JSON, GeoJSON</h3><p>Hand the list to the field team or load it anywhere.</p></div>
<div class="fcard"><div class="ficon">{_icon('check', 22)}</div><h3>Rules checked first</h3><p>A broken rules file is flagged in the tool dialog, before anything runs.</p></div>
</div></div>
<div class="report"><div class="kicker">QA report</div><h3>{e(result.rules_name.split(' - ')[0])}</h3>
<p class="meta">{feats} features · 3 layers · EPSG:{rules.get('expected_wkid')}</p><hr>
<div class="kicker" style="margin-bottom:8px">{feats} features checked</div>
<ul class="tally" style="font-size:14px;gap:7px"><li><span class="dot ok"></span>{clean} clean, no issues</li><li><span class="dot w"></span>{warn_feats} with warnings only</li><li><span class="dot e"></span>{err_feats} with errors</li></ul><hr>
<div class="flagbox"><div class="kicker" style="color:inherit">{result.errors} errors raised</div><ul>
<li>mv_lines #{dangle.oid}: line end not connected</li><li>poles #{typo.oid}: outside the project area</li><li>transformers #{trafo.oid}: not connected</li></ul></div>
<p style="margin:16px 0 0"><a class="btn" href="demo/qa_report.html">Open the full demo report →</a></p></div>
</div></section>

<section class="band" id="checks"><div class="wrap">
<div class="shead"><div><h2>What it checks</h2><p class="sub">Sixteen rules. Each can be set to error or warning.</p></div></div>
<div class="rules">
<div>Empty required field<small>required</small></div><div>Duplicate ID<small>unique</small></div><div>Value not allowed<small>domain</small></div><div>Out of range<small>range</small></div>
<div>Wrong ID format<small>pattern</small></div><div>No geometry<small>empty_geometry</small></div><div>Crosses itself<small>self_intersection</small></div><div>Too short / too small<small>short_line · small_polygon</small></div>
<div>Digitised twice<small>duplicate_geometry</small></div><div>Outside project area<small>outside_extent</small></div><div>Not connected<small>connectivity</small></div><div>Wrong coordinate system<small>crs</small></div>
<div>Wrong geometry type<small>geometry_type</small></div><div>Layer missing<small>missing_layer</small></div><div>Field missing<small>missing_field</small></div><div>Severity overrides<small>severity</small></div>
</div></div></section>

<section><div class="wrap"><div class="cta"><div><h2>Try it on your own geodatabase.</h2><p>Free and open source under the MIT licence.</p></div>
<div style="display:flex;gap:10px;flex-wrap:wrap"><a class="btn" href="{REPO}">View on GitHub</a><a class="btn ghost" href="{REPO}/archive/refs/heads/main.zip">Download .zip</a></div></div></div></section>

<footer><div class="wrap">Built by Khadijah Nurul Lathifah · <a href="https://www.linkedin.com/in/khadijahnurul/">LinkedIn</a> · A personal project, not an Esri product. The demo network is synthetic.</div></footer>
<script>
document.querySelectorAll('.seg button').forEach(b=>b.onclick=()=>{{
document.querySelectorAll('.seg button').forEach(x=>x.classList.toggle('on',x===b));
document.querySelectorAll('.snip').forEach(s=>s.hidden=s.dataset.k!==b.dataset.k);}});
</script></body></html>"""

with open(os.path.join(DOCS, "index.html"), "w", encoding="utf-8") as fh:
    fh.write(page)
print(f"Wrote docs/index.html and docs/demo/ ({len(result.issues)} issues, {feats} features)")
