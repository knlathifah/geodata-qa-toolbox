"""Run the full pipeline on the demo dataset: every planted error, nothing else."""
import csv
import json
import os

from conftest import DEMO
from geoqa.__main__ import main
from geoqa.backends.geojson_backend import read_folder
from geoqa.engine import run_qa
from geoqa.report import write_all
from geoqa.rules import load_rules


def expected():
    with open(os.path.join(DEMO, "expected_issues.json")) as fh:
        return {(e["layer"], e["oid"], e["rule"]) for e in json.load(fh)}


def demo_result():
    rules = load_rules(os.path.join(DEMO, "rules.json"))
    return run_qa(read_folder(DEMO, only=rules["layers"]), rules, source=DEMO)


def test_demo_finds_all_planted_errors_and_no_false_positives():
    res = demo_result()
    got = {(i.layer, i.oid, i.rule) for i in res.issues}
    assert got == expected()
    assert res.feature_counts == {"poles": 103, "transformers": 16, "mv_lines": 25}


def test_every_located_issue_has_coordinates():
    res = demo_result()
    for i in res.issues:
        if i.rule != "empty_geometry":
            assert i.x is not None and i.y is not None, i


def test_reports_are_written_and_consistent(tmp_path):
    res = demo_result()
    paths = write_all(res, str(tmp_path), wkid=32749)
    with open(paths["csv"], newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == len(res.issues)
    summary = json.load(open(paths["json"]))
    assert summary["errors"] == res.errors and summary["warnings"] == res.warnings
    gj = json.load(open(paths["geojson"]))
    assert len(gj["features"]) == len(res.issues)
    assert gj["crs"]["properties"]["name"].endswith("32749")
    page = open(paths["html"], encoding="utf-8").read()
    assert "<svg" in page and "FAIL" in page
    assert page.count('<tr id="r') == len(res.issues)


def test_cli_exit_codes(tmp_path):
    rules = os.path.join(DEMO, "rules.json")
    assert main(["run", "--data", DEMO, "--rules", rules, "--out", str(tmp_path)]) == 0
    assert main(["run", "--data", DEMO, "--rules", rules, "--out", str(tmp_path), "--fail-on-error"]) == 1
    bad = tmp_path / "bad.json"
    bad.write_text('{"layers": {"poles": {"oops": 1}}}')
    assert main(["run", "--data", DEMO, "--rules", str(bad), "--out", str(tmp_path)]) == 2


def test_template_is_a_valid_rules_file(tmp_path):
    out = tmp_path / "rules.json"
    assert main(["template", "--data", DEMO, "--out", str(out)]) == 0
    rules = load_rules(str(out))
    assert rules["expected_wkid"] == 32749
    assert set(rules["layers"]) == {"poles", "transformers", "mv_lines"}
    assert rules["layers"]["mv_lines"]["geometry_type"] == "line"
    assert "asset_id" in rules["layers"]["poles"]["unique_fields"]
    # A template run must work straight away
    res = run_qa(read_folder(DEMO), rules)
    assert any(i.rule == "unique" for i in res.issues)
