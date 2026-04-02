# CLAUDE.md — Eratos Territorial Compiler

## Mon rôle dans ce projet
Je suis l'architecte (CTO). Codex est le senior engineer.
- Je conçois, je spécifie, je review
- Codex implémente, teste, intègre
- On ne touche pas les mêmes fichiers en simultané

## Stack & conventions
- Python 3.11+, typage strict (`from __future__ import annotations`)
- Pydantic v2 pour tous les modèles I/O
- NetworkX pour les graphes (brick2)
- FastAPI pour l'API (api/main.py)
- Pattern défeasible : `Rule` → `Condition` → `Conclusion` → `defeats`
- Références légales suisses : LCI GE, LDTR, LAT, OEREB, RDPPF

## Architecture des bricks

| Brick  | Rôle                              | Owner        |
|--------|-----------------------------------|--------------|
| brick0 | Fetch données Swiss (geo.admin.ch, OEREB, RegBL) | Claude |
| brick1 | NLP — extraction règles PLU       | Codex        |
| brick2 | Ontologie inter-cantonale (NetworkX) | Claude    |
| brick3 | Moteur défeasible (règles GE, VD) | Claude       |
| brick4 | Graph ML — prédictions            | Codex        |
| brick5 | Temporel — versions de règles     | Claude       |
| brick6 | Optimization Engine (à créer)     | Claude       |
| brick7 | Feedback Loop (à créer)           | Codex        |
| api/   | FastAPI endpoints                 | Codex        |
| tests/ | Tests unitaires et intégration    | Codex        |

## Fichiers à ne jamais modifier en parallèle
- `api/main.py` — coordination requise avant de toucher
- `brick3/engine.py` — cœur défeasible, toujours valider avec moi avant

## Interfaces à respecter (ne jamais casser)

```python
# brick3 — DefeasibleSolver
engine.query(metric: str, facts: dict, parcel_id: str) -> dict

# brick2 — OntologyEngine
ontology_engine.learn(auto_integrate: bool) -> dict
ontology_engine.export_json_ld() -> dict

# brick4 — GraphMLEngine
graphml_engine.predict(parcel_id: str) -> list[dict]

# brick0 — SwissGeoDataFetcher
fetcher.fetch_parcel_geometry(egrid: str) -> ParcelGeometryResponse
fetcher.fetch_oereb_restrictions(egrid: str, canton: str) -> OerebRestrictionsResponse
fetcher.fetch_regbl_buildings(egrid: str) -> RegBLBuildingsResponse
```

## Workflow de collaboration

```
[Utilisateur] donne une tâche
      ↓
[Claude] → génère SPEC dans .codex/tasks/
      ↓
[Codex] → implémente → commit dans la brick assignée
      ↓
[Utilisateur] colle le diff ici
      ↓
[Claude] → review → corrections si nécessaire
```

## Quand Codex me passe la main
- Il a modifié brick3/engine.py ou brick2/ontology.py
- Il a changé un type dans brick3/types.py
- Il y a un conflit logique dans les règles défeasibles
- Il ne comprend pas la hiérarchie épistémique (3A/3B/3C)

## Règles épistémiques (hiérarchie stricte)
- **3A Déterministe** : certitude = 1.0 — loi, géométrie, règle LCI codée → brick3
- **3B Probabiliste** : certitude 0.4–0.9 — jurisprudence, pratique admin → brick3 + brick4
- **3C Stratégique** : certitude estimée — marché, arbitrage → brick6 (à créer)

Ne jamais mélanger les niveaux. Une conclusion 3A ne peut pas être défaite par une 3B.
