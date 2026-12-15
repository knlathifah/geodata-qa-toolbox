# GeoData QA Toolbox

**An ArcGIS Pro Python toolbox that checks GIS asset data before it goes into a digital twin, a utility network or a production geodatabase.**

You describe the rules once in a JSON file: required fields, unique IDs, domains, value ranges, ID formats, geometry validity, project extent and network connectivity. The toolbox then checks every feature class against them and gives you:

- an **HTML report** with a map of where the problems are,
- a **CSV / JSON** list of every issue,
- an **error point feature class** you can open in ArcGIS Pro and zoom to.

The checks are plain Python and do not depend on arcpy, so the same rules also run from the command line or in CI on GeoJSON exports.

[![tests](https://github.com/knlathifah/geodata-qa-toolbox/actions/workflows/tests.yml/badge.svg)](https://github.com/knlathifah/geodata-qa-toolbox/actions/workflows/tests.yml)
![Python 3.7+](https://img.shields.io/badge/python-3.7%2B-blue)
![ArcGIS Pro](https://img.shields.io/badge/ArcGIS%20Pro-Python%20toolbox-2C7AC3)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

---

## Demo

The demo data is a **fictional 20 kV distribution network near Yogyakarta, Indonesia**, with 103 poles, 16 transformers and 25 medium-voltage line segments in UTM 49S (EPSG:32749). Twenty errors were planted in it on purpose. The toolbox finds all 20 and flags nothing else, and the test suite checks this on every commit.

![QA report overview: result, counts, map of issues and issues by layer](docs/images/report_overview.png)

Click a ring on the map to jump to that row in the issue table. You can filter the table by severity, layer and rule:

![Issue table filtered to errors](docs/images/report_issues.png)

▶ **[Open the full interactive report](https://knlathifah.github.io/geodata-qa-toolbox/demo/qa_report.html)**

### What was planted, and what the toolbox reported

| Layer | Planted error | Rule that caught it | Severity |
|---|---|---|---|
| poles | `status` left empty (once as `NULL`, once as blank spaces) | `required` | error |
| poles | Two poles share asset ID `TG-00032` | `unique` | error |
| poles | Material `Bambu` is not in the domain | `domain` | error |
| poles | Height of 45 m | `range` | warning |
| poles | Asset ID `TG-12` does not match `TG-#####` | `pattern` | warning |
| poles | Same pole digitised twice, 0.2 m apart | `duplicate_geometry` | warning |
| poles | Feature with no geometry | `empty_geometry` | error |
| poles | Easting typo: the point lands about 90 km east | `outside_extent` | error |
| transformers | Placed 6.6 m from the nearest pole (tolerance 2 m) | `connectivity` | error |
| transformers | `capacity_kva = 75` is not a standard size | `domain` | error |
| transformers | Install year 2031 | `range` | warning |
| mv_lines | Line end left dangling, 60 m from the nearest pole | `connectivity` | error |
| mv_lines | Line that loops over itself | `self_intersection` | error |
| mv_lines | 0.3 m sliver segment | `short_line` | warning |
| mv_lines | Same span digitised twice (reversed) | `duplicate_geometry` | warning |
| mv_lines | `voltage_kv = 2` (a typo for 20) | `range` | warning |

Total: **11 errors and 9 warnings across 144 features**.

---

## Use it in ArcGIS Pro

1. Download or clone this repository. Keep `GeoDataQA.pyt` next to the `geoqa/` folder.
2. In ArcGIS Pro, open **Catalog**, right-click **Toolboxes**, choose **Add Toolbox** and select `GeoDataQA.pyt`.
3. Run **Create Rules Template** on your geodatabase. It writes a starter `rules.json` listing each feature class with its geometry type, spatial reference, extent and fields.
4. Edit the rules: add your domains, ranges, ID patterns and connectivity. `examples/yogyakarta_grid/rules.json` is a complete example.
5. Run **Run QA Checks**.

| Tool | Parameter | Notes |
|---|---|---|
| Run QA Checks | Input Workspace | File GDB, enterprise GDB (`.sde`) or a folder of shapefiles. Feature datasets are searched. |
| | Rules File (JSON) | Checked as soon as you pick it, so a broken rules file is reported before the tool runs. |
| | Output Folder | Receives `qa_report.html/.csv/.json`, `qa_report_issues.geojson` and `qa_results.gdb`. |
| | Write error feature class | Default on. Writes `qa_results.gdb/qa_issues`: points with layer, OID, rule, severity, field and message. |
| | Open HTML report when finished | Opens the report in your browser. |
| Create Rules Template | Input Workspace, Output Rules File, Rule Set Name | |

Feature classes are matched to the rules by name, ignoring case and any `database.owner.` prefix. In an enterprise geodatabase, `GISDB.DBO.Poles` therefore matches a rule called `poles`.

## Use it without ArcGIS

You only need Python 3.7+. There are no third-party packages.

```bash
# run the demo
python -m geoqa run --data examples/yogyakarta_grid \
                    --rules examples/yogyakarta_grid/rules.json --out out

# use in CI: exit code 1 if any error is found
python -m geoqa run --data exports/ --rules rules.json --out qa --fail-on-error

# starter rules from your own GeoJSON layers
python -m geoqa template --data exports/ --out my_rules.json
```

```
poles: checking 103 features
transformers: checking 16 features
mv_lines: checking 25 features

11 error(s), 9 warning(s) in 144 features
  html     out/qa_report.html
  csv      out/qa_report.csv
  json     out/qa_report.json
  geojson  out/qa_report_issues.geojson
```

Each `<layer>.geojson` file in the folder becomes one layer. A legacy `crs` member, for example `EPSG::32749`, is read as the layer's spatial reference.

---

## Checks

| Rule | Configured with | Default severity |
|---|---|---|
| `missing_layer` / `missing_field` | Any layer or field named in the rules | error |
| `geometry_type` | `geometry_type`: `point`, `line` or `polygon` | error |
| `crs` | `expected_wkid` at the top level | error |
| `required` | `required_fields`. Blank strings count as empty. | error |
| `unique` | `unique_fields`. Every feature sharing the value is flagged. | error |
| `domain` | `domains: {field: [allowed values]}` | error |
| `range` | `ranges: {field: {min, max}}`. Non-numeric values are flagged too. | warning |
| `pattern` | `patterns: {field: "regex"}`. The whole value must match. | warning |
| `empty_geometry` | `geometry.check_empty` | error |
| `self_intersection` | `geometry.self_intersection` (lines and polygon rings) | error |
| `short_line` / `small_polygon` | `geometry.min_length` / `geometry.min_area` | warning |
| `duplicate_geometry` | `geometry.duplicate_tolerance` (points, and lines with the same vertices in either direction) | warning |
| `outside_extent` | `extent: [xmin, ymin, xmax, ymax]` | error |
| `connectivity` | `connectivity: [{to_layers, tolerance, ends}]`. Points, or both / any end of each line, must lie within the tolerance of a target layer's points or line vertices. | error |

To change a severity, add `"severity": {"range": "error"}` at the top level. Keys that start with `_` are treated as comments.

```json
"mv_lines": {
  "geometry_type": "line",
  "required_fields": ["asset_id", "voltage_kv", "conductor", "status"],
  "unique_fields": ["asset_id"],
  "domains":  {"conductor": ["AAAC 70", "AAAC 150", "AAAC 240"]},
  "ranges":   {"voltage_kv": {"min": 6, "max": 24}},
  "patterns": {"asset_id": "SUTM-\\d{3}"},
  "geometry": {"self_intersection": true, "min_length": 1.0, "duplicate_tolerance": 0.5},
  "connectivity": [{"to_layers": ["poles"], "tolerance": 1.0, "ends": "both"}]
}
```

---

## Testing

```bash
pip install pytest
python -m pytest -q        # 50 tests
```

| Test file | What it proves |
|---|---|
| `test_geometry.py` | Segment intersection, self-intersection of lines and rings, area, length, spatial grid index |
| `test_checks.py` | Each rule on small hand-made cases: blanks, case-insensitive field names, tolerances, `both` vs `any` connectivity, severity overrides, and a precise message for each kind of broken rules file |
| `test_end_to_end.py` | On the demo data, the toolbox finds exactly the 20 planted errors, with no misses and no false positives. The CSV, JSON, GeoJSON and HTML outputs agree. CLI exit codes. The template output is a valid rules file. |
| `test_toolbox_pyt.py` | Loads `GeoDataQA.pyt` and calls its `getParameterInfo`, `updateMessages` and `execute` exactly as ArcGIS Pro does. Checks that the error feature class contains the 20 expected rows with EPSG:32749, plus polygon interior-ring handling and enterprise GDB name matching. |

`test_toolbox_pyt.py` runs against `tests/fake_arcpy.py`, a small stand-in that copies the arcpy calls the toolbox makes. This lets the toolbox wiring be tested in CI on Linux. It does not replace a run in ArcGIS Pro itself; see the checklist below.

**Verified in ArcGIS Pro:** ☐ Pro version ____ on a file geodatabase · ☐ on an enterprise geodatabase

---

## Project layout

```
GeoDataQA.pyt              ArcGIS Pro toolbox: Run QA Checks, Create Rules Template
geoqa/
  model.py                 Layer / Feature / Issue (backend-neutral)
  geometry.py              planar geometry helpers, no dependencies
  rules.py                 rules file loading and validation
  checks.py                the checks
  engine.py                runs the configured checks
  report.py                HTML (with SVG map), CSV, JSON, GeoJSON output
  template.py              starter rules from existing layers
  backends/arcpy_backend.py    read feature classes, write the error feature class
  backends/geojson_backend.py  read GeoJSON (CLI, CI)
examples/                  demo data generator, data, rules, expected issues
tests/                     pytest suite and the arcpy stand-in
docs/                      demo report and screenshots
```

## Limits

- Tolerances are in map units, so use a projected coordinate system (metres), as in the demo.
- Values in coded-value domains are compared as stored codes, not as descriptions.
- Connectivity checks line **ends** against target points and vertices, not against the interior of target segments.
- All features are read into memory. That is fine up to a few hundred thousand features per layer. For larger data, run it per feature dataset or per area.

---

Built by **Khadijah Nurul Lathifah** · [Portfolio](https://app.notion.com/p/Khadijah-Nurul-Lathifah-3f0908f04b8b803db148daf4bdb26562) · [LinkedIn](https://www.linkedin.com/in/khadijahnurul/)

This is a personal project. It is not an Esri product, and the demo network is synthetic. MIT licence.
