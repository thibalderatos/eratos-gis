# RELEASE CHECKLIST

Checklist simple avant/apres livraison.

## Pre-release

- dependencies installees:
  - `pip install -r requirements.txt`
- API demarre localement sans erreur:
  - `uvicorn eratos.api.main:app --reload`
- tests cibles passes:
  - `pytest`
- endpoints critiques verifies:
  - `/health`
  - `/events/health`
  - `/events/health/prometheus`
  - flux source->dataset->compile

## Smoke tests (manuels)

- run live source GE:
  - `POST /sources/run-live`
- run stocke:
  - `POST /sources/store/save`
- dataset materialise:
  - `POST /datasets/materialize/from-source-run`
- compile depuis run:
  - `POST /compile/from-source-run`
- telemetrie et metrics:
  - `POST /events/recent`
  - `GET /events/health`
  - `GET /events/health/prometheus`

## Post-release

- verifier que `events_total` augmente
- verifier au moins 1 event par categorie clef (`ingestion`, `compile`, `dataset`)
- verifier absence d'erreurs 404 inattendues sur runs stockes
- consigner la version livree + date + responsable

## Liens utiles

- Operations/supervision: `docs/OPERATIONS.md`
- Runbook incident/recovery: `docs/RUNBOOK.md`
- Cas e2e metier: `docs/E2E_CASES.md`
