# TASK — Définir et exposer l'API v1 versionnée

## Contexte Phase 3
L'API existe mais n'est pas versionnée. Pour la productisation, tous les endpoints critiques doivent être préfixés `/v1/` et les contrats stabilisés.

## Ce que tu dois faire

### 1. Préfixer les routes sous `/v1/`
Dans `api/main.py`, créer un router `v1` avec APIRouter :

```python
from fastapi import APIRouter
v1 = APIRouter(prefix="/v1")
```

Migrer vers `/v1/` les endpoints suivants (garder les anciens pour compatibilité) :

| Endpoint actuel | Endpoint v1 |
|-----------------|-------------|
| `POST /reason` | `POST /v1/reason` |
| `POST /reason/temporal` | `POST /v1/reason/temporal` |
| `POST /compile` | `POST /v1/compile` |
| `GET /ontology/export/turtle` | `GET /v1/ontology/export/turtle` |
| `POST /ontology/query/sparql` | `POST /v1/ontology/query/sparql` |
| `GET /predict/{parcel_id}` | `GET /v1/predict/{parcel_id}` |
| `GET /health` | `GET /v1/health` |
| `POST /report` | `POST /v1/report` |

### 2. Stabiliser les contrats de réponse

Chaque endpoint v1 doit retourner une structure enveloppée :

```python
class V1Response(BaseModel):
    api_version: str = "1.0"
    status: str  # "ok" | "error"
    data: dict | list | None = None
    error: str | None = None
    request_id: str  # UUID généré à chaque requête
```

### 3. Endpoint de version

```
GET /v1/version
→ {"api_version": "1.0", "engine_bricks": 16, "ontology_concepts": N}
```

### 4. Codes d'erreur standardisés

| Code HTTP | Cas |
|-----------|-----|
| 200 | Succès |
| 400 | Payload malformé |
| 404 | Parcelle ou métrique inconnue |
| 422 | Validation Pydantic |
| 500 | Erreur interne (avec message safe) |

### 5. Tests à ajouter
Dans `tests/test_api_v1.py` :
- Test de chaque endpoint `/v1/` en nominal
- Test que les anciens endpoints (sans `/v1/`) répondent encore
- Test de la structure `V1Response` (champs requis présents)
- Test du `request_id` unique par requête

## Conventions
- `from __future__ import annotations` en premier
- Pydantic v2
- Pas de breaking change sur les modèles existants

## Fichiers à créer/modifier
- `eratos/api/main.py` — ajouter le router v1
- `tests/test_api_v1.py` — tests des nouveaux endpoints

## Quand terminé
Dis à l'utilisateur :
> "Codex terminé Phase 3 API v1 — diff prêt pour review Claude"
