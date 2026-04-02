# Territorial Compiler — Architecture v4

> Système d'analyse et d'optimisation foncière structuré en 7 couches épistémiques.
> Ce fichier est la source de vérité pour le pipeline Claude ↔ Codex.

---

## Vue d'ensemble

```
Input (parcelle · objectif · portefeuille)
    ↓
[1] Canonical Data Layer
    ↓
[2] Knowledge Graph
    ↓
[3A] Déterministe · [3B] Probabiliste · [3C] Stratégique
    ↓
[4] Optimization Engine
    ↓
[5] Strategic Output Layer
    ↓
[6] Portfolio Intelligence Layer
    ↓
[7] Feedback Loop → revient en [1]
```

---

## Couche 1 — Canonical Data Layer

**Rôle** : Source unique de vérité. Toutes les données brutes normalisées ici avant d'entrer dans le système.

**Données ingérées** :
- Cadastre (parcelles, limites, références)
- Zones PLU / PLUi
- Servitudes (SUP, ERP, inondation, etc.)
- Données marché (prix/m², transactions)
- Historiques (permis, recours, jurisprudence locale)
- Score de confiance par source

**Interface attendue** :
```python
class CanonicalDataLayer:
    def ingest(self, source: str, data: dict) -> CanonicalRecord
    def get_parcelle(self, ref_cadastrale: str) -> CanonicalRecord
    def get_confidence_score(self, record_id: str) -> float
```

**Bricks existantes** : `brick0/fetch.py` (fetch données brutes)

---

## Couche 2 — Knowledge Graph

**Rôle** : Noyau central — tout le système converge ici. Représentation relationnelle de l'ensemble du domaine foncier.

**Entités** :
- Parcelles, zones, plans d'urbanisme, acteurs (promoteurs, mairies, notaires)

**Relations** :
- Dépendances (parcelle → zone → PLU)
- Hiérarchies (commune → EPCI → région)
- Flux (propriétaire → promoteur → mairie)

**Mémoire** :
- Jurisprudence indexée
- Historique des décisions
- Issues et contentieux

**Interface attendue** :
```python
class KnowledgeGraph:
    def add_entity(self, entity_type: str, data: dict) -> str
    def add_relation(self, from_id: str, relation: str, to_id: str)
    def query(self, sparql_or_cypher: str) -> list
    def get_context(self, parcelle_id: str) -> dict  # tout ce qui concerne cette parcelle
```

---

## Couche 3 — Moteurs épistémiques (hiérarchie stricte)

### 3A — Déterministe (certitude = 1.0)
- DSL réglementaire (loi, décrets, PLU)
- Géométrie (calculs de surface, COS, emprise)
- Résultat : règle applicable ou non, sans nuance

### 3B — Probabiliste (certitude = 0.4–0.9)
- Jurisprudence et pratiques administratives
- Score + intervalle de confiance
- Ex : "permis accordé dans 72% des cas similaires"

### 3C — Stratégique (certitude = estimée)
- Analyse de marché, arbitrage
- Hypothèses sur phasage, financement, sortie
- Ex : "TRI estimé à 18% avec hypothesis H1"

**Interface attendue** :
```python
class EpistemicEngine:
    def evaluate_3a(self, rule: str, context: dict) -> DeterministicResult  # certitude=1.0
    def evaluate_3b(self, question: str, context: dict) -> ProbabilisticResult  # score + CI
    def evaluate_3c(self, hypothesis: str, context: dict) -> StrategicResult  # estimé
```

---

## Couche 4 — Optimization Engine

**Pipeline interne** :
```
Scenario Generator → Constraint Solver → Evaluation Engine → Ranking Engine → Strategy Selector
```

1. **Scenario Generator** : génère N scénarios possibles (VEFA, division, surélévation, etc.)
2. **Constraint Solver** : élimine les scénarios illégaux (3A)
3. **Evaluation Engine** : calcule TRI, marge, risque pour chaque scénario
4. **Ranking Engine** : score multicritère (financier + légal + temporel)
5. **Strategy Selector** : sélectionne la décision optimale

---

## Couche 5 — Strategic Output Layer

**Sortie par parcelle** :
- Scénarios classés (top 3–5)
- Légalité (probabilité d'acceptation)
- Acceptabilité politique
- TRI projeté + sensibilités
- Risques identifiés
- Argumentaire structuré

---

## Couche 6 — Portfolio Intelligence Layer

**Sortie multi-actifs** :
- Ranking de portefeuille
- Clustering d'opportunités
- Allocation de capital optimisée
- Détection de pipeline institutionnel

---

## Couche 7 — Feedback Loop (boucle fermée)

```
Décisions → Permis obtenus → Outcomes réels → Canonical Layer → Knowledge Graph → Engines
```

- Re-calibrage continu des scores de confiance
- Système auto-améliorant dans le temps

---

## Test ultime

> 1 000 parcelles en entrée → top 50 opportunités avec stratégie, probabilité d'acceptation, TRI

---

## Mapping bricks Eratos

| Architecture     | Brick actuelle       | Status     |
|------------------|----------------------|------------|
| Layer 1 (Data)   | `brick0/fetch.py`    | Partiel    |
| Layer 2 (Graph)  | —                    | À créer    |
| Layer 3A (DSL)   | `brick2/`            | À vérifier |
| Layer 3B (Proba) | `brick3/`            | À vérifier |
| Layer 3C (Strat) | `brick4/`            | À vérifier |
| Layer 4 (Optim)  | `brick5/`            | À vérifier |
| Layer 5–6 (Out)  | `api/`               | Partiel    |
| Layer 7 (Loop)   | —                    | À créer    |
