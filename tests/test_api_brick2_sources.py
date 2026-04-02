from fastapi.testclient import TestClient

from eratos.api.main import app
from tests.test_brick2_sources import _build_source_ontology_xlsx


def test_ontology_learn_sources_endpoint_returns_source_report(tmp_path):
    workbook = tmp_path / "sources.xlsx"
    _build_source_ontology_xlsx(workbook)
    client = TestClient(app)

    response = client.post(
        "/ontology/learn/sources",
        json={
            "workbook_path": str(workbook),
            "limit": 10,
            "include_maps": True,
            "include_legal": True,
            "auto_integrate": False,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["source_concepts_added"] >= 3
    assert payload["source_proposals_top"]
