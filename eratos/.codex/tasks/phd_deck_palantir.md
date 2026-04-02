# TASK — Deck de présentation niveau Palantir / conférence PhD

## Skill à utiliser
Lire **`.codex/skills/pptx/SKILL.md`** en entier avant de commencer.
Lire aussi **`.codex/skills/pptx/pptxgenjs.md`** pour la création from scratch.

---

## Standard de qualité attendu

Niveau **principal engineer presenting at Palantir TechForum** ou **thèse de doctorat soutenue devant jury international**. Aucune slide d'amateur : chaque slide a une thèse précise, des données mesurées, et un design sobre mais impactant.

---

## Fichier à produire

`docs/deck/eratos_technical_deck.pptx`

---

## Palette de couleurs

**Midnight Executive** (choix pour ce domaine technique/légal) :
- Primary : `#1E2761` (navy profond)
- Secondary : `#CADCFC` (ice blue pour textes secondaires)
- Accent : `#FFFFFF` (blanc pour textes principaux)
- Background body : `#0A0F2E` (quasi-noir pour slides de contenu)
- Background title : `#1E2761` pour ouverture/fermeture

---

## Structure du deck (18-22 slides)

### Slide 1 — Title (dark background)
**Titre** : "Eratos: A Defeasible Ontological Engine for Swiss Territorial Law"
**Sous-titre** : "Computational Legal Reasoning at Scale"
**Footer** : Version confidentielle — Avril 2026

### Slide 2 — The Problem (1 seule phrase + visuel)
> Swiss building law is non-monotonic, multi-cantonal, and temporally versioned.
> Classical reasoning fails.

Visualiser : 3 règles en conflit → résultat incorrect avec logique classique → résultat correct avec logique défaisable

### Slide 3 — The GD-07 Case (exemple choc)
Montrer visuellement le cas non-monotonique :
```
Zone5 → H=10m   [règle générale]
  + PLQ → H=14m  [exception locale #1]
    + Jurisprudence terrasse → H=10m  [exception #2]
```
"This is what we're solving."

### Slide 4 — Our Approach
Schéma des 7 couches architecturales. Sobre, lisible, pas de jargon inutile.

### Slide 5 — Formal Foundation
**"We don't approximate. We prove."**
- Citer Prakken & Sartor (1997)
- Théorème de terminaison O(n² · m)
- Hiérarchie épistémique 3A/3B/3C avec justification formelle

### Slide 6 — The Defeasible Solver (brick3)
Pseudocode minimaliste de l'argument game. Architecture : RuleBase + FactBase + Defeater + Solver + ProofTree.

### Slide 7 — The Ontology Engine (brick2)
PLQ (GE) ≡ PPA (VD) — exemple d'équivalence inter-cantonale induite automatiquement.
Schéma graphe NetworkX avec quelques nœuds clés.

### Slide 8 — The API (contrat v1)
Endpoints critiques avec exemple de payload et réponse. Code snippet minimaliste.

### Slide 9 — Golden Dataset
Tableau des 7 cas avec ✓/✗. 100% de précision. Insister sur GD-07.

### Slide 10 — Performance Metrics
| Métrique | Valeur |
|----------|--------|
| Précision golden dataset | 100% |
| Temps moyen par parcelle | X ms |
| Bricks actives | 16 |
| Endpoints API | N |
| Cantons couverts | 2 (GE, VD) |

### Slide 11 — Architecture Deep Dive
Couches 1→7 avec détail des bricks par couche.

### Slide 12 — Scalability
Graphique : N parcelles en entrée → temps de traitement. Courbe O(n²·m) vs mesuré.

### Slide 13 — Technical Differentiation
Tableau comparatif vs alternatives (OWL DL, systèmes experts, LLM naïf) :
| Critère | OWL DL | LLM | Eratos |
|---------|--------|-----|--------|
| Non-monotonique | ✗ | ~ | ✓ |
| Trace légale | ✗ | ✗ | ✓ |
| Temporel | ✗ | ✗ | ✓ |
| Reproductible | ✓ | ✗ | ✓ |

### Slide 14 — Roadmap 90J — Phase 3 en cours
Tableau Roadmap avec statuts. Insister sur ce qui reste (API v1, e2e tests, runbook).

### Slide 15 — Use Case End-to-End
Parcelle CH976380396516 : de l'EGRID à la décision d'investissement. Timeline visuelle.

### Slide 16 — Limitations & Honest Assessment
"We don't oversell."
- 2 cantons couverts sur 26
- Dépendance aux APIs officielles suisses
- Jurisprudence : couverture partielle

### Slide 17 — Next Steps
- Extension 26 cantons
- Layer 2 (Knowledge Graph complet)
- Feedback Loop (Layer 7)
- Déploiement production

### Slide 18 — Thank You / Q&A (dark background)
Logo Eratos. Contact. "The code is the proof."

---

## Design guidelines (niveau Palantir)

- **Pas de bullet points en cascade** — une idée = un visuel + une phrase
- **Contraste fort** : texte blanc sur fond sombre
- **Données mesurées uniquement** — jamais "performant" ou "efficace" sans chiffre
- **Code snippets** : monospace, fond légèrement plus clair que background
- **Schémas** : pas de clipart, uniquement des diagrammes de flux propres
- **Footnotes** : source académique sur chaque slide qui cite un travail externe

---

## Quand terminé
Dis à l'utilisateur :
> "Codex terminé — deck Palantir PhD prêt. Diff disponible pour review Claude."
