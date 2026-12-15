"""Small, dependency-free planar geometry helpers.

Coordinates are assumed to be in a projected system (metres), which is
what tolerances in the rules file are expressed in.
"""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .model import LINE, POINT, Coord

EPS = 1e-9


def distance(a: Coord, b: Coord) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def is_empty(geometry_type: str, geometry) -> bool:
    if geometry is None:
        return True
    if geometry_type == POINT:
        return len(geometry) < 2 or any(v is None for v in geometry[:2])
    return not any(len(part) > 0 for part in geometry)


def representative_point(geometry_type: str, geometry) -> Optional[Coord]:
    """A point to place the issue on a map (first vertex / ring centroid)."""
    if is_empty(geometry_type, geometry):
        return None
    if geometry_type == POINT:
        return (float(geometry[0]), float(geometry[1]))
    if geometry_type == LINE:
        part = next(p for p in geometry if p)
        return midpoint_along(part)
    ring = next(r for r in geometry if r)
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    return (sum(xs) / len(xs), sum(ys) / len(ys))


def line_length(parts: Sequence[Sequence[Coord]]) -> float:
    total = 0.0
    for part in parts:
        for a, b in zip(part, part[1:]):
            total += distance(a, b)
    return total


def midpoint_along(part: Sequence[Coord]) -> Coord:
    total = line_length([part])
    if total == 0:
        return (float(part[0][0]), float(part[0][1]))
    half = total / 2.0
    run = 0.0
    for a, b in zip(part, part[1:]):
        seg = distance(a, b)
        if run + seg >= half and seg > 0:
            t = (half - run) / seg
            return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
        run += seg
    return (float(part[-1][0]), float(part[-1][1]))


def ring_area(ring: Sequence[Coord]) -> float:
    """Signed shoelace area."""
    pts = list(ring)
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    area = 0.0
    for i, a in enumerate(pts):
        b = pts[(i + 1) % len(pts)]
        area += a[0] * b[1] - b[0] * a[1]
    return area / 2.0


def _orient(a: Coord, b: Coord, c: Coord) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _on_segment(a: Coord, b: Coord, c: Coord) -> bool:
    return (
        min(a[0], b[0]) - EPS <= c[0] <= max(a[0], b[0]) + EPS
        and min(a[1], b[1]) - EPS <= c[1] <= max(a[1], b[1]) + EPS
    )


def segments_intersect(p1: Coord, p2: Coord, q1: Coord, q2: Coord) -> bool:
    d1 = _orient(q1, q2, p1)
    d2 = _orient(q1, q2, p2)
    d3 = _orient(p1, p2, q1)
    d4 = _orient(p1, p2, q2)
    if ((d1 > EPS and d2 < -EPS) or (d1 < -EPS and d2 > EPS)) and (
        (d3 > EPS and d4 < -EPS) or (d3 < -EPS and d4 > EPS)
    ):
        return True
    if abs(d1) <= EPS and _on_segment(q1, q2, p1):
        return True
    if abs(d2) <= EPS and _on_segment(q1, q2, p2):
        return True
    if abs(d3) <= EPS and _on_segment(p1, p2, q1):
        return True
    if abs(d4) <= EPS and _on_segment(p1, p2, q2):
        return True
    return False


def self_intersection(path: Sequence[Coord], closed: bool = False) -> Optional[Coord]:
    """Return a location where a path crosses itself, or None.

    Adjacent segments (which share a vertex) are skipped. For a closed
    ring the first and last segments are adjacent too.
    """
    segs = list(zip(path, path[1:]))
    n = len(segs)
    for i in range(n):
        for j in range(i + 2, n):
            if closed and i == 0 and j == n - 1:
                continue
            a, b = segs[i]
            c, d = segs[j]
            if segments_intersect(a, b, c, d):
                return ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
    return None


class GridIndex:
    """Uniform grid for 'is there a point within tolerance?' lookups."""

    def __init__(self, points: Iterable[Tuple[object, Coord]], cell: float):
        self.cell = max(cell, EPS)
        self.cells: Dict[Tuple[int, int], List[Tuple[object, Coord]]] = defaultdict(list)
        for key, pt in points:
            self.cells[self._key(pt)].append((key, pt))

    def _key(self, pt: Coord) -> Tuple[int, int]:
        return (int(math.floor(pt[0] / self.cell)), int(math.floor(pt[1] / self.cell)))

    def within(self, pt: Coord, tolerance: float) -> List[Tuple[object, Coord, float]]:
        cx, cy = self._key(pt)
        reach = int(math.ceil(tolerance / self.cell))
        hits = []
        for dx in range(-reach, reach + 1):
            for dy in range(-reach, reach + 1):
                for key, other in self.cells.get((cx + dx, cy + dy), ()):
                    d = distance(pt, other)
                    if d <= tolerance + EPS:
                        hits.append((key, other, d))
        return hits
