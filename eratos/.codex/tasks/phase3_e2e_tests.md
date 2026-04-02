# TASK — Tests e2e flux compile → report

## Contexte Phase 3
Le flux complet source→décision existe mais n'est pas testé de bout en bout. L'objectif est de couvrir 3 cas métier critiques qui démontrent la reproductibilité du système.

## Ce que tu dois faire

### Créer `tests/test_e2e_compile_report.py`

#### Cas 1 — Parcelle GE Zone 5 standard

```python
def test_e2e_ge_zone5_standard():
    """
    Scénario : parcelle GE en Zone 5, pas de PLQ, pas d'exception.
    Flux : facts → /compile → reasoning_steps → /report
    Résultat attendu : H_max_m = 10.0 (règle Zone5 GE sans exception)
    """
    facts = {
        "canton": "GE",
        "zone": "Zone5",
        "area_m2": 820,
        "energy_std": "standard",
        "pdcom_densification": False,
        "plq_height_m": None,
    }
    # Step 1 : compile
    compile_resp = client.post("/compile", json={"parcel_id": "CH-E2E-001", "facts": facts})
    assert compile_resp.status_code == 200
    data = compile_resp.json()
    assert data["final_decision"]["metric"] == "H_max_m"
    assert data["final_decision"]["value"] == 10.0

    # Step 2 : report (si endpoint disponible)
    # report_resp = client.post("/report", json={"parcel_id": "CH-E2E-001", ...})
    # assert report_resp.status_code == 200
```

#### Cas 2 — Override PLQ (non-monotonique)

```python
def test_e2e_ge_plq_override():
    """
    Scénario : PLQ élève la hauteur à 14m — exception locale l'emporte sur règle générale.
    Flux : facts + plq_height_m → /compile → H_max_m = 14.0
    """
    facts = {
        "canton": "GE",
        "zone": "Zone5",
        "area_m2": 820,
        "energy_std": "standard",
        "pdcom_densification": False,
        "plq_height_m": 14.0,
    }
    resp = client.post("/compile", json={"parcel_id": "CH-E2E-002", "facts": facts})
    assert resp.status_code == 200
    data = resp.json()
    assert data["final_decision"]["value"] == 14.0
```

#### Cas 3 — Cas GD-07 (jurisprudence annule le PLQ)

```python
def test_e2e_gd07_jurisprudence_defeats_plq():
    """
    Cas non-monotonique : jurisprudence annule l'override PLQ en présence d'une terrasse.
    C'est le cas de référence du golden dataset.
    Flux : facts + plq_height_m + roof_type=terrasse → H_max_m = 10.0 (revient à la règle générale)
    """
    facts = {
        "canton": "GE",
        "zone": "Zone5",
        "area_m2": 820,
        "energy_std": "THPE",
        "pdcom_densification": True,
        "plq_height_m": 14.0,
        "roof_type": "terrasse",
    }
    resp = client.post("/compile", json={"parcel_id": "CH-E2E-GD07", "facts": facts})
    assert resp.status_code == 200
    data = resp.json()
    assert data["final_decision"]["value"] == 10.0
    # Vérifier que la jurisprudence apparaît dans la trace
    step_ids = [s.get("rule_id", "") for s in data.get("reasoning_steps", [])]
    assert any("GD" in sid or "jurisp" in sid.lower() for sid in step_ids)
```

### Tests de robustesse à ajouter

```python
def test_e2e_missing_canton():
    """Facts sans canton → 422 ou réponse avec reservations."""

def test_e2e_unknown_zone():
    """Zone inconnue → reasoning_steps vide ou réponse avec incertitude."""

def test_e2e_ontology_then_reason():
    """
    Flux : ontology/learn → reason sur un concept appris.
    Vérifie que le raisonnement bénéficie de l'ontologie enrichie.
    """
```

## Structure de réponse attendue pour `/compile`

```json
{
  "parcel_id": "CH-E2E-001",
  "final_decision": {
    "metric": "H_max_m",
    "value": 10.0,
    "unit": "m",
    "certainty": 1.0
  },
  "reasoning_steps": [
    {
      "rule_id": "GE-ZONE5-HEIGHT",
      "label": "Hauteur maximale Zone 5 GE",
      "status": "ACTIVE",
      "value": 10.0
    }
  ],
  "reservations": []
}
```

## Conventions
- `from __future__ import annotations` en premier
- Utiliser `TestClient` de FastAPI (httpx)
- Fixtures réelles, pas de mocks des engines
- Chaque test est indépendant (pas d'état partagé entre tests)

## Fichiers à créer
- `tests/test_e2e_compile_report.py`

## Quand terminé
Dis à l'utilisateur :
> "Codex terminé Phase 3 e2e tests — diff prêt pour review Claude"
