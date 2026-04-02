# TASK — Écrire les tests de l'API Eratos

## Contexte
L'API FastAPI est dans `eratos/api/main.py`. Elle expose 6 endpoints.
Les tests n'existent pas encore.

## Endpoints à tester

```
GET  /health
POST /reason              → DefeasibleSolver.query()
POST /reason/temporal     → TemporalEngine.query()
POST /ontology/learn
GET  /ontology/export
GET  /predict/{parcel_id}
POST /extract/rules
```

## Fichier à créer
`tests/test_api.py`

## Conventions
- pytest + httpx (TestClient FastAPI)
- Fixtures réelles, pas de mocks des engines
- Cas nominal + cas limite pour chaque endpoint

## Exemple de facts valide pour /reason
```json
{
  "parcel_id": "CH123456789",
  "metric": "H_max_m",
  "facts": {
    "canton": "GE",
    "zone": "zone_5",
    "energy_std": "standard"
  }
}
```

## Cas à couvrir

### /reason
- Facts valides → réponse avec reasoning_steps et final_decision
- Metric inconnue → 422 ou réponse vide
- Facts incomplets → doit retourner reservations non vide

### /reason/temporal
- Avec deposit_date avant 2022-01-01 → règle legacy s'applique
- Avec deposit_date après 2022-01-01 → règle actuelle

### /health
- Toujours 200 {"status": "ok"}

## Quand terminé
Dis à l'utilisateur : "Codex terminé tests API — diff prêt pour review Claude"
