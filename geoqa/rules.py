"""Load and validate the JSON rules file that drives a QA run."""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List

from .model import GEOMETRY_TYPES

DEFAULT_SEVERITY = {
    "missing_layer": "error",
    "geometry_type": "error",
    "missing_field": "error",
    "crs": "error",
    "required": "error",
    "unique": "error",
    "domain": "error",
    "range": "warning",
    "pattern": "warning",
    "empty_geometry": "error",
    "self_intersection": "error",
    "short_line": "warning",
    "small_polygon": "warning",
    "duplicate_geometry": "warning",
    "outside_extent": "error",
    "connectivity": "error",
}

LAYER_KEYS = {
    "geometry_type",
    "required_fields",
    "unique_fields",
    "domains",
    "ranges",
    "patterns",
    "geometry",
    "extent",
    "connectivity",
}
GEOMETRY_KEYS = {
    "check_empty",
    "self_intersection",
    "min_length",
    "min_area",
    "duplicate_tolerance",
}


class RulesError(ValueError):
    """The rules file is malformed; the message says where."""


def load_rules(path: str) -> Dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            rules = json.load(fh)
    except json.JSONDecodeError as exc:
        raise RulesError(f"{path}: invalid JSON at line {exc.lineno}: {exc.msg}") from exc
    validate_rules(rules)
    return rules


def _fail(where: str, msg: str) -> None:
    raise RulesError(f"{where}: {msg}")


def _list_of_str(value: Any, where: str) -> None:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        _fail(where, "must be a list of field names")


def validate_rules(rules: Dict[str, Any]) -> None:
    if not isinstance(rules, dict):
        _fail("rules", "top level must be a JSON object")
    layers = rules.get("layers")
    if not isinstance(layers, dict) or not layers:
        _fail("rules.layers", "must be an object with at least one layer")
    wkid = rules.get("expected_wkid")
    if wkid is not None and not isinstance(wkid, int):
        _fail("rules.expected_wkid", "must be an integer (e.g. 32749)")
    sev = rules.get("severity", {})
    if not isinstance(sev, dict):
        _fail("rules.severity", "must be an object of rule -> error|warning")
    for rule, level in sev.items():
        if rule not in DEFAULT_SEVERITY:
            _fail(f"rules.severity.{rule}", f"unknown rule; use one of {sorted(DEFAULT_SEVERITY)}")
        if level not in ("error", "warning"):
            _fail(f"rules.severity.{rule}", "must be 'error' or 'warning'")

    for name, cfg in layers.items():
        where = f"layers.{name}"
        if not isinstance(cfg, dict):
            _fail(where, "must be an object")
        unknown = {k for k in set(cfg) - LAYER_KEYS if not k.startswith("_")}
        if unknown:
            _fail(where, f"unknown key(s) {sorted(unknown)}; allowed: {sorted(LAYER_KEYS)}")
        gtype = cfg.get("geometry_type")
        if gtype is not None and gtype not in GEOMETRY_TYPES:
            _fail(f"{where}.geometry_type", f"must be one of {GEOMETRY_TYPES}")
        for key in ("required_fields", "unique_fields"):
            if key in cfg:
                _list_of_str(cfg[key], f"{where}.{key}")
        for fld, allowed in cfg.get("domains", {}).items():
            if not isinstance(allowed, list) or not allowed:
                _fail(f"{where}.domains.{fld}", "must be a non-empty list of allowed values")
        for fld, rng in cfg.get("ranges", {}).items():
            if not isinstance(rng, dict) or not ({"min", "max"} & set(rng)):
                _fail(f"{where}.ranges.{fld}", "must be an object with 'min' and/or 'max'")
            for bound in ("min", "max"):
                if bound in rng and not isinstance(rng[bound], (int, float)):
                    _fail(f"{where}.ranges.{fld}.{bound}", "must be a number")
        for fld, pattern in cfg.get("patterns", {}).items():
            try:
                re.compile(pattern)
            except (re.error, TypeError) as exc:
                _fail(f"{where}.patterns.{fld}", f"invalid regular expression: {exc}")
        geom = cfg.get("geometry", {})
        if not isinstance(geom, dict):
            _fail(f"{where}.geometry", "must be an object")
        unknown = set(geom) - GEOMETRY_KEYS
        if unknown:
            _fail(f"{where}.geometry", f"unknown key(s) {sorted(unknown)}; allowed: {sorted(GEOMETRY_KEYS)}")
        for key in ("min_length", "min_area", "duplicate_tolerance"):
            if key in geom and (not isinstance(geom[key], (int, float)) or geom[key] < 0):
                _fail(f"{where}.geometry.{key}", "must be a number >= 0")
        if "extent" in cfg:
            ext = cfg["extent"]
            if (
                not isinstance(ext, list)
                or len(ext) != 4
                or not all(isinstance(v, (int, float)) for v in ext)
                or ext[0] >= ext[2]
                or ext[1] >= ext[3]
            ):
                _fail(f"{where}.extent", "must be [xmin, ymin, xmax, ymax] with xmin<xmax, ymin<ymax")
        conns = cfg.get("connectivity", [])
        if not isinstance(conns, list):
            _fail(f"{where}.connectivity", "must be a list")
        for i, conn in enumerate(conns):
            cw = f"{where}.connectivity[{i}]"
            if not isinstance(conn, dict) or "to_layers" not in conn:
                _fail(cw, "must be an object with 'to_layers' and 'tolerance'")
            _list_of_str(conn["to_layers"], f"{cw}.to_layers")
            for target in conn["to_layers"]:
                if target not in layers:
                    _fail(f"{cw}.to_layers", f"layer '{target}' is not defined in rules.layers")
            tol = conn.get("tolerance")
            if not isinstance(tol, (int, float)) or tol < 0:
                _fail(f"{cw}.tolerance", "must be a number >= 0 (map units, e.g. metres)")
            if conn.get("ends", "both") not in ("both", "any"):
                _fail(f"{cw}.ends", "must be 'both' or 'any'")


def severity_for(rules: Dict[str, Any], rule: str) -> str:
    return rules.get("severity", {}).get(rule, DEFAULT_SEVERITY[rule])


def layer_names(rules: Dict[str, Any]) -> List[str]:
    return list(rules["layers"].keys())
