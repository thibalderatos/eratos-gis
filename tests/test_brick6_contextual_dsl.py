from __future__ import annotations

from eratos.brick6 import EratosConstraintEngine, build_regulatory_envelope_dsl


def test_build_regulatory_envelope_dsl_for_ge():
    facts = {
        "canton": "GE",
        "zone": "Zone5",
        "area_m2": 820,
        "energy_std": "THPE",
    }
    dsl = build_regulatory_envelope_dsl(facts)
    assert "var plot_area [820..820]" in dsl
    assert "var IUS [0.3..0.3]" in dsl
    assert "constraint setback: D >= max(5.0, H / 2)" in dsl


def test_build_regulatory_envelope_dsl_for_vd():
    facts = {
        "canton": "VD",
        "zone": "ZoneVilla",
        "area_m2": 900,
        "ius_pga_communal": 0.4,
        "h_pga_communal": 7.0,
        "energy_std": "Minergie_P",
    }
    dsl = build_regulatory_envelope_dsl(facts)
    assert "var plot_area [900..900]" in dsl
    assert "var IUS [0.46..0.46]" in dsl
    assert "constraint setback: D >= max(4.0, H / 3)" in dsl


def test_contextual_dsl_is_solvable():
    facts = {
        "canton": "GE",
        "zone": "Zone5",
        "area_m2": 820,
        "energy_std": "standard",
    }
    result = EratosConstraintEngine().solve_dsl(build_regulatory_envelope_dsl(facts))
    assert result.status.value == "feasible"
    assert result.objective_value == 205.0
