"""Simplified deterministic 2D geometry for territorial parcels (stdlib only)."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any, Iterable, Sequence


def _q(x: float, nd: int = 9) -> float:
    return round(float(x), nd)


def _deep_sort_dict(d: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k in sorted(d.keys()):
        v = d[k]
        if isinstance(v, dict):
            out[str(k)] = _deep_sort_dict(v)
        elif isinstance(v, list):
            out[str(k)] = [_canon(x) for x in v]
        else:
            out[str(k)] = v
    return out


def _canon(obj: Any) -> Any:
    if obj is None or isinstance(obj, (bool, int, str)):
        return obj
    if isinstance(obj, float):
        return _q(obj)
    if isinstance(obj, dict):
        return _deep_sort_dict(obj)
    if isinstance(obj, list):
        return [_canon(x) for x in obj]
    raise TypeError(f"Unsupported type for serialization: {type(obj)!r}")


def dumps_deterministic(data: Any) -> str:
    return json.dumps(
        _canon(data),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


@dataclass(frozen=True)
class Point2D:
    x: float
    y: float

    def to_dict(self) -> dict[str, Any]:
        return {"x": _q(self.x), "y": _q(self.y)}


@dataclass(frozen=True)
class BBox2D:
    min_x: float
    min_y: float
    max_x: float
    max_y: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "max_x": _q(self.max_x),
            "max_y": _q(self.max_y),
            "min_x": _q(self.min_x),
            "min_y": _q(self.min_y),
        }

    def width(self) -> float:
        return self.max_x - self.min_x

    def height(self) -> float:
        return self.max_y - self.min_y


@dataclass(frozen=True)
class Polygon2D:
    """
    Simple polygon vertices in counter-clockwise order (no repeated closing vertex).
    """

    vertices: tuple[Point2D, ...]

    def __post_init__(self) -> None:
        if len(self.vertices) < 3:
            raise ValueError("Polygon2D requires at least 3 vertices")

    def to_dict(self) -> dict[str, Any]:
        return {"vertices": [p.to_dict() for p in self.vertices]}

    def area(self) -> float:
        return GeometryEngine.polygon_area(self)

    def bounding_box(self) -> BBox2D:
        return GeometryEngine.bounding_box(self)


@dataclass(frozen=True)
class SetbackZone:
    """Per-side setbacks (meters), axis-aligned parcel semantics: left/right/bottom/top."""

    left: float = 0.0
    right: float = 0.0
    bottom: float = 0.0
    top: float = 0.0

    @classmethod
    def uniform(cls, distance: float) -> SetbackZone:
        d = float(distance)
        return cls(left=d, right=d, bottom=d, top=d)

    def to_dict(self) -> dict[str, Any]:
        return {
            "bottom": _q(self.bottom),
            "left": _q(self.left),
            "right": _q(self.right),
            "top": _q(self.top),
        }


@dataclass(frozen=True)
class BuildEnvelope2D:
    """Buildable footprint after setbacks (None envelope ⇒ inconstructible)."""

    envelope: Polygon2D | None
    setbacks: SetbackZone
    parcel_id: str = ""

    def is_buildable(self) -> bool:
        return self.envelope is not None and self.buildable_area() > 0.0

    def buildable_area(self) -> float:
        if self.envelope is None:
            return 0.0
        return self.envelope.area()

    def to_dict(self) -> dict[str, Any]:
        return _deep_sort_dict(
            {
                "buildable_area": _q(self.buildable_area()),
                "envelope": None if self.envelope is None else self.envelope.to_dict(),
                "is_buildable": self.is_buildable(),
                "parcel_id": self.parcel_id,
                "setbacks": self.setbacks.to_dict(),
            }
        )


class GeometryEngine:
    """Deterministic 2D helpers: area, bbox, rectangle setbacks, convex intersection."""

    @staticmethod
    def point(x: float, y: float) -> Point2D:
        return Point2D(float(x), float(y))

    @staticmethod
    def polygon_from_points(points: Sequence[tuple[float, float] | Point2D]) -> Polygon2D:
        verts: list[Point2D] = []
        for p in points:
            if isinstance(p, Point2D):
                verts.append(p)
            else:
                verts.append(Point2D(float(p[0]), float(p[1])))
        return Polygon2D(tuple(verts))

    @staticmethod
    def axis_aligned_rectangle(xmin: float, ymin: float, xmax: float, ymax: float) -> Polygon2D:
        """CCW rectangle (xmin,ymin)-(xmax,ymin)-(xmax,ymax)-(xmin,ymax)."""
        if xmax <= xmin or ymax <= ymin:
            raise ValueError("Invalid rectangle: max must be strictly greater than min")
        return Polygon2D(
            (
                Point2D(xmin, ymin),
                Point2D(xmax, ymin),
                Point2D(xmax, ymax),
                Point2D(xmin, ymax),
            )
        )

    @staticmethod
    def polygon_area(poly: Polygon2D) -> float:
        v = poly.vertices
        n = len(v)
        s = 0.0
        for i in range(n):
            j = (i + 1) % n
            s += v[i].x * v[j].y - v[j].x * v[i].y
        return abs(s) * 0.5

    @staticmethod
    def bounding_box(poly: Polygon2D) -> BBox2D:
        xs = [p.x for p in poly.vertices]
        ys = [p.y for p in poly.vertices]
        return BBox2D(min(xs), min(ys), max(xs), max(ys))

    @staticmethod
    def _is_axis_aligned_rectangle(poly: Polygon2D) -> bool:
        if len(poly.vertices) != 4:
            return False
        xs = {round(p.x, 9) for p in poly.vertices}
        ys = {round(p.y, 9) for p in poly.vertices}
        return len(xs) == 2 and len(ys) == 2

    @staticmethod
    def apply_setback(parcel: Polygon2D, setbacks: SetbackZone, *, parcel_id: str = "") -> BuildEnvelope2D:
        """
        Inset an axis-aligned rectangular parcel by per-side setbacks.
        Returns BuildEnvelope2D with envelope=None if nothing remains.
        """
        if not GeometryEngine._is_axis_aligned_rectangle(parcel):
            raise ValueError("apply_setback requires an axis-aligned rectangular parcel (4 orthogonal vertices)")
        bb = GeometryEngine.bounding_box(parcel)
        nx0 = bb.min_x + setbacks.left
        ny0 = bb.min_y + setbacks.bottom
        nx1 = bb.max_x - setbacks.right
        ny1 = bb.max_y - setbacks.top
        if nx1 <= nx0 or ny1 <= ny0 or not math.isfinite(nx0):
            return BuildEnvelope2D(envelope=None, setbacks=setbacks, parcel_id=parcel_id)
        inner = GeometryEngine.axis_aligned_rectangle(nx0, ny0, nx1, ny1)
        return BuildEnvelope2D(envelope=inner, setbacks=setbacks, parcel_id=parcel_id)

    @staticmethod
    def intersection(poly_a: Polygon2D, poly_b: Polygon2D) -> Polygon2D | None:
        """Convex polygon intersection (Sutherland–Hodgman); vertices must be CCW."""
        a = list(poly_a.vertices)
        b = list(poly_b.vertices)
        if not GeometryEngine._is_convex_ccw(a) or not GeometryEngine._is_convex_ccw(b):
            raise ValueError("intersection() requires convex CCW polygons")
        out = GeometryEngine._sutherland_hodgman(a, b)
        if len(out) < 3:
            return None
        return Polygon2D(tuple(out))

    @staticmethod
    def _cross(o: Point2D, a: Point2D, b: Point2D) -> float:
        return (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x)

    @staticmethod
    def _is_convex_ccw(pts: Sequence[Point2D]) -> bool:
        n = len(pts)
        if n < 3:
            return False
        pos = neg = 0
        for i in range(n):
            o, a, b = pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
            c = GeometryEngine._cross(o, a, b)
            if c > 1e-12:
                pos += 1
            elif c < -1e-12:
                neg += 1
            if pos and neg:
                return False
        return True

    @staticmethod
    def _is_inside(p: Point2D, a: Point2D, b: Point2D) -> bool:
        """True if p is on the left of edge a→b (CCW clip boundary)."""
        return GeometryEngine._cross(a, b, p) >= -1e-12

    @staticmethod
    def _intersection_segment(p1: Point2D, p2: Point2D, a: Point2D, b: Point2D) -> Point2D | None:
        """Line p1–p2 with infinite line a–b; returns intersection point or None."""
        x1, y1, x2, y2 = p1.x, p1.y, p2.x, p2.y
        x3, y3, x4, y4 = a.x, a.y, b.x, b.y
        den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
        if abs(den) < 1e-15:
            return None
        t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / den
        ix = x1 + t * (x2 - x1)
        iy = y1 + t * (y2 - y1)
        return Point2D(ix, iy)

    @staticmethod
    def _sutherland_hodgman(subject: list[Point2D], clip: list[Point2D]) -> list[Point2D]:
        output = list(subject)
        c = len(clip)
        for i in range(c):
            if not output:
                return []
            inp = output
            output = []
            a = clip[i]
            b = clip[(i + 1) % c]
            for j in range(len(inp)):
                cur = inp[j]
                prev = inp[j - 1]
                cur_in = GeometryEngine._is_inside(cur, a, b)
                prev_in = GeometryEngine._is_inside(prev, a, b)
                if cur_in:
                    if not prev_in:
                        inter = GeometryEngine._intersection_segment(prev, cur, a, b)
                        if inter is not None:
                            output.append(inter)
                    output.append(cur)
                elif prev_in:
                    inter = GeometryEngine._intersection_segment(prev, cur, a, b)
                    if inter is not None:
                        output.append(inter)
        return GeometryEngine._dedupe_vertices(output)

    @staticmethod
    def _dedupe_vertices(pts: Iterable[Point2D]) -> list[Point2D]:
        out: list[Point2D] = []
        for p in pts:
            if out and math.isclose(p.x, out[-1].x, rel_tol=0, abs_tol=1e-9) and math.isclose(
                p.y, out[-1].y, rel_tol=0, abs_tol=1e-9
            ):
                continue
            out.append(p)
        if (
            len(out) >= 2
            and math.isclose(out[0].x, out[-1].x, rel_tol=0, abs_tol=1e-9)
            and math.isclose(out[0].y, out[-1].y, rel_tol=0, abs_tol=1e-9)
        ):
            out.pop()
        return out
