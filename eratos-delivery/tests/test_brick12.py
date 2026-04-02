"""Tests — geometry (delivery)."""

from __future__ import annotations

import pytest

from eratos.brick12 import GeometryEngine, SetbackZone


def test_rectangle_area():
    rect = GeometryEngine.axis_aligned_rectangle(0, 0, 10, 20)
    assert rect.area() == pytest.approx(200.0)


def test_uniform_setback():
    parcel = GeometryEngine.axis_aligned_rectangle(0, 0, 10, 10)
    be = GeometryEngine.apply_setback(parcel, SetbackZone.uniform(2))
    assert be.is_buildable()
    assert be.buildable_area() == pytest.approx(36.0)


def test_unconstructible_setback():
    parcel = GeometryEngine.axis_aligned_rectangle(0, 0, 5, 5)
    be = GeometryEngine.apply_setback(parcel, SetbackZone.uniform(3))
    assert be.envelope is None
