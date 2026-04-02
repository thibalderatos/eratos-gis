# TASK — White Paper académique niveau PhD
## "Eratos: A Defeasible Ontological Engine for Swiss Territorial Law"

## Skill à utiliser
Lire **`.codex/skills/docx/SKILL.md`** en entier avant de commencer.
Lire **`.codex/skills/pdf/SKILL.md`** pour la conversion finale en PDF.

---

## Standard de qualité attendu

Ce document doit atteindre le niveau d'un **senior researcher chez Palantir** ou d'une **thèse de doctorat en informatique** soumise à une conférence ACL/AAAI/ISWC. Chaque section doit être rigoureuse, précise et citer des travaux académiques réels.

---

## Fichier à produire

`docs/whitepaper/eratos_whitepaper.docx` (puis export PDF)

---

## Structure du document (30-40 pages)

### Abstract (300 mots)
- Problème : le droit de la construction suisse est non-monotonique, multi-cantonal, et change dans le temps
- Contribution : moteur de raisonnement défaisable avec ontologie inter-cantonale RDF
- Résultats : golden dataset de 7 cas juridiques, reproductibilité complète
- Mots-clés : defeasible logic, legal reasoning, ontology learning, territorial intelligence

### 1. Introduction
- Contexte : fragmentation réglementaire suisse (26 cantons, LCI GE, LDTR, LAT, OEREB)
- Problème de recherche : comment automatiser un raisonnement juridique correct sur des règles conflictuelles ?
- Contributions listées :
  1. Moteur de raisonnement défaisable formalisé (brick3)
  2. Ontologie inter-cantonale auto-induite (brick2)
  3. Pipeline source→décision reproductible
  4. Golden dataset de 7 cas avec cas non-monotonique GD-07
- Plan de l'article

### 2. Background & Related Work
Citer et comparer avec :
- **Prakken & Sartor (1997)** — "Argument-based extended defeasible reasoning" *Journal of Logic and Computation*
- **Governatori et al. (2004)** — "Defeasible Logic for Legal Reasoning" *Artificial Intelligence and Law*
- **Lam & Governatori (2009)** — "Compliance checking with defeasible logic"
- **Maedche & Staab (2001)** — "Ontology Learning for the Semantic Web" *IEEE Intelligent Systems*
- **Noy & McGuinness (2001)** — "Ontology Development 101"
- **Berman & Hafner (1987)** — "The Potential of Artificial Intelligence to Help Solve the Crisis in our Legal System"
- Comparaison avec OWL/RDF standards (W3C), SPARQL, LegalXML, ODRL

Expliquer pourquoi les approches existantes (systèmes experts classiques, OWL DL) sont insuffisantes pour le droit de la construction suisse.

### 3. Formal Model

#### 3.1 Defeasible Logic Framework
Définir formellement :

```
Définition 1 (Règle défaisable) :
Une règle r = ⟨id, type, priority, cond, concl, defeats⟩ où :
  - type ∈ {STRICT, DEFEASIBLE, DEFEATER, PRESUMPTION}
  - priority ∈ ℕ (ordre partiel sur les règles)
  - cond : FactBase → {⊤, ⊥}
  - concl : FactBase → Conclusion
  - defeats ⊆ {id_i} ensemble des règles vaincues

Définition 2 (Argument) :
Un argument A est un tuple ⟨R, C⟩ où R est un ensemble de règles
et C est la conclusion supportée, construit par chaînage avant.

Définition 3 (Attaque) :
Un argument A attaque B si A contient une règle dont defeats ∩ rules(B) ≠ ∅
et priority(A) ≥ priority(B).

Théorème 1 (Terminaison) :
Le solveur Eratos termine en O(n² · m) où n = |rules| et m = |facts|.
```

#### 3.2 Hiérarchie épistémique
Formaliser les trois niveaux (certitude = 1.0 / 0.4-0.9 / estimée) avec justification formelle de pourquoi 3A ne peut pas être défaite par 3B.

#### 3.3 Ontologie inter-cantonale
Définir formellement :
- ConceptNode, RelationType (IS_A, EQUIVALENT_TO, OVERRIDES, etc.)
- Mesure de similarité fonctionnelle entre concepts cantonaux
- Algorithme d'induction d'équivalences

### 4. Architecture système (les 7 couches)
Reproduire le schéma de ARCHITECTURE.md en prose académique avec justifications de design.

Inclure un diagramme ASCII ou figure montrant le flux :
```
Input → [1] Canonical Data → [2] Knowledge Graph → [3A/3B/3C] Moteurs →
[4] Optimization → [5] Output → [6] Portfolio → [7] Feedback Loop
```

### 5. Implémentation

#### 5.1 Brick3 — DefeasibleSolver
Pseudocode formel de l'algorithme de résolution (argument game).

#### 5.2 Brick2 — OntologyEngine
Algorithme d'induction d'équivalences inter-cantonales.

#### 5.3 API et endpoints
Contrat API v1 documenté formellement.

### 6. Évaluation

#### 6.1 Golden Dataset
Tableau des 7 cas du golden dataset :

| ID | Canton | Zone | PLQ | Jurisprudence | H_max attendu | Résultat Eratos | ✓/✗ |
|----|--------|------|-----|---------------|--------------|-----------------|-----|
| GD-01 | GE | Zone5 | — | — | 10.0m | 10.0m | ✓ |
| ... | | | | | | | |
| GD-07 | GE | Zone5 | 14m | Terrasse | 10.0m | 10.0m | ✓ |

#### 6.2 Métriques
- Précision, rappel, F1 sur le golden dataset
- Temps de raisonnement par cas (ms)
- Scalabilité : N parcelles → temps de traitement

#### 6.3 Discussion des limites
- Couverture actuelle : GE et VD uniquement (16 cantons restants)
- Données de jurisprudence : dépendance aux sources officielles

### 7. Cas d'usage — Exemple complet
Parcelle CH976380396516 : end-to-end walkthrough avec trace de raisonnement complète.

### 8. Conclusion & Travaux futurs
- Résumé des contributions
- Travaux futurs : extension à 26 cantons, apprentissage actif, interface NLP

### Références (format ACM)
Toutes les références citées dans le texte, format académique strict.

---

## Standards de rédaction

- Prose académique anglaise (ou française selon choix) — pas de bullet points dans les sections de contenu
- Définitions formelles en LaTeX-style (via ReportLab ou docx math)
- Figures/tableaux numérotés avec légendes
- Citations entre crochets [1], [2], etc.
- Table des matières automatique
- En-tête : "Eratos Technical White Paper — Confidentiel" + numéro de page
- Police : Times New Roman 11pt pour le body, Arial pour les headings

---

## Niveau de rigueur attendu

Chaque affirmation doit être soit :
1. Prouvée formellement
2. Supportée par une expérience reproductible
3. Citée depuis la littérature

Aucune vague assertion du type "le système est performant" — uniquement des chiffres mesurés.

---

## Quand terminé
Dis à l'utilisateur :
> "Codex terminé — white paper PhD prêt. Diff disponible pour review Claude."
