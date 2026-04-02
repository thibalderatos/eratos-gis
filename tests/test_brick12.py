"""Tests Brique 12 — Territorial Geometry Engine."""

from __future__ import annotations

import json

import pytest

from eratos.brick12 import (
    BuildEnvelope2D,
    GeometryEngine,
    Point2D,
    Polygon2D,
    SetbackZone,
    dumps_deterministic,
)


def test_rectangle_area():
    rect = GeometryEngine.axis_aligned_rectangle(0, 0, 10, 20)
    assert rect.area() == pytest.approx(200.0)
    assert GeometryEngine.polygon_area(rect) == pytest.approx(200.0)


def test_bounding_box():
    rect = GeometryEngine.axis_aligned_rectangle(3, -2, 8, 5)
    bb = GeometryEngine.bounding_box(rect)
    assert bb.min_x == pytest.approx(3)
    assert bb.min_y == pytest.approx(-2)
    assert bb.max_x == pytest.approx(8)
    assert bb.max_y == pytest.approx(5)
    assert bb.width() == pytest.approx(5)
    assert bb.height() == pytest.approx(7)


def test_uniform_setback_inner_rectangle():
    parcel = GeometryEngine.axis_aligned_rectangle(0, 0, 10, 10)
    sb = SetbackZone.uniform(2)
    be = GeometryEngine.apply_setback(parcel, sb)
    assert be.is_buildable()
    assert be.envelope is not None
    assert be.buildable_area() == pytest.approx(36.0)
    inner = be.envelope
    bb = GeometryEngine.bounding_box(inner)
    assert bb.width() == pytest.approx(6)
    assert bb.height() == pytest.approx(6)


def test_build_envelope_remaining_polygon():
    parcel = GeometryEngine.axis_aligned_rectangle(0, 0, 20, 10)
    sb = SetbackZone(left=3, right=3, bottom=1, top=2)
    be = GeometryEngine.apply_setback(parcel, sb, parcel_id="P-1")
    assert be.parcel_id == "P-1"
    assert be.envelope is not None
    assert be.buildable_area() == pytest.approx(14.0 * 7.0)


def test_unconstructible_setback():
    parcel = GeometryEngine.axis_aligned_rectangle(0, 0, 5, 5)
    sb = SetbackZone.uniform(3)
    be = GeometryEngine.apply_setback(parcel, sb)
    assert be.envelope is None
    assert not be.is_buildable()
    assert be.buildable_area() == 0.0


def test_unconstructible_zero_thickness():
    parcel = GeometryEngine.axis_aligned_rectangle(0, 0, 10, 10)
    sb = SetbackZone(left=5, right=5, bottom=0, top=0)
    be = GeometryEngine.apply_setback(parcel, sb)
    assert be.envelope is None


def test_intersection_overlapping_rectangles():
    a = GeometryEngine.axis_aligned_rectangle(0, 0, 4, 4)
    b = GeometryEngine.axis_aligned_rectangle(2, 2, 6, 6)
    inter = GeometryEngine.intersection(a, b)
    assert inter is not None
    assert inter.area() == pytest.approx(4.0)


def test_intersection_no_overlap():
    a = GeometryEngine.axis_aligned_rectangle(0, 0, 1, 1)
    b = GeometryEngine.axis_aligned_rectangle(2, 2, 3, 3)
    assert GeometryEngine.intersection(a, b) is None


def test_stable_serialization_polygon_and_build_envelope():
    rect = GeometryEngine.axis_aligned_rectangle(0, 0, 10, 20)
    d1 = dumps_deterministic(rect.to_dict())
    d2 = dumps_deterministic(rect.to_dict())
    assert d1 == d2
    be = GeometryEngine.apply_setback(rect, SetbackZone.uniform(1))
    j1 = dumps_deterministic(be.to_dict())
    j2 = dumps_deterministic(be.to_dict())
    assert j1 == j2
    json.loads(j1)


def test_point2d_polygon_from_points():
    poly = GeometryEngine.polygon_from_points([(0.0, 0.0), (1.0, 0.0), (0.0, 1.0)])
    assert poly.area() == pytest.approx(0.5)


def test_apply_setback_rejects_non_rect_parcel():
    tri = GeometryEngine.polygon_from_points([(0, 0), (5, 0), (2, 4)])
    with pytest.raises(ValueError, match="axis-aligned"):
        GeometryEngine.apply_setback(tri, SetbackZone.uniform(1))


def test_polygon_requires_three_vertices():
    with pytest.raises(ValueError):
        Polygon2D((Point2D(0, 0), Point2D(1, 0)))


def test_invalid_rectangle_raises():
    with pytest.raises(ValueError):
        GeometryEngine.axis_aligned_rectangle(1, 1, 1, 2)
