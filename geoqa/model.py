"""Backend-neutral data model shared by every check.

A backend (ArcPy, GeoJSON, ...) only has to turn its source data into
``Layer`` objects. The checks never import arcpy, so they run and are
tested anywhere Python runs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

Coord = Tuple[float, float]

POINT = "point"
LINE = "line"
POLYGON = "polygon"
GEOMETRY_TYPES = (POINT, LINE, POLYGON)


@dataclass
class Feature:
    """One feature.

    ``geometry`` layout by type:
      point   -> (x, y) or None
      line    -> [[(x, y), ...], ...]   one list per part
      polygon -> [[(x, y), ...], ...]   one list per ring
    """

    oid: Any
    attributes: Dict[str, Any]
    geometry: Any


@dataclass
class Layer:
    name: str
    geometry_type: str
    features: List[Feature]
    fields: List[str] = field(default_factory=list)
    wkid: Optional[int] = None

    def __post_init__(self) -> None:
        if self.geometry_type not in GEOMETRY_TYPES:
            raise ValueError(
                f"Layer '{self.name}': unknown geometry type '{self.geometry_type}'"
            )


@dataclass
class Issue:
    layer: str
    oid: Any
    rule: str
    severity: str
    message: str
    field: Optional[str] = None
    x: Optional[float] = None
    y: Optional[float] = None

    def as_dict(self) -> Dict[str, Any]:
        return {
            "layer": self.layer,
            "oid": self.oid,
            "rule": self.rule,
            "severity": self.severity,
            "field": self.field,
            "message": self.message,
            "x": self.x,
            "y": self.y,
        }
