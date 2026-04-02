from fastapi.testclient import TestClient

from eratos.api.main import app


SCENARIOS = [
    {
        "id": "SAFE",
        "label": "Safe",
        "surface_m2": 850,
        "cout_construction_chf": 2_000_000,
        "revenu_projete_chf": 2_800_000,
        "risque_reglementaire": 0.10,
        "confiance_juridique": 0.90,
        "notes": "Scenario prudent",
    },
    {
        "id": "BALANCED",
        "label": "Balanced",
        "surface_m2": 1100,
        "cout_construction_chf": 2_700_000,
        "revenu_projete_chf": 4_000_000,
        "risque_reglementaire": 0.25,
        "confiance_juridique": 0.78,
        "notes": "Scenario equilibre",
    },
    {
        "id": "AGGRESSIVE",
        "label": "Aggressive",
        "surface_m2": 1400,
        "cout_construction_chf": 3_400_000,
        "revenu_projete_chf": 5_000_000,
        "risque_reglementaire": 0.55,
        "confiance_juridique": 0.62,
        "notes": "Scenario plus risque",
    },
]


def test_portfolio_rank_endpoint_returns_recommended_scenario():
    client = TestClient(app)

    response = client.post("/portfolio/rank", json={"scenarios": SCENARIOS})

    assert response.status_code == 200
    payload = response.json()
    assert payload["recommended"]["rank"] == 1
    assert payload["recommended"]["recommended"] is True
    assert len(payload["ranking"]) == 3


def test_compile_portfolio_endpoint_returns_consolidated_recommendation():
    client = TestClient(app)

    response = client.post("/compile/portfolio", json={"scenarios": SCENARIOS})

    assert response.status_code == 200
    payload = response.json()
    assert payload["recommended_scenario"]["rank"] == 1
    assert payload["portfolio"]["recommended"]["scenario_id"] == payload["recommended_scenario"]["scenario_id"]
    assert payload["portfolio"]["audit_trail"]
