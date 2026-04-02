from __future__ import annotations

from eratos.brick0 import IngestionRunStore
from eratos.brick3 import TerritorialContextLoader


def _save_run(store: IngestionRunStore, run_id: str, executed_jobs: list[dict]):
    return store.save(
        run_id=run_id,
        stored_at="2026-04-02T10:00:00+00:00",
        payload={
            "executed_count": len(executed_jobs),
            "skipped_count": 0,
            "summary": "test run",
            "groups": {"ogc_services": len(executed_jobs)},
            "executed_jobs": executed_jobs,
            "skipped_jobs": [],
        },
    )


def test_context_loader_infers_ge_from_cadastre_and_zoning(tmp_path):
    store = IngestionRunStore(tmp_path)
    run = _save_run(
        store,
        "ge-parcel",
        [
            {
                "job_id": "arcgis:ge-cadastre",
                "execution_mode": "executable_now",
                "status": "executed",
                "batch_group": "ogc_services",
                "connector_name": "Ville de Genève — Cadastre REST",
                "endpoint": "https://ge.example/cadastre/MapServer",
                "score": 95,
                "message": "ok",
            },
            {
                "job_id": "wfs:ge-zones",
                "execution_mode": "executable_now",
                "status": "executed",
                "batch_group": "ogc_services",
                "connector_name": "GE — PLQ WFS",
                "endpoint": "https://ge.example/plq?service=WFS",
                "score": 90,
                "message": "ok",
            },
        ],
    )
    context = TerritorialContextLoader().load_from_stored_run(run, parcel_id="P_GE")

    assert context.facts["canton"] == "GE"
    assert context.facts["zone"] == "Zone5"
    assert context.facts["H_proposed_m"] == 10.0
    assert context.confidence >= 0.7


def test_context_loader_infers_vd_and_pga_defaults(tmp_path):
    store = IngestionRunStore(tmp_path)
    run = _save_run(
        store,
        "vd-parcel",
        [
            {
                "job_id": "arcgis:vd-cadastre",
                "execution_mode": "executable_now",
                "status": "executed",
                "batch_group": "ogc_services",
                "connector_name": "VD — Cadastre REST",
                "endpoint": "https://vd.example/cadastre/MapServer",
                "score": 93,
                "message": "ok",
            },
            {
                "job_id": "rest:vd-pga",
                "execution_mode": "executable_now",
                "status": "executed",
                "batch_group": "rest_catalogs",
                "connector_name": "VD — PGA communal zoning",
                "endpoint": "https://vd.example/pga",
                "score": 88,
                "message": "ok",
            },
        ],
    )
    context = TerritorialContextLoader().load_from_stored_run(run, parcel_id="P_VD")

    assert context.facts["canton"] == "VD"
    assert context.facts["zone"] == "ZoneVilla"
    assert context.facts["ius_pga_communal"] == 0.4
    assert context.facts["h_pga_communal"] == 7.0


def test_context_loader_applies_overrides(tmp_path):
    store = IngestionRunStore(tmp_path)
    run = _save_run(store, "generic", [])
    context = TerritorialContextLoader().load_from_stored_run(
        run,
        parcel_id="P_X",
        overrides={"canton": "GE", "zone": "Zone4B", "H_proposed_m": 11.0},
    )

    assert context.facts["canton"] == "GE"
    assert context.facts["zone"] == "Zone4B"
    assert context.facts["H_proposed_m"] == 11.0
    assert len(context.warnings) >= 1
