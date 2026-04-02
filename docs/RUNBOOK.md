# RUNBOOK

Runbook d'exploitation locale pour lancer, tester et diagnostiquer Eratos sans connaissance interne du code.

## Prerequis

- Python 3.9+ disponible localement
- `pip`
- workspace ouvert depuis la racine du projet
- optionnel : un fichier sources suisse local, par defaut :
  - `/Users/thibald/Documents/eratos-gis/sources_geodata_suisse-2.xlsx`
  - fallback : `/Users/thibald/Downloads/sources_geodata_suisse-2.xlsx`

## Installation

Depuis la racine du repo :

```bash
pip install -r requirements.txt
```

## Lancer l'API en local

```bash
uvicorn eratos.api.main:app --reload --port 8000
```

Verification minimale :

```bash
curl -sS http://127.0.0.1:8000/health
```

Attendu :

```json
{"status":"ok"}
```

Verification `v1` :

```bash
curl -sS http://127.0.0.1:8000/v1/health
```

## Lancer les tests

Tous les tests :

```bash
pytest tests/ -v
```

Une brique precise :

```bash
pytest tests/test_brick3.py -v
```

API `v1` uniquement :

```bash
pytest tests/test_api_v1.py -v
```

Resume rapide :

```bash
pytest tests/ --tb=short -q
```

## Scenarios complets

### 1. Zone 5 standard

Cas rapide purement reglementaire :

```bash
curl -sS -X POST http://127.0.0.1:8000/v1/reason \
  -H "Content-Type: application/json" \
  -d '{
    "parcel_id": "CH976380396516",
    "metric": "IUS",
    "facts": {
      "canton": "GE",
      "zone": "Zone5",
      "area_m2": 820,
      "energy_std": "THPE",
      "pdcom_densification": true
    }
  }'
```

Attendu :

- enveloppe `v1` avec `status = ok`
- `data.query = "IUS"`
- decision finale presente

### 2. Override PLQ

Compilation standard avec faits explicites :

```bash
curl -sS -X POST http://127.0.0.1:8000/v1/compile \
  -H "Content-Type: application/json" \
  -d '{
    "parcel_id": "P_PLQ_OVERRIDE",
    "facts": {
      "canton": "GE",
      "zone": "Zone5",
      "area_m2": 820,
      "plq_height_m": 18.0,
      "roof_type": "standard"
    },
    "include_predictions": false
  }'
```

Attendu :

- `reasoning_report` present
- `dsl_solution` present
- `report.executive_summary` present

### 3. Cas GD-07 jurisprudence

Le golden dataset garde le cas non monotone ou la jurisprudence annule l'override PLQ.

```bash
pytest tests/test_brick3.py -k "GD-07 or gd07" -v
```

Attendu :

- les tests `GD-07` passent
- la preuve montre que l'override PLQ est defaite dans ce contexte

## Pipeline reel GE

### Option rapide : bootstrap end-to-end

Endpoint unique recommande :

```bash
curl -sS -X POST http://127.0.0.1:8000/bootstrap/ge/full \
  -H "Content-Type: application/json" \
  -d '{
    "parcel_id": "P_GE_REAL",
    "parcel_label": "Parcelle GE test",
    "execution_mode": "live",
    "include_predictions": false
  }'
```

Attendu :

- `plan`
- `stored_run`
- `dataset`
- `compiled_object`
- `reasoning_report`
- `dsl_solution`
- `geometry_envelope`
- `provenance_graph`

### Option detaillee : etapes explicites

1. Profil de sources GE :

```bash
curl -sS http://127.0.0.1:8000/sources/profile/ge
```

2. Run live du bundle GE :

```bash
curl -sS -X POST http://127.0.0.1:8000/sources/profile/ge/run-live \
  -H "Content-Type: application/json" \
  -d '{
    "execution_mode": "live",
    "max_jobs_per_use_case": 3,
    "max_jobs_total": 10
  }'
```

3. Materialisation dataset :

```bash
curl -sS -X POST http://127.0.0.1:8000/datasets/materialize/from-source-run \
  -H "Content-Type: application/json" \
  -d '{
    "store_dir": ".eratos_storage/brick0/ingestion_runs",
    "run_id": "A_REMPLACER",
    "dataset_store_dir": ".eratos_storage/brick13/datasets",
    "dataset_id": "source_run_jobs",
    "territory": "CH_GE",
    "record_type": "ingestion_job",
    "storage_format": "jsonl"
  }'
```

4. Compilation depuis run stocke :

```bash
curl -sS -X POST http://127.0.0.1:8000/compile/from-source-run \
  -H "Content-Type: application/json" \
  -d '{
    "store_dir": ".eratos_storage/brick0/ingestion_runs",
    "run_id": "A_REMPLACER",
    "parcel_id": "GE_TEST_0001",
    "parcel_label": "Parcelle test GE",
    "include_predictions": false,
    "fact_overrides": {
      "canton": "GE",
      "zone": "Zone5",
      "area_m2": 820,
      "energy_std": "THPE",
      "pdcom_densification": true
    }
  }'
```

## Endpoints de supervision

Etat general :

```bash
curl -sS http://127.0.0.1:8000/health
curl -sS http://127.0.0.1:8000/v1/health
```

Journal et supervision :

```bash
curl -sS http://127.0.0.1:8000/events/health
curl -sS -X POST http://127.0.0.1:8000/events/recent \
  -H "Content-Type: application/json" \
  -d '{"limit": 20}'
curl -sS http://127.0.0.1:8000/events/health/prometheus
```

Ontologie :

```bash
curl -sS http://127.0.0.1:8000/ontology/export/turtle
curl -sS -X POST http://127.0.0.1:8000/ontology/query/sparql \
  -H "Content-Type: application/json" \
  -d '{"query":"PREFIX er: <https://eratos.ai/ontology/> SELECT ?s WHERE { ?s a er:Concept . } LIMIT 2"}'
```

Qualite des sources :

```bash
curl -sS "http://127.0.0.1:8000/sources/quality?workbook_path=/Users/thibald/Downloads/sources_geodata_suisse-2.xlsx"
```

## Variables de configuration

Variables principales definies dans [config.py](/Users/thibald/Documents/eratos-gis/eratos/config.py) :

- `ERATOS_ENV`
  - `dev` par defaut
  - `prod` possible
- `ERATOS_STORAGE_ROOT`
  - racine globale de stockage
- `ERATOS_STORAGE_ROOT_DEV`
  - override racine dev
- `ERATOS_STORAGE_ROOT_PROD`
  - override racine prod
- `ERATOS_SOURCES_WORKBOOK`
  - chemin du classeur sources
- `ERATOS_INGESTION_STORE_DIR`
  - repertoire des runs `brick0`
- `ERATOS_OBJECT_STORE_DIR`
  - repertoire des objets `brick10`
- `ERATOS_DATASET_STORE_DIR`
  - repertoire des datasets `brick13`
- `ERATOS_EVENT_LOG_DIR`
  - repertoire du journal d'evenements

Exemple local :

```bash
export ERATOS_ENV=dev
export ERATOS_STORAGE_ROOT="$PWD/.eratos_storage"
export ERATOS_SOURCES_WORKBOOK="/Users/thibald/Downloads/sources_geodata_suisse-2.xlsx"
```

## Diagnostic des problemes courants

| Symptome | Cause probable | Solution |
| --- | --- | --- |
| `ModuleNotFoundError: eratos` | commande lancee hors racine du projet | relancer depuis `/Users/thibald/Documents/eratos-gis` |
| `422 Unprocessable Entity` | payload malforme ou champ manquant | verifier `parcel_id`, `metric`, `facts`, types JSON |
| `stored_run_not_found` | mauvais `run_id` ou mauvais `store_dir` | lister via `/sources/store/list`, puis reutiliser le bon identifiant |
| `reasoning_steps: []` | contexte trop pauvre | ajouter au minimum `canton` et `zone` |
| `/v1/predict/{parcel_id}` retourne `[]` | parcelle inconnue dans le graphe ML | tester avec une parcelle connue ou enrichir le contexte/dataset |
| `/sources/quality` retourne des invalides | workbook incomplet ou sources sans endpoint exploitable | verifier le classeur et les colonnes `endpoint/url` |
| aucune metrique Prometheus | peu ou pas d'evenements journalises | lancer un appel metier, puis reconsulter `/events/health/prometheus` |
| `500 Internal Server Error` | erreur metier ou environnement | relancer avec `uvicorn eratos.api.main:app --reload --log-level debug` |

## Checklist de reprise rapide

1. verifier `/health`
2. verifier `/events/health`
3. verifier le workbook via `/sources/quality`
4. rejouer `POST /bootstrap/ge/full`
5. si besoin, relancer uniquement les tests cibles :

```bash
pytest tests/test_api_v1.py -v
pytest tests/test_api_ge_bootstrap.py -v
pytest tests/test_api_telemetry.py -v
```

## Liens utiles

- pipeline reel GE : [TEST_REAL_PIPELINE.md](/Users/thibald/Documents/eratos-gis/docs/TEST_REAL_PIPELINE.md)
- supervision : [OPERATIONS.md](/Users/thibald/Documents/eratos-gis/docs/OPERATIONS.md)
- checklist release : [RELEASE_CHECKLIST.md](/Users/thibald/Documents/eratos-gis/docs/RELEASE_CHECKLIST.md)
- cas e2e : [E2E_CASES.md](/Users/thibald/Documents/eratos-gis/docs/E2E_CASES.md)
