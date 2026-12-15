import pytest

from geoqa import Feature, Layer, run_qa
from geoqa.rules import RulesError, validate_rules


def pts(rows, fields=("asset_id", "status")):
    return Layer("poles", "point",
                 [Feature(i + 1, dict(zip(fields, r[2:])), (r[0], r[1]) if r[0] is not None else None)
                  for i, r in enumerate(rows)],
                 fields=list(fields), wkid=32749)


def rules_for(cfg, **top):
    return {"name": "t", "layers": {"poles": cfg}, **top}


def rules_of(result):
    return sorted((i.oid, i.rule) for i in result.issues)


def test_clean_data_has_no_issues():
    layer = pts([(0, 0, "A1", "In Service"), (10, 0, "A2", "Planned")])
    res = run_qa({"poles": layer}, rules_for({
        "required_fields": ["asset_id", "status"], "unique_fields": ["asset_id"],
        "domains": {"status": ["In Service", "Planned"]},
        "geometry": {"duplicate_tolerance": 1}}, expected_wkid=32749))
    assert res.issues == []
    assert res.errors == 0


def test_required_treats_whitespace_as_empty():
    layer = pts([(0, 0, "A1", " "), (10, 0, None, "x")])
    res = run_qa({"poles": layer}, rules_for({"required_fields": ["asset_id", "status"]}))
    assert rules_of(res) == [(1, "required"), (2, "required")]


def test_unique_flags_every_member():
    layer = pts([(0, 0, "A1", "s"), (10, 0, "A1", "s"), (20, 0, "A2", "s")])
    res = run_qa({"poles": layer}, rules_for({"unique_fields": ["asset_id"]}))
    assert rules_of(res) == [(1, "unique"), (2, "unique")]


def test_domain_skips_blank_values():
    layer = pts([(0, 0, "A1", "Bad"), (10, 0, "A2", None)])
    res = run_qa({"poles": layer}, rules_for({"domains": {"status": ["Good"]}}))
    assert rules_of(res) == [(1, "domain")]


def test_range_and_non_numeric():
    layer = Layer("poles", "point", [
        Feature(1, {"h": 5}, (0, 0)), Feature(2, {"h": 30}, (1, 0)),
        Feature(3, {"h": "tall"}, (2, 0)), Feature(4, {"h": 12}, (3, 0))], fields=["h"])
    res = run_qa({"poles": layer}, rules_for({"ranges": {"h": {"min": 7, "max": 20}}}))
    assert rules_of(res) == [(1, "range"), (2, "range"), (3, "range")]
    assert all(i.severity == "warning" for i in res.issues)


def test_pattern_is_full_match():
    layer = pts([(0, 0, "TG-00001", "s"), (1, 0, "TG-1", "s"), (2, 0, "xTG-00001", "s")])
    res = run_qa({"poles": layer}, rules_for({"patterns": {"asset_id": r"TG-\d{5}"}}))
    assert rules_of(res) == [(2, "pattern"), (3, "pattern")]


def test_missing_field_reported_once_and_not_crashing():
    layer = pts([(0, 0, "A1", "s")])
    res = run_qa({"poles": layer}, rules_for({"required_fields": ["owner"], "domains": {"owner": ["x"]}}))
    assert [(i.rule, i.field) for i in res.issues] == [("missing_field", "owner")]


def test_field_names_are_case_insensitive():
    layer = Layer("poles", "point", [Feature(1, {"ASSET_ID": None}, (0, 0))], fields=["ASSET_ID"])
    res = run_qa({"poles": layer}, rules_for({"required_fields": ["asset_id"]}))
    assert rules_of(res) == [(1, "required")]


def test_crs_and_missing_layer():
    layer = pts([(0, 0, "A1", "s")])
    layer.wkid = 4326
    rules = {"name": "t", "expected_wkid": 32749,
             "layers": {"poles": {}, "lines": {"geometry_type": "line"}}}
    res = run_qa({"poles": layer}, rules)
    assert sorted((i.layer, i.rule) for i in res.issues) == [("lines", "missing_layer"), ("poles", "crs")]


def test_duplicate_points_within_tolerance():
    layer = pts([(0, 0, "A", "s"), (0.3, 0, "B", "s"), (5, 0, "C", "s")])
    res = run_qa({"poles": layer}, rules_for({"geometry": {"duplicate_tolerance": 0.5}}))
    assert rules_of(res) == [(1, "duplicate_geometry"), (2, "duplicate_geometry")]


def test_empty_geometry_and_extent():
    layer = pts([(None, None, "A", "s"), (50, 50, "B", "s"), (500, 50, "C", "s")])
    res = run_qa({"poles": layer}, rules_for({"extent": [0, 0, 100, 100]}))
    assert rules_of(res) == [(1, "empty_geometry"), (3, "outside_extent")]


def test_line_checks():
    lines = Layer("lines", "line", [
        Feature(1, {}, [[(0, 0), (10, 10), (10, 0), (0, 10)]]),     # crosses itself
        Feature(2, {}, [[(20, 0), (20, 0.4)]]),                      # too short
        Feature(3, {}, [[(30, 0), (40, 0), (50, 0)]]),
        Feature(4, {}, [[(50, 0.1), (40, 0), (30, 0)]]),            # duplicate of 3, reversed
    ], fields=[])
    rules = {"name": "t", "layers": {"lines": {"geometry": {
        "self_intersection": True, "min_length": 1, "duplicate_tolerance": 0.5}}}}
    res = run_qa({"lines": lines}, rules)
    assert rules_of(res) == [(1, "self_intersection"), (2, "short_line"),
                             (3, "duplicate_geometry"), (4, "duplicate_geometry")]


def test_polygon_checks():
    polys = Layer("parcels", "polygon", [
        Feature(1, {}, [[(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)]]),
        Feature(2, {}, [[(0, 0), (10, 10), (10, 0), (0, 10), (0, 0)]]),   # bow-tie
        Feature(3, {}, [[(0, 0), (0.5, 0), (0.5, 0.5), (0, 0.5), (0, 0)]]),  # tiny
    ], fields=[])
    rules = {"name": "t", "layers": {"parcels": {"geometry": {"self_intersection": True, "min_area": 1}}}}
    res = run_qa({"parcels": polys}, rules)
    assert (2, "self_intersection") in rules_of(res)
    assert (3, "small_polygon") in rules_of(res)
    assert all(oid != 1 for oid, _ in rules_of(res))


def test_connectivity_both_and_any():
    poles = pts([(0, 0, "P1", "s"), (100, 0, "P2", "s")])
    lines = Layer("lines", "line", [
        Feature(1, {}, [[(0, 0.5), (100, 0)]]),     # both ends at poles
        Feature(2, {}, [[(0, 0), (50, 50)]]),       # one end loose
        Feature(3, {}, [[(30, 30), (60, 60)]]),     # both loose
    ], fields=[])
    both = {"name": "t", "layers": {"poles": {}, "lines": {
        "connectivity": [{"to_layers": ["poles"], "tolerance": 1}]}}}
    assert rules_of(run_qa({"poles": poles, "lines": lines}, both)) == [(2, "connectivity"), (3, "connectivity")]
    anyend = {"name": "t", "layers": {"poles": {}, "lines": {
        "connectivity": [{"to_layers": ["poles"], "tolerance": 1, "ends": "any"}]}}}
    assert rules_of(run_qa({"poles": poles, "lines": lines}, anyend)) == [(3, "connectivity")]


def test_line_does_not_connect_to_itself():
    lines = Layer("lines", "line", [Feature(1, {}, [[(0, 0), (10, 0)]])], fields=[])
    rules = {"name": "t", "layers": {"lines": {"connectivity": [{"to_layers": ["lines"], "tolerance": 1}]}}}
    assert rules_of(run_qa({"lines": lines}, rules)) == [(1, "connectivity")]


def test_severity_override():
    layer = pts([(0, 0, "A1", None)])
    res = run_qa({"poles": layer}, rules_for({"required_fields": ["status"]},
                                              severity={"required": "warning"}))
    assert res.issues[0].severity == "warning" and res.errors == 0


@pytest.mark.parametrize("bad, where", [
    ({"layers": {}}, "rules.layers"),
    ({"layers": {"a": {"geometry_type": "blob"}}}, "layers.a.geometry_type"),
    ({"layers": {"a": {"typo_key": 1}}}, "layers.a"),
    ({"layers": {"a": {"patterns": {"f": "("}}}}, "layers.a.patterns.f"),
    ({"layers": {"a": {"ranges": {"f": {"low": 1}}}}}, "layers.a.ranges.f"),
    ({"layers": {"a": {"extent": [10, 0, 5, 5]}}}, "layers.a.extent"),
    ({"layers": {"a": {"connectivity": [{"to_layers": ["zzz"], "tolerance": 1}]}}}, "layers.a.connectivity[0].to_layers"),
    ({"layers": {"a": {}}, "severity": {"required": "fatal"}}, "rules.severity.required"),
])
def test_rules_validation_messages_point_to_the_problem(bad, where):
    with pytest.raises(RulesError) as exc:
        validate_rules(bad)
    assert str(exc.value).startswith(where)


def test_underscore_keys_are_comments():
    validate_rules({"layers": {"a": {"_note": "ignored"}}})
