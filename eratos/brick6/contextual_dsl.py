from __future__ import annotations

from typing import Any


def build_regulatory_envelope_dsl(facts: dict[str, Any]) -> str:
    """
    Construit un DSL minimal exploitable à partir d'un contexte Brick 3.

    Ce template n'est pas encore une géométrie complète.
    Il fabrique une enveloppe réglementaire compacte pour permettre
    une simulation rapide et auditable.
    """
    canton = facts.get("canton", "*")
    zone = facts.get("zone", "")
    area_m2 = float(facts.get("area_m2", 0) or 0)

    if canton == "GE":
        h_max = float(facts.get("plq_height_m") or (11.0 if zone == "Zone4B" else 10.0))
        ius = 0.25
        if facts.get("energy_std") == "HPE":
            ius = 0.275
        elif facts.get("energy_std") == "THPE":
            ius = 0.30
        setback_expr = "max(5.0, H / 2)"
    elif canton == "VD":
        h_max = float(facts.get("h_pga_communal", 7.0))
        ius = float(facts.get("ius_pga_communal", 0.4))
        energy = facts.get("energy_std")
        if energy == "Minergie":
            ius = round(ius * 1.10, 3)
        elif energy in ("Minergie_P", "Minergie-P"):
            ius = round(ius * 1.15, 3)
        setback_expr = "max(4.0, H / 3)"
    else:
        h_max = float(facts.get("H_proposed_m", 10.0))
        ius = float(facts.get("IUS", 0.4))
        setback_expr = "D >= 0"

    return (
        f"var H [0..{_fmt(h_max)}]\n"
        "var D [0..50]\n"
        "var SBP [0..20000]\n"
        f"var plot_area [{_fmt(area_m2)}..{_fmt(area_m2)}]\n"
        f"var IUS [{_fmt(ius)}..{_fmt(ius)}]\n"
        f"constraint height_limit: H <= {_fmt(h_max)}\n"
        f"constraint setback: D >= {setback_expr}\n"
        "constraint footprint: SBP <= IUS * plot_area\n"
        "constraint sbp_positive: SBP >= 0\n"
        "maximize SBP\n"
    )


def _fmt(value: float) -> str:
    if float(value).is_integer():
        return str(int(value))
    return str(round(float(value), 3))
