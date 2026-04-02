# Eratos

Compilateur territorial pour transformer des données foncières suisses en décisions d'investissement immobilier.

## Structure

```text
eratos/
├── brick0/    # Fetch des APIs officielles suisses
├── brick3/    # Moteur de logique défaisable GE/VD
└── api/       # API FastAPI
tests/         # Golden dataset et tests pytest
```

## Installation

```bash
pip install -r requirements.txt
```

## Lancer l'API

```bash
uvicorn eratos.api.main:app --reload
```

Endpoints utiles:

- `POST /reason`
- `GET /health`
- `POST /events/recent`
- `GET /events/health`
- `GET /ontology/export/turtle`
- `POST /ontology/query/sparql`
- `GET /docs`

Exemple de payload (`POST /reason`):

```json
{
  "parcel_id": "CH976380396516",
  "metric": "H_max_m",
  "facts": {
    "canton": "GE",
    "zone": "Zone5",
    "area_m2": 820,
    "energy_std": "THPE",
    "pdcom_densification": true,
    "plq_height_m": null,
    "roof_type": "standard"
  }
}
```

## Supervision locale (telemetrie)

Runbook detaille: `docs/OPERATIONS.md`

Endpoints de supervision:

- `POST /events/recent`
- `GET /events/health`
- `GET /events/health/prometheus` (format metrics texte; selon version, peut etre indisponible)

## Test pipeline reel (GE)

Guide pas-a-pas: `docs/TEST_REAL_PIPELINE.md`

## Exploitation et release

- Runbook operations: `docs/RUNBOOK.md`
- Checklist release: `docs/RELEASE_CHECKLIST.md`
- Cas e2e metier: `docs/E2E_CASES.md`

## Tests

```bash
pytest
```

Le golden dataset couvre les 7 cas juridiques attendus, y compris le cas non-monotonique `GD-07` où la jurisprudence annule l'override PLQ en présence d'une terrasse en toiture.
