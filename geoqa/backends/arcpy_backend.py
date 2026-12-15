"""Read feature classes and write error feature classes with ArcPy.

Imported only inside ArcGIS Pro (or any Python that has arcpy). Works with
file geodatabases, enterprise geodatabases (.sde connection files) and
folders of shapefiles, including feature classes inside feature datasets.
"""
from __future__ import annotations

import os
from typing import Dict, Iterable, List, Optional

import arcpy  # noqa: F401  (resolved at runtime inside ArcGIS)

from ..engine import QAResult
from ..model import LINE, POINT, POLYGON, Feature, Layer

SHAPE_TYPES = {
    "Point": POINT,
    "Multipoint": POINT,
    "Polyline": LINE,
    "Polygon": POLYGON,
}
SKIP_FIELD_TYPES = {"OID", "Geometry", "Blob", "Raster"}


def _short_name(path: str) -> str:
    """'C:/x.sde/GIS.DBO.Poles' -> 'Poles'; 'grid.gdb/Network/poles' -> 'poles'."""
    base = os.path.basename(path)
    if base.lower().endswith(".shp"):
        return base[:-4]
    return base.split(".")[-1]  # enterprise names are db.owner.name


def list_feature_classes(workspace: str) -> Dict[str, str]:
    """{short name: full path} for every feature class in the workspace."""
    out: Dict[str, str] = {}
    for dirpath, _dirnames, filenames in arcpy.da.Walk(workspace, datatype="FeatureClass"):
        for name in filenames:
            out[_short_name(name)] = os.path.join(dirpath, name)
    return out


def _convert(shape, geometry_type: str):
    if shape is None:
        return None
    if geometry_type == POINT:
        pt = shape.firstPoint if hasattr(shape, "firstPoint") else None
        if pt is None:
            return None
        return (pt.X, pt.Y)
    parts: List[list] = []
    for part in shape:
        current: list = []
        for pnt in part:
            if pnt is None:  # ArcPy separates polygon interior rings with None
                if current:
                    parts.append(current)
                current = []
                continue
            current.append((pnt.X, pnt.Y))
        if current:
            parts.append(current)
    return parts


def read_feature_class(path: str, name: Optional[str] = None) -> Layer:
    desc = arcpy.Describe(path)
    shape_type = desc.shapeType
    if shape_type not in SHAPE_TYPES:
        raise ValueError(f"{path}: shape type '{shape_type}' is not supported (point, multipoint, polyline, polygon)")
    gtype = SHAPE_TYPES[shape_type]
    fields = [f.name for f in desc.fields if f.type not in SKIP_FIELD_TYPES]
    sr = desc.spatialReference
    wkid = getattr(sr, "factoryCode", None) or None
    features: List[Feature] = []
    with arcpy.da.SearchCursor(path, ["OID@", "SHAPE@"] + fields) as cursor:
        for row in cursor:
            attrs = dict(zip(fields, row[2:]))
            features.append(Feature(oid=row[0], attributes=attrs, geometry=_convert(row[1], gtype)))
    return Layer(name=name or _short_name(path), geometry_type=gtype,
                 features=features, fields=fields, wkid=wkid)


def read_workspace(workspace: str, only: Optional[Iterable[str]] = None, progress=None) -> Dict[str, Layer]:
    say = progress or (lambda _m: None)
    available = list_feature_classes(workspace)
    lookup = {k.lower(): (k, v) for k, v in available.items()}
    names = list(only) if only else list(available)
    layers: Dict[str, Layer] = {}
    for name in names:
        hit = lookup.get(name.lower())
        if hit is None:
            continue  # the engine reports it as missing_layer
        say(f"Reading {hit[1]}")
        try:
            layers[name] = read_feature_class(hit[1], name)
        except ValueError as exc:  # e.g. multipatch / annotation
            say(f"Skipped: {exc}")
    return layers


ERROR_FIELDS = [
    ("layer", "TEXT", 64),
    ("feature_oid", "TEXT", 32),
    ("rule", "TEXT", 32),
    ("severity", "TEXT", 10),
    ("field_name", "TEXT", 64),
    ("message", "TEXT", 255),
]


def write_error_feature_class(result: QAResult, out_gdb: str, name: str = "qa_issues",
                              wkid: Optional[int] = None) -> str:
    folder, gdb_name = os.path.split(out_gdb)
    if not arcpy.Exists(out_gdb):
        arcpy.management.CreateFileGDB(folder, gdb_name)
    fc = os.path.join(out_gdb, name)
    if arcpy.Exists(fc):
        arcpy.management.Delete(fc)
    sr = arcpy.SpatialReference(wkid) if wkid else None
    arcpy.management.CreateFeatureclass(out_gdb, name, "POINT", spatial_reference=sr)
    for fname, ftype, flen in ERROR_FIELDS:
        arcpy.management.AddField(fc, fname, ftype, field_length=flen)
    cols = ["SHAPE@XY"] + [f[0] for f in ERROR_FIELDS]
    with arcpy.da.InsertCursor(fc, cols) as cursor:
        for i in result.issues:
            xy = (i.x, i.y) if i.x is not None else None
            cursor.insertRow([
                xy, i.layer, None if i.oid is None else str(i.oid), i.rule, i.severity,
                i.field, (i.message or "")[:255],
            ])
    return fc
