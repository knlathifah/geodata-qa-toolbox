"""The QA checks. Each takes a Layer plus its rule block and returns Issues."""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Optional, Tuple

from . import geometry as g
from .model import LINE, POINT, POLYGON, Coord, Feature, Issue, Layer


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def _loc(layer: Layer, feat: Feature) -> Tuple[Optional[float], Optional[float]]:
    pt = g.representative_point(layer.geometry_type, feat.geometry)
    return (pt[0], pt[1]) if pt else (None, None)


def _issue(layer, feat, rule, severity, message, fld=None, at: Optional[Coord] = None) -> Issue:
    x, y = at if at else _loc(layer, feat)
    return Issue(layer.name, feat.oid, rule, severity, message, fld, x, y)


def check_fields_exist(layer: Layer, cfg: Dict[str, Any], sev) -> List[Issue]:
    """Every field named in the rules must exist; otherwise the other attribute checks are meaningless."""
    named = set(cfg.get("required_fields", [])) | set(cfg.get("unique_fields", []))
    for key in ("domains", "ranges", "patterns"):
        named |= set(cfg.get(key, {}))
    present = {f.lower() for f in layer.fields}
    missing = sorted(f for f in named if f.lower() not in present)
    return [
        Issue(layer.name, None, "missing_field", sev("missing_field"),
              f"Field '{f}' named in the rules does not exist in the layer", f)
        for f in missing
    ]


def _get(attrs: Dict[str, Any], fld: str) -> Any:
    if fld in attrs:
        return attrs[fld]
    lower = fld.lower()
    for k, v in attrs.items():
        if k.lower() == lower:
            return v
    return None


def check_required(layer: Layer, fields: Iterable[str], sev) -> List[Issue]:
    out = []
    for feat in layer.features:
        for fld in fields:
            if _blank(_get(feat.attributes, fld)):
                out.append(_issue(layer, feat, "required", sev("required"),
                                  f"'{fld}' is empty", fld))
    return out


def check_unique(layer: Layer, fields: Iterable[str], sev) -> List[Issue]:
    out = []
    for fld in fields:
        seen: Dict[Any, List[Feature]] = defaultdict(list)
        for feat in layer.features:
            value = _get(feat.attributes, fld)
            if not _blank(value):
                key = value.strip() if isinstance(value, str) else value
                seen[key].append(feat)
        for value, feats in seen.items():
            if len(feats) > 1:
                oids = ", ".join(str(f.oid) for f in feats)
                for feat in feats:
                    out.append(_issue(layer, feat, "unique", sev("unique"),
                                      f"'{fld}' value '{value}' is shared by OIDs {oids}", fld))
    return out


def check_domains(layer: Layer, domains: Dict[str, List[Any]], sev) -> List[Issue]:
    out = []
    for fld, allowed in domains.items():
        allowed_set = set(allowed)
        for feat in layer.features:
            value = _get(feat.attributes, fld)
            if _blank(value):
                continue  # emptiness is the 'required' check's job
            if value not in allowed_set:
                out.append(_issue(layer, feat, "domain", sev("domain"),
                                  f"'{fld}' = '{value}' is not an allowed value", fld))
    return out


def check_ranges(layer: Layer, ranges: Dict[str, Dict[str, float]], sev) -> List[Issue]:
    out = []
    for fld, rng in ranges.items():
        lo, hi = rng.get("min"), rng.get("max")
        for feat in layer.features:
            value = _get(feat.attributes, fld)
            if _blank(value):
                continue
            try:
                num = float(value)
            except (TypeError, ValueError):
                out.append(_issue(layer, feat, "range", sev("range"),
                                  f"'{fld}' = '{value}' is not numeric", fld))
                continue
            if (lo is not None and num < lo) or (hi is not None and num > hi):
                out.append(_issue(layer, feat, "range", sev("range"),
                                  f"'{fld}' = {value} is outside [{lo}, {hi}]", fld))
    return out


def check_patterns(layer: Layer, patterns: Dict[str, str], sev) -> List[Issue]:
    out = []
    for fld, pattern in patterns.items():
        rx = re.compile(pattern)
        for feat in layer.features:
            value = _get(feat.attributes, fld)
            if _blank(value):
                continue
            if not rx.fullmatch(str(value)):
                out.append(_issue(layer, feat, "pattern", sev("pattern"),
                                  f"'{fld}' = '{value}' does not match {pattern}", fld))
    return out


def check_geometry(layer: Layer, gcfg: Dict[str, Any], sev) -> List[Issue]:
    out = []
    gtype = layer.geometry_type
    for feat in layer.features:
        if g.is_empty(gtype, feat.geometry):
            if gcfg.get("check_empty", True):
                out.append(Issue(layer.name, feat.oid, "empty_geometry", sev("empty_geometry"),
                                 "Feature has no geometry"))
            continue
        if gtype == LINE:
            if gcfg.get("self_intersection", True):
                for part in feat.geometry:
                    hit = g.self_intersection(part)
                    if hit:
                        out.append(_issue(layer, feat, "self_intersection", sev("self_intersection"),
                                          "Line crosses itself", at=hit))
                        break
            min_len = gcfg.get("min_length")
            if min_len is not None:
                length = g.line_length(feat.geometry)
                if length < min_len:
                    out.append(_issue(layer, feat, "short_line", sev("short_line"),
                                      f"Line length {length:.2f} is below {min_len}"))
        elif gtype == POLYGON:
            if gcfg.get("self_intersection", True):
                for ring in feat.geometry:
                    hit = g.self_intersection(ring, closed=True)
                    if hit:
                        out.append(_issue(layer, feat, "self_intersection", sev("self_intersection"),
                                          "Polygon ring crosses itself", at=hit))
                        break
            min_area = gcfg.get("min_area")
            if min_area is not None:
                area = abs(sum(g.ring_area(r) for r in feat.geometry[:1]))
                if area < min_area:
                    out.append(_issue(layer, feat, "small_polygon", sev("small_polygon"),
                                      f"Polygon area {area:.2f} is below {min_area}"))
    tol = gcfg.get("duplicate_tolerance")
    if tol is not None and gtype == POINT:
        out.extend(_duplicate_points(layer, tol, sev))
    elif tol is not None and gtype == LINE:
        out.extend(_duplicate_lines(layer, tol, sev))
    return out


def _duplicate_points(layer: Layer, tol: float, sev) -> List[Issue]:
    pts = [(f.oid, (f.geometry[0], f.geometry[1])) for f in layer.features
           if not g.is_empty(POINT, f.geometry)]
    index = g.GridIndex(pts, cell=max(tol, 1e-6))
    by_oid = {f.oid: f for f in layer.features}
    out = []
    for oid, pt in pts:
        others = [k for k, _, _ in index.within(pt, tol) if k != oid]
        if others:
            out.append(_issue(layer, by_oid[oid], "duplicate_geometry", sev("duplicate_geometry"),
                              f"Point lies within {tol} of OID(s) {', '.join(map(str, sorted(others, key=str)))}"))
    return out


def _duplicate_lines(layer: Layer, tol: float, sev) -> List[Issue]:
    """Two lines are duplicates when every vertex of one lies within tol of the other's vertices (same order or reversed)."""
    feats = [f for f in layer.features if not g.is_empty(LINE, f.geometry)]
    sig = {f.oid: [p for part in f.geometry for p in part] for f in feats}
    by_oid = {f.oid: f for f in feats}
    # Candidates share a start or end vertex, so only those pairs are compared.
    ends = []
    for f in feats:
        ends.append((f.oid, sig[f.oid][0]))
        ends.append((f.oid, sig[f.oid][-1]))
    index = g.GridIndex(ends, cell=max(tol, 1e-6))
    partners: Dict[Any, set] = defaultdict(set)
    for f in feats:
        va = sig[f.oid]
        for other, _, _ in index.within(va[0], tol):
            if other == f.oid or other in partners[f.oid]:
                continue
            vb = sig[other]
            if len(va) != len(vb):
                continue
            same = all(g.distance(p, q) <= tol for p, q in zip(va, vb))
            rev = all(g.distance(p, q) <= tol for p, q in zip(va, reversed(vb)))
            if same or rev:
                partners[f.oid].add(other)
                partners[other].add(f.oid)
    out = []
    for oid in sorted(partners, key=str):
        if partners[oid]:
            others = ", ".join(str(o) for o in sorted(partners[oid], key=str))
            out.append(_issue(layer, by_oid[oid], "duplicate_geometry", sev("duplicate_geometry"),
                              f"Line duplicates OID(s) {others}"))
    return out


def check_extent(layer: Layer, extent: List[float], sev) -> List[Issue]:
    xmin, ymin, xmax, ymax = extent
    out = []
    for feat in layer.features:
        if g.is_empty(layer.geometry_type, feat.geometry):
            continue
        if layer.geometry_type == POINT:
            verts = [feat.geometry]
        else:
            verts = [p for part in feat.geometry for p in part]
        bad = next((p for p in verts if not (xmin <= p[0] <= xmax and ymin <= p[1] <= ymax)), None)
        if bad:
            out.append(_issue(layer, feat, "outside_extent", sev("outside_extent"),
                              f"Vertex ({bad[0]:.1f}, {bad[1]:.1f}) is outside the project extent",
                              at=(bad[0], bad[1])))
    return out


def _endpoints(gtype: str, geometry) -> List[Coord]:
    if gtype == POINT:
        return [(geometry[0], geometry[1])]
    if gtype == LINE:
        ends = []
        for part in geometry:
            if part:
                ends.append(part[0])
                if len(part) > 1:
                    ends.append(part[-1])
        return ends
    return []


def check_connectivity(layer: Layer, conn: Dict[str, Any], layers: Dict[str, Layer], sev) -> List[Issue]:
    """Point features, or both/any end of each line, must lie within tolerance of a target layer.

    Targets are the points of point layers and every vertex of line layers.
    A feature never connects to itself.
    """
    tol = float(conn["tolerance"])
    mode = conn.get("ends", "both")
    targets = []
    for tname in conn["to_layers"]:
        tl = layers.get(tname)
        if tl is None:
            continue
        for f in tl.features:
            if g.is_empty(tl.geometry_type, f.geometry):
                continue
            key = (tname, f.oid)
            if tl.geometry_type == POINT:
                targets.append((key, (f.geometry[0], f.geometry[1])))
            else:
                for part in f.geometry:
                    for p in part:
                        targets.append((key, p))
    index = g.GridIndex(targets, cell=max(tol, 1e-6))
    names = " / ".join(conn["to_layers"])
    out = []
    for feat in layer.features:
        if g.is_empty(layer.geometry_type, feat.geometry):
            continue
        ends = _endpoints(layer.geometry_type, feat.geometry)
        own = (layer.name, feat.oid)
        loose = [p for p in ends if not any(k != own for k, _, _ in index.within(p, tol))]
        if not loose:
            continue
        if mode == "any" and len(loose) < len(ends):
            continue
        what = "Point" if layer.geometry_type == POINT else f"{len(loose)} line end(s)"
        out.append(_issue(layer, feat, "connectivity", sev("connectivity"),
                          f"{what} not within {tol} of {names}", at=loose[0]))
    return out
