# Test reel pipeline GE: source -> run -> dataset -> compile

Ce guide decrit un test bout-en-bout en local avec des appels API concrets.

## 1) Lancer l'API

```bash
uvicorn eratos.api.main:app --reload
```

Dans un second terminal:

```bash
export ERATOS_API_BASE="http://127.0.0.1:8000"
```

Verification rapide:

```bash
curl -sS "$ERATOS_API_BASE/health"
```

## 2) Executer un run live de sources GE

Endpoint: `POST /sources/run-live`

```bash
curl -sS -X POST "$ERATOS_API_BASE/sources/run-live" \
  -H "Content-Type: application/json" \
  -d '{
    "workbook_path": "/Users/thibald/Downloads/sources_geodata_suisse-2.xlsx",
    "territory": "GE",
    "use_case": "parcel",
    "include_legal": true,
    "include_maps": true,
    "max_jobs": 10
  }'
```

Attendu: objet avec `plan` et `live_run`.

## 3) Sauvegarder un run source (persistant)

Endpoint: `POST /sources/store/save`

```bash
curl -sS -X POST "$ERATOS_API_BASE/sources/store/save" \
  -H "Content-Type: application/json" \
  -d '{
    "workbook_path": "/Users/thibald/Downloads/sources_geodata_suisse-2.xlsx",
    "territory": "GE",
    "use_case": "parcel",
    "include_legal": true,
    "include_maps": true,
    "max_jobs": 10,
    "store_dir": "/tmp/eratos/runs",
    "run_id": "ge-parcel-real-001"
  }'
```

Attendu: objet stocke avec `run_id`.

## 4) Materialiser un dataset depuis le run

Endpoint: `POST /datasets/materialize/from-source-run`

```bash
curl -sS -X POST "$ERATOS_API_BASE/datasets/materialize/from-source-run" \
  -H "Content-Type: application/json" \
  -d '{
    "store_dir": "/tmp/eratos/runs",
    "run_id": "ge-parcel-real-001",
    "dataset_store_dir": "/tmp/eratos/datasets",
    "dataset_id": "source_run_jobs",
    "territory": "CH_GE",
    "record_type": "ingestion_job",
    "storage_format": "jsonl"
  }'
```

Attendu: `dataset.row_count` > 0 et `version.version_id`.

## 5) Compiler une parcelle depuis le run stocke

Endpoint: `POST /compile/from-source-run`

```bash
curl -sS -X POST "$ERATOS_API_BASE/compile/from-source-run" \
  -H "Content-Type: application/json" \
  -d '{
    "store_dir": "/tmp/eratos/runs",
    "run_id": "ge-parcel-real-001",
    "parcel_id": "GE_TEST_0001",
    "parcel_label": "Parcelle test GE",
    "include_predictions": true,
    "fact_overrides": {
      "canton": "GE",
      "zone": "Zone5",
      "area_m2": 820,
      "energy_std": "THPE",
      "pdcom_densification": true,
      "plq_height_m": null,
      "roof_type": "standard"
    }
  }'
```

Attendu:

- `context` present
- `reasoning_report` present
- `dsl_solution.status` present
- `report.executive_summary.decision` present

## 6) Verifier les metriques Prometheus

Endpoint: `GET /events/health/prometheus`

```bash
curl -sS "$ERATOS_API_BASE/events/health/prometheus"
```

Attendu: texte Prometheus contenant notamment:

- `eratos_telemetry_events_total`
- metriques par categorie (`ontology`, `ingestion`, `compile`, `dataset`, ...)

## 7) Ordre recommande des appels

1. `/sources/run-live`
2. `/sources/store/save`
3. `/datasets/materialize/from-source-run`
4. `/compile/from-source-run`
5. `/events/health/prometheus`

Ce flux permet de valider un cycle reel GE de l'ingestion jusqu'a la compilation et la supervision.
