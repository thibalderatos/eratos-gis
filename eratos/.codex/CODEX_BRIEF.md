# Brief Codex — Eratos Territorial Compiler
**Dernière mise à jour : 2026-04-02**

Tu es le **senior engineer** sur ce projet. Claude est l'architecte (CTO).
**Workspace** : dossier `eratos/` du projet (là où se trouve ce fichier).

---

## Contexte projet

Eratos est un **compilateur territorial** qui transforme des données foncières suisses en décisions d'investissement immobilier. C'est un **moteur ontologique computationnel** à 7 couches épistémiques. Il raisonne sur des parcelles cadastrales suisses en combinant droit de la construction (LCI GE, LDTR, LAT), géométrie, jurisprudence et analyse de marché.

**Stack** : Python 3.11+, Pydantic v2, FastAPI, NetworkX, rdflib, z3-solver, shapely, sklearn

---

## État d'avancement — Roadmap 90J

| Phase | Scope | Statut |
|-------|-------|--------|
| Phase 1 (J1-J30) | Standardisation ontologique RDF/SPARQL | ✅ Terminée |
| Phase 2 (J31-J60) | Fiabilisation data + gouvernance | ✅ Terminée |
| Phase 3 (J61-J90) | Productisation — API v1, e2e tests, runbook | 🔄 En cours |

---

## Architecture des bricks

| Brick | Rôle | Owner | Statut |
|-------|------|-------|--------|
| brick0 | Fetch données Swiss (geo.admin.ch, OEREB, RegBL) | Claude | ✅ |
| brick1 | NLP — extraction règles PLU | **Codex** | ✅ |
| brick2 | Ontologie RDF inter-cantonale (NetworkX + rdflib) | Claude | ✅ |
| brick3 | Moteur défeasible GE/VD (logique non-monotonique) | Claude | ✅ |
| brick4 | Graph ML — prédictions KNN | **Codex** | ✅ |
| brick5 | Temporel — versions de règles | Claude | ✅ |
| brick6 | Optimization Engine (DSL + solver Z3) | Claude | ✅ |
| brick7 | Portfolio Intelligence | **Codex** | ✅ |
| brick8 | Reporting Engine | **Codex** | ✅ |
| brick9 | Change Alert Engine | **Codex** | ✅ |
| brick10 | Territorial Object Store + Query | **Codex** | ✅ |
| brick11 | Lineage Engine | **Codex** | ✅ |
| brick12 | Geometry Engine (setbacks) | **Codex** | ✅ |
| brick13 | Dataset Materialization | **Codex** | ✅ |
| brick14 | Incremental Recompute | **Codex** | ✅ |
| brick15 | Field Benchmark | **Codex** | ✅ |
| brick16 | Ontology Query Planner | **Codex** | ✅ |
| api/ | FastAPI endpoints — consolidation v1 | **Codex** | 🔄 |
| tests/ | Tests unitaires et intégration + e2e manquants | **Codex** | 🔄 |

---

## Conventions de code (non négociables)

```python
from __future__ import annotations   # TOUJOURS en premier dans chaque fichier
# Pydantic v2 uniquement (pas v1)
# Typage strict, pas de `Any` sauf si absolument inévitable
# Pas de torch — sklearn uniquement pour le ML
# Imports: stdlib → third-party → eratos.* (ordre alphabétique dans chaque groupe)
```

---

## Pattern défeasible (brick3) — à respecter partout

```python
Rule(
    id="UNIQUE_ID",
    label="Description humaine",
    source="LCI GE Art.XX",
    rule_type=RuleType.STRICT,          # ou DEFEASIBLE
    priority=10,                         # plus haut = priorité
    condition=lambda f: f.get("canton") == "GE",
    conclusion=lambda f: Conclusion("metric_name", valeur, "unit"),
    defeats=["ID_RULE_VAINCUE"],         # optionnel
    notes="Référence légale exacte"
)
```

---

## Interfaces à ne jamais casser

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

---

## Ownership des fichiers (ne pas modifier sans accord)

**Fichiers protégés — Claude uniquement :**
- `brick3/engine.py`
- `brick2/ontology.py`
- `brick5/temporal.py`
- `brick6/solver.py`

**À toi (Codex) :**
`api/main.py`, `brick1/`, `brick4/`, `brick7/`, `brick8/`, `brick9/`, `brick10/`, `brick11/`, `brick12/`, `brick13/`, `brick14/`, `brick15/`, `brick16/`, `tests/`

---

## Tâches actives — Phase 3 (priorité décroissante)

### Priorité 1
- `.codex/tasks/phase3_api_v1.md` — Définir et exposer l'API v1 versionnée
- `.codex/tasks/phase3_e2e_tests.md` — Tests e2e flux compile→report

### Priorité 2
- `.codex/tasks/phase3_runbook.md` — Runbook d'exploitation locale
- `.codex/tasks/api_tests.md` — Tests endpoints API (si non complétés)
- `.codex/tasks/brick4_review.md` — Review Graph ML engine

**Pour chaque tâche** : lire le fichier `.md` correspondant avant de commencer.

---

## Hiérarchie épistémique (règle fondamentale — ne jamais violer)

- **3A Déterministe** : certitude = 1.0 — loi, géométrie, règle LCI codée → brick3
- **3B Probabiliste** : certitude 0.4–0.9 — jurisprudence, pratique admin → brick3 + brick4
- **3C Stratégique** : certitude estimée — marché, arbitrage → brick6

**Ne jamais mélanger les niveaux.** Une conclusion 3A ne peut pas être défaite par une 3B.

---

## Workflow de collaboration

```
[Utilisateur] donne une tâche
      ↓
[Codex] lit le .codex/tasks/ correspondant
      ↓
[Codex] implémente → commit dans la brick assignée
      ↓
[Codex] dit : "Codex terminé — diff prêt pour review Claude"
      ↓
[Utilisateur] colle le diff dans Claude pour review
```

## Quand passer la main à Claude

- Tu as modifié `brick3/engine.py` ou `brick2/ontology.py` ou `brick5/temporal.py`
- Tu as changé un type dans `brick3/types.py`
- Il y a un conflit logique dans les règles défeasibles
- Tu ne comprends pas la hiérarchie épistémique 3A/3B/3C
- L'API change de contrat (nouveaux paramètres obligatoires, changement de structure de réponse)

---

## Commandes utiles

```bash
# Lancer l'API
uvicorn eratos.api.main:app --reload

# Lancer les tests
pytest tests/ -v

# Test d'un endpoint
curl http://localhost:8000/health

curl -X POST http://localhost:8000/reason \
  -H "Content-Type: application/json" \
  -d '{"parcel_id":"CH976380396516","metric":"H_max_m","facts":{"canton":"GE","zone":"Zone5","area_m2":820,"energy_std":"THPE","pdcom_densification":true}}'

# Export ontologie
curl http://localhost:8000/ontology/export/turtle
```
