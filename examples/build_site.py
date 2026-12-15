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
from geoqa.report import RULE_LABELS, _svg_map, write_all  # noqa: E402
from geoqa.rules import DEFAULT_SEVERITY, load_rules  # noqa: E402

DEMO = os.path.join(ROOT, "examples", "yogyakarta_grid")
DOCS = os.path.join(ROOT, "docs")
REPO = "https://github.com/knlathifah/geodata-qa-toolbox"
FONT_URL = "https://fonts.googleapis.com/css2?family=Montserrat:wght@400;500;600;700&display=swap"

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

CATCHES = {
    "required": "A field the rules mark as required is empty or only spaces.",
    "unique": "Two or more features share an ID that must be unique.",
    "domain": "A value is not in the list of allowed values.",
    "range": "A number falls outside its minimum or maximum.",
    "pattern": "An ID does not match its format, such as TG-#####.",
    "empty_geometry": "A feature has no shape at all.",
    "self_intersection": "A line or polygon ring crosses itself.",
    "short_line": "A line is shorter than the minimum length.",
    "small_polygon": "A polygon is smaller than the minimum area.",
    "duplicate_geometry": "The same point or line was digitised twice.",
    "outside_extent": "A vertex lies outside the project area.",
    "connectivity": "A point or line end is not within tolerance of the network.",
    "crs": "A layer is not in the expected coordinate system.",
    "geometry_type": "A layer has a different geometry type than the rules expect.",
    "missing_layer": "A layer named in the rules is not in the geodatabase.",
    "missing_field": "A field named in the rules is not in the layer.",
}
assert set(CATCHES) == set(DEFAULT_SEVERITY), "every rule needs a line on the landing page"
check_rows = "".join(
    f'<tr><td>{html.escape(RULE_LABELS[r])}<span class="code">{r}</span></td>'
    f'<td>{html.escape(CATCHES[r])}</td>'
    f'<td><span class="dot {DEFAULT_SEVERITY[r]}"></span>{DEFAULT_SEVERITY[r].capitalize()}</td></tr>'
    for r in CATCHES)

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
    f'<pre class="snip" id="snip-{k}" role="tabpanel" aria-labelledby="tab-{k}" tabindex="0"'
    f'{"" if k == "attributes" else " hidden"}><code>{e(v)}</code></pre>'
    for k, v in SNIPPETS.items())
tabs = "".join(
    f'<button type="button" role="tab" id="tab-{k}" aria-controls="snip-{k}" '
    f'aria-selected="{"true" if k == "attributes" else "false"}" tabindex="{"0" if k == "attributes" else "-1"}">'
    f'{k.capitalize()}</button>'
    for k in SNIPPETS)
RED_RING = ('<svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true"><circle cx="11" cy="11" r="7" '
            'fill="none" stroke="#d64545" stroke-width="2.6"/></svg>')
AMBER_RING = ('<svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true"><circle cx="11" cy="11" r="7" '
              'fill="none" stroke="#b7791f" stroke-width="2.6" stroke-dasharray="3 2.4"/></svg>')

page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>GeoData QA Toolbox · catch bad GIS data before it goes live</title>
<meta name="description" content="An ArcGIS Pro Python toolbox that checks GIS asset data against a JSON rules file and reports every problem on a map.">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONT_URL}" media="print" onload="this.media='all'"><noscript><link rel="stylesheet" href="{FONT_URL}"></noscript>
<style>
:root{{--ink:#282e33;--mute:#5e6266;--soft:#6b7075;--line:#e8e6e3;--brand:#1a7f52;--brand-d:#126140;--tint:#e6f3eb;--tint-2:#f2f9f5;
--band:#f5f5f4;--blue:#1c6d9b;--ok:#1f9d61;--warn:#b7791f;--err:#d64545;--r:14px}}
*{{box-sizing:border-box}}
body{{margin:0;font:400 15px/1.55 Montserrat,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--ink)}}
a[href],button,select,summary,label[for]{{cursor:pointer}}button:disabled{{cursor:not-allowed}}
:focus-visible{{outline:3px solid var(--brand-d);outline-offset:2px}}
.skip{{position:absolute;left:12px;top:-60px;background:#fff;color:var(--brand-d);padding:10px 14px;border-radius:8px;font-weight:600;z-index:10}}.skip:focus{{top:10px}}
.wrap{{max-width:1120px;margin:0 auto;padding:0 28px}}
.top{{position:sticky;top:0;z-index:5;background:#fff;border-bottom:1px solid var(--line)}}
.top .wrap{{display:flex;align-items:center;gap:28px;height:64px}}
.logo{{font-weight:700;font-size:21px;letter-spacing:-.4px;color:var(--ink);text-decoration:none}}.logo span{{color:var(--brand)}}
.top nav{{display:flex;gap:26px;align-items:center}}
.top a.lnk{{color:var(--ink);text-decoration:none;font-weight:500;font-size:14px;padding:12px 0}}.top a.lnk:hover{{color:var(--brand-d);text-decoration:underline}}
.sp{{flex:1}}
.btn{{display:inline-flex;align-items:center;justify-content:center;min-height:44px;background:var(--brand);color:#fff;border:0;border-radius:8px;padding:10px 20px;font:600 15px Montserrat,sans-serif;text-decoration:none}}
.btn:hover{{background:var(--brand-d)}}.btn:active{{background:#0c4a30}}
.btn.ghost{{background:#fff;color:var(--brand-d);border:1.5px solid var(--brand)}}.btn.ghost:hover{{background:var(--tint-2)}}.btn.ghost:active{{background:var(--tint)}}
.btn.sm{{font-size:14px;padding:9px 16px}}
.hero{{background:linear-gradient(var(--tint) 0 74%,#fff 74%);padding:40px 0 64px}}
.hero .wrap{{display:grid;grid-template-columns:1fr 1fr;gap:56px;align-items:start}}
.hero .wrap>*,.split>*{{min-width:0}}
.eyebrow{{color:var(--blue);font-weight:600;font-size:14px;margin:0 0 12px}}
h1{{font-size:42px;line-height:1.05;letter-spacing:-.9px;margin:0 0 14px}}
.lede{{font-size:18px;font-weight:500;color:var(--mute);margin:0 0 22px}}
.form{{background:#fff;border:1px solid #d6dcd8;border-radius:var(--r);padding:20px 22px}}
.label{{display:block;font-weight:600;font-size:14px;margin:0 0 8px}}.label small{{font-weight:500;color:var(--mute);font-size:14px}}
.seg{{display:flex;background:#ecebea;border-radius:10px;padding:3px;gap:2px;margin-bottom:14px}}
.seg button{{flex:1;min-height:42px;border:0;background:none;font:500 14px Montserrat,sans-serif;color:var(--mute);padding:6px 10px;border-radius:7px}}
.seg button:hover{{color:var(--ink);background:#f6f5f4}}
.seg button[aria-selected=true]{{background:#fff;color:var(--brand-d);font-weight:700;box-shadow:inset 0 -2px 0 var(--brand)}}
.snip{{margin:0;background:#faf8f6;border:1px solid var(--line);border-radius:10px;padding:12px 14px;font:12.5px/1.55 ui-monospace,SFMono-Regular,Menlo,monospace;color:#3d4449;overflow:auto;min-height:178px}}
.formfoot{{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:14px;flex-wrap:wrap}}
.formfoot small{{color:var(--mute);font-size:12.5px}}
.stage{{position:relative;padding:8px 0 0}}
.mapframe{{background:#fff;border:1px solid #d6dcd8;border-radius:22px;padding:12px;margin:0 34px}}
.mapframe svg{{width:100%;height:auto;border-radius:14px;display:block}}
.mapframe .legend,.mapframe .note{{display:none}}
.pill{{position:absolute;display:flex;align-items:center;gap:9px;background:#fff;border-radius:999px;padding:7px 14px 7px 8px;margin:0;font-size:12.5px;font-weight:600;box-shadow:0 6px 18px -6px #0000002e;white-space:nowrap}}
.pill svg{{flex:none}}.pill small{{display:block;font-weight:500;color:var(--mute);font-size:11.5px;line-height:1.25}}
.p1{{top:28px;left:-6px}}.p2{{top:128px;right:-8px}}.p3{{top:232px;left:-14px}}
.rcard{{position:relative;margin:-38px 0 0 auto;width:272px;background:#fff;border-radius:var(--r);padding:16px 18px;box-shadow:0 16px 36px -16px #0000003d}}
.rcard .label{{color:var(--mute);font-size:13px;margin:0}}.rcard h2{{margin:2px 0 8px;font-size:17px;letter-spacing:0}}
.tally{{list-style:none;margin:0 0 10px;padding:0;display:grid;gap:4px;font-size:13px;font-weight:600}}
.dot{{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:8px}}.dot.ok{{background:var(--ok)}}.dot.warning{{background:var(--warn)}}.dot.error{{background:var(--err)}}
.redflag{{background:#fdecec;color:#9b2c2c;border-radius:8px;padding:8px 10px;font-size:13px;font-weight:600;margin:0}}
section{{padding:72px 0}}section.band{{background:var(--band)}}
h2{{font-size:32px;line-height:1.15;letter-spacing:-.6px;margin:0 0 8px}}.sub{{margin:0;color:var(--mute);font-weight:500;font-size:17px;max-width:640px}}
.split{{display:grid;grid-template-columns:.9fr 1.1fr;gap:48px;align-items:start}}
.cases{{list-style:none;margin:0;padding:0;display:grid;gap:12px}}
.case{{border:1px solid var(--line);border-radius:var(--r);padding:16px 18px;display:grid;grid-template-columns:22px 1fr;gap:12px;align-items:start}}
.case p{{margin:0 0 4px;font-weight:500}}.case small{{color:var(--mute);font-size:12.5px}}
.code{{display:block;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11.5px;color:var(--soft);font-weight:400}}
.flow{{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:1fr 1fr 1.25fr;border-top:3px solid var(--brand)}}
.flow li{{padding:22px 28px 0 0}}
.flow li+li{{padding-left:28px;border-left:1px solid #dcdad7}}
.flow .file{{display:inline-block;font:600 13px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--brand-d);background:#fff;border:1px solid #c9d6cf;border-radius:6px;padding:3px 8px;margin-bottom:12px}}
.flow h3{{margin:0 0 6px;font-size:19px}}.flow p{{margin:0;color:var(--mute)}}
.honest{{margin:34px 0 0;padding-top:16px;border-top:1px solid #dcdad7;color:var(--mute);font-size:13.5px}}.honest b{{color:var(--ink)}}
.outputs{{margin:0}}
.outputs div{{padding:16px 0;border-bottom:1px solid var(--line)}}.outputs div:first-child{{padding-top:0}}
.outputs dt{{font-weight:700;font-size:16px}}.outputs dt code{{font:600 12.5px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--brand-d);margin-left:6px}}
.outputs dd{{margin:3px 0 0;color:var(--mute);font-size:14.5px}}
.report{{border:1px solid var(--line);border-radius:var(--r);padding:22px 24px;background:#fff;box-shadow:0 20px 44px -26px #0000004d}}
.report .label{{color:var(--mute);font-size:13px;margin:0}}.report h3{{margin:2px 0;font-size:20px}}.report .meta{{color:var(--mute);font-size:13px;margin:0 0 14px}}
.report hr{{border:0;border-top:1px solid var(--line);margin:16px -24px}}
.report .flagbox{{background:#fdecec;border-radius:10px;padding:12px 14px;color:#9b2c2c;font-size:13.5px}}.report .flagbox ul{{margin:6px 0 0;padding-left:18px}}
.checks{{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line);font-size:14px}}
.checks th,.checks td{{text-align:left;padding:11px 16px;border-bottom:1px solid var(--line);vertical-align:top}}
.checks th{{font-size:12.5px;font-weight:600;color:var(--mute)}}.checks td:first-child{{font-weight:600;width:28%}}.checks td:last-child{{white-space:nowrap;width:120px}}
.tablewrap{{overflow-x:auto;border-radius:var(--r)}}
.cta{{background:var(--tint);border-radius:20px;padding:40px 44px;display:flex;align-items:center;justify-content:space-between;gap:24px;flex-wrap:wrap}}
.cta h2{{font-size:28px;margin:0 0 6px}}.cta p{{margin:0;color:var(--mute);font-weight:500}}
footer{{padding:24px 0 40px;color:var(--mute);font-size:13px}}footer a{{color:var(--blue)}}
@media (max-width:920px){{
.hero{{background:var(--tint)}}.hero .wrap,.split{{grid-template-columns:1fr}}h1{{font-size:33px}}.wrap{{padding:0 18px}}
.top nav{{display:none}}.flow{{grid-template-columns:1fr}}.flow li+li{{padding-left:0;border-left:0;border-top:1px solid #dcdad7}}.flow li{{padding-bottom:20px}}
.mapframe{{margin:0}}.pill{{position:static;margin:10px 0 0;white-space:normal;border-radius:12px}}.rcard{{margin:12px 0 0;width:auto}}
.cta{{padding:28px 22px}}}}
@media (max-width:520px){{.top .lnk{{display:none}}.top .wrap{{gap:12px}}.seg button{{padding:6px 4px;font-size:13px}}.form{{padding:16px}}}}
</style></head><body>
<a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap"><a class="logo" href="./">geodata<span>qa</span></a>
<nav aria-label="Page sections"><a class="lnk" href="#how">How it works</a><a class="lnk" href="#report">What you get</a><a class="lnk" href="#checks">Checks</a></nav>
<span class="sp"></span><a class="lnk" href="{REPO}">GitHub</a><a class="btn sm" href="demo/qa_report.html">Open the demo report</a></div></header>

<main id="main">
<div class="hero"><div class="wrap">
<div>
<p class="eyebrow">ArcGIS Pro Python toolbox · demo data from Yogyakarta</p>
<h1>Catch bad GIS data before it reaches your digital twin.</h1>
<p class="lede">Write the rules once. Run them in ArcGIS Pro. Get a report that puts every empty field, duplicate ID and dangling line on a map.</p>
<div class="form">
<p class="label" id="checkq">What should the toolbox check?</p>
<div class="seg" role="tablist" aria-labelledby="checkq">{tabs}</div>
<p class="label">Your rules file <small>(rules.json)</small></p>
{snips}
<div class="formfoot"><small>Made for ArcGIS Pro. Also runs with plain Python,<br>no extra packages.</small>
<a class="btn" href="demo/qa_report.html">See this run's report</a></div>
</div></div>

<div class="stage">
<div class="mapframe" role="img" aria-label="Demo network map with the issues the toolbox found">{_svg_map(result, width=560, height=430, link_rows=False)}</div>
<p class="pill p1">{RED_RING}<span>Line end not connected<small>mv_lines #{dangle.oid} · error · 60 m from a pole</small></span></p>
<p class="pill p2">{RED_RING}<span>Duplicate asset ID<small>poles #{dup.oid} · error · TG-00032</small></span></p>
<p class="pill p3">{AMBER_RING}<span>Pole height 45 m<small>poles #{height.oid} · warning · allowed 7 to 20 m</small></span></p>
<aside class="rcard" aria-label="Demo report summary"><p class="label">Demo report</p><h2>{feats} features checked</h2>
<ul class="tally"><li><span class="dot ok"></span>{clean} clean, no issues</li><li><span class="dot warning"></span>{warn_feats} with warnings only</li><li><span class="dot error"></span>{err_feats} with errors</li></ul>
<p class="redflag">{result.errors} errors raised</p></aside>
</div>
</div></div>

<section><div class="wrap split">
<div><h2>Bad data looks fine in an attribute table.</h2>
<p class="sub">A typo in an easting, a transformer placed a few metres off its pole, a span digitised twice. None of it stands out in a table, and all of it breaks a network model or a 3D twin later. These three are from the demo run.</p></div>
<ul class="cases">
<li class="case">{RED_RING}<div><p>The easting has one extra digit, so the pole sits about 90 km east of the network.</p><small>poles #{typo.oid} · outside project area · error</small></div></li>
<li class="case">{RED_RING}<div><p>The transformer is 6.6 m from the nearest pole. Snapping tolerance is 2 m, so it is not on the network.</p><small>transformers #{trafo.oid} · not connected · error</small></div></li>
<li class="case">{RED_RING}<div><p>Two poles carry the same asset ID, so any join or work order picks one at random.</p><small>poles #31 and #32 · duplicate ID · error</small></div></li>
</ul></div></section>

<section class="band" id="how"><div class="wrap">
<h2>How it works</h2><p class="sub" style="margin-bottom:30px">One rules file in, one tool run, a report and an error layer out.</p>
<ol class="flow">
<li><span class="file">rules.json</span><h3>Write the rules</h3><p>Run <b>Create Rules Template</b> on your geodatabase, then add domains, ranges, ID formats and connectivity.</p></li>
<li><span class="file">GeoDataQA.pyt</span><h3>Run the checks</h3><p>Add the toolbox to an ArcGIS Pro project and run <b>Run QA Checks</b> on a file or enterprise geodatabase.</p></li>
<li><span class="file">qa_report.html · qa_issues</span><h3>Fix what it found</h3><p>Open the report to see every issue on a map, or zoom to the error points in Pro and fix them in place.</p></li>
</ol>
<p class="honest"><b>How it is tested:</b> 50 automated tests run on every commit, and the demo must find all {len(result.issues)} planted errors and nothing else. The ArcGIS Pro side is tested against an arcpy stand-in; a run inside ArcGIS Pro itself has not been recorded yet.</p>
</div></section>

<section id="report"><div class="wrap split">
<div><h2>Every run ends in a report you can act on.</h2>
<p class="sub" style="margin-bottom:24px">Not just pass or fail. Each issue has the feature ID, the rule it broke, the reason and a location.</p>
<dl class="outputs">
<div><dt>HTML report <code>qa_report.html</code></dt><dd>The summary, a map of every issue and a table you can filter by severity, layer and rule.</dd></div>
<div><dt>Error points <code>qa_results.gdb/qa_issues</code></dt><dd>A feature class in ArcGIS Pro with the layer, ID, rule and message for each issue.</dd></div>
<div><dt>Lists <code>.csv .json .geojson</code></dt><dd>The same issues for the field team, a spreadsheet or another GIS.</dd></div>
<div><dt>Rules checked first</dt><dd>A broken rules file is flagged in the tool dialog, naming the part that is wrong, before anything runs.</dd></div>
</dl></div>
<div class="report"><p class="label">QA report</p><h3>{e(result.rules_name.split(' - ')[0])}</h3>
<p class="meta">{feats} features · 3 layers · EPSG:{rules.get('expected_wkid')}</p><hr>
<ul class="tally" style="font-size:14px;gap:7px"><li><span class="dot ok"></span>{clean} clean, no issues</li><li><span class="dot warning"></span>{warn_feats} with warnings only</li><li><span class="dot error"></span>{err_feats} with errors</li></ul><hr>
<div class="flagbox"><b>{result.errors} errors raised</b><ul>
<li>mv_lines #{dangle.oid}: line end not connected</li><li>poles #{typo.oid}: outside the project area</li><li>transformers #{trafo.oid}: not connected</li></ul></div>
<p style="margin:16px 0 0"><a class="btn" href="demo/qa_report.html">Open the full demo report</a></p></div>
</div></section>

<section class="band" id="checks"><div class="wrap">
<h2>What it checks</h2><p class="sub" style="margin-bottom:26px">Sixteen rules. Any of them can be switched between error and warning in the rules file.</p>
<div class="tablewrap"><table class="checks"><thead><tr><th scope="col">Rule</th><th scope="col">Catches</th><th scope="col">Default</th></tr></thead><tbody>{check_rows}</tbody></table></div>
</div></section>

<section><div class="wrap"><div class="cta"><div><h2>Try it on your own geodatabase.</h2><p>Free and open source under the MIT licence.</p></div>
<div style="display:flex;gap:10px;flex-wrap:wrap"><a class="btn" href="{REPO}">View the code on GitHub</a><a class="btn ghost" href="{REPO}/archive/refs/heads/main.zip">Download the .zip</a></div></div></div></section>
</main>

<footer><div class="wrap">Built by Khadijah Nurul Lathifah · <a href="https://www.linkedin.com/in/khadijahnurul/">LinkedIn</a> · A personal project, not an Esri product. The demo network is synthetic.</div></footer>
<script>
const tabs=[...document.querySelectorAll('[role=tab]')];
function pick(t){{tabs.forEach(x=>{{const on=x===t;x.setAttribute('aria-selected',on);x.tabIndex=on?0:-1;document.getElementById(x.getAttribute('aria-controls')).hidden=!on;}});}}
tabs.forEach((t,i)=>{{t.onclick=()=>pick(t);t.onkeydown=ev=>{{const d=ev.key==='ArrowRight'?1:ev.key==='ArrowLeft'?-1:0;if(!d)return;
const n=tabs[(i+d+tabs.length)%tabs.length];pick(n);n.focus();ev.preventDefault();}};}});
</script></body></html>"""

with open(os.path.join(DOCS, "index.html"), "w", encoding="utf-8") as fh:
    fh.write(page)
print(f"Wrote docs/index.html and docs/demo/ ({len(result.issues)} issues, {feats} features)")
