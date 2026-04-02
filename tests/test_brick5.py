from datetime import date

from eratos.brick5.temporal import EratosTemporalEngine


def test_ius_2021_uses_old_law():
    engine = EratosTemporalEngine()
    r = engine.query("IUS", {
        "canton": "GE", "zone": "Zone5", "area_m2": 820,
        "energy_std": "standard", "pdcom_densification": False,
        "plq_height_m": None, "roof_type": "standard",
    }, deposit_date=date(2021, 6, 15), parcel_id="TEST")
    assert r["final_decision"]["value"] == 0.20


def test_ius_2023_uses_new_law():
    engine = EratosTemporalEngine()
    r = engine.query("IUS", {
        "canton": "GE", "zone": "Zone5", "area_m2": 820,
        "energy_std": "standard", "pdcom_densification": False,
        "plq_height_m": None, "roof_type": "standard",
    }, deposit_date=date(2023, 3, 1), parcel_id="TEST")
    assert r["final_decision"]["value"] == 0.25


def test_plq_valid_before_ata_2019():
    engine = EratosTemporalEngine()
    r = engine.query("H_max_m", {
        "canton": "GE", "zone": "Zone5", "area_m2": 820,
        "energy_std": "standard", "pdcom_densification": False,
        "plq_height_m": 14.0, "roof_type": "terrasse",
    }, deposit_date=date(2018, 5, 1), parcel_id="TEST")
    assert r["final_decision"]["value"] == 14.0


def test_plq_defeated_after_ata_2019():
    engine = EratosTemporalEngine()
    r = engine.query("H_max_m", {
        "canton": "GE", "zone": "Zone5", "area_m2": 820,
        "energy_std": "standard", "pdcom_densification": False,
        "plq_height_m": 14.0, "roof_type": "terrasse",
    }, deposit_date=date(2020, 1, 1), parcel_id="TEST")
    assert r["final_decision"]["value"] == 10.0
