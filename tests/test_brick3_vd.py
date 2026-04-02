from eratos.brick3.engine import EratosReasoningEngine


def test_vd_ius_uses_pga_communal_base():
    engine = EratosReasoningEngine()
    result = engine.query(
        "IUS",
        {
            "canton": "VD",
            "zone": "ZoneVilla",
            "ius_pga_communal": 0.40,
            "energy_std": "standard",
        },
        parcel_id="VD-TEST-001",
    )

    assert result["final_decision"]["value"] == 0.40


def test_vd_height_uses_communal_pga_limit():
    engine = EratosReasoningEngine()
    result = engine.query(
        "H_max_m",
        {
            "canton": "VD",
            "zone": "ZoneVilla",
            "h_pga_communal": 9.5,
        },
        parcel_id="VD-TEST-002",
    )

    assert result["final_decision"]["value"] == 9.5


def test_vd_setback_is_based_on_third_of_height():
    engine = EratosReasoningEngine()
    result = engine.query(
        "setback_m",
        {
            "canton": "VD",
            "zone": "ZoneVilla",
            "H_proposed_m": 15.0,
        },
        parcel_id="VD-TEST-003",
    )

    assert result["final_decision"]["value"] == 5.0


def test_vd_minergie_p_bonus_defeats_minergie():
    engine = EratosReasoningEngine()
    result = engine.query(
        "IUS",
        {
            "canton": "VD",
            "zone": "ZoneVilla",
            "ius_pga_communal": 0.40,
            "energy_std": "Minergie_P",
        },
        parcel_id="VD-TEST-004",
    )

    assert result["final_decision"]["value"] == 0.46
