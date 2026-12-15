"""Exercise GeoDataQA.pyt and the arcpy backend against the arcpy stand-in.

The demo GeoJSON is loaded into a fake file geodatabase, then the toolbox's
own execute() runs exactly as ArcGIS Pro would call it.
"""
import importlib.machinery
import importlib.util
import json
import os
import sys

import pytest

import fake_arcpy
from conftest import DEMO, ROOT

WS = "/fake/yogyakarta_grid.gdb"
SHAPE = {"point": "Point", "line": "Polyline", "polygon": "Polygon"}


def _fake_shape(gtype, geom):
    if geom is None:
        return None
    if gtype == "point":
        return fake_arcpy.PointGeometry(*geom)
    return fake_arcpy.MultiPartGeometry([[fake_arcpy.Point(*p) for p in part] for part in geom])


def load_demo_into_fake_gdb():
    from geoqa.backends.geojson_backend import read_folder
    for name, layer in read_folder(DEMO).items():
        ftypes = []
        for f in layer.fields:
            sample = next((ft.attributes.get(f) for ft in layer.features if ft.attributes.get(f) is not None), "")
            ftypes.append((f, "Integer" if isinstance(sample, int) else "Double" if isinstance(sample, float) else "String"))
        rows = [(ft.oid, _fake_shape(layer.geometry_type, ft.geometry), *[ft.attributes.get(f) for f in layer.fields])
                for ft in layer.features]
        fake_arcpy.register_fc(WS, name, SHAPE[layer.geometry_type], layer.wkid, ftypes, rows)


@pytest.fixture
def pyt():
    fake_arcpy.reset()
    sys.modules["arcpy"] = fake_arcpy
    load_demo_into_fake_gdb()
    path = os.path.join(ROOT, "GeoDataQA.pyt")
    loader = importlib.machinery.SourceFileLoader("GeoDataQA", path)
    spec = importlib.util.spec_from_loader("GeoDataQA", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    yield mod
    sys.modules.pop("arcpy", None)


def params_for(tool, **values):
    params = tool.getParameterInfo()
    by_name = {p.name: p for p in params}
    for k, v in values.items():
        by_name[k].value = v
    return params


def test_toolbox_lists_tools(pyt):
    tb = pyt.Toolbox()
    assert tb.alias == "geodataqa"
    assert [t().label for t in tb.tools] == ["Run QA Checks", "Create Rules Template"]


def test_parameters_are_well_formed(pyt):
    for tool_cls in pyt.Toolbox().tools:
        for p in tool_cls().getParameterInfo():
            assert p.parameterType in ("Required", "Optional", "Derived")
            assert p.direction in ("Input", "Output")
            if p.parameterType == "Derived":
                assert p.direction == "Output"


def test_update_messages_flags_a_broken_rules_file(pyt, tmp_path):
    bad = tmp_path / "rules.json"
    bad.write_text('{"layers": {"poles": {"extent": [1, 2, 3]}}}')
    tool = pyt.RunQAChecks()
    params = params_for(tool, rules_file=str(bad))
    tool.updateMessages(params)
    assert params[1].errorMessage.startswith("layers.poles.extent")


def test_run_qa_checks_end_to_end(pyt, tmp_path):
    tool = pyt.RunQAChecks()
    params = params_for(tool, in_workspace=WS, rules_file=os.path.join(DEMO, "rules.json"),
                        out_folder=str(tmp_path))
    msgs = fake_arcpy.Messages()
    tool.execute(params, msgs)

    expected = {(e["layer"], str(e["oid"]), e["rule"])
                for e in json.load(open(os.path.join(DEMO, "expected_issues.json")))}
    fc = os.path.join(str(tmp_path), "qa_results.gdb", "qa_issues")
    rows = fake_arcpy.CREATED[fc]["rows"]
    assert {(r["layer"], r["feature_oid"], r["rule"]) for r in rows} == expected
    assert fake_arcpy.CREATED[fc]["sr"].factoryCode == 32749
    assert fake_arcpy.PARAM_OUT[5].endswith("qa_report.html") and os.path.exists(fake_arcpy.PARAM_OUT[5])
    assert fake_arcpy.PARAM_OUT[6] == fc
    assert fake_arcpy.PARAM_OUT[7] == 11
    assert msgs.warnings == ["11 error(s), 9 warning(s)"]
    assert not msgs.errors


def test_template_tool_writes_valid_rules(pyt, tmp_path):
    from geoqa.rules import load_rules
    tool = pyt.CreateRulesTemplate()
    out = str(tmp_path / "template.json")
    tool.execute(params_for(tool, in_workspace=WS, out_rules=out, rule_set_name="Grid"), fake_arcpy.Messages())
    rules = load_rules(out)
    assert rules["name"] == "Grid" and set(rules["layers"]) == {"poles", "transformers", "mv_lines"}


def test_arcpy_polygon_rings_split_on_none(pyt):
    from geoqa.backends import arcpy_backend
    P = fake_arcpy.Point
    shape = fake_arcpy.MultiPartGeometry([[P(0, 0), P(10, 0), P(10, 10), P(0, 0), None,
                                           P(2, 2), P(3, 2), P(3, 3), P(2, 2)]])
    rings = arcpy_backend._convert(shape, "polygon")
    assert len(rings) == 2 and rings[1][0] == (2, 2)


@pytest.mark.parametrize("path, short", [
    ("C:/gis/grid.gdb/Network/poles", "poles"),
    ("C:/gis/prod.sde/GISDB.DBO.Poles", "Poles"),
    ("C:/gis/shp/poles.shp", "poles"),
])
def test_short_names(pyt, path, short):
    from geoqa.backends import arcpy_backend
    assert arcpy_backend._short_name(path) == short
