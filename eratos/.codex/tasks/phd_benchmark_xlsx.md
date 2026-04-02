# TASK — Benchmark & Métriques — Classeur Excel niveau PhD

## Skill à utiliser
Lire **`.codex/skills/xlsx/SKILL.md`** en entier avant de commencer.

---

## Standard de qualité attendu

Niveau **data scientist senior Palantir** : couleurs industry-standard (bleu = inputs, noir = formules), zéro erreur de formule, sources documentées pour chaque hardcode.

---

## Fichier à produire

`docs/benchmark/eratos_benchmark.xlsx`

---

## Onglets du classeur

### Onglet 1 — "Golden Dataset"
Tableau des 7 cas de test avec colonnes :

| ID | Canton | Zone | area_m2 | PLQ_height_m | roof_type | energy_std | pdcom_densification | Metric | Expected | Actual | Match | Time_ms | Certainty |
|----|--------|------|---------|--------------|-----------|------------|---------------------|--------|----------|--------|-------|---------|-----------|
| GD-01 | GE | Zone5 | 820 | — | standard | standard | False | H_max_m | 10.0 | 10.0 | ✓ | — | 1.0 |
| ... |
| GD-07 | GE | Zone5 | 820 | 14.0 | terrasse | THPE | True | H_max_m | 10.0 | 10.0 | ✓ | — | 1.0 |

**Couleurs** :
- Inputs (bleu `#0000FF`) : Expected, Metric, toutes les colonnes de facts
- Formules (noir `#000000`) : Match (=IF(Expected=Actual,"✓","✗")), colonnes calculées
- Row GD-07 en surbrillance jaune (cas non-monotonique clé)

**Formules à inclure** :
- `Precision = COUNTIF(Match,"✓") / COUNTA(Match)` → en bas du tableau
- `Avg_Certainty = AVERAGE(Certainty)` → en bas
- `Avg_Time_ms = AVERAGE(Time_ms)` → en bas

### Onglet 2 — "Performance"
Tableau de scalabilité avec colonnes :

| N_parcelles | N_rules | N_facts_avg | Time_ms_avg | Time_ms_p95 | Memory_MB | O_theoretical |
|-------------|---------|-------------|-------------|-------------|-----------|---------------|

- `O_theoretical = n_rules^2 * n_facts_avg` (formule noire)
- Graphique courbe : Time_ms_avg vs N_parcelles (ligne bleue) + O_theoretical (ligne grise)
- Note source : "Source: pytest benchmark, tests/test_brick3.py, Avril 2026"

### Onglet 3 — "Comparatif"
Tableau comparatif avec les approches alternatives :

| Critère | OWL DL | Systèmes experts | LLM (GPT-4) | Eratos |
|---------|--------|-----------------|-------------|--------|
| Non-monotonique | ✗ | Partiel | ~ | ✓ |
| Trace légale reproductible | ✗ | ✗ | ✗ | ✓ |
| Versioning temporel | ✗ | ✗ | ✗ | ✓ |
| RDF/SPARQL export | ✓ | ✗ | ✗ | ✓ |
| Cantons couverts | N/A | 1 | N/A | 2 |
| Précision golden dataset | — | — | ~60%* | 100% |
| Temps moyen (ms) | >1000 | 50 | 800 | X |

*Estimation — non testé formellement

**Couleurs** :
- ✓ en vert `#00AA00`, ✗ en rouge `#CC0000`
- Colonne Eratos en fond bleu très léger `#E8F0FE`

### Onglet 4 — "Roadmap Progress"
Tableau de suivi de la Roadmap 90J :

| Phase | Item | Statut | Date cible | Brick(s) | Owner |
|-------|------|--------|------------|----------|-------|
| Phase 1 | Export RDF/Turtle | ✅ Terminé | J30 | brick2 | Claude |
| Phase 1 | Endpoint SPARQL | ✅ Terminé | J30 | brick2, api | Claude |
| Phase 2 | Validation sources | ✅ Terminé | J60 | brick0 | Codex |
| Phase 2 | Journalisation runs | ✅ Terminé | J60 | telemetry | Codex |
| Phase 3 | API v1 | 🔄 En cours | J90 | api | Codex |
| Phase 3 | Tests e2e | 🔄 En cours | J90 | tests | Codex |
| Phase 3 | Runbook | 🔄 En cours | J90 | docs | Codex |

- Graphique barres horizontales : progression Phase 1/2/3 (% complété)

### Onglet 5 — "API Contract"
Documentation du contrat API v1 :

| Endpoint | Method | Input | Output | Status code | Description |
|----------|--------|-------|--------|-------------|-------------|
| /v1/reason | POST | ReasonRequest | V1Response | 200/422 | Raisonnement défaisable |
| /v1/compile | POST | CompileRequest | V1Response | 200/422 | Flux complet |
| /v1/ontology/export/turtle | GET | — | text/turtle | 200 | Export RDF |
| /v1/ontology/query/sparql | POST | SPARQLQuery | V1Response | 200/400 | Requête SPARQL |
| /v1/predict/{parcel_id} | GET | path param | V1Response | 200/404 | Prédiction KNN |
| /v1/health | GET | — | {"status":"ok"} | 200 | Santé |
| /v1/version | GET | — | VersionInfo | 200 | Version |

---

## Conventions Excel (non négociables)

- Police : Arial dans tout le classeur
- Blue text `RGB(0,0,255)` : inputs hardcodés
- Black text `RGB(0,0,0)` : toutes les formules
- Zéro erreur `#REF! / #DIV/0! / #N/A` — vérifier chaque cellule
- Chaque hardcode commenté : "Source: golden_dataset.py, tests/test_brick3.py, Avril 2026"
- En-têtes de colonnes : gras, fond bleu `#1E2761`, texte blanc

---

## Quand terminé
Dis à l'utilisateur :
> "Codex terminé — benchmark Excel PhD prêt. Diff disponible pour review Claude."
