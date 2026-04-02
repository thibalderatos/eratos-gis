from __future__ import annotations

from fastapi.testclient import TestClient

from eratos.api.main import app
from tests.test_brick0_catalog import _build_minimal_xlsx


def test_source_quality_endpoint_returns_validation_report(tmp_path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    client = TestClient(app)

    response = client.get(
        "/sources/quality",
        params={"workbook_path": str(workbook)},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["connectors_total"] >= 2
    assert payload["connectors_invalid"] == 0
