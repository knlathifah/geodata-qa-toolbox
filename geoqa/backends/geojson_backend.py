"""Read layers from GeoJSON files (no ArcGIS needed).

Used for the command-line demo, CI tests and anyone without ArcGIS Pro.
Each ``<name>.geojson`` file in a folder becomes a layer called ``<name>``.
"""
from __future__ import annotations

import glob
import json
import os
import re
from typing import Dict, Iterable, List, Optional

from ..model import LINE, POINT, POLYGON, Feature, Layer

_TYPE = {
    "Point": POINT, "MultiPoint": POINT,
    "LineString": LINE, "MultiLineString": LINE,
    "Polygon": POLYGON, "MultiPolygon": POLYGON,
}


def _wkid(fc: dict) -> Optional[int]:
    crs = fc.get("crs")
    if not crs:
        return 4326  # RFC 7946 default
    name = str(crs.get("properties", {}).get("name", ""))
    m = re.search(r"(\d{4,6})\s*$", name)
    return int(m.group(1)) if m else None


def _convert(geom: Optional[dict]):
    if not geom:
        return None, None
    gtype = geom.get("type")
    c = geom.get("coordinates")
    if gtype == "Point":
        return POINT, (tuple(c[:2]) if c else None)
    if gtype == "MultiPoint":
        return POINT, (tuple(c[0][:2]) if c else None)
    if gtype == "LineString":
        return LINE, [[tuple(p[:2]) for p in c]] if c else []
    if gtype == "MultiLineString":
        return LINE, [[tuple(p[:2]) for p in part] for part in c or []]
    if gtype == "Polygon":
        return POLYGON, [[tuple(p[:2]) for p in ring] for ring in c or []]
    if gtype == "MultiPolygon":
        return POLYGON, [[tuple(p[:2]) for p in ring] for poly in c or [] for ring in poly]
    raise ValueError(f"Unsupported GeoJSON geometry type: {gtype}")


def read_layer(path: str, name: Optional[str] = None) -> Layer:
    with open(path, "r", encoding="utf-8") as fh:
        fc = json.load(fh)
    name = name or os.path.splitext(os.path.basename(path))[0]
    features: List[Feature] = []
    fields: List[str] = []
    seen_fields = set()
    layer_type = None
    for i, f in enumerate(fc.get("features", []), start=1):
        props = dict(f.get("properties") or {})
        for k in props:
            if k not in seen_fields:
                seen_fields.add(k)
                fields.append(k)
        gtype, geom = _convert(f.get("geometry"))
        if gtype and layer_type is None:
            layer_type = gtype
        oid = f.get("id", props.get("OBJECTID", i))
        features.append(Feature(oid=oid, attributes=props, geometry=geom))
    declared = fc.get("geometry_type")  # optional hint for all-empty layers
    return Layer(name=name, geometry_type=layer_type or declared or POINT,
                 features=features, fields=fields, wkid=_wkid(fc))


def read_folder(folder: str, only: Optional[Iterable[str]] = None) -> Dict[str, Layer]:
    wanted = {n.lower() for n in only} if only else None
    layers = {}
    for path in sorted(glob.glob(os.path.join(folder, "*.geojson"))):
        name = os.path.splitext(os.path.basename(path))[0]
        if wanted is None or name.lower() in wanted:
            layers[name] = read_layer(path, name)
    return layers
