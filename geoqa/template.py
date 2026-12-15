"""Build a starter rules file from the layers that exist in a workspace."""
from __future__ import annotations

from typing import Any, Dict

from . import geometry as g
from .model import LINE, POINT, Layer

ID_HINTS = ("asset_id", "assetid", "facilityid", "facility_id", "globalid_ref", "id_aset")


def build_template(layers: Dict[str, Layer], name: str = "Data QA") -> Dict[str, Any]:
    wkids = {l.wkid for l in layers.values() if l.wkid}
    rules: Dict[str, Any] = {"name": name}
    if len(wkids) == 1:
        rules["expected_wkid"] = wkids.pop()
    rules["layers"] = {}
    for lname, layer in layers.items():
        ids = [f for f in layer.fields if f.lower() in ID_HINTS]
        cfg: Dict[str, Any] = {
            "geometry_type": layer.geometry_type,
            "required_fields": ids,
            "unique_fields": ids,
            "domains": {},
            "ranges": {},
            "patterns": {},
            "geometry": {"check_empty": True},
        }
        if layer.geometry_type == POINT:
            cfg["geometry"]["duplicate_tolerance"] = 0.5
        elif layer.geometry_type == LINE:
            cfg["geometry"].update({"self_intersection": True, "min_length": 1.0})
        else:
            cfg["geometry"].update({"self_intersection": True, "min_area": 1.0})
        xs, ys = [], []
        for f in layer.features:
            if g.is_empty(layer.geometry_type, f.geometry):
                continue
            pts = [f.geometry] if layer.geometry_type == POINT else [p for part in f.geometry for p in part]
            xs += [p[0] for p in pts]
            ys += [p[1] for p in pts]
        if xs and max(xs) > min(xs) and max(ys) > min(ys):
            cfg["extent"] = [round(min(xs), 3), round(min(ys), 3), round(max(xs), 3), round(max(ys), 3)]
        cfg["_fields_found"] = layer.fields  # keys starting with "_" are ignored by the checks
        rules["layers"][lname] = cfg
    return rules
